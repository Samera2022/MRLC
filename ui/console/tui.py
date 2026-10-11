from __future__ import annotations

import argparse
import curses
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlparse
from uuid import uuid4

from .client import APIError, ConsoleClient

# UI-029b: the TUI section set must cover the same capabilities as the Web, even where the
# terminal uses a flatter list. "Overview" mirrors the Web overview, and "Decisions" is the
# Project Bank decision log; both are read from the same snapshot projection.
SECTIONS = [("projects", "Projects"), ("overview", "Overview"), ("tasks", "Tasks"),
            ("sessions", "Sessions"),
            ("scheduler", "Queue"), ("issues", "Decisions"), ("decisions", "Decision log"),
            ("delegations", "Reviews"),
            ("frontier", "Frontier"), ("delegate_runs", "Children"), ("candidates", "A2CM"), ("artifacts", "Artifacts"),
            ("memory", "Memory"), ("usage", "Budget"), ("evidence", "Evidence"), ("audit", "Audit"), ("events", "Trace"),
            ("operations", "Operations"), ("admin", "Admin"),
            ("messages", "Chat"), ("resources", "Strata"), ("members", "Members"),
            ("roles", "Roles")]
CONTROL = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\|$)|\x1b\[[0-?]*[ -/]*[@-~]|\x1b[^\x1b]?|[\x00-\x1f\x7f-\x9f]")
SLOT_LABELS = {"NONE": "UNCONFIRMED", "UNKNOWN": "UNKNOWN", "ACTIVE": "ACTIVE", "PARKED": "PARKED",
              "READY": "READY", "DRAINING": "DRAINING", "FAILED": "FAILED"}


def safe_text(value):
    return CONTROL.sub("", str(value))


def cell_width(text):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1
               for c in safe_text(text))


def fit(text, width):
    result = ""
    for character in safe_text(text):
        if cell_width(result + character) > width:
            break
        result += character
    return result


