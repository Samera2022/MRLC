from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def _adapter_map(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(item.get("adapter")): item for item in payload.get("scenarios", [])}


def validate_live_worker_artifacts(
    *,
    codex: dict[str, Any],
    dsh: dict[str, Any],
    park_resume: dict[str, Any],
    reconcile: dict[str, Any],
    review: dict[str, Any],
    tool_trace: dict[str, Any],
) -> dict[str, Any]:
    for name, payload in (("codex", codex), ("dsh", dsh)):
        result = payload.get("result", {})
        if result.get("return_package_status") != "READY_FOR_REVIEW":
            raise ValueError(f"{name} live adapter did not reach READY_FOR_REVIEW")
        if not result.get("tests_passed") or not all(result["tests_passed"]):
            raise ValueError(f"{name} live adapter acceptance tests did not pass")

    parks = _adapter_map(park_resume)
    reconciled = _adapter_map(reconcile)
    reviews = _adapter_map(review)
    for name in ("codex", "dsh"):
        park = parks.get(name)
        if (
            park is None
            or park.get("park_health", {}).get("status") != "PARKED"
            or park.get("resume_health", {}).get("status") != "RUNNING"
            or park.get("return_package_status") != "READY_FOR_REVIEW"
        ):
            raise ValueError(f"{name} park/resume evidence is incomplete")
        recovered = reconciled.get(name)
        if (
            recovered is None
            or recovered.get("pre_reconcile_health", {}).get("alive") is not False
            or recovered.get("return_package_status") != "READY_FOR_REVIEW"
        ):
            raise ValueError(f"{name} reconcile evidence is incomplete")
        reviewed = reviews.get(name)
        if reviewed is None or reviewed.get("parent_review_state") != "ACCEPTED":
            raise ValueError(f"{name} review evidence is incomplete")

    events = set(tool_trace.get("coding_task", {}).get("events_include", []))
    if not {"TOOL_CALL_STARTED", "TOOL_CALL_FINISHED"}.issubset(events):
        raise ValueError("worker tool-loop trace is incomplete")

    return {
        "status": "PASS",
        "adapters": ["codex", "dsh"],
        "live_tasks": 2,
        "park_resume": True,
        "runtime_reconcile": True,
        "parent_review": True,
        "tool_loop_local": True,
    }


def _load(relative: str) -> dict[str, Any]:
    payload = json.loads((ROOT / relative).read_text())
    if not isinstance(payload, dict):
        raise ValueError(f"artifact is not an object: {relative}")
    return payload


def _run_contracts() -> dict[str, Any]:
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "tests/contract/test_worker_adapter_contract.py",
        "tests/contract/test_worker_recovery.py",
        "tests/test_worker_integration.py",
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)
    return {
        "status": "PASS",
        "command": " ".join(command),
        "result": result.stdout.strip().splitlines()[-1],
        "workflow_events": ["NEED_EXPERT", "NEED_USER", "TASK_BLOCKED", "READY_FOR_REVIEW"],
    }


def verify(output: Path) -> Path:
    refs = {
        "codex": "completion-evidence/e2e/dev_codex/g4-codex-managed-adapter-20261007.json",
        "dsh": "completion-evidence/e2e/dev_dsh/g4-dsh-managed-adapter-20261007.json",
        "park_resume": "completion-evidence/recovery/g4-worker-park-resume-live-20261007.json",
        "reconcile": "completion-evidence/recovery/g4-worker-runtime-reconcile-live-20261007.json",
        "review": "completion-evidence/e2e/dev_codex/g6-dev-review-live-20261007.json",
        "tool_trace": "completion-evidence/gates/g3-dsh-mrlc-routing.json",
        "cancel": "completion-evidence/recovery/g4-codex-managed-cancel-20261007.json",
    }
    live = validate_live_worker_artifacts(
        codex=_load(refs["codex"]),
        dsh=_load(refs["dsh"]),
        park_resume=_load(refs["park_resume"]),
        reconcile=_load(refs["reconcile"]),
        review=_load(refs["review"]),
        tool_trace=_load(refs["tool_trace"]),
    )
    cancel = _load(refs["cancel"]).get("result", {})
    if cancel.get("stored_status") != "CANCELLED" or cancel.get("final_health", {}).get("alive") is not False:
        raise ValueError("managed cancellation evidence is incomplete")
    contracts = _run_contracts()
    source_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    payload = {
        "gate": "PASS",
        "gate_id": "G4",
        "requirements": ["R-013", "R-014", "R-015", "R-016"],
        "generated_at": datetime.now(UTC).isoformat(),
        "source_commit": source_commit,
        "environment": {
            "python": platform.python_version(),
            "platform": f"{platform.system()} {platform.machine()}",
            "provider_gateway": "http://127.0.0.1:3456/v1",
            "infra_gateway": "http://127.0.0.1:8787",
        },
        "checks": {
            "live_worker_chain": live,
            "adapter_contracts": contracts,
            "managed_cancel": {"status": "PASS", "stored_status": "CANCELLED"},
        },
        "evidence_refs": list(refs.values()),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the MRLC G4 worker gate")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "completion-evidence/gates/g4-worker-regression.json",
    )
    args = parser.parse_args()
    try:
        path = verify(args.output)
    except Exception as error:
        print(f"worker verification failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"status": "PASS", "evidence": str(path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
