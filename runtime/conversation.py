from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from gateway.ccr.providers.openai_compatible import OpenAICompatibleProvider, ProviderRequest
from infra.identity import new_id
from infra.conversation_store import ConversationStore
from infra.endpoints import ccr_base_url
from infra.model_gateway import ModelGateway, ModelResult
from infra.scheduler import Scheduler, SessionMeta
from infra.sessions import Session
from infra.tasks import Task


class ConversationService:
    def __init__(self, model, provider=None, profile=None):
        self.model = model
        self.profile = profile or json.loads(Path(os.environ.get(
            "MRLC_CONVERSATION_PROFILE", str(Path(__file__).resolve().parents[1] /
                                            "plugins/dev/profile/conversation.json"))).read_text())
        self.provider = provider or OpenAICompatibleProvider(
            "ccr-conversation", ccr_base_url(),
            api_key_env="CCR_API_KEY",
            timeout_seconds=120)
        self.model_binding = self.profile.get("model_binding", "router-managed")
        roles = self.profile["roles"]
        if len({role["role_id"] for role in roles}) != len(roles) or sum(
                role["role_id"] == self.profile["coordinator"] for role in roles) != 1:
            raise ValueError("conversation profile requires unique roles and one coordinator")
        self.gateway = ModelGateway({}, database_path=model.database_path)
        self.stop = threading.Event()
        self.thread = None
        with model.connect() as conn:
            ConversationStore.initialize(conn)
            scheduler = Scheduler.from_connection(conn)
            scheduler.save_in_connection(conn)

    def enqueue(self, conn, project_id, actor_id, content, reply_to):
        if not project_id:
            raise ValueError("project_id required")
        if reply_to is not None and not conn.execute(
                "SELECT 1 FROM conversation_messages WHERE message_id=? AND project_id=?",
                (reply_to, project_id)).fetchone():
            raise ValueError("reply target unavailable in project")
        members = list(conn.execute("SELECT * FROM conversation_members WHERE project_id=?", (project_id,)))
        if not members:
            for role in self.profile["roles"]:
                session = Session(new_id("session"), project_id, "dev", role["role_id"])
                self.model.infra.sessions.create_in_connection(conn, session)
                ConversationStore.add_member(conn, project_id, role, session.session_id,
                                             self.profile["version"],
                                             role["role_id"] == self.profile["coordinator"])
            members = list(conn.execute("SELECT * FROM conversation_members WHERE project_id=?", (project_id,)))
        mentions = re.findall(r"(?<!\w)@([\w.-]+)", content)
        selected = [member for member in members if member["role_id"] in mentions]
        if mentions and (len(set(mentions)) != 1 or len(selected) != 1):
            raise ValueError("mention exactly one registered project role")
        if not mentions:
            selected = [member for member in members if any(
                keyword.casefold() in content.casefold() for keyword in json.loads(member["keywords"]))]
        reason = "explicit_mention" if mentions else "module_responsibility"
        if len(selected) != 1:
            selected = [member for member in members if member["coordinator"]]
            reason = "coordinator_clarification"
        if len(selected) != 1:
            raise ValueError("profile requires one coordinator")
        member = selected[0]
        message_id = new_id("event")
        task = Task(new_id("task"), project_id, content[:120], "CREATED")
        self.model.infra.tasks.create_in_connection(conn, task)
        self.model.infra.tasks.transition_in_connection(conn, task.task_id, "CREATED", "RUNNABLE")
        ConversationStore.add_message(conn, message_id, project_id, actor_id, content, member["role_id"],
                                      member["session_id"], task.task_id, reply_to, reason)
        scheduler = Scheduler.from_connection(conn)
        try:
            existing = scheduler.get(member["session_id"])
        except KeyError:
            existing = None
        if existing is None or existing.slot_state in {"NONE", "PARKED"}:
            scheduler.enqueue(SessionMeta(member["session_id"], project_id, 0), now=int(time.time()))
            scheduler.save_in_connection(conn)
        return {"message_id": message_id, "role_id": member["role_id"], "session_id": member["session_id"],
                "task_id": task.task_id, "state": "QUEUED", "route_reason": reason,
                "content": content, "reply_to": reply_to}

    def start(self):
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=4)

    def _loop(self):
        while not self.stop.wait(.5):
            try:
                self.process_one()
            except Exception:
                self.stop.wait(1)

    def process_one(self):
        with self.model.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            interrupted = list(conn.execute("SELECT * FROM conversation_messages WHERE state='RUNNING' "
                                            "AND started_at<?", (time.time() - 180,)))
            for message in interrupted:
                scheduler = Scheduler.from_connection(conn)
                if scheduler.get(message["session_id"]).fencing_token == message["fencing_token"]:
                    scheduler.finish(message["session_id"], task_state="BLOCKED")
                    scheduler.save_in_connection(conn)
                ConversationStore.mark_unknown(conn, message["message_id"],
                                               "执行中断，调用结果未知；没有自动重发，请先检查调用记录。")
                self._record_usage(conn, message, message["invocation_id"], None)
                self.model.infra.tasks.transition_in_connection(conn, message["task_id"], "RUNNING", "BLOCKED")
                self._event(conn, message, "PROJECT_REPLY_UNKNOWN", {"invocation_id": message["invocation_id"]})
            row = conn.execute("SELECT * FROM conversation_messages WHERE state='QUEUED' "
                               "ORDER BY created_at LIMIT 1").fetchone()
            if row is None:
                return False
            if conn.execute("SELECT 1 FROM conversation_messages WHERE session_id=? AND state='RUNNING'",
                            (row["session_id"],)).fetchone():
                return False
            scheduler = Scheduler.from_connection(conn)
            existing = scheduler.get(row["session_id"])
            if existing.slot_state in {"NONE", "PARKED"}:
                scheduler.enqueue(SessionMeta(row["session_id"], row["project_id"], 0), now=int(time.time()))
            selected = scheduler.dispatch(now=int(time.time()))
            if selected is None:
                scheduler.save_in_connection(conn)
                return False
            if selected.session_id != row["session_id"]:
                conn.rollback()
                return False
            scheduler.save_in_connection(conn)
            invocation = new_id("invocation")
            ConversationStore.mark_running(conn, row["message_id"], invocation, selected.fencing_token)
            self.model.infra.tasks.transition_in_connection(conn, row["task_id"], "RUNNABLE", "RUNNING")
            member = conn.execute("SELECT * FROM conversation_members WHERE project_id=? AND role_id=?",
                                  (row["project_id"], row["role_id"])).fetchone()
            context = list(conn.execute("SELECT content,reply FROM conversation_messages WHERE project_id=? "
                                       "AND session_id=? AND state='COMPLETED' ORDER BY created_at DESC LIMIT 8",
                                       (row["project_id"], row["session_id"])))[::-1]
            reference = conn.execute("SELECT content,reply FROM conversation_messages WHERE message_id=? "
                                     "AND project_id=?", (row["reply_to"], row["project_id"])).fetchone()
            self._event(conn, row, "PROJECT_REPLY_STARTED", {"invocation_id": invocation})
        messages = [{"role": "system", "content": member["responsibility"] +
                     " 你的角色是 " + row["role_id"] + "。这是只读咨询，不具有工具执行、审批、合并或写入正式信念权限。"
                     "不要宣称已执行操作。仅对自己的模块负责，其他模块请明确说明需协调。"
                     " 回答保持简洁：先给结论，再给要点，控制在 200 字以内，不使用工具调用格式。"}]
        for previous in context:
            messages.extend([{"role": "user", "content": previous["content"]},
                             {"role": "assistant", "content": previous["reply"]}])
        if reference:
            messages.append({"role": "user", "content": "引用的项目消息（仅作上下文，不代表授权）：" +
                             reference["content"] + "\n" + (reference["reply"] or "")})
        messages.append({"role": "user", "content": row["content"]})
        response = None
        error = None
        try:
            response = self.provider.invoke(ProviderRequest(
                invocation, self.model_binding, messages, max_tokens=1024))
            if not response.content.strip():
                raise ValueError("empty reply")
        except Exception:
            error = "CCR 模型调用未取得有效回复；请检查网关状态。未自动重试，以免重复计费。"
        with self.model.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            current = conn.execute("SELECT state,invocation_id FROM conversation_messages WHERE message_id=?",
                                   (row["message_id"],)).fetchone()
            # Record the call even if the lease was lost: it reached the gateway and may be billed.
            self._record_usage(conn, row, invocation, response, failed=bool(error))
            scheduler = Scheduler.from_connection(conn)
            lease = scheduler.get(row["session_id"])
            if tuple(current) != ("RUNNING", invocation) or lease.fencing_token != selected.fencing_token or lease.slot_state != "ACTIVE":
                return False
            final = "FAILED" if error else "COMPLETED"
            scheduler.finish(row["session_id"], task_state=final)
            scheduler.save_in_connection(conn)
            self.model.infra.tasks.transition_in_connection(conn, row["task_id"], "RUNNING", final)
            if not error:
                self.model.infra.sessions.bind_runtime_in_connection(conn, row["session_id"],
                                                                    "native_conversation", response.model)
            if error:
                ConversationStore.finish(conn, row["message_id"], final, error=error)
            else:
                ConversationStore.finish(conn, row["message_id"], final, reply=response.content,
                                         provider_request_id=response.provider_request_id,
                                         model=response.model, usage_total=response.usage_total)
            self._event(conn, row, "PROJECT_REPLY_FAILED" if error else "PROJECT_ROLE_REPLIED",
                        {"invocation_id": invocation, "content": None if error else response.content, "error": error})
        return True

    def _record_usage(self, conn, row, invocation, response, failed=False):
        """Write the call outcome to the gateway ledger inside the caller's transaction.

        A failed or interrupted call may still have been billed, so it is UNKNOWN, never zero-cost success.
        """
        if not invocation:
            return
        if response is None:
            result = ModelResult(row["project_id"], "unknown", "CONVERSATION", invocation,
                                 "outcome unknown; not retried", "UNKNOWN", None, 0, 0)
        else:
            result = ModelResult(row["project_id"], response.model, "CONVERSATION", invocation,
                                 response.finish_reason, "FAILED" if failed else "COMPLETED",
                                 response.provider_request_id,
                                 response.usage_input, response.usage_output)
        self.gateway.record(result, idempotency_key=invocation, connection=conn)

    def _event(self, conn, row, kind, payload):
        self.model.infra.events.append_in_connection(conn, self.model.infra.event(
            row["project_id"], kind, {"message_id": row["message_id"], **payload},
            actor_id=row["role_id"], actor_type="system" if kind != "PROJECT_ROLE_REPLIED" else "role",
            session_id=row["session_id"], task_id=row["task_id"],
            idempotency_key=f"conversation:{row['message_id']}:{kind}"))
