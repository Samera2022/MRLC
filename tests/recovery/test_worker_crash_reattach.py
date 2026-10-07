from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from unittest.mock import patch

from adapters.codex.adapter import CodexAdapter
from adapters.contract import TaskPackage, WorkerSessionSpec
from adapters.dsh.adapter import DshAdapter
from adapters.worker_state import WorkerRunStore


def test_process_start_ticks_handles_exit_during_proc_read() -> None:
    with patch.object(Path, "read_text", side_effect=ProcessLookupError):
        assert WorkerRunStore._process_start_ticks(999999) is None


def test_zombie_process_is_not_reported_alive(monkeypatch: pytest.MonkeyPatch) -> None:
    stat = "1 (worker) Z " + " ".join(str(index) for index in range(4, 53))
    monkeypatch.setattr(Path, "read_text", lambda _path: stat)
    monkeypatch.setattr(os, "kill", lambda _pid, _signal: None)
    start_ticks = WorkerRunStore._process_start_ticks(1234)
    assert start_ticks is not None
    assert WorkerRunStore._process_alive(1234, start_ticks) is False


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_runtime_crash_can_reattach_and_control_worker(tmp_path: Path, kind: str) -> None:
    database = tmp_path / "worker-runs.sqlite"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    pid_file = tmp_path / "worker.pid"
    handle = f"{kind}-orphan"
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            _registrar_script(),
            str(database),
            str(workspace),
            str(pid_file),
            kind,
            handle,
        ],
        cwd=Path(__file__).parents[2],
        check=False,
    )
    assert child.returncode == 17
    pid = int(pid_file.read_text())
    adapter = (
        CodexAdapter("/bin/true", state_store=WorkerRunStore(database))
        if kind == "codex"
        else DshAdapter(
            "/bin/true", ccr_base_url="http://127.0.0.1:3456",
            state_store=WorkerRunStore(database),
        )
    )
    try:
        assert adapter.health(handle, fencing_token=21).alive is True
        assert adapter.request_park(
            handle, deadline_seconds=5, fencing_token=21
        ).disposition == "READY"
        assert adapter.resume_parked(handle, fencing_token=21).status == "RUNNING"
        assert adapter.cancel(
            handle, reason="recovery verified", fencing_token=21
        ).status == "CANCELLED"
        _wait_for_exit(pid)
        assert adapter.health(handle, fencing_token=21).alive is False
    finally:
        try:
            os.kill(pid, 9)
        except ProcessLookupError:
            pass


def _registrar_script() -> str:
    return """
import os, subprocess, sys
from pathlib import Path
from adapters.contract import WorkerSessionSpec
from adapters.worker_state import WorkerRunStore
database, workspace, pid_file, kind, handle = sys.argv[1:]
process = subprocess.Popen(['sleep', '30'], start_new_session=True)
Path(pid_file).write_text(str(process.pid))
spec = WorkerSessionSpec(
    project_id='prj-1', session_id='ses-crash', task_id='tsk-crash', role_id='engineer',
    profile_id='dev', cwd=Path(workspace), model_binding='router-managed', context_ref='ctx-1',
    permissions=('workspace-write',), lease_token=21, event_cursor=0,
)
store = WorkerRunStore(database)
store.register_process(kind, spec, handle, process.pid)
store.mark_checkpoint(handle, 21, f'checkpoint://{handle}/1')
os._exit(17)
"""


