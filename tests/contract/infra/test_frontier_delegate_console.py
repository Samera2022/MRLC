from __future__ import annotations

import json
import subprocess

import pytest

from adapters.codex.adapter import CodexAdapter
from infra.console_commands import Conflict, ConsoleCommands
from infra.console_projection import ConsoleModel
from infra.sessions import Session
from infra.tasks import Task
from runtime.frontier_delegate import FrontierDelegateRunner

WORKER = """#!/usr/bin/env python3
import json, pathlib, sys
args = sys.argv
cwd = pathlib.Path.cwd()
(cwd / "hello.py").write_text("def greet(name):\\n    return f'Hello, {name}!'\\n")
# Self-report every requested acceptance command as passed; the Parent must verify independently.
claimed = [line[2:] for line in args[-1].splitlines() if line.startswith("- ")]
result = {"summary": "added greet", "tests": [{"command": c, "passed": True, "output": ""} for c in claimed]}
pathlib.Path(args[args.index("-o") + 1]).write_text(json.dumps(result))
print(json.dumps({"type": "thread.started", "thread_id": "native-delegate"}), flush=True)
print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 40, "output_tokens": 2}}), flush=True)
"""
@pytest.fixture
def console(tmp_path, monkeypatch):
    monkeypatch.setenv("MRLC_FRONTIER_ALLOW_DELEGATION", "true")
    monkeypatch.setenv("MRLC_DELEGATE_PERMISSION", "danger-full-access")
    model = ConsoleModel(tmp_path / "infra.sqlite3")
    project = model.infra.create_project("Delegate", actor_id="owner").project_id
    with model.connect() as conn:
        owner = Session("ses-owner", project, "dev", "dev.engineer")
        model.infra.sessions.create_in_connection(conn, owner)
        model.infra.tasks.create_in_connection(conn, Task("tsk-parent", project, "Parent task", "CREATED"))
    commands = ConsoleCommands(model)
    identity = {"actor_id": "owner", "projects": [project], "sessions": ["ses-owner"],
                "authority": ["frontier.delegate", "delegation.review"]}
    return model, project, commands, identity, tmp_path


def worker(tmp_path, body=WORKER):
    path = tmp_path / "codex-worker"
    path.write_text(body)
    path.chmod(0o755)
    return CodexAdapter(path)


def delegate(model, project, commands, identity, operation="d-1", commands_list=None, confirmation="tsk-parent"):
    revision = model.snapshot((project,), project)["revision"]
    grant = commands.operations.challenge(identity, {"project_id": project, "kind": "frontier_delegate",
                                                     "target": "tsk-parent", "expected_revision": revision})
    assert grant["risk"] == "R3" and grant["confirmation"] == "tsk-parent"
    return commands.execute(identity, {
        "operation_id": operation, "kind": "frontier_delegate", "project_id": project,
        "expected_revision": revision, "parameters": {
            "capability": "implementation", "objective": "Create hello.py with greet(name)",
            "acceptance_commands": commands_list or ["python3 -c 'import hello; assert hello.greet(\"A\") == \"Hello, A!\"'"],
            "owner_session_id": "ses-owner", "budget": 500, "target": "tsk-parent",
            "authorization_ref": grant["authorization_ref"], "confirmation": confirmation,
            "rationale": "delegate implementation"}})


def review(model, project, commands, identity, relation_id, decision, operation="r-1"):
    revision = model.snapshot((project,), project)["revision"]
    return commands.execute(identity, {
        "operation_id": operation, "kind": "review_delegation", "project_id": project,
        "expected_revision": revision,
        "parameters": {"relation_id": relation_id, "decision": decision, "rationale": "reviewed diff and tests"}})


