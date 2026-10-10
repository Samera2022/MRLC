from __future__ import annotations

import os
from pathlib import Path

from adapters.codex.adapter import CodexAdapter, TaskPackage, WorkerSessionSpec


def test_codex_adapter_normalizes_jsonl_and_returns_review_package(tmp_path) -> None:
    binary = tmp_path / "fake-codex"
    binary.write_text(
        """#!/usr/bin/env python3
import json, pathlib, sys
args=sys.argv
out=pathlib.Path(args[args.index('-o')+1])
cwd=pathlib.Path(args[args.index('-C')+1])
(cwd/'result.txt').write_text('done\\n')
out.write_text(json.dumps({'summary':'done','tests':[{'command':'check','passed':True,'output':'ok'}]}))
print(json.dumps({'type':'thread.started','thread_id':'thread-1'}))
print(json.dumps({'type':'turn.started'}))
print(json.dumps({'type':'item.completed','item':{'id':'item-1','type':'agent_message','text':'working'}}))
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':3,'output_tokens':2}}))
"""
    )
    binary.chmod(0o755)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = CodexAdapter(binary)
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-1", task_id="tsk-1", role_id="engineer",
        profile_id="dev", cwd=workspace, model_binding="router-managed", context_ref="ctx-1",
        permissions=("workspace-write",), lease_token=1, event_cursor=0,
    )

    result = adapter.run(spec, TaskPackage("write result", ("check",)))

    assert [event.event_type for event in result.events] == ["STARTED", "PROGRESS", "PROGRESS", "READY_FOR_REVIEW"]
    assert result.handle == "thread-1"
    assert result.return_package.status == "READY_FOR_REVIEW"
    assert result.return_package.changed_files == ("result.txt",)
    assert result.return_package.tests[0].passed is True
    assert Path(result.return_package.log_ref).is_file()


def test_codex_adapter_accepts_valid_return_package_with_auxiliary_nonzero_exit(tmp_path) -> None:
    binary = tmp_path / "fake-codex"
    binary.write_text(
        """#!/usr/bin/env python3
import json, os, pathlib, sys
args=sys.argv
out=pathlib.Path(args[args.index('-o')+1])
cwd=pathlib.Path(args[args.index('-C')+1])
(cwd/'result.txt').write_text('done\\n')
out.write_text(json.dumps({'summary':'done','tests':[{'command':'check','passed':True,'output':'ok'}]}))
print(json.dumps({'type':'thread.started','thread_id':'thread-nonzero'}))
print(json.dumps({'type':'turn.started'}))
sys.stdout.flush()
os._exit(7)
"""
    )
    binary.chmod(0o755)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = CodexAdapter(binary)
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-nonzero", task_id="tsk-nonzero", role_id="engineer",
        profile_id="dev", cwd=workspace, model_binding="router-managed", context_ref="ctx-nonzero",
        permissions=("workspace-write",), lease_token=1, event_cursor=0,
    )

    result = adapter.run(spec, TaskPackage("write result", ("check",)))

    assert result.return_package.status == "READY_FOR_REVIEW"
    assert result.return_package.tests[0].passed is True


def test_codex_adapter_resumes_persisted_thread_in_workspace(tmp_path) -> None:
    binary = tmp_path / "fake-codex"
    binary.write_text(
        """#!/usr/bin/env python3
import json, pathlib, sys
args=sys.argv
assert args[1:3] == ['exec', 'resume']
assert 'thread-existing' in args
assert '--ephemeral' in args
assert pathlib.Path.cwd().name == 'workspace'
out=pathlib.Path(args[args.index('-o')+1])
out.write_text(json.dumps({'summary':'resumed','tests':[]}))
print(json.dumps({'type':'thread.started','thread_id':'thread-existing'}))
print(json.dumps({'type':'turn.started'}))
"""
    )
    binary.chmod(0o755)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = CodexAdapter(binary)
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-2", task_id="tsk-2", role_id="engineer",
        profile_id="dev", cwd=workspace, model_binding="router-managed", context_ref="ctx-2",
        permissions=("workspace-write",), lease_token=2, event_cursor=3,
    )

    result = adapter.resume(spec, TaskPackage("continue", ()), "thread-existing")

    assert result.handle == "thread-existing"
    assert result.events[0].sequence == 4
    assert result.return_package.status == "READY_FOR_REVIEW"


def test_return_package_embedded_in_fenced_block_is_accepted(tmp_path: Path) -> None:
    final = tmp_path / "final.txt"
    final.write_text('Done.\n```json\n{"summary": "ok", "tests": [{"command": "check", "passed": true, "output": ""}]}\n```')
    assert CodexAdapter._read_final(final, "")["tests"][0]["command"] == "check"
    final.write_text('```json\n{"status": "completed"}\n```')
    assert CodexAdapter._read_final(final, "")["tests"] == []
