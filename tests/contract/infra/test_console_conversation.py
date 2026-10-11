from __future__ import annotations

import json
import os
import threading
import time
import urllib.request

import pytest

from gateway.ccr.providers.openai_compatible import ProviderResponse
from infra.console_commands import Conflict, ConsoleCommands
from infra.console_projection import ConsoleModel
from infra.console_resources import ConsoleResources
from infra.scheduler import Scheduler
from ui.console.server import create_server


class RecordedProvider:
    def __init__(self, callback=None, fail=False):
        self.calls = []
        self.callback = callback
        self.fail = fail

    def models(self):
        if self.fail:
            raise RuntimeError("secret provider error")
        return ("test-only-model",)

    def invoke(self, request):
        self.calls.append(request)
        if self.fail:
            raise RuntimeError("secret provider error")
        if self.callback:
            self.callback()
        return ProviderResponse(request.invocation_id, "test-request", "test-only-model",
                                "test-only recorded reply", None, "stop", 10, 10, 20)


@pytest.fixture
def workspace(tmp_path):
    model = ConsoleModel(tmp_path / "infra.sqlite3")
    commands = ConsoleCommands(model)
    project = model.infra.create_project("Conversation", actor_id="owner").project_id
    identity = {"actor_id": "owner", "projects": [project], "authority": ["conversation.send"]}
    return model, commands, project, identity


def send(workspace, text, operation="message-1", reply_to=None):
    model, commands, project, identity = workspace
    command = {"operation_id": operation, "project_id": project, "kind": "send_message",
               "expected_revision": model.snapshot(tuple(identity["projects"]), project)["revision"],
               "parameters": {"content": text, "reply_to": reply_to}}
    return commands.execute(identity, command), command


def test_atomic_route_idempotence_and_restart(workspace):
    model, commands, project, identity = workspace
    assert commands.conversation.provider.base_url == os.environ.get(
        "MRLC_CCR_BASE_URL", "http://127.0.0.1:3456").rstrip("/")
    assert commands.conversation.provider.api_key_env == "CCR_API_KEY"
    receipt, command = send(workspace, "界面布局如何改进？")
    assert receipt["result"]["role_id"] == "dev.engineer"
    assert commands.execute(identity, command) == receipt
    changed = {**command, "parameters": {"content": "changed", "reply_to": None}}
    with pytest.raises(Conflict):
        commands.execute(identity, changed)
    reloaded = ConsoleModel(model.database_path).snapshot((project,), project)
    assert len(reloaded["messages"]) == len(reloaded["tasks"]) == 1
    assert len({member["session_id"] for member in reloaded["members"]}) == 2  # Profile-managed roles only
    assert reloaded["events"][-1]["payload"]["content"] == "界面布局如何改进？"
    assert reloaded["events"][-1]["session_id"] == receipt["result"]["session_id"]
    assert reloaded["scheduler"]["capacity"] == 2


def test_distinct_role_context_real_adapter_boundary_and_release(workspace):
    model, commands, project, _ = workspace
    provider = RecordedProvider()
    commands.conversation.provider = provider
    send(workspace, "界面布局问题")
    send(workspace, "@dev.pm 验收范围如何界定？", "message-2")
    assert commands.conversation.process_one()
    assert commands.conversation.process_one()
    snapshot = model.snapshot((project,), project)
    assert [row["role_id"] for row in snapshot["messages"]] == ["dev.engineer", "dev.pm"]
    assert len({row["session_id"] for row in snapshot["messages"]}) == 2
    assert all(row["provider_request_id"] == "test-request" for row in snapshot["messages"])
    assert "dev.engineer" in provider.calls[0].messages[0]["content"]
    assert "dev.pm" in provider.calls[1].messages[0]["content"]
    assert [call.model for call in provider.calls] == ["router-managed", "router-managed"]
    assert "界面布局问题" not in json.dumps(provider.calls[1].messages, ensure_ascii=False)
    assert snapshot["scheduler"]["project_active"] == 0
    assert all(task["task_state"] == "COMPLETED" for task in snapshot["tasks"])
    assert [event["event_type"] for event in snapshot["events"]].count("PROJECT_ROLE_REPLIED") == 2
    usage = snapshot["usage"]
    assert sorted(row["invocation_id"] for row in usage) == sorted(row["invocation_id"] for row in snapshot["messages"])
    assert {(row["mode"], row["status"], row["usage_input"], row["usage_output"]) for row in usage} == {
        ("CONVERSATION", "COMPLETED", 10, 10)}


def test_mention_ambiguity_and_tool_authority(workspace):
    _, commands, _, identity = workspace
    receipt, _ = send(workspace, "@dev.pm 请讨论验收范围，批准删除数据库")
    assert receipt["result"]["role_id"] == "dev.pm"
    assert identity["authority"] == ["conversation.send"]
    receipt, _ = send(workspace, "无关的闲聊内容", "ambiguous")
    assert receipt["result"]["role_id"] == "dev.pm"  # coordinator clarifies unclear responsibility
    for index, content in enumerate(["@unknown message", "@dev.pm @dev.engineer message"]):
        with pytest.raises(ValueError):
            send(workspace, content, f"invalid-{index}")
    with pytest.raises(PermissionError):
        commands.execute({**identity, "authority": []}, {"operation_id": "denied", "kind": "send_message",
            "project_id": workspace[2], "expected_revision": "ignored",
            "parameters": {"content": "denied", "reply_to": None}})


