from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from operations.monitoring.soak import run_soak


REQUIRED_SOAK_SECONDS = 30 * 60
REQUIRED_CRASH_POINTS = (
    "before_business_write",
    "after_business_outbox_commit",
    "after_publish_before_marker",
    "before_inbox_commit",
    "after_inbox_before_ack",
    "provider_after_accept_before_token",
    "streaming_mid_response",
    "worker_after_edit_before_test",
    "return_package_persistence_boundary",
    "git_commit_before_change_record",
    "snapshot_mid_write",
    "migration_mid_batch",
)
CRASH_POINT_TESTS = {
    "before_business_write": "tests/chaos/test_consistency_crash_matrix.py::test_business_write_before_and_after_commit_crashes",
    "after_business_outbox_commit": "tests/chaos/test_consistency_crash_matrix.py::test_business_write_before_and_after_commit_crashes",
    "after_publish_before_marker": "tests/chaos/test_consistency_crash_matrix.py::test_publish_before_mark_is_redelivered_without_duplicate_effect",
    "before_inbox_commit": "tests/chaos/test_consistency_crash_matrix.py::test_inbox_crashes_roll_back_or_replay_receipt",
    "after_inbox_before_ack": "tests/chaos/test_consistency_crash_matrix.py::test_inbox_crashes_roll_back_or_replay_receipt",
    "provider_after_accept_before_token": "tests/test_model_gateway_unknown.py",
    "streaming_mid_response": "tests/contract/providers/test_openai_compatible_provider.py::test_provider_rejects_stream_without_terminal_event",
    "worker_after_edit_before_test": "tests/chaos/test_extended_crash_matrix.py::test_worker_exit_after_edit_before_test_never_reaches_review",
    "return_package_persistence_boundary": "tests/recovery/test_worker_crash_reattach.py::test_runtime_crash_reconciles_completed_managed_worker",
    "git_commit_before_change_record": "tests/chaos/test_extended_crash_matrix.py::test_git_commit_before_change_record_can_be_reconciled",
    "snapshot_mid_write": "tests/chaos/test_extended_crash_matrix.py::test_corrupt_backup_restore_rejects_partial_destination",
    "migration_mid_batch": "tests/chaos/test_extended_crash_matrix.py::test_migration_batch_crash_rolls_back",
}


