from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gateway.ccr.providers.openai_compatible import OpenAICompatibleProvider, ProviderRequest
from infra.frontier import FrontierMode, FrontierPolicy, FrontierRequest, FrontierService
from infra.model_gateway import ModelGateway, ModelRequest
from infra.credentials import load_credentials
from infra.endpoints import STRATA_API_KEY_ENV, strata_url as default_strata_url
from scripts.writer_audit import audit_writers


GATEWAY_BINDING_ENV = "MRLC_VERIFY_MODEL_BINDING"


def gateway_binding() -> str:
    """The CCR binding G3 acceptance must exercise.

    CCR owns model selection, so the default stays `router-managed`. The override lets an
    operator point acceptance at a specific, verified-reliable route without editing source; it
    names a binding, never a hardcoded provider, model id, or site address.
    """
    return (os.environ.get(GATEWAY_BINDING_ENV) or "").strip() or "router-managed"


def _assertion(result: dict[str, Any], token: str) -> dict[str, Any]:
    """Judge one gateway assertion strictly while keeping the raw reply for diagnosis.

    Acceptance demands the exact token. A relay that stops short (`FAST_PRO`) or splices noise
    (`FAST_PRO##_OK`) reports `finish_reason=stop` but never produced the required answer, so a
    substring match would hide a real gateway defect. An unmeasured reply cannot pass either.
    """
    content = str(result.get("content", "")).strip()
    usage_total = int(result.get("usage_total", 0) or 0)
    return {
        "expected": token,
        "observed": content,
        "exact": content == token,
        "measured": usage_total > 0,
        "usage_total": usage_total,
        "finish_reason": result.get("finish_reason"),
    }


def validate_provider_gate(
    *,
    local: dict[str, Any],
    local_stream: dict[str, Any],
    fast: dict[str, Any],
    consult: dict[str, Any],
    delegate: dict[str, Any],
    consistency: dict[str, Any],
    faults: dict[str, Any],
) -> dict[str, Any]:
    assertions = {
        "local": _assertion(local, "STRATA_176B_OK"),
        "local_stream": _assertion(local_stream, "STRATA_STREAM_OK"),
        "fast": _assertion(fast, "FAST_PROFILE_OK"),
        "consult": _assertion(consult, "CONSULT_OK"),
        "delegate": _assertion(
            {"content": delegate.get("provider_content", ""), "usage_total": delegate.get("usage_total", 0)},
            "DELEGATE_RESULT_OK",
        ),
    }
    checks = {
        "local": assertions["local"]["exact"] and assertions["local"]["measured"] and local.get("finish_reason") == "stop",
        "local_stream": assertions["local_stream"]["exact"] and assertions["local_stream"]["measured"] and local_stream.get("finish_reason") == "stop",
        "fast": assertions["fast"]["exact"] and assertions["fast"]["measured"],
        "consult": assertions["consult"]["exact"] and assertions["consult"]["measured"],
        "delegate": assertions["delegate"]["exact"] and assertions["delegate"]["measured"]
        and delegate.get("review_state") == "ACCEPTED" and bool(delegate.get("child_session_id")),
        "consistency": all(consistency.get(key) is True for key in ("fallback", "budget_rejected", "unknown_reconciled")),
        "faults": all(faults.get(key) is True for key in ("rate_limited", "timeout_classified", "client_disconnect_cancelled")),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        detail = ", ".join(f"{name}->{assertions[name]['observed']!r}" for name in failed if name in assertions)
        suffix = f" ({detail})" if detail else ""
        raise ValueError(f"provider gate checks failed: {', '.join(failed)}{suffix}")
    return {"status": "PASS", "checks": checks, "assertions": assertions}


def _response_payload(result: Any) -> dict[str, Any]:
    return {
        "invocation_id": result.invocation_id,
        "provider_request_id": result.provider_request_id,
        "model": result.model,
        "content": result.content,
        "finish_reason": result.finish_reason,
        "usage_input": result.usage_input,
        "usage_output": result.usage_output,
        "usage_total": result.usage_total,
    }


def _run_ccr_disconnect() -> dict[str, Any]:
    checkout = ROOT / "Router/claude-code-router"
    compile_result = subprocess.run(
        ["node", "build/test.mjs", "core", "--scope", "integration"],
        cwd=checkout,
        capture_output=True,
        text=True,
        check=False,
    )
    if compile_result.returncode != 0:
        raise RuntimeError(compile_result.stdout + compile_result.stderr)
    test_home = Path(tempfile.mkdtemp(prefix="ccr-disconnect-test-"))
    env = {
        **os.environ,
        "CCR_INTERNAL_APP_DATA_DIR": str(test_home / "app-data"),
        "CCR_INTERNAL_HOME_DIR": str(test_home),
        "CCR_INTERNAL_USER_DATA_DIR": str(test_home / "user-data"),
        "HOME": str(test_home),
    }
    result = subprocess.run(
        ["node", "--test", ".test-dist/core/test/gateway/gateway-client-disconnect.test.js"],
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)
    return {"status": "PASS", "result": "1 test passed", "test_home": str(test_home)}


def _run_fault_contracts() -> dict[str, Any]:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/contract/providers/test_openai_compatible_provider.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)
    return {"status": "PASS", "result": result.stdout.strip().splitlines()[-1]}


