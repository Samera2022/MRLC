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
