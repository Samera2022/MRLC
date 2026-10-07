from __future__ import annotations

import json
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import pytest

from adapters.codex.adapter import CodexAdapter
from adapters.contract import TaskPackage, WorkerSessionSpec
from adapters.dsh.adapter import DshAdapter
from adapters.worker_state import CursorGap, FencingViolation, WorkerRunStore


def _fake_codex(path: Path) -> None:
    path.write_text(
        """#!/usr/bin/env python3
import json, pathlib, sys
args=sys.argv
out=pathlib.Path(args[args.index('-o')+1])
out.write_text(json.dumps({'summary':'done','tests':[]}))
print(json.dumps({'type':'thread.started','thread_id':'worker-handle'}))
print(json.dumps({'type':'turn.started'}))
print(json.dumps({'type':'turn.completed','usage':{}}))
"""
    )
    path.chmod(0o755)


def _fake_dsh(path: Path) -> None:
    path.write_text(
        """#!/usr/bin/env python3
import json
print(json.dumps({'type':'session','sessionId':'worker-handle'}))
print(json.dumps({'type':'status','phase':'turn_start'}))
print(json.dumps({'type':'final','text':json.dumps({'summary':'done','tests':[]})}))
"""
    )
    path.chmod(0o755)


def _fake_slow_worker(path: Path, kind: str) -> None:
    session_event = (
        "{'type':'thread.started','thread_id':'native-codex'}"
        if kind == "codex"
        else "{'type':'session','sessionId':'native-dsh'}"
    )
    path.write_text(
        f"""#!/usr/bin/env python3
import json, pathlib, sys, time
args=sys.argv
if {kind!r} == 'codex':
    pathlib.Path(args[args.index('-o')+1]).write_text(json.dumps({{'summary':'done','tests':[]}}))
print(json.dumps({session_event}), flush=True)
print(json.dumps({{'type':'checkpoint','checkpointRef':'checkpoint://managed/1'}}), flush=True)
time.sleep(30)
"""
    )
    path.chmod(0o755)


