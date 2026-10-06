from __future__ import annotations

import json
from pathlib import Path

import pytest

from adapters.codex.adapter import CodexAdapter
from adapters.contract import TaskPackage, WorkerSessionSpec
from adapters.dsh.adapter import DshAdapter
from adapters.worker_state import WorkerRunStore


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_worker_adapter_declares_shared_capabilities(kind: str, tmp_path: Path) -> None:
    adapter = _adapter(kind, tmp_path / "worker", WorkerRunStore(tmp_path / "state.sqlite"))

    capabilities = adapter.capabilities()

    assert capabilities.adapter == kind
    assert capabilities.supports_resume is True
    assert capabilities.supports_park is True
    assert capabilities.supports_cancel is True
    assert capabilities.supports_reconcile is True
    assert "workspace-write" in capabilities.permission_modes


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_worker_adapter_projects_workflow_events_and_isolates_worktree(
    kind: str, tmp_path: Path
) -> None:
    binary = tmp_path / f"workflow-{kind}"
    _write_workflow_worker(binary, kind)
    store = WorkerRunStore(tmp_path / "state.sqlite")
    adapter = _adapter(kind, binary, store)
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    sibling = tmp_path / "sibling"
    sibling.mkdir()
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-contract", task_id="tsk-contract",
        role_id="engineer", profile_id="dev", cwd=worktree,
        model_binding="router-managed", context_ref="ctx-1",
        permissions=("workspace-write",), lease_token=51, event_cursor=0,
        allowed_mcp=("git",), allowed_skills=("review",),
        environment_refs=("CCR_TOKEN",), output_contract_ref="return-v1",
        worktree_ref="wt-1",
    )

    handle = adapter.start(spec, TaskPackage("workflow", ("check",)))
    result = adapter.wait(handle, timeout=5)

    event_types = [event.event_type for event in result.events]
    assert event_types == [
        "STARTED", "NEED_EXPERT", "NEED_USER", "TASK_BLOCKED",
        "PROGRESS", "CHECKPOINTED", "READY_FOR_REVIEW",
    ]
    assert result.return_package.status == "READY_FOR_REVIEW"
    assert result.return_package.artifact_refs
    assert (worktree / "result.txt").read_text() == "isolated\n"
    assert not (sibling / "result.txt").exists()


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_worker_adapter_surfaces_permission_denial(kind: str, tmp_path: Path) -> None:
    binary = tmp_path / f"denied-{kind}"
    _write_permission_denied_worker(binary, kind)
    store = WorkerRunStore(tmp_path / "state.sqlite")
    adapter = _adapter(kind, binary, store)
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-denied", task_id="tsk-denied",
        role_id="engineer", profile_id="dev", cwd=worktree,
        model_binding="router-managed", context_ref="ctx-1",
        permissions=("read-only",), lease_token=52, event_cursor=0,
    )

    result = adapter.wait(adapter.start(spec, TaskPackage("write", ())), timeout=5)

    assert result.return_package.status == "FAILED"
    denied = [event for event in result.events if event.payload.get("code") == "PERMISSION_DENIED"]
    assert denied and denied[0].event_type == "FAILED"
    assert not (worktree / "result.txt").exists()


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_worker_adapter_starts_session_then_dispatches_task(kind: str, tmp_path: Path) -> None:
    binary = tmp_path / f"dispatch-{kind}"
    _write_workflow_worker(binary, kind)
    store = WorkerRunStore(tmp_path / "state.sqlite")
    adapter = _adapter(kind, binary, store)
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-dispatch", task_id="tsk-dispatch",
        role_id="engineer", profile_id="dev", cwd=worktree,
        model_binding="router-managed", context_ref="ctx-dispatch",
        permissions=("workspace-write",), lease_token=53, event_cursor=0,
    )

    handle = adapter.start(spec)
    assert adapter.attach(handle, fencing_token=53).status == "IDLE"
    receipt = adapter.send_task(
        handle, TaskPackage("workflow", ("check",)), fencing_token=53
    )
    result = adapter.wait(handle, timeout=5)

    assert receipt.accepted is True
    assert receipt.handle == handle
    assert result.return_package.status == "READY_FOR_REVIEW"