def verify(*, strata_url: str, ccr_url: str, ccr_api_key_env: str, output: Path) -> Path:
    with tempfile.TemporaryDirectory(prefix="mrlc-provider-") as temporary:
        workdir = Path(temporary)
        strata = OpenAICompatibleProvider("strata-local-176b", strata_url, api_key_env=STRATA_API_KEY_ENV,
                                          timeout_seconds=180)
        health = strata.health()
        models = strata.models()
        if not health.get("loaded") or not models:
            raise RuntimeError("Strata local backend is not loaded")
        local_result = strata.invoke(
            ProviderRequest(
                "inv-local-176b",
                models[0],
                [{"role": "user", "content": "Reply exactly STRATA_176B_OK"}],
                max_tokens=128,
            )
        )
        stream_events = tuple(
            strata.stream(
                ProviderRequest(
                    "inv-local-stream",
                    models[0],
                    [{"role": "user", "content": "Reply exactly STRATA_STREAM_OK"}],
                    max_tokens=128,
                )
            )
        )
        local_stream = {
            "provider_request_id": stream_events[-1].provider_request_id,
            "model": stream_events[-1].model,
            "content": "".join(event.content_delta for event in stream_events),
            "finish_reason": next((event.finish_reason for event in reversed(stream_events) if event.finish_reason), None),
            "usage_input": max(event.usage_input for event in stream_events),
            "usage_output": max(event.usage_output for event in stream_events),
            "usage_total": max(event.usage_total for event in stream_events),
        }

        ccr = OpenAICompatibleProvider("ccr-frontier", ccr_url, api_key_env=ccr_api_key_env, timeout_seconds=120)
        binding = gateway_binding()
        fast_result = ccr.invoke(
            ProviderRequest("inv-fast", binding, [{"role": "user", "content": "Reply exactly FAST_PROFILE_OK"}], max_tokens=128)
        )
        consult_result = ccr.invoke(
            ProviderRequest("inv-consult", binding, [{"role": "user", "content": "Reply exactly CONSULT_OK"}], max_tokens=128)
        )

        frontier = FrontierService(
            FrontierPolicy(allow_delegation=True, budget=10, max_depth=1),
            database_path=workdir / "frontier.sqlite",
        )
        delegated = frontier.execute(
            FrontierRequest("prj-g3", "tsk-parent", "ses-owner", "deep_reasoning", FrontierMode.DELEGATE, 3)
        )
        delegate_result = ccr.invoke(
            ProviderRequest("inv-delegate", binding, [{"role": "user", "content": "Reply exactly DELEGATE_RESULT_OK"}], max_tokens=128)
        )
        reviewed = FrontierService(
            FrontierPolicy(allow_delegation=True, budget=10, max_depth=1),
            database_path=workdir / "frontier.sqlite",
        ).review(delegated.request_id, "ses-owner", "ACCEPT", completed=True)
        delegate = {
            "provider_request_id": delegate_result.provider_request_id,
            "provider_content": delegate_result.content,
            "model": delegate_result.model,
            "usage_total": delegate_result.usage_total,
            "child_session_id": delegated.child_session_id,
            "return_contract": delegated.return_contract,
            "review_state": reviewed.review_state,
            "task_owner_session_id": reviewed.task_owner_session_id,
        }

        gateway_db = workdir / "gateway.sqlite"
        gateway = ModelGateway(
            {"fast": ["unavailable-fast", f"strata/{models[0]}"]},
            unavailable_models={"unavailable-fast"},
            database_path=gateway_db,
        )
        route = gateway.invoke(ModelRequest("fast", "CONSULT", "prj-g3", "inv-unknown"))
        unknown = gateway.mark_unknown(
            "inv-unknown",
            provider_request_id=local_result.provider_request_id,
            reason="response lost after provider accept",
        )
        restarted = ModelGateway({"fast": [f"strata/{models[0]}"]}, database_path=gateway_db)
        reconciled = restarted.reconcile(
            "inv-unknown",
            status="COMPLETED",
            usage_input=local_result.usage_input,
            usage_output=local_result.usage_output,
            provider_request_id=local_result.provider_request_id,
        )
        budget_rejected = False
        try:
            ModelGateway({"fast": [f"strata/{models[0]}"]}, hard_budget=1).invoke(
                ModelRequest("fast", "CONSULT", "prj-g3", "inv-budget", estimated_cost=2)
            )
        except RuntimeError as error:
            budget_rejected = "budget" in str(error)
        consistency = {
            "fallback": route.fallback_reason == "unavailable-fast unavailable",
            "budget_rejected": budget_rejected,
            "unknown_state": unknown.status,
            "unknown_reconciled": reconciled.status == "COMPLETED" and reconciled.provider_request_id == local_result.provider_request_id,
        }

        fault_contracts = _run_fault_contracts()
        disconnect = _run_ccr_disconnect()
        faults = {
            "rate_limited": fault_contracts["status"] == "PASS",
            "timeout_classified": fault_contracts["status"] == "PASS",
            "client_disconnect_cancelled": disconnect["status"] == "PASS",
            "contract_result": fault_contracts["result"],
            "disconnect_result": disconnect["result"],
        }

    local = _response_payload(local_result)
    fast = _response_payload(fast_result)
    consult = _response_payload(consult_result)
    validation = validate_provider_gate(
        local=local,
        local_stream=local_stream,
        fast=fast,
        consult=consult,
        delegate=delegate,
        consistency=consistency,
        faults=faults,
    )
    writer_report = audit_writers(ROOT, roots=("infra", "runtime", "gateway", "adapters", "plugins"))
    if writer_report.legacy_writers:
        raise RuntimeError(f"legacy writers found: {writer_report.legacy_writers}")
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    payload = {
        "gate": "PASS",
        "gate_id": "G3",
        "requirements": ["R-007", "R-008", "R-009", "R-010", "R-011", "R-012"],
        "generated_at": datetime.now(UTC).isoformat(),
        "source_commit": commit,
        "environment": {
            "python": platform.python_version(),
            "platform": f"{platform.system()} {platform.machine()}",
            "strata_url": strata_url,
            "ccr_url": ccr_url,
            "gateway_binding": binding,
        },
        "routing": {
            "fast_profile": {"candidates": [f"CCR {binding}", f"strata/{models[0]}"], "selected": fast["model"], "reason": "CCR-owned fast profile route"},
            "high_quality_profile": {"candidates": [f"strata/{models[0]}"], "selected": local["model"], "reason": "local 176B Strata backend loaded"},
        },
        "checks": {
            "validation": validation,
            "strata_health": health,
            "strata_models": list(models),
            "local_high_quality": local,
            "local_stream": local_stream,
            "fast_cognition": fast,
            "frontier_consult": consult,
            "frontier_delegate": delegate,
            "consistency": consistency,
            "faults": faults,
            "writer_audit": {
                "status": "PASS",
                "legacy_writers": list(writer_report.legacy_writers),
                "approved_non_authoritative": list(writer_report.approved_non_authoritative),
            },
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return output


def main() -> int:
    load_credentials()
    parser = argparse.ArgumentParser(description="Verify MRLC G3 Provider Gateway")
    parser.add_argument("--strata-url", default=default_strata_url())
    parser.add_argument("--ccr-url", default=os.environ.get("MRLC_CCR_BASE_URL", "http://127.0.0.1:3456"))
    parser.add_argument("--ccr-api-key-env", default="CCR_API_KEY")
    parser.add_argument("--output", type=Path, default=ROOT / "completion-evidence/gates/g3-provider-regression.json")
    args = parser.parse_args()
    try:
        path = verify(
            strata_url=args.strata_url,
            ccr_url=args.ccr_url,
            ccr_api_key_env=args.ccr_api_key_env,
            output=args.output,
        )
    except Exception as error:
        print(f"provider verification failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"status": "PASS", "evidence": str(path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
