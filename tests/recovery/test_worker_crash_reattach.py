from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from adapters.codex.adapter import CodexAdapter
from adapters.dsh.adapter import DshAdapter
from adapters.worker_state import WorkerRunStore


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
