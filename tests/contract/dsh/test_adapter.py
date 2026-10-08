from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock, patch

from adapters.dsh.adapter import DshAdapter, TaskPackage, WorkerSessionSpec


def test_dsh_adapter_routes_headless_through_ccr_and_returns_review_package(tmp_path) -> None:
    binary = tmp_path / "fake-dsh"
    binary.write_text(
        """#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv
patch = pathlib.Path(args[args.index('--patch') + 1]).read_text()
assert os.environ['CCR_BASE_URL'] == 'http://127.0.0.1:3456'
assert os.environ['CCR_TOKEN'] == 'gateway-token'
assert os.environ['CCR_API_KEY'] == 'gateway-token'
assert os.environ['DSH_CCR_LLM_ADAPTER'] == 'pi-ai'
assert os.environ['CCR_CLIENT'] == 'dsh'
assert os.environ['CCR_SESSION_ID'] == 'ses-1'
assert os.environ['MRLC_INFRA_BASE_URL'] == 'http://127.0.0.1:8787'
assert os.environ['MRLC_PROJECT_ID'] == 'prj-1'
assert os.environ['MRLC_INFRA_AUTHORITY'] == 'required'
assert os.environ['DSH_PERMISSION_MODE'] == 'workspace-write'
assert 'provider: ccr' in patch
assert 'model: router-managed' in patch
assert 'id: session-persistence-jsonl' in patch
assert 'disabled: true' in patch
assert "name: '@deepseek-ai/dsh-llm-pi-ai'" in patch
assert 'api: openai-completions' in patch
assert 'baseURL: http://127.0.0.1:3456/v1' in patch
cwd = pathlib.Path.cwd()
(cwd / 'result.txt').write_text('done\\n')
print(json.dumps({'type': 'session', 'sessionId': 'dsh-session-1', 'cwd': str(cwd)}))
print(json.dumps({'type': 'status', 'phase': 'turn_start', 'turn': 1}))
print(json.dumps({'type': 'tool_call', 'callId': 'call-1', 'tool': 'shell', 'input': {'command': 'check'}}))
print(json.dumps({'type': 'tool_result', 'callId': 'call-1', 'status': 'completed', 'result': 'ok'}))
print(json.dumps({'type': 'final', 'text': json.dumps({'summary': 'done', 'tests': [{'command': 'check', 'passed': True, 'output': 'ok'}]})}))
"""
    )
    binary.chmod(0o755)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    adapter = DshAdapter(
        binary,
        ccr_base_url="http://127.0.0.1:3456",
        ccr_token="gateway-token",
        infra_base_url="http://127.0.0.1:8787",
    )
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-1", task_id="tsk-1", role_id="engineer",
        profile_id="dev", cwd=workspace, model_binding="router-managed", context_ref="ctx-1",
        permissions=("workspace-write",), lease_token=1, event_cursor=0,
    )

    result = adapter.run(spec, TaskPackage("write result", ("check",)))

    assert [event.event_type for event in result.events] == [
        "STARTED",
        "PROGRESS",
        "TOOL_CALL_STARTED",
        "TOOL_CALL_FINISHED",
        "READY_FOR_REVIEW",
    ]
    assert result.handle == "dsh-session-1"
    assert result.return_package.status == "READY_FOR_REVIEW"
    assert result.return_package.changed_files == ("result.txt",)
    assert result.return_package.tests[0].passed is True
    assert Path(result.return_package.log_ref).is_file()


