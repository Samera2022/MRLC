from __future__ import annotations

import json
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


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_worker_run_can_reattach_replay_cursor_and_fence_old_owner(tmp_path, kind: str) -> None:
    binary = tmp_path / f"fake-{kind}"
    store = WorkerRunStore(tmp_path / "worker-runs.sqlite")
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
