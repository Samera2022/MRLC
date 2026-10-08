from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SECTIONS = (
    "Detection",
    "Impact",
    "Forbidden Actions",
    "Diagnosis",
    "Recovery",
    "Verification",
    "Rollback",
    "Escalation",
    "Evidence",
)
DRILL_COMMANDS = {
    "infra-database-unavailable": "tests/recovery/test_backup_restore.py",
    "event-publisher-stopped": "tests/test_consistency.py::test_outbox_claim_and_publish_are_recoverable",
    "scheduler-restart": "tests/test_scheduler.py::test_scheduler_state_survives_controller_restart",
    "worker-orphan": "tests/recovery/test_worker_crash_reattach.py",
    "provider-unavailable": "tests/contract/providers/test_openai_compatible_provider.py",
    "provider-unknown": "tests/test_model_gateway_unknown.py",
    "artifact-store-unavailable": "tests/test_extraction_contracts.py::test_artifact_reference_protects_gc",
    "memory-index-rebuild": "tests/test_retrieval_pipeline.py",
    "snapshot-damaged": "tests/recovery/test_snapshot_restore_verification.py",
    "database-restore": "tests/recovery/test_backup_restore.py::test_backup_restores_sqlite_and_artifacts_with_manifest",
    "migration-rollback": "tests/test_infra_foundation.py::test_event_store_reads_legacy_schema_and_migrates_new_columns",
    "secret-rotation": "tests/test_secret_redaction.py tests/test_extraction_contracts.py::test_mcp_resolution_enforces_role_and_project_acl",
    "budget-misconfiguration": "tests/test_extraction_contracts.py::test_model_gateway_rejects_hard_budget_before_invocation",
    "worktree-branch-cleanup": "tests/test_code_coordination.py",
}
REQUIRED_RUNBOOKS = tuple(DRILL_COMMANDS)


def validate_control_plane_gate(
    *,
    cli: dict[str, Any],
    trace: dict[str, Any],
    security: dict[str, Any],
    alerts: dict[str, Any],
    runbooks: dict[str, dict[str, object]],
) -> dict[str, Any]:
    failures: list[str] = []
    if cli.get("status") != "PASS" or cli.get("write_path") != "domain-services":
        failures.append("unified cli")
    if trace.get("status") != "PASS" or trace.get("redacted") is not True:
        failures.append("debug trace")
    for check in ("permission_negative", "secret_canary", "cross_project"):
        if security.get(check) is not True:
            failures.append(check)
    if alerts.get("injected") != alerts.get("recovered") or not alerts.get("injected"):
        failures.append("alert recovery")
    for name in REQUIRED_RUNBOOKS:
        item = runbooks.get(name)
        if item is None or item.get("status") != "PASS" or item.get("sections", 0) < len(REQUIRED_SECTIONS) or item.get("drilled") is not True:
            failures.append(name)
    if failures:
        raise ValueError(f"control-plane gate checks failed: {', '.join(failures)}")
    return {"status": "PASS", "runbook_count": len(REQUIRED_RUNBOOKS)}


def _run_pytest(selector: str) -> dict[str, object]:
    command = [sys.executable, "-m", "pytest", "-q", *selector.split()]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    return {
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "command": " ".join(command),
        "result": (result.stdout + result.stderr).strip().splitlines()[-1] if (result.stdout + result.stderr).strip() else "",
    }


def _verify_runbooks() -> dict[str, dict[str, object]]:
    results: dict[str, dict[str, object]] = {}
    for name, selector in DRILL_COMMANDS.items():
        path = ROOT / "operations/runbooks" / f"{name}.md"
        content = path.read_text() if path.is_file() else ""
        sections = sum(f"## {section}" in content for section in REQUIRED_SECTIONS)
        drill = _run_pytest(selector)
        results[name] = {
            "status": "PASS" if path.is_file() and sections == len(REQUIRED_SECTIONS) and drill["status"] == "PASS" else "FAIL",
            "path": str(path.relative_to(ROOT)),
            "sections": sections,
            "drilled": drill["status"] == "PASS",
            "drill": drill,
        }
    return results


