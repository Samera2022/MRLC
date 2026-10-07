from __future__ import annotations

from pathlib import Path

from adapters.contract import ReturnPackage, StandardWorkerEvent, TestResult
from adapters.worker_state import WorkerRunStore
from adapters.contract import WorkerSessionSpec


def test_worker_state_redacts_secrets_from_event_and_result(tmp_path: Path) -> None:
    store = WorkerRunStore(tmp_path / "worker.sqlite")
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-1", task_id="tsk-1", role_id="engineer",
        profile_id="dev", cwd=tmp_path, model_binding="router-managed", context_ref="ctx-1",
        permissions=("workspace-write",), lease_token=1, event_cursor=0,
    )
    package = ReturnPackage(
        "READY_FOR_REVIEW", "Authorization: Bearer live-token-123", (),
        (TestResult("check", True, "api_key=live-token-123"),), "log",
    )
    event = StandardWorkerEvent(
        "event-1", 1, "PROGRESS", {"output": "token=live-token-123"}, 1
    )

    store.record("codex", spec, type("Result", (), {
        "handle": "codex:ses-1:tsk-1",
        "events": (event,),
        "return_package": package,
    })())

    raw = (tmp_path / "worker.sqlite").read_bytes()
    assert b"live-token-123" not in raw
    assert "[REDACTED]" in store.events("codex:ses-1:tsk-1", 0, 1)[0].payload["output"]
    assert "[REDACTED]" in store.collect_result("codex:ses-1:tsk-1", 1).summary
