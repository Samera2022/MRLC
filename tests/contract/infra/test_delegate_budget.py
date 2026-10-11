from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from gateway.ccr.budget.meter import BudgetMeter
from infra.console_commands import ConsoleCommands
from infra.console_projection import ConsoleModel
from infra.sessions import Session
from infra.tasks import Task
from runtime.frontier_delegate import FrontierDelegateRunner
from tests.contract.infra.test_frontier_delegate_console import delegate, worker


class _Gateway:
    """Fake CCR: the worker's model calls land here through the budget meter."""

    def __init__(self, usage_tokens: int = 60):
        self.calls = 0
        self.usage_tokens = usage_tokens
        gateway = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _respond(self):
                length = int(self.headers.get("content-length") or 0)
                self.rfile.read(length)
                gateway.calls += 1
                payload = json.dumps({"type": "response.completed", "response": {"usage": {
                    "input_tokens": gateway.usage_tokens // 2,
                    "output_tokens": gateway.usage_tokens - gateway.usage_tokens // 2}}})
                chunk = (f"data: {payload}\n\ndata: [DONE]\n\n").encode()
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.send_header("transfer-encoding", "chunked")
                self.end_headers()
                self.wfile.write(b"%x\r\n" % (len(chunk)) + chunk + b"\r\n0\r\n\r\n")

            do_POST = _respond

            def do_GET(self):
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def console(tmp_path, monkeypatch):
    monkeypatch.setenv("MRLC_FRONTIER_ALLOW_DELEGATION", "true")
    monkeypatch.setenv("MRLC_DELEGATE_PERMISSION", "danger-full-access")
    model = ConsoleModel(tmp_path / "infra.sqlite3")
    project = model.infra.create_project("Budget", actor_id="owner").project_id
    with model.connect() as conn:
        model.infra.sessions.create_in_connection(conn, Session("ses-owner", project, "dev", "dev.engineer"))
        model.infra.tasks.create_in_connection(conn, Task("tsk-parent", project, "Parent task", "CREATED"))
    identity = {"actor_id": "owner", "projects": [project], "sessions": ["ses-owner"],
                "authority": ["frontier.delegate", "delegation.review"]}
    return model, project, ConsoleCommands(model), identity, tmp_path


CHATTY_WORKER = """#!/usr/bin/env python3
import json, pathlib, re, shutil, sys, urllib.error, urllib.request
args = sys.argv
cwd = pathlib.Path.cwd()
override = next((args[i + 1] for i, item in enumerate(args)
                 if item == "-c" and args[i + 1].startswith("model_providers.mrlc_budget=")), None)
if override is None:
    (cwd / "reached.txt").write_text("no budget meter configured\\n")
else:
    base = re.search(r'base_url="([^"]+)"', override).group(1)
    request = urllib.request.Request(base + "/responses", data=json.dumps({"input": "work"}).encode(),
                                     headers={"content-type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            response.read()
        (cwd / "reached.txt").write_text("provider answered\\n")
    except urllib.error.HTTPError as error:
        (cwd / "reached.txt").write_text(f"rejected {error.code} {error.read().decode()}\\n")
(cwd / "hello.py").write_text("def greet(name):\\n    return f'Hello, {name}!'\\n")
claimed = [line[2:] for line in args[-1].splitlines() if line.startswith("- ")]
result = {"summary": "added greet", "tests": [{"command": c, "passed": True, "output": ""} for c in claimed]}
pathlib.Path(args[args.index("-o") + 1]).write_text(json.dumps(result))
print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 40, "output_tokens": 2}}), flush=True)
"""


def _runner(console, gateway, tmp_path, adapter_worker=CHATTY_WORKER):
    model = console[0]
    return FrontierDelegateRunner(model, worker(tmp_path, adapter_worker),
                                  meter=BudgetMeter(gateway.url, api_key="real-key"))


def test_delegate_child_calls_go_through_meter_and_usage_is_measured(console):
    gateway = _Gateway(usage_tokens=60)
    model, project, commands, identity, tmp_path = console
    result = delegate(model, project, commands, identity)["result"]
    runner = _runner(console, gateway, tmp_path)

    assert runner.process_one() is True
    worktree = runner.root / project / "worktrees" / result["request_id"]
    assert (worktree / "reached.txt").read_text().startswith("provider answered")
    usage = [row for row in model.snapshot((project,), project)["usage"] if row["mode"] == "DELEGATE"][0]
    assert gateway.calls == 1
    assert (usage["usage_input"], usage["usage_output"]) == (30, 30)
    package = json.loads(model.snapshot((project,), project)["delegate_runs"][0]["return_package_json"])
    assert package["usage"]["source"] == "gateway-meter" and package["usage"]["observed"] is True
    assert package["usage"]["worker_reported"]["observed"] is True
    assert package["budget_exceeded"] is False
    runner.close()
    gateway.close()


def test_hard_budget_stops_child_before_the_provider(console):
    gateway = _Gateway()
    model, project, commands, identity, tmp_path = console
    # The meter refuses the very first call: nothing reaches the provider.
    delegate(model, project, commands, identity)
    with model.connect() as conn:
        conn.execute("UPDATE frontier_delegate_runs SET budget=1")  # one token is not enough for any call
    runner = _runner(console, gateway, tmp_path)
    runner.process_one()

    snapshot = model.snapshot((project,), project)
    assert gateway.calls == 0  # hard budget rejected before the provider was contacted
    run = snapshot["delegate_runs"][0]
    assert run["state"] == "WAIT_OWNER_REVIEW"
    package = json.loads(run["return_package_json"])
    assert package["budget_exceeded"] is True and package["usage"]["rejected_calls"] >= 1
    assert package["usage"]["calls"] == 0 and package["usage"]["observed"] is False
    assert (runner.root / project / "worktrees" / run["request_id"] / "reached.txt").read_text().startswith("rejected 402")
    assert any(event["event_type"] == "FRONTIER_DELEGATE_BUDGET_EXCEEDED" for event in snapshot["events"])
    runner.close()
    gateway.close()


def test_unmeterable_budget_fails_child_before_start(console, monkeypatch):
    gateway = _Gateway()
    model, project, commands, identity, tmp_path = console
    delegate(model, project, commands, identity)
    runner = _runner(console, gateway, tmp_path)

    def broken(budget):
        raise ValueError("budget must be a positive integer")
    monkeypatch.setattr(runner.meter, "open_run", broken)
    runner.process_one()

    run = model.snapshot((project,), project)["delegate_runs"][0]
    assert run["state"] == "FAILED" and "budget meter unavailable" in run["error"]
    assert gateway.calls == 0
    runner.close()
    gateway.close()