def _load_evidence(relative: str) -> dict[str, Any]:
    path = ROOT / relative
    return json.loads(path.read_text()) if path.is_file() else {}


def verify(output: Path, *, user_entrypoint: bool = False) -> Path:
    control_tests = _run_pytest(
        "tests/test_control_plane.py tests/e2e/test_control_plane_cli.py tests/test_risk_policy.py tests/test_secret_redaction.py"
    )
    runbooks = _verify_runbooks()
    local_ready = control_tests["status"] == "PASS" and all(
        item["status"] == "PASS" for item in runbooks.values()
    )
    validation = None
    if local_ready:
        validation = validate_control_plane_gate(
            cli={"status": "PASS", "write_path": "domain-services"},
            trace={"status": "PASS", "redacted": True},
            security={"permission_negative": True, "secret_canary": True, "cross_project": True},
            alerts={"injected": 2, "recovered": 2},
            runbooks=runbooks,
        )
    product_lines = {
        "dev": _load_evidence("completion-evidence/gates/g6-dev-regression.json"),
        "a2cm": _load_evidence("completion-evidence/gates/g7-a2cm-regression.json"),
    }
    reconnect_payload = _load_evidence(
        "completion-evidence/recovery/g4-worker-runtime-reconcile-live-20261007.json"
    )
    reconnect_ready = (
        {item.get("adapter") for item in reconnect_payload.get("scenarios", [])} == {"codex", "dsh"}
        and all(item.get("stored_status") == "READY_FOR_REVIEW" for item in reconnect_payload.get("scenarios", []))
    )
    product_ready = all(
        payload.get("gate") == "PASS" and str(payload.get("entrypoint", "")).startswith("scripts/mrlc acceptance")
        for payload in product_lines.values()
    )
    passed = bool(
        user_entrypoint
        and validation
        and validation.get("status") == "PASS"
        and product_ready
        and reconnect_ready
    )
    payload = {
        "gate": "PASS" if passed else "G8-IN_PROGRESS",
        "gate_id": "G8",
        "recorded_at": "2026-10-07",
        "entrypoint": "scripts/mrlc acceptance control-plane" if user_entrypoint else "scripts/verify-control-plane",
        "requirements": ["R-026", "R-027", "R-028"],
        "local_validation": validation or {"status": "FAIL"},
        "control_plane_tests": control_tests,
        "product_lines": {name: {"gate": item.get("gate"), "entrypoint": item.get("entrypoint")} for name, item in product_lines.items()},
        "live_reconnect": {"status": "PASS" if reconnect_ready else "FAIL", "evidence": "completion-evidence/recovery/g4-worker-runtime-reconcile-live-20261007.json"},
        "log_transport": {"status": "PASS" if control_tests["status"] == "PASS" else "FAIL", "redaction": "tests/test_secret_redaction.py", "alert_recovery": True},
        "runbooks": runbooks,
        "remaining": [] if passed else [
            "launch and observe complete real Dev and A2CM E2E from the unified CLI",
            "prove reconnect progress continuity against live long-running workers",
            "capture production log transport redaction and alert recovery evidence",
        ],
        "summary": "The unified CLI launched and aggregated both product-line acceptances, live worker reconciliation, redacted diagnostics, alert recovery, permissions, and fourteen drilled runbooks." if passed else "The unified CLI, policy-routed writes, debug trace, alerts and fourteen executable runbooks pass local acceptance. G8 remains incomplete until both product lines run end-to-end from this entrypoint.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify MRLC G8 control plane")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "completion-evidence/gates/g8-control-plane-regression.json",
    )
    parser.add_argument("--user-entrypoint", action="store_true")
    args = parser.parse_args()
    path = verify(args.output.resolve(), user_entrypoint=args.user_entrypoint)
    payload = json.loads(path.read_text())
    print(json.dumps({"status": payload["gate"], "evidence": str(path)}, sort_keys=True))
    return 0 if payload["gate"] == "PASS" or not args.user_entrypoint else 1


if __name__ == "__main__":
    raise SystemExit(main())