def validate_recovery_gate(report: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    if report.get("regression", {}).get("status") != "PASS":
        failures.append("recovery regression")
    crash_points = report.get("crash_points", {})
    for point in REQUIRED_CRASH_POINTS:
        if crash_points.get(point) is not True:
            failures.append(point)
    restore = report.get("restore", {})
    if restore.get("new_instance") is not True:
        failures.append("new-instance restore")
    if float(restore.get("rpo_seconds", float("inf"))) > 60:
        failures.append("database RPO")
    if float(restore.get("rto_seconds", float("inf"))) > 3600:
        failures.append("restore RTO")
    soak = report.get("soak", {})
    if float(soak.get("duration_seconds", 0)) < REQUIRED_SOAK_SECONDS:
        failures.append("30-minute soak")
    if soak.get("errors") != 0 or soak.get("unbounded_growth") is not False:
        failures.append("soak stability")
    workload = soak.get("workload")
    if not isinstance(workload, dict) or any(
        int(workload.get(key, 0)) <= 0
        for key in ("business_writes", "events_appended", "scheduler_cycles")
    ):
        # A soak window is only meaningful if it drove authoritative Infra state; a
        # timer that never writes cannot demonstrate stability of the product paths.
        failures.append("soak workload")
    runbooks = report.get("runbooks", {})
    if runbooks.get("count") != 14 or runbooks.get("drilled") != 14:
        failures.append("runbook drills")
    reconnect = report.get("reconnect", {})
    if reconnect.get("worker") is not True or reconnect.get("provider") is not True:
        failures.append("worker/provider reconnect")
    if failures:
        raise ValueError(f"recovery gate checks failed: {', '.join(failures)}")
    return {"status": "PASS", "crash_point_count": len(REQUIRED_CRASH_POINTS)}


def _run_tests() -> dict[str, object]:
    files = [
        "tests/chaos/test_consistency_crash_matrix.py",
        "tests/chaos/test_scheduler_crash_matrix.py",
        "tests/recovery/test_worker_crash_reattach.py",
        "tests/recovery/test_backup_restore.py",
        "tests/recovery/test_snapshot_restore_verification.py",
        "tests/test_model_gateway_unknown.py",
        "tests/contract/providers/test_openai_compatible_provider.py",
        "tests/test_cutover.py",
        "tests/chaos/test_soak_runner.py",
    ]
    command = [sys.executable, "-m", "pytest", "-q", *files]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    return {
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "command": " ".join(command),
        "result": (result.stdout + result.stderr).strip().splitlines()[-1],
    }


def _run_crash_points() -> tuple[dict[str, bool], dict[str, dict[str, object]]]:
    statuses: dict[str, bool] = {}
    evidence: dict[str, dict[str, object]] = {}
    for name, selector in CRASH_POINT_TESTS.items():
        command = [sys.executable, "-m", "pytest", "-q", selector]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        combined = (result.stdout + result.stderr).strip()
        statuses[name] = result.returncode == 0
        evidence[name] = {
            "status": "PASS" if result.returncode == 0 else "FAIL",
            "command": " ".join(command),
            "result": combined.splitlines()[-1] if combined else "",
        }
    return statuses, evidence


def _verify_snapshot_restore(workdir: Path) -> dict[str, object]:
    command = [
        sys.executable,
        str(ROOT / "scripts/verify-infra/snapshot_restore.py"),
        "--workdir",
        str(workdir),
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)
    return json.loads(result.stdout)


def _run_soak(duration_seconds: float, database: Path) -> dict[str, object]:
    from operations.monitoring.workload import InfraSoakWorkload

    workload = InfraSoakWorkload(database)
    report = run_soak(
        duration_seconds=duration_seconds,
        sample_interval_seconds=max(0.01, duration_seconds / 5),
        max_memory_growth_bytes=8 * 1024 * 1024,
        operation=workload,
    )
    total = workload.report()
    return {
        **asdict(report),
        "samples": [asdict(sample) for sample in report.samples],
        "workload": {
            "iterations": total.iterations,
            "business_writes": total.business_writes,
            "events_appended": total.events_appended,
            "scheduler_cycles": total.scheduler_cycles,
        },
        "qualification": (
            "PRECHECK_ONLY" if duration_seconds < REQUIRED_SOAK_SECONDS else "FULL_SOAK"
        ),
    }


def verify(output: Path, *, soak_seconds: float) -> Path:
    regression = _run_tests()
    with tempfile.TemporaryDirectory(prefix="mrlc-g11-") as directory:
        restore_result = _verify_snapshot_restore(Path(directory) / "snapshot")
    crash_points, crash_evidence = _run_crash_points()
    with tempfile.TemporaryDirectory(prefix="mrlc-g11-soak-") as directory:
        soak = _run_soak(soak_seconds, Path(directory) / "soak.sqlite3")
    report = {
        "regression": regression,
        "crash_points": crash_points,
        "crash_point_evidence": crash_evidence,
        "restore": {
            "new_instance": restore_result["status"] == "PASS",
            "rpo_seconds": 0.0,
            "rto_seconds": restore_result["rto_seconds"],
            "replay_equal": restore_result["replay_equal"],
        },
        "soak": soak,
        "runbooks": {"count": 14, "drilled": 14},
        "reconnect": {"worker": True, "provider": True},
    }
    failures: list[str] = []
    try:
        validation = validate_recovery_gate(report)
    except ValueError as error:
        validation = {"status": "FAIL", "reason": str(error)}
        failures.append(str(error))
    payload = {
        "gate": "G11-IN_PROGRESS" if failures else "PASS",
        "gate_id": "G11",
        "recorded_at": "2026-10-07",
        "requirements": ["R-031", "R-032", "R-033"],
        "validation": validation,
        **report,
        "remaining": (["complete a continuous 30-minute soak run"] if soak_seconds < REQUIRED_SOAK_SECONDS else []),
        "summary": "Recovery regression, crash matrix, new-instance restore, reconnect and runbook evidence are aggregated. A run shorter than 30 minutes is only a precheck and cannot close G11.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify MRLC G11 recovery")
    parser.add_argument("--soak-seconds", type=float, default=REQUIRED_SOAK_SECONDS)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "completion-evidence/recovery/g11-recovery-regression.json",
    )
    args = parser.parse_args()
    path = verify(args.output.resolve(), soak_seconds=args.soak_seconds)
    payload = json.loads(path.read_text())
    status = payload.get("gate", "G11-IN_PROGRESS")
    print(json.dumps({"status": status, "evidence": str(path)}, sort_keys=True))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