class TerminalConsole:
    FIELD_BOUNDS = {"frontier_consult": (1, 1000), "frontier_delegate": (1, 1000)}

    def __init__(self, client):
        self.client = client
        self.project = None
        self.section = 0
        self.selected = 0
        self.snapshot = None
        self.me = None
        self.filter = ""
        self.online = False
        self.message = "Connecting"
        self.detail = False
        self.detail_scroll = 0
        self.help = False
        self.pending = None
        self.edit = None
        self.last_refresh = 0
        self.resources = {}
        self.evidence = {"chains": []}

    def refresh(self):
        try:
            self.me = self.client.request("/api/me")
            self.snapshot = self.client.request("/api/snapshot" + (
                "?project_id=" + quote(self.project) if self.project else ""))
            self.online = True
            if self.project and SECTIONS[self.section][0] == "resources":
                self.resources = self.client.request("/api/resources?project_id=" + quote(self.project))
            if self.project and SECTIONS[self.section][0] == "evidence":
                self.evidence = self.client.request("/api/evidence?project_id=" + quote(self.project))
            self.message = "Synced " + self.snapshot["server_time"]
            if self.pending:
                try:
                    receipt = self.client.request("/api/operations/" + quote(self.pending["operation_id"]))
                    self.pending = None
                    self.message = "Operation committed: " + receipt["operation_id"]
                    self.edit = None
                except APIError as error:
                    if error.status != 404:
                        raise
                    self.message = "Unknown result; waiting for operation receipt"
        except Exception as error:
            self.online = False
            self.message = "Offline / read-only: " + safe_text(error)
        self.last_refresh = time.monotonic()

    def rows(self):
        if not self.snapshot:
            return []
        key = SECTIONS[self.section][0]
        if key == "resources":
            return [{"name": name, **value} for name, value in getattr(self, "resources", {}).items()]
        if key == "overview":
            # Mirrors the Web overview: the counts a user acts on, plus the current cursor, as
            # plain rows so the terminal keeps the same information without a bespoke layout.
            tasks = self.snapshot.get("tasks", [])
            sessions = self.snapshot.get("sessions", [])
            issues = self.snapshot.get("issues", [])
            rows = [
                {"title": "任务", "state": str(len(tasks))},
                {"title": "活动会话", "state": str(sum(1 for s in sessions if s.get("lifecycle") == "ACTIVE"))},
                {"title": "待决策", "state": str(sum(1 for i in issues if i.get("status") == "OPEN"))},
                {"title": "事件游标", "state": str(self.snapshot.get("cursor", "UNKNOWN"))},
            ]
        elif key == "scheduler":
            rows = list(self.snapshot.get("scheduler", {}).get("sessions", {}).values())
        elif key == "roles":
            # Project role catalogue: profile baseline plus per-project overrides/custom roles,
            # each row carrying its routing background and any delegated role authorities.
            rows = [{"role_id": entry["role_id"], "title": entry["role_id"] + " · " + entry["module"],
                     "state": "已停用" if entry.get("status") == "DISABLED" else "启用",
                     "responsibility": entry.get("responsibility", ""),
                     "authorities": "、".join(entry.get("authorities", [])) or "-",
                     "origin": entry.get("origin")}
                    for entry in self.snapshot.get("role_catalogue", [])]
        elif key == "messages":
            # Group chat, one item per row, chronological, with actor distinction so the TUI
            # reads like the Web timeline and stays auditable message-by-message.
            rows = [{"message_id": row["message_id"],
                     "title": ("系统" if row.get("actor_type") == "system"
                               else row["role_id"] if row.get("reply") or row.get("actor_type") == "role"
                               else (row.get("actor_id") or "用户") + "·用户")
                              + "：" + row.get("content", ""),
                     "state": row.get("state"),
                     "role_id": row.get("role_id"), "reply": row.get("reply"),
                     "route_reason": row.get("route_reason"), "turn_id": row.get("turn_id")}
                    for row in self.snapshot.get("messages", [])]
        elif key == "evidence":
            # One row per stage so a missing link is visible without opening details.
            rows = [{"title": chain["request_id"][-12:] + " " + node["stage"], "status": node["status"],
                     "chain_state": chain["chain_state"], **{k: node[k] for k in ("ref", "summary", "source")}}
                    for chain in self.evidence.get("chains", []) for node in chain["nodes"]]
        elif key == "admin":
            rows = [{"field": k, "value": v} for k, v in (self.me or {}).items() if k != "csrf"]
        else:
            rows = self.snapshot.get(key, [])
        if key == "issues":
            rows = [r for r in rows if r["status"] not in {"RESOLVED", "WONT_FIX", "DUPLICATE"}]
        return [row for row in rows if self.filter.lower() in json.dumps(row, ensure_ascii=False).lower()]

    def put(self, screen, y, x, text, attr=0):
        h, w = screen.getmaxyx()
        if not 0 <= y < h or not 0 <= x < w:
            return
        try:
            screen.addstr(y, x, fit(text, max(0, w - x - 1)), attr)
        except curses.error:
            pass

    def render(self, screen):
        screen.erase()
        h, w = screen.getmaxyx()
        self.put(screen, 0, 1, "MRLC | " + (self.snapshot or {}).get("project", {}).get("name", "Workspace")
                 + " | " + ("ONLINE" if self.online else "OFFLINE"), curses.A_BOLD)
        if h < 24 or w < 80:
            self.put(screen, 2, 1, "Terminal below 80x24: read-only summary")
            self.put(screen, 4, 1, f"Rows: {len(self.rows())}  Cursor: {(self.snapshot or {}).get('cursor', 'UNKNOWN')}")
            self.put(screen, 6, 1, self.message)
            self.put(screen, h - 1, 1, "q Exit | r Sync")
            screen.refresh()
            return
        # Keep navigation dimensions stable; selected section is always visible.
        start = max(0, self.section - 2)
        nav = "  ".join(("[" + name + "]") if i == self.section else name
                        for i, (_, name) in enumerate(SECTIONS) if start <= i < start + 6)
        self.put(screen, 2, 1, nav)
        self.put(screen, 3, 1, "-" * (w - 2))
        self.put(screen, 4, 1, "Filter: " + (self.filter or "none"))
        self.put(screen, 5, 1, "Item                          Task State      Session Lifecycle  Slot State")
        rows = self.rows()
        self.selected = min(max(0, self.selected), max(0, len(rows) - 1))
        top = max(0, self.selected - (h - 12))
        split = w >= 120 and h >= 32
        content_width = w // 2 - 2 if split else w - 2
        if not rows:
            capability = (self.snapshot or {}).get("capabilities", {}).get(SECTIONS[self.section][0], {})
            self.put(screen, 8, 2, "Unavailable: " + capability.get("reason", "") if capability.get("available") is False
                     else "No records" if self.project or self.section == 0 else "Select a project first")
        for index, row in enumerate(rows[top:top + h - 10], top):
            title = str(next((row[key] for key in ("name", "title", "content", "event_type", "action", "role_id", "field") if row.get(key)),
                             next(iter(row.values()), "")))
            line = fit(title, 27).ljust(27) + " " + fit(row.get("task_state", "-"), 15).ljust(15)
            slot = row.get("slot_state", row.get("status", row.get("state", "-")))
            line += " " + fit(row.get("lifecycle", "-"), 18).ljust(18) + " " + SLOT_LABELS.get(str(slot), str(slot))
            self.put(screen, 7 + index - top, 1, fit(line, content_width), curses.A_REVERSE if index == self.selected else 0)
        if rows and (self.detail or split):
            selected = rows[self.selected]
            x = w // 2 if split and not self.detail else 1
            if self.detail and not split:
                for y in range(5, h - 3):
                    self.put(screen, y, 1, " " * (w - 2))
            lines = []
            for key, value in selected.items():
                raw = safe_text(f"{key}: {json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value}")
                while raw:
                    segment = fit(raw, w - x - 2)
                    if not segment:
                        break
                    lines.append(segment)
                    raw = raw[len(segment):]
            for y, line in enumerate(lines[self.detail_scroll:self.detail_scroll + h - 10], 6):
                self.put(screen, y, x, line)
        if self.help:
            for y, line in enumerate(["Tab / Shift-Tab: views | Up/Down: select", "Enter: details | Esc: return | /: filter",
                "n: create project/task | a: answer selected issue", "f: CONSULT | d: DELEGATE R3 (Frontier) | c: cancel (Children)",
                "a: Primary review of selected candidate (A2CM view)",
                "r: sync | q: exit client only | Ctrl+C: exit", "Worker completion is not Parent acceptance"], 7):
                self.put(screen, y, 2, line, curses.A_REVERSE)
        if self.edit:
            for y in range(6, h - 3):
                self.put(screen, y, 1, " " * (w - 2))
            self.put(screen, 7, 2, self.edit["label"], curses.A_BOLD)
            if self.edit.get("grant"):
                self.put(screen, 6, 2, "R3: Whole Infra, ALL projects and private data. Active DB unchanged.", curses.A_BOLD)
                self.put(screen, 8, 2, "Target: " + self.edit["grant"]["target"])
            self.put(screen, 9, 2, self.edit["text"])
            self.put(screen, 11, 2, "Enter: submit | Esc: cancel (letters remain text)")
            self.put(screen, 13, 2, self.edit.get("error", ""))
        self.put(screen, h - 3, 1, "-" * (w - 2))
        self.put(screen, h - 2, 1, self.message)
        self.put(screen, h - 1, 1, "Tab View  Arrows Select  Enter Detail  m Message  n New  a Reply  ? Help  q Exit")
        screen.refresh()

    def submit(self):
        if self.edit["kind"] == "filter":
            self.filter = self.edit["text"]
            self.edit = None
            return
        if not self.online or self.pending:
            self.edit["error"] = "Offline or operation awaiting reconciliation"
            return
        text = self.edit["text"].strip()
        if not text:
            return
        fields = self.edit.get("fields")
        if fields:
            name, label, field_type = fields[self.edit["index"]]
            if field_type == "number":
                bounds = self.edit.get("bounds", (-100, 100))
                try:
                    number = int(text)
                    if not bounds[0] <= number <= bounds[1]:
                        raise ValueError()
                    text = number
                except ValueError:
                    self.edit["error"] = f"Integer between {bounds[0]} and {bounds[1]} required"
                    return
            if field_type == "review" and text not in {"ACCEPT", "REWORK"}:
                self.edit["error"] = "Enter REWORK or ACCEPT"
                return
            if field_type == "promotion" and text not in {"PROMOTE", "REJECT", "DEFER"}:
                self.edit["error"] = "Enter PROMOTE, REJECT or DEFER"
                return
            if field_type == "commands":
                # Shell commands may contain ';', so commands are separated by ' ;; '.
                text = [item.strip() for item in text.split(" ;; ") if item.strip()]
            if field_type == "lines":
                text = [] if text == "-" else [item.strip() for item in text.split(";") if item.strip()]
            if field_type == "confirmation" and text != self.edit["grant"]["confirmation"]:
                self.edit["error"] = "Target confirmation does not match; nothing executed"
                return
            self.edit["parameters"][name] = text
            if self.edit["index"] + 1 < len(fields):
                self.edit["index"] += 1
                self.edit["label"] = fields[self.edit["index"]][1]
                self.edit["text"] = ""
                self.edit["error"] = ""
                return
        kind = self.edit["kind"]
        params = self.edit["parameters"] if fields else {"content": text, "reply_to": self.edit.get("reply_to")} if kind == "send_message" else {"name": text} if kind == "create_project" else {"title": text} if kind == "create_task" else {
            "issue_id": self.edit["issue_id"], "rationale": text}
        command = {"operation_id": str(uuid4()), "expected_revision": self.edit["revision"],
                   "project_id": self.edit["project_id"], "kind": kind, "parameters": params}
        self.pending = command
        try:
            receipt = self.client.request("/api/commands", command)
            if kind.startswith("export_"):
                directory = Path(".mrlc/exports")
                directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                path = directory / (command["operation_id"] + ".json")
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as stream:
                    json.dump(receipt["result"], stream, ensure_ascii=False, indent=2)
            self.pending = None
            self.edit = None
            self.message = "Committed " + receipt["operation_id"]
            if kind.startswith("export_"):
                self.message = "Export: " + str(path)
            self.refresh()
        except APIError as error:
            self.pending = None
            self.edit["error"] = str(error)
            self.refresh()
            self.edit["revision"] = (self.snapshot or {}).get("revision")
        except Exception:
            self.online = False
            self.edit["error"] = "Result unknown; original operation retained"

    def run(self, screen):
        curses.curs_set(0)
        screen.timeout(200)
        self.refresh()
        while True:
            if time.monotonic() - self.last_refresh >= 3 and not self.edit:
                previous_rows = self.rows()
                selected = previous_rows[self.selected] if self.selected < len(previous_rows) else None
                self.refresh()
                if selected:
                    id_key = next((k for k in selected if k.endswith("_id")), None)
                    if id_key:
                        self.selected = next((i for i, r in enumerate(self.rows()) if r.get(id_key) == selected[id_key]), self.selected)
            self.render(screen)
            try:
                key = screen.get_wch()
            except curses.error:
                continue
            if self.edit:
                if key == "\x1b":
                    if not self.pending:
                        self.edit = None
                elif key in {"\n", "\r", curses.KEY_ENTER}:
                    self.submit()
                elif key in {"\x7f", "\b", curses.KEY_BACKSPACE}:
                    self.edit["text"] = self.edit["text"][:-1]
                elif isinstance(key, str) and key.isprintable() and len(self.edit["text"]) < 4000:
                    self.edit["text"] += key
                continue
            if key in {"q", "\x03"}:
                break
            if key == "r":
                self.refresh()
            if key == "?":
                self.help = not self.help
            if key in {"\t", curses.KEY_BTAB}:
                self.section = (self.section + (1 if key == "\t" else -1)) % len(SECTIONS)
                self.selected = 0
                self.detail = False
            if key == "\x1b":
                self.detail = False
                self.help = False
                self.detail_scroll = 0
            if key in {curses.KEY_UP, curses.KEY_DOWN}:
                delta = 1 if key == curses.KEY_DOWN else -1
                if self.detail:
                    self.detail_scroll = max(0, self.detail_scroll + delta)
                else:
                    self.selected = min(max(0, self.selected + delta), max(0, len(self.rows()) - 1))
            if key in {"\n", "\r", curses.KEY_ENTER} and self.rows():
                row = self.rows()[self.selected]
                if self.section == 0:
                    self.project = row["project_id"]
                    self.section = next(index for index, section in enumerate(SECTIONS) if section[0] == "messages")
                    self.selected = 0
                    self.snapshot = None
                    self.refresh()
                else:
                    self.detail = True
            h, w = screen.getmaxyx()
            if h < 24 or w < 80 or not self.online or self.pending:
                continue
            if key == "/":
                self.edit = {"kind": "filter", "text": self.filter, "label": "Filter"}
            if key == "n" and (self.section in {0, 1} or SECTIONS[self.section][0] == "messages"):
                kind = "create_project" if self.section == 0 else "create_task"
                if kind == "create_task" and not self.project:
                    continue
                self.edit = {"kind": kind, "text": "", "label": "Project name" if self.section == 0 else "Task title",
                             "revision": self.snapshot["revision"], "project_id": None if self.section == 0 else self.project}
                if kind == "create_project" and self.project:
                    workspace = self.client.request("/api/snapshot")
                    self.edit["revision"] = workspace["revision"]
            if key == "a" and SECTIONS[self.section][0] == "issues" and self.rows():
                row = self.rows()[self.selected]
                self.edit = {"kind": "answer_issue", "text": "", "label": "Decision and rationale: " + row["title"],
                             "issue_id": row["issue_id"], "revision": self.snapshot["revision"], "project_id": self.project}
            section = SECTIONS[self.section][0]
            if key == "m" and self.project:
                self.edit = {"kind": "send_message", "text": "", "label": "Message (@role optional; read-only consultation)",
                             "revision": self.snapshot["revision"], "project_id": self.project}
            if key == "a" and section == "messages" and self.rows():
                self.edit = {"kind": "send_message", "text": "", "label": "Reply to selected message",
                             "reply_to": self.rows()[self.selected]["message_id"],
                             "revision": self.snapshot["revision"], "project_id": self.project}
            if self.project and key in {"x", "e"}:
                self.start_fields("export_audit" if key == "x" else "export_evidence",
                                  [("rationale", "Export reason", "text")], {})
            if key == "b" and section == "operations" and self.project:
                self.start_operation("create_backup", "infra")
            if key == "a" and section == "operations" and self.rows():
                row = self.rows()[self.selected]
                if row["kind"] == "create_backup" and row["state"] == "SUCCEEDED":
                    self.start_operation("restore_drill", row["job_id"])
            if key == "n" and section == "sessions" and self.project:
                self.start_fields("create_session", [("role_id", "Role ID", "text"),
                    ("application_id", "Application ID (dev/a2cm)", "text")], {})
            if key == "p" and section == "scheduler" and self.rows():
                self.start_fields("change_priority", [("priority", "Priority (-100 to 100)", "number"),
                    ("rationale", "Reason", "text")], {"session_id": self.rows()[self.selected]["session_id"]})
            if key == "a" and section == "delegations" and self.rows():
                row = self.rows()[self.selected]
                if row["owner_session_id"] not in self.me.get("sessions", []):
                    self.message = "Identity is not bound to this Owner session"
                    continue
                self.start_fields("review_delegation", [("decision", "Review (REWORK or ACCEPT)", "review"),
                    ("rationale", "Review rationale", "text")], {"relation_id": row["relation_id"]})
            if key == "a" and section == "candidates" and self.rows():
                row = self.rows()[self.selected]
                primary = self.primary_session()
                if row.get("status") not in {"CANDIDATE", "DEFERRED"}:
                    self.message = "Candidate is not awaiting review"
                    continue
                if primary is None:
                    self.message = "Identity is not bound to this project's A2CM Primary session"
                    continue
                self.start_fields("review_candidate", [("decision", "Review (PROMOTE, REJECT or DEFER)", "promotion"),
                    ("policy_version", "Policy version", "text"),
                    ("counterevidence", "Counter-evidence (';' separated, '-' for none)", "lines"),
                    ("uncertainty", "Uncertainty (';' separated, '-' for none)", "lines"),
                    ("rationale", "Review rationale", "text")],
                    {"candidate_id": row["candidate_id"], "primary_session_id": primary})
            if key == "f" and section == "frontier" and self.project:
                reported = (self.snapshot.get("command_capabilities") or {}).get("frontier_consult", {})
                if reported.get("available") is False:
                    self.message = safe_text(reported.get("reason") or "Frontier advisor is not bound")
                    continue
                task = (self.snapshot.get("tasks") or [{}])[0].get("task_id", "tsk_console")
                self.start_fields("frontier_consult", [("capability", "Capability", "text"),
                    ("parent_task_id", "Parent task ID", "text"),
                    ("owner_session_id", "Owner session ID", "text"),
                    ("budget", "Budget (tokens)", "number")],
                    {"parent_task_id": task, "owner_session_id": self.me.get("sessions", [""])[0],
                     "budget": 200})
            if key == "c" and section == "delegate_runs" and self.rows():
                row = self.rows()[self.selected]
                if row.get("state") not in {"QUEUED", "RUNNING"}:
                    self.message = "Child is not queued or running"
                    continue
                if row["owner_session_id"] not in self.me.get("sessions", []):
                    self.message = "Identity is not bound to this Owner session"
                    continue
                self.start_fields("cancel_child", [("rationale", "Cancel reason", "text")],
                                  {"request_id": row["request_id"]})
            if key == "d" and section == "frontier" and self.project:
                reported = (self.snapshot.get("command_capabilities") or {}).get("frontier_delegate", {})
                parent = next((task for task in self.snapshot.get("tasks") or []
                               if not str(task.get("title", "")).startswith("[DELEGATE]")), None)
                if reported.get("available") is False:
                    self.message = safe_text(reported.get("reason") or "Frontier delegation is disabled")
                    continue
                if parent is None:
                    self.message = "Create a parent task first"
                    continue
                self.start_delegate(parent["task_id"])
            if key == "m" and self.project and SECTIONS[self.section][0] in self.snapshot.get("capabilities", {}):
                capability = self.snapshot["capabilities"][section]
                if capability.get("truncated"):
                    try:
                        page = self.client.request("/api/rows?project_id=" + quote(self.project)
                            + "&kind=" + section + "&after=" + str(capability["cursor"]))
                        self.snapshot[section].extend(page["rows"])
                        capability.update(cursor=page["cursor"], truncated=page["has_more"])
                    except Exception as error:
                        self.message = safe_text(error)

    def start_fields(self, kind, fields, parameters):
        authority = {"create_session": "session.create", "change_priority": "task.prioritize",
                     "review_delegation": "delegation.review", "export_audit": "audit.export",
                     "export_evidence": "evidence.export", "create_backup": "infra.backup",
                     "restore_drill": "infra.restore", "frontier_consult": "frontier.consult",
                     "review_candidate": "belief.review", "frontier_delegate": "frontier.delegate",
                     "cancel_child": "task.cancel"}[kind]
        if authority not in self.me["authority"]:
            self.message = "Missing authority: " + authority
            return
        self.edit = {"kind": kind, "fields": fields, "index": 0, "parameters": parameters,
                     "text": "", "label": fields[0][1], "revision": self.snapshot["revision"],
                     "project_id": self.project, "bounds": self.FIELD_BOUNDS.get(kind, (-100, 100))}

    def primary_session(self):
        bound = set(self.me.get("sessions", []))
        return next((row["session_id"] for row in self.snapshot.get("sessions", [])
                     if row.get("application_id") == "a2cm" and row.get("role_id") == "a2cm.primary"
                     and row.get("lifecycle") == "ACTIVE" and row["session_id"] in bound), None)

    def start_delegate(self, target):
        try:
            grant = self.client.request("/api/authorizations", {"project_id": self.project,
                "kind": "frontier_delegate", "target": target, "expected_revision": self.snapshot["revision"]})
            limit = (self.snapshot.get("command_capabilities", {}).get("frontier_delegate") or {}).get("budget_limit")
            self.start_fields("frontier_delegate", [("capability", "Capability", "text"),
                ("objective", "Objective", "text"),
                ("acceptance_commands", "Acceptance commands (' ;; ' separated)", "commands"),
                ("owner_session_id", "Owner session ID", "text"),
                ("budget", "Budget (tokens)", "number"),
                ("rationale", "R3 delegation reason", "text"),
                ("confirmation", "Repeat parent task ID (Esc cancels)", "confirmation")],
                {"target": target, "authorization_ref": grant["authorization_ref"],
                 **({"budget": limit} if limit else {})})
            if self.edit:
                self.edit["grant"] = grant
                self.message = safe_text("R3: " + grant["scope"] + "; " + grant["effect"])
        except Exception as error:
            self.message = safe_text(error)

    def start_operation(self, kind, target):
        try:
            grant = self.client.request("/api/authorizations", {"project_id": self.project,
                "kind": kind, "target": target, "expected_revision": self.snapshot["revision"]})
            self.start_fields(kind, [("rationale", "Authorization reason", "text"),
                ("confirmation", "Repeat exact target (Esc cancels)", "confirmation")],
                {"target": target, "authorization_ref": grant["authorization_ref"]})
            if self.edit:
                self.edit["grant"] = grant
        except Exception as error:
            self.message = safe_text(error)


def main():
    parser = argparse.ArgumentParser(description="MRLC interactive terminal console")
    parser.add_argument("--url", default="http://127.0.0.1:8790")
    parser.add_argument("--token-file", help="File containing a Bearer token, not the identity JSON")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("TUI requires a terminal; use scripts/mrlc for CLI automation.", file=sys.stderr)
        return 2
    url = urlparse(args.url)
    if url.scheme != "https" and url.hostname not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("remote TUI access requires HTTPS")
    token = Path(args.token_file).read_text().strip() if args.token_file else os.environ.get("MRLC_UI_TOKEN")
    if not token:
        default = Path(".mrlc/ui-identities.json")
        if default.exists() and url.hostname in {"127.0.0.1", "localhost", "::1"}:
            identities = json.loads(default.read_text())
            if len(identities) == 1:
                token = next(iter(identities))
    if not token:
        parser.error("set MRLC_UI_TOKEN or provide --token-file")
    try:
        curses.wrapper(TerminalConsole(ConsoleClient(args.url, token)).run)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