def test_dsh_adapter_binds_concrete_model_before_launch(tmp_path) -> None:
    binary = tmp_path / "fake-dsh"
    binary.write_text(
        """#!/usr/bin/env python3
import json
print(json.dumps({'type': 'session', 'sessionId': 'dsh-session-2'}))
print(json.dumps({'type': 'final', 'text': json.dumps({'summary': 'done', 'tests': []})}))
"""
    )
    binary.chmod(0o755)
    adapter = DshAdapter(binary, ccr_base_url="http://127.0.0.1:3456", ccr_token="gateway-token")
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-2", task_id="tsk-2", role_id="engineer",
        profile_id="dev", cwd=tmp_path, model_binding="KDY Kimi/kimi-k3", context_ref="ctx-2",
        permissions=("workspace-write",), lease_token=2, event_cursor=0,
    )
    marker = tmp_path / "model-bound"

    def bind_model(_spec: WorkerSessionSpec) -> None:
        marker.write_text("bound")

    binary.write_text(
        f"""#!/usr/bin/env python3
import json, pathlib
assert pathlib.Path({str(marker)!r}).read_text() == 'bound'
print(json.dumps({{'type': 'session', 'sessionId': 'dsh-session-2'}}))
print(json.dumps({{'type': 'final', 'text': json.dumps({{'summary': 'done', 'tests': []}})}}))
"""
    )
    binary.chmod(0o755)

    with patch.object(adapter, "_bind_model", side_effect=bind_model) as bind_model_mock:
        adapter.run(spec, TaskPackage("answer", ()))

    bind_model_mock.assert_called_once_with(spec)


def test_dsh_adapter_model_binding_uses_ccr_session_headers(tmp_path) -> None:
    adapter = DshAdapter("dsh", ccr_base_url="http://127.0.0.1:3456", ccr_token="gateway-token")
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-3", task_id="tsk-3", role_id="engineer",
        profile_id="dev", cwd=tmp_path, model_binding="KDY Kimi/kimi-k3", context_ref="ctx-3",
        permissions=("workspace-write",), lease_token=3, event_cursor=0,
    )
    response = Mock()
    response.read.return_value = b'{"success":true}'
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)

    with patch("adapters.dsh.adapter.urllib.request.urlopen", return_value=response) as urlopen:
        adapter._bind_model(spec)

    request = urlopen.call_args.args[0]
    headers = {key.lower(): value for key, value in request.header_items()}
    assert request.full_url == "http://127.0.0.1:3456/__ccr/model-control/v1/switch"
    assert request.method == "POST"
    assert headers["authorization"] == "Bearer gateway-token"
    assert headers["x-cc-switch-client"] == "dsh"
    assert headers["x-ccr-session-id"] == "ses-3"
    assert json.loads(request.data) == {
        "sessionKey": "dsh:ses-3",
        "targetModel": "KDY Kimi/kimi-k3",
        "reason": "MRLC task tsk-3 model binding",
    }


def test_dsh_adapter_extracts_fenced_json_return_package() -> None:
    payload = DshAdapter._read_final(
        "done\n```json\n"
        '{"summary":"ok","tests":[{"command":"check","passed":true,"output":"ok"}]}'
        "\n```"
    )

    assert payload["summary"] == "ok"
    assert payload["tests"][0]["passed"] is True


def test_dsh_adapter_resumes_persisted_session(tmp_path) -> None:
    binary = tmp_path / "fake-dsh"
    binary.write_text(
        """#!/usr/bin/env python3
import json, sys
args=sys.argv
assert args[args.index('--session-id') + 1] == 'session-existing'
print(json.dumps({'type':'session','sessionId':'session-existing'}))
print(json.dumps({'type':'status','phase':'turn_start'}))
print(json.dumps({'type':'final','text':json.dumps({'summary':'resumed','tests':[]})}))
"""
    )
    binary.chmod(0o755)
    adapter = DshAdapter(binary, ccr_base_url="http://127.0.0.1:3456")
    spec = WorkerSessionSpec(
        project_id="prj-1", session_id="ses-4", task_id="tsk-4", role_id="engineer",
        profile_id="dev", cwd=tmp_path, model_binding="router-managed", context_ref="ctx-4",
        permissions=("workspace-write",), lease_token=4, event_cursor=3,
    )

    result = adapter.resume(spec, TaskPackage("continue", ()), "session-existing")

    assert result.handle == "session-existing"
    assert result.events[0].sequence == 4
    assert result.return_package.status == "READY_FOR_REVIEW"