def _wait_for_exit(pid: int) -> None:
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        import time

        time.sleep(0.01)
    raise AssertionError(f"worker process {pid} did not exit")


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_runtime_crash_reconciles_completed_managed_worker(tmp_path: Path, kind: str) -> None:
    database = tmp_path / "managed.sqlite"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    binary = tmp_path / f"reconcile-{kind}"
    _write_reconcile_worker(binary, kind)
    handle_file = tmp_path / "handle.txt"
    launcher = subprocess.run(
        [
            sys.executable, "-c", _managed_launcher_script(),
            kind, str(binary), str(database), str(workspace), str(handle_file),
        ],
        cwd=Path(__file__).parents[2],
        check=False,
    )
    assert launcher.returncode == 19
    handle = handle_file.read_text()
    spec = _managed_spec(workspace)
    adapter = (
        CodexAdapter(binary, state_store=WorkerRunStore(database))
        if kind == "codex"
        else DshAdapter(
            binary, ccr_base_url="http://127.0.0.1:3456",
            state_store=WorkerRunStore(database),
        )
    )
    for _ in range(200):
        if not adapter.health(handle, fencing_token=41).alive:
            break
        import time

        time.sleep(0.01)
    else:
        raise AssertionError("orphan worker did not finish")

    result = adapter.reconcile(
        handle, spec=spec, task=TaskPackage("complete", ("check",)), fencing_token=41
    )

    assert result.handle == handle
    assert result.return_package.status == "READY_FOR_REVIEW"
    assert result.return_package.tests[0].command == "check"
    assert result.return_package.tests[0].passed is True
    assert adapter.attach(handle, fencing_token=41).status == "READY_FOR_REVIEW"
    assert [event.event_type for event in result.events][0] == "STARTED"
    assert [event.event_type for event in result.events][-1] == "READY_FOR_REVIEW"


def _managed_spec(workspace: Path) -> WorkerSessionSpec:
    return WorkerSessionSpec(
        project_id="prj-1", session_id="ses-reconcile", task_id="tsk-reconcile",
        role_id="engineer", profile_id="dev", cwd=workspace,
        model_binding="router-managed", context_ref="ctx-1",
        permissions=("workspace-write",), lease_token=41, event_cursor=0,
    )


def _write_reconcile_worker(path: Path, kind: str) -> None:
    session_event = (
        "{'type':'thread.started','thread_id':'native-reconcile'}"
        if kind == "codex"
        else "{'type':'session','sessionId':'native-reconcile'}"
    )
    final_event = (
        "{'type':'turn.completed','usage':{}}"
        if kind == "codex"
        else "{'type':'final','text':json.dumps(result)}"
    )
    path.write_text(
        f"""#!/usr/bin/env python3
import json, pathlib, sys, time
args=sys.argv
result={{'summary':'reconciled','tests':[{{'command':'check','passed':True,'output':'ok'}}]}}
print(json.dumps({session_event}), flush=True)
print(json.dumps({{'type':'checkpoint','checkpointRef':'checkpoint://reconcile/1'}}), flush=True)
time.sleep(0.3)
if {kind!r} == 'codex':
    pathlib.Path(args[args.index('-o')+1]).write_text(json.dumps(result))
print(json.dumps({final_event}), flush=True)
"""
    )
    path.chmod(0o755)


def _managed_launcher_script() -> str:
    return """
import os, sys, time
from pathlib import Path
from adapters.codex.adapter import CodexAdapter
from adapters.contract import TaskPackage, WorkerSessionSpec
from adapters.dsh.adapter import DshAdapter
from adapters.worker_state import WorkerRunStore
kind, binary, database, workspace, handle_file = sys.argv[1:]
store = WorkerRunStore(database)
adapter = CodexAdapter(binary, state_store=store) if kind == 'codex' else DshAdapter(
    binary, ccr_base_url='http://127.0.0.1:3456', state_store=store
)
if kind == 'dsh': adapter._bind_model = lambda _spec: None
spec = WorkerSessionSpec(
    project_id='prj-1', session_id='ses-reconcile', task_id='tsk-reconcile', role_id='engineer',
    profile_id='dev', cwd=Path(workspace), model_binding='router-managed', context_ref='ctx-1',
    permissions=('workspace-write',), lease_token=41, event_cursor=0,
)
handle = adapter.start(spec, TaskPackage('complete', ('check',)))
Path(handle_file).write_text(handle)
for _ in range(200):
    try:
        if store.metadata(handle, 41).get('log_path') and store.attach(handle, 41).last_sequence > 0:
            break
    except KeyError:
        pass
    time.sleep(0.005)
os._exit(19)
"""