def test_delegate_creates_child_worktree_and_merges_only_after_parent_review(console):
    model, project, commands, identity, tmp_path = console
    receipt = delegate(model, project, commands, identity)
    result = receipt["result"]
    assert result["state"] == "QUEUED" and result["child_session_id"] and result["return_contract"]
    snapshot = model.snapshot((project,), project)
    assert [row["mode"] for row in snapshot["frontier"]] == ["DELEGATE"]
    assert snapshot["delegations"][0]["state"] == "OPEN"
    assert snapshot["frontier"][0]["review_state"] == "CHILD_QUEUED"
    assert any(row["session_id"] == result["child_session_id"] and row["role_id"] == "frontier.child"
               for row in snapshot["sessions"])
    child = next(task for task in snapshot["tasks"] if task["task_id"] == result["child_task_id"])
    assert child["parent_task"] == {"task_id": "tsk-parent", "title": "Parent task", "task_state": "CREATED"}

    runner = FrontierDelegateRunner(model, worker(tmp_path))
    assert runner.process_one() is True
    run = model.snapshot((project,), project)["delegate_runs"][0]
    assert run["state"] == "WAIT_OWNER_REVIEW" and run["branch"] == "frontier/" + result["request_id"]
    package = json.loads(run["return_package_json"])
    assert package["changed_files"] == ["hello.py"] and package["verification"][0]["passed"] is True
    repository = runner.repository(project)
    # Nothing reaches the integration branch before Parent Review.
    assert not (repository / "hello.py").exists()
    usage = [row for row in model.snapshot((project,), project)["usage"] if row["mode"] == "DELEGATE"]
    # Usage is authoritative only from the gateway meter; this Worker never calls a provider,
    # so the run records UNKNOWN instead of trusting the Worker's self-reported tokens (DEC-0161).
    assert (usage[0]["usage_input"], usage[0]["usage_output"], usage[0]["status"]) == (0, 0, "UNKNOWN")
    assert package["usage"]["calls"] == 0 and package["usage"]["source"] == "gateway-meter"
    assert package["budget_exceeded"] is False

    commands.delegate = runner
    reviewed = review(model, project, commands, identity, result["relation_id"], "ACCEPT")
    assert reviewed["result"]["state"] == "ACCEPTED"
    assert reviewed["result"]["frontier"]["merge_sha"]
    assert (repository / "hello.py").exists()
    log = subprocess.run(["git", "log", "--oneline", "main"], cwd=repository, capture_output=True, text=True).stdout
    assert "merge: reviewed frontier" in log
    final = model.snapshot((project,), project)
    assert final["frontier"][0]["review_state"] == "ACCEPTED"
    assert final["delegate_runs"][0]["merge_sha"] == reviewed["result"]["frontier"]["merge_sha"]
    types = [event["event_type"] for event in final["events"]]
    for expected in ("FRONTIER_DELEGATE_REQUESTED", "FRONTIER_DELEGATE_QUEUED", "FRONTIER_DELEGATE_RUNNING",
                     "FRONTIER_DELEGATE_WORKSPACE_READY", "FRONTIER_DELEGATE_READY_FOR_REVIEW", "DELEGATION_REVIEWED"):
        assert expected in types


def test_rework_keeps_integration_branch_untouched(console):
    model, project, commands, identity, tmp_path = console
    result = delegate(model, project, commands, identity)["result"]
    runner = FrontierDelegateRunner(model, worker(tmp_path))
    runner.process_one()
    commands.delegate = runner
    reviewed = review(model, project, commands, identity, result["relation_id"], "REWORK")
    assert reviewed["result"]["frontier"]["state"] == "REWORK"
    assert not (runner.repository(project) / "hello.py").exists()


def test_independent_verification_rejects_self_reported_success(console):
    model, project, commands, identity, tmp_path = console
    result = delegate(model, project, commands, identity,
                      commands_list=["python3 -c 'import hello; assert hello.greet(\"A\") == \"nope\"'"])["result"]
    runner = FrontierDelegateRunner(model, worker(tmp_path))
    runner.process_one()
    snapshot = model.snapshot((project,), project)
    assert snapshot["delegate_runs"][0]["state"] == "FAILED"
    assert "verification" in snapshot["delegate_runs"][0]["error"]
    assert snapshot["delegations"][0]["state"] == "FAILED"
    commands.delegate = runner
    with pytest.raises(ValueError):
        review(model, project, commands, identity, result["relation_id"], "ACCEPT")


def test_restart_mid_run_marks_unknown_without_relaunch(console):
    model, project, commands, identity, tmp_path = console
    delegate(model, project, commands, identity)
    with model.connect() as conn:
        conn.execute("UPDATE frontier_delegate_runs SET state='RUNNING'")
        conn.execute("UPDATE tasks SET state='RUNNING' WHERE title LIKE '[DELEGATE]%'")
    runner = FrontierDelegateRunner(model, worker(tmp_path))
    runner.recover()
    assert runner.process_one() is False
    snapshot = model.snapshot((project,), project)
    assert snapshot["delegate_runs"][0]["state"] == "UNKNOWN"
    assert snapshot["frontier"][0]["review_state"] == "UNKNOWN"