@pytest.mark.parametrize("kind", ["codex", "dsh"])
def test_worker_adapter_resumes_blocked_native_session(kind: str, tmp_path: Path) -> None:
    binary = tmp_path / f"blocked-{kind}"
    _write_block_resume_worker(binary, kind)
    store = WorkerRunStore(tmp_path / "state.sqlite")
    adapter = _adapter(kind, binary, store)
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-blocked", task_id="tsk-blocked",
        role_id="engineer", profile_id="dev", cwd=worktree,
        model_binding="router-managed", context_ref="ctx-blocked",
        permissions=("workspace-write",), lease_token=54, event_cursor=0,
    )

    handle = adapter.start(spec, TaskPackage("block", ("check",)))
    blocked = adapter.wait(handle, timeout=5)
    first_last_sequence = blocked.events[-1].sequence
    assert blocked.return_package.status == "TASK_BLOCKED"

    receipt = adapter.send_task(
        handle, TaskPackage("resume", ("check",)), fencing_token=54
    )
    resumed = adapter.wait(handle, timeout=5)

    assert receipt.event_cursor == first_last_sequence
    assert resumed.return_package.status == "READY_FOR_REVIEW"
    assert [event.sequence for event in resumed.events] == list(
        range(1, len(resumed.events) + 1)
    )
    assert sum(event.event_type == "TASK_BLOCKED" for event in resumed.events) == 1


def _adapter(kind: str, binary: Path, store: WorkerRunStore):
    if kind == "codex":
        return CodexAdapter(binary, state_store=store)
    adapter = DshAdapter(binary, ccr_base_url="http://127.0.0.1:3456", state_store=store)
    adapter._bind_model = lambda _spec: None  # type: ignore[method-assign]
    return adapter


def _write_workflow_worker(path: Path, kind: str) -> None:
    started = (
        {"type": "thread.started", "thread_id": "native-contract"}
        if kind == "codex" else {"type": "session", "sessionId": "native-contract"}
    )
    final = (
        {"type": "turn.completed", "usage": {}}
        if kind == "codex" else {"type": "final", "text": "__RESULT__"}
    )
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import json, pathlib, sys\n"
        f"kind={kind!r}\nstarted={started!r}\nfinal={final!r}\n"
        "args=sys.argv; cwd=pathlib.Path.cwd(); (cwd/'result.txt').write_text('isolated\\n')\n"
        "result={'summary':'done','tests':[{'command':'check','passed':True,'output':'ok'}]}\n"
        "if kind == 'codex': pathlib.Path(args[args.index('-o')+1]).write_text(json.dumps(result))\n"
        "if kind == 'dsh': final['text']=json.dumps(result)\n"
        "events=[started,\n"
        " {'type':'mrlc.workflow','event':'NEED_EXPERT','payload':{'capability':'security'}},\n"
        " {'type':'mrlc.workflow','event':'NEED_USER','payload':{'question':'approve'}},\n"
        " {'type':'mrlc.workflow','event':'TASK_BLOCKED','payload':{'reason':'dependency'}},\n"
        " {'type':'mrlc.workflow','event':'PROGRESS','payload':{'state':'context_rollover'}},\n"
        " {'type':'checkpoint','checkpointRef':'checkpoint://contract/1'}, final]\n"
        "for event in events: print(json.dumps(event), flush=True)\n"
    )
    path.chmod(0o755)


def _write_permission_denied_worker(path: Path, kind: str) -> None:
    started = (
        {"type": "thread.started", "thread_id": "native-denied"}
        if kind == "codex" else {"type": "session", "sessionId": "native-denied"}
    )
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        f"started={started!r}\n"
        "print(json.dumps(started), flush=True)\n"
        "print(json.dumps({'type':'mrlc.workflow','event':'FAILED','payload':"
        "{'reason':'write denied','code':'PERMISSION_DENIED'}}), flush=True)\n"
        "sys.exit(13)\n"
    )
    path.chmod(0o755)


def _write_block_resume_worker(path: Path, kind: str) -> None:
    path.write_text(
        f"""#!/usr/bin/env python3
import json, pathlib, sys
args=sys.argv; kind={kind!r}
resuming = ('resume' in args) if kind == 'codex' else ('--session-id' in args)
native = 'native-blocked'
started = {{'type':'thread.started','thread_id':native}} if kind == 'codex' else {{'type':'session','sessionId':native}}
print(json.dumps(started), flush=True)
if not resuming:
    print(json.dumps({{'type':'mrlc.workflow','event':'TASK_BLOCKED','payload':{{'reason':'dependency'}}}}), flush=True)
    sys.exit(0)
result={{'summary':'resumed','tests':[{{'command':'check','passed':True,'output':'ok'}}]}}
if kind == 'codex': pathlib.Path(args[args.index('-o')+1]).write_text(json.dumps(result))
else: print(json.dumps({{'type':'final','text':json.dumps(result)}}), flush=True)
"""
    )
    path.chmod(0o755)