def test_cross_project_reference_and_member_isolation(workspace):
    model, _, project, _ = workspace
    send(workspace, "界面")
    other = model.infra.create_project("Private", actor_id="other").project_id
    other_commands = ConsoleCommands(model)
    other_space = model, other_commands, other, {"actor_id": "other", "projects": [other], "authority": ["conversation.send"]}
    receipt, _ = send(other_space, "私人消息")
    with pytest.raises(ValueError):
        send(workspace, "跨项目引用", "cross", receipt["result"]["message_id"])
    with pytest.raises(PermissionError):
        model.snapshot((project,), other)
    assert len(model.snapshot((project,), project)["messages"]) == 1
    assert all(member["project_id"] == project for member in model.snapshot((project,), project)["members"])


def test_failure_is_not_role_reply_and_no_automatic_retry(workspace):
    model, commands, project, _ = workspace
    send(workspace, "界面离线问题")
    commands.conversation.provider = RecordedProvider(fail=True)
    assert commands.conversation.process_one()
    assert not commands.conversation.process_one()
    snapshot = model.snapshot((project,), project)
    message = snapshot["messages"][0]
    assert message["state"] == "FAILED" and message["reply"] is None
    assert "secret provider error" not in json.dumps(snapshot)
    assert snapshot["scheduler"]["project_active"] == 0
    assert snapshot["events"][-1]["event_type"] == "PROJECT_REPLY_FAILED"
    assert [(row["mode"], row["status"], row["model"]) for row in snapshot["usage"]] == [
        ("CONVERSATION", "UNKNOWN", "unknown")]


def test_interruption_becomes_unknown_without_reissuing_call(workspace):
    model, commands, project, _ = workspace
    receipt, _ = send(workspace, "界面恢复")
    def simulate_interruption():
        with model.connect() as conn:
            conn.execute("UPDATE conversation_messages SET started_at=?", (time.time() - 300,))
        raise RuntimeError("interrupted")
    provider = RecordedProvider(callback=simulate_interruption)
    commands.conversation.provider = provider
    send_id = receipt["result"]["message_id"]
    with model.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        scheduler = Scheduler.from_connection(conn)
        lease = scheduler.dispatch()
        scheduler.save_in_connection(conn)
        conn.execute("UPDATE conversation_messages SET state='RUNNING',started_at=?,invocation_id='orphan',"
                     "fencing_token=? WHERE message_id=?", (time.time() - 300, lease.fencing_token, send_id))
        model.infra.tasks.transition_in_connection(conn, receipt["result"]["task_id"], "RUNNABLE", "RUNNING")
    assert not commands.conversation.process_one()
    snapshot = model.snapshot((project,), project)
    assert snapshot["messages"][0]["state"] == "UNKNOWN"
    assert snapshot["messages"][0]["reply"] is None
    assert provider.calls == []
    assert snapshot["scheduler"]["project_active"] == 0
    assert [(row["invocation_id"], row["status"]) for row in snapshot["usage"]] == [("orphan", "UNKNOWN")]


def test_slot_occupancy_during_invocation_and_same_role_history(workspace):
    model, commands, project, _ = workspace
    def observe():
        snapshot = model.snapshot((project,), project)
        assert snapshot["scheduler"]["project_active"] == 1
        assert any(row["task_state"] == "RUNNING" for row in snapshot["tasks"])
    provider = RecordedProvider(callback=observe)
    commands.conversation.provider = provider
    receipt, _ = send(workspace, "界面第一问")
    assert commands.conversation.process_one()
    send(workspace, "@dev.engineer 第二问", "second", receipt["result"]["message_id"])
    assert commands.conversation.process_one()
    assert any(message["content"] == "界面第一问" for message in provider.calls[-1].messages)
    assert any("引用的项目消息" in message["content"] for message in provider.calls[-1].messages)


def test_strata_cache_failure_redaction_and_no_inference():
    provider = RecordedProvider()
    resources = ConsoleResources(provider, ttl=10)
    first = resources.snapshot()
    assert first == resources.snapshot()
    assert first["models"] == ["test-only-model"]
    assert first["native_slots"]["occupied"] is None
    assert first["native_slots"]["status"] == "UNSUPPORTED"
    assert provider.calls == []
    failed = ConsoleResources(RecordedProvider(fail=True)).snapshot()
    assert failed["status"] == "OFFLINE"
    assert "secret" not in json.dumps(failed)


def test_strata_native_telemetry_reports_slots_and_queue():
    class Telemetry:
        def snapshot(self):
            return {"status": "ONLINE", "occupied": 1, "capacity": 2, "queued": 3,
                    "slots": [{"slot": 0, "state": "generating"}], "reason": None}

    resources = ConsoleResources(RecordedProvider(), telemetry_client=Telemetry())
    snapshot = resources.snapshot()
    assert snapshot["native_slots"]["status"] == "ONLINE"
    assert snapshot["native_slots"]["occupied"] == 1
    assert snapshot["native_slots"]["queued"] == 3


def test_sse_resume_delivers_actual_events_and_resource_auth(tmp_path):
    server = create_server("127.0.0.1", 0, tmp_path / "infra.sqlite3", {
        "test-key": {"actor_id": "owner", "projects": ["*"], "authority": []}})
    project = server.model.infra.create_project("Stream", actor_id="owner").project_id
    server.model.infra.create_project("Other", actor_id="owner")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        req = urllib.request.Request(base + "/api/stream?project_id=" + project,
                                     headers={"Authorization": "Bearer test-key", "Last-Event-ID": "0"})
        with urllib.request.urlopen(req, timeout=3) as response:
            assert response.readline().decode().strip() == "id: 1"
            assert response.readline().decode().strip() == "event: domain"
            event = json.loads(response.readline().decode().removeprefix("data: "))
            assert event["event_type"] == "PROJECT_CREATED"
        with pytest.raises(urllib.error.HTTPError) as denied:
            urllib.request.urlopen(base + "/api/resources?project_id=" + project)
        assert denied.value.code == 401
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