def test_park_controls_the_managed_worker_process_group(tmp_path: Path) -> None:
    database = tmp_path / "worker-runs.sqlite"
    child_pid_file = tmp_path / "child.pid"
    process = subprocess.Popen(
        ["bash", "-c", f"sleep 30 & echo $! > {child_pid_file}; wait"],
        start_new_session=True,
    )
    child_pid = None
    for _ in range(100):
        if child_pid_file.exists():
            child_pid = int(child_pid_file.read_text())
            break
        time.sleep(0.01)
    assert child_pid is not None
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    spec = WorkerSessionSpec(
        project_id="prj-group", session_id="ses-group", task_id="tsk-group",
        role_id="engineer", profile_id="dev", cwd=workspace,
        model_binding="router-managed", context_ref="ctx-group",
        permissions=("workspace-write",), lease_token=91, event_cursor=0,
    )
    store = WorkerRunStore(database)
    store.register_process(
        "codex", spec, "codex-group", process.pid,
        {"process_group_id": process.pid},
    )
    try:
        store.mark_checkpoint("codex-group", 91, "checkpoint://group/1")
        assert store.request_park("codex-group", 5, 91).disposition == "READY"
        child_state = Path(f"/proc/{child_pid}/stat").read_text().split()[2]
        assert child_state in {"T", "t"}
        assert store.resume_parked("codex-group", 91).status == "RUNNING"
    finally:
        store.cancel("codex-group", "test complete", 91)
        process.wait(timeout=5)


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_worker_run_can_reattach_replay_cursor_and_fence_old_owner(tmp_path, kind: str) -> None:
    binary = tmp_path / f"fake-{kind}"
    database = tmp_path / "worker-runs.sqlite"
    store = WorkerRunStore(database)
    if kind == "codex":
        _fake_codex(binary)
        adapter = CodexAdapter(binary, state_store=store)
    else:
        _fake_dsh(binary)
        adapter = DshAdapter(binary, ccr_base_url="http://127.0.0.1:3456", state_store=store)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-1", task_id="tsk-1", role_id="engineer",
        profile_id="dev", cwd=workspace, model_binding="router-managed", context_ref="ctx-1",
        permissions=("workspace-write",), lease_token=7, event_cursor=0,
    )

    result = adapter.run(spec, TaskPackage("finish", ()))

    attached = adapter.attach(result.handle, fencing_token=7)
    assert attached.status == "READY_FOR_REVIEW"
    assert attached.last_sequence == len(result.events)
    assert adapter.events(result.handle, cursor=0, fencing_token=7) == result.events
    assert adapter.events(result.handle, cursor=2, fencing_token=7) == result.events[2:]
    assert adapter.collect_result(result.handle, fencing_token=7) == result.return_package
    store.record(kind, spec, result)
    assert adapter.attach(result.handle, fencing_token=7).last_sequence == len(result.events)
    conflicting = replace(
        result,
        events=(replace(result.events[0], event_id="conflicting-event"), *result.events[1:]),
    )
    with pytest.raises(CursorGap):
        store.record(kind, spec, conflicting)

    adapter.advance_fence(result.handle, fencing_token=8)

    with pytest.raises(FencingViolation):
        store.record(kind, spec, result)
    with pytest.raises(FencingViolation):
        adapter.events(result.handle, cursor=0, fencing_token=7)
    with pytest.raises(FencingViolation):
        adapter.collect_result(result.handle, fencing_token=7)
    assert adapter.attach(result.handle, fencing_token=8).last_sequence == len(result.events)
    with pytest.raises(CursorGap):
        adapter.events(result.handle, cursor=len(result.events) + 1, fencing_token=8)


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_worker_process_can_park_resume_cancel_and_reattach(tmp_path, kind: str) -> None:
    binary = tmp_path / f"fake-{kind}"
    if kind == "codex":
        _fake_codex(binary)
    else:
        _fake_dsh(binary)
    database = tmp_path / "worker-runs.sqlite"
    store = WorkerRunStore(database)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-1", task_id="tsk-live", role_id="engineer",
        profile_id="dev", cwd=workspace, model_binding="router-managed", context_ref="ctx-1",
        permissions=("workspace-write",), lease_token=11, event_cursor=0,
    )
    process = subprocess.Popen(["sleep", "30"])
    handle = f"{kind}-live"
    try:
        store.register_process(kind, spec, handle, process.pid)
        adapter = (
            CodexAdapter(binary, state_store=store)
            if kind == "codex"
            else DshAdapter(binary, ccr_base_url="http://127.0.0.1:3456", state_store=store)
        )

        health = adapter.health(handle, fencing_token=11)
        assert health.status == "RUNNING"
        assert health.alive is True
        deferred = adapter.request_park(handle, deadline_seconds=5, fencing_token=11)
        assert deferred.disposition == "DEFER"
        assert deferred.until_event == "CHECKPOINTED"

        store.mark_checkpoint(handle, fencing_token=11, checkpoint_ref=f"checkpoint://{handle}/1")
        parked = adapter.request_park(handle, deadline_seconds=5, fencing_token=11)
        assert parked.disposition == "READY"
        assert parked.checkpoint_ref == f"checkpoint://{handle}/1"
        assert adapter.health(handle, fencing_token=11).status == "PARKED"

        reattached = (
            CodexAdapter(binary, state_store=WorkerRunStore(database))
            if kind == "codex"
            else DshAdapter(
                binary, ccr_base_url="http://127.0.0.1:3456",
                state_store=WorkerRunStore(database),
            )
        )
        resumed = reattached.resume_parked(handle, fencing_token=11)
        assert resumed.status == "RUNNING"
        assert resumed.alive is True

        cancelled = reattached.cancel(handle, reason="test complete", fencing_token=11)
        assert cancelled.status == "CANCELLED"
        process.wait(timeout=5)
        assert reattached.health(handle, fencing_token=11).alive is False
        assert reattached.collect_result(handle, fencing_token=11).status == "CANCELLED"

        reattached.advance_fence(handle, fencing_token=12)
        with pytest.raises(FencingViolation):
            adapter.health(handle, fencing_token=11)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_managed_start_registers_real_process_and_cancel_converges(tmp_path, kind: str) -> None:
    binary = tmp_path / f"slow-{kind}"
    _fake_slow_worker(binary, kind)
    database = tmp_path / "worker-runs.sqlite"
    store = WorkerRunStore(database)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = (
        CodexAdapter(binary, state_store=store)
        if kind == "codex"
        else DshAdapter(binary, ccr_base_url="http://127.0.0.1:3456", state_store=store)
    )
    if kind == "dsh":
        adapter._bind_model = lambda _spec: None  # type: ignore[method-assign]
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-managed", task_id="tsk-managed",
        role_id="engineer", profile_id="dev", cwd=workspace,
        model_binding="router-managed", context_ref="ctx-1",
        permissions=("workspace-write",), lease_token=31, event_cursor=0,
    )

    handle = adapter.start(spec, TaskPackage("wait", ()))
    for _ in range(100):
        try:
            if adapter.health(handle, fencing_token=31).alive:
                break
        except KeyError:
            pass
        time.sleep(0.01)
    else:
        raise AssertionError("managed worker was not registered")
    for _ in range(100):
        parked = adapter.request_park(handle, deadline_seconds=5, fencing_token=31)
        if parked.disposition == "READY":
            break
        time.sleep(0.01)
    else:
        raise AssertionError("managed worker checkpoint was not projected")
    assert parked.checkpoint_ref == "checkpoint://managed/1"
    metadata = WorkerRunStore(database).metadata(handle, fencing_token=31)
    log_path = Path(str(metadata["log_path"]))
    assert log_path.is_file()
    assert '"checkpointRef": "checkpoint://managed/1"' in log_path.read_text()
    assert adapter.resume_parked(handle, fencing_token=31).status == "RUNNING"

    reattached = (
        CodexAdapter(binary, state_store=WorkerRunStore(database))
        if kind == "codex"
        else DshAdapter(
            binary, ccr_base_url="http://127.0.0.1:3456",
            state_store=WorkerRunStore(database),
        )
    )
    assert reattached.cancel(handle, reason="stop managed worker", fencing_token=31).status == "CANCELLED"
    result = adapter.wait(handle, timeout=5)
    assert result.handle == handle
    assert result.return_package.status == "CANCELLED"