def test_delegate_requires_r3_grant_authority_and_owner_binding(console, monkeypatch):
    model, project, commands, identity, tmp_path = console
    with pytest.raises(PermissionError):
        delegate(model, project, commands, identity, confirmation="wrong-target")
    with pytest.raises(PermissionError):
        commands.operations.challenge({**identity, "authority": []}, {
            "project_id": project, "kind": "frontier_delegate", "target": "tsk-parent",
            "expected_revision": model.snapshot((project,), project)["revision"]})
    with pytest.raises(PermissionError, match="owner session"):
        delegate(model, project, commands, {**identity, "sessions": ["ses-other"]}, operation="d-2")
    assert model.snapshot((project,), project)["frontier"] == []
    monkeypatch.setenv("MRLC_FRONTIER_ALLOW_DELEGATION", "false")
    disabled = ConsoleCommands(model)
    assert disabled.capabilities()["frontier_delegate"]["available"] is False
    with pytest.raises(Conflict, match="disabled"):
        delegate(model, project, disabled, identity, operation="d-3")
    audit = [row for row in model.snapshot((project,), project)["audit"] if row["action"] == "frontier_delegate"]
    assert audit and all(row["result"] == "DENIED" for row in audit)


SLOW_WORKER = """#!/usr/bin/env python3
import json, sys, time
print(json.dumps({"type": "thread.started", "thread_id": "native-slow"}), flush=True)
time.sleep(30)
"""


def cancel(model, project, commands, identity, request_id, operation="c-1"):
    revision = model.snapshot((project,), project)["revision"]
    return commands.execute({**identity, "authority": identity["authority"] + ["task.cancel"]}, {
        "operation_id": operation, "kind": "cancel_child", "project_id": project, "expected_revision": revision,
        "parameters": {"request_id": request_id, "rationale": "no longer needed"}})


def test_cancel_queued_child_is_immediate(console):
    model, project, commands, identity, tmp_path = console
    result = delegate(model, project, commands, identity)["result"]
    receipt = cancel(model, project, commands, identity, result["request_id"])
    assert receipt["result"]["state"] == "CANCELLED"
    snapshot = model.snapshot((project,), project)
    assert snapshot["delegate_runs"][0]["state"] == "CANCELLED"
    assert snapshot["delegations"][0]["state"] == "FAILED"
    assert FrontierDelegateRunner(model, worker(tmp_path)).process_one() is False


def test_cancel_running_child_signals_worker_and_executor_confirms(console):
    import threading
    import time
    model, project, commands, identity, tmp_path = console
    result = delegate(model, project, commands, identity)["result"]
    runner = FrontierDelegateRunner(model, worker(tmp_path, SLOW_WORKER))
    commands.delegate = runner
    thread = threading.Thread(target=runner.process_one)
    thread.start()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and not model.snapshot((project,), project)["delegate_runs"][0]["worker_handle"]:
        time.sleep(.1)
    time.sleep(.5)
    receipt = cancel(model, project, commands, identity, result["request_id"])
    assert receipt["result"]["state"] == "CANCEL_REQUESTED"
    thread.join(timeout=15)
    assert not thread.is_alive()
    snapshot = model.snapshot((project,), project)
    assert snapshot["delegate_runs"][0]["state"] == "CANCELLED"
    assert snapshot["frontier"][0]["review_state"] == "CANCELLED"
    assert not (runner.repository(project) / "hello.py").exists()
    with pytest.raises(Conflict):
        cancel(model, project, commands, identity, result["request_id"], operation="c-2")


def test_worker_kind_selects_adapter_and_rejects_unknown(console, monkeypatch):
    from adapters.dsh.adapter import DshAdapter
    model, project, commands, identity, tmp_path = console
    monkeypatch.setenv("MRLC_DELEGATE_WORKER", "dsh")
    runner = FrontierDelegateRunner(model)
    assert isinstance(runner.adapter, DshAdapter) and runner.worker_kind == "dsh"
    assert ConsoleCommands(model).capabilities()["frontier_delegate"]["worker"] == "dsh"
    monkeypatch.setenv("MRLC_DELEGATE_WORKER", "other")
    with pytest.raises(ValueError, match="MRLC_DELEGATE_WORKER"):
        FrontierDelegateRunner(model)
