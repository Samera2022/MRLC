from __future__ import annotations

import pytest

from scripts.verify_workers import validate_live_worker_artifacts


def test_validate_live_worker_artifacts_accepts_complete_dual_adapter_chain() -> None:
    summary = validate_live_worker_artifacts(
        codex={"result": {"return_package_status": "READY_FOR_REVIEW", "tests_passed": [True]}},
        dsh={
            "result": {"return_package_status": "READY_FOR_REVIEW", "tests_passed": [True]},
            "permission_boundary": {"workspace_write_without_approval": "FAILED as expected"},
        },
        park_resume={
            "scenarios": [
                {"adapter": "codex", "park_health": {"status": "PARKED"}, "resume_health": {"status": "RUNNING"}, "return_package_status": "READY_FOR_REVIEW"},
                {"adapter": "dsh", "park_health": {"status": "PARKED"}, "resume_health": {"status": "RUNNING"}, "return_package_status": "READY_FOR_REVIEW"},
            ]
        },
        reconcile={
            "scenarios": [
                {"adapter": "codex", "pre_reconcile_health": {"alive": False}, "return_package_status": "READY_FOR_REVIEW"},
                {"adapter": "dsh", "pre_reconcile_health": {"alive": False}, "return_package_status": "READY_FOR_REVIEW"},
            ]
        },
        review={
            "scenarios": [
                {"adapter": "codex", "parent_review_state": "ACCEPTED"},
                {"adapter": "dsh", "parent_review_state": "ACCEPTED"},
            ]
        },
        tool_trace={"coding_task": {"events_include": ["TOOL_CALL_STARTED", "TOOL_CALL_FINISHED"]}},
    )

    assert summary["status"] == "PASS"
    assert summary["adapters"] == ["codex", "dsh"]


def test_validate_live_worker_artifacts_rejects_missing_review() -> None:
    with pytest.raises(ValueError, match="review"):
        validate_live_worker_artifacts(
            codex={"result": {"return_package_status": "READY_FOR_REVIEW", "tests_passed": [True]}},
            dsh={"result": {"return_package_status": "READY_FOR_REVIEW", "tests_passed": [True]}},
            park_resume={
                "scenarios": [
                    {"adapter": name, "park_health": {"status": "PARKED"}, "resume_health": {"status": "RUNNING"}, "return_package_status": "READY_FOR_REVIEW"}
                    for name in ("codex", "dsh")
                ]
            },
            reconcile={
                "scenarios": [
                    {"adapter": name, "pre_reconcile_health": {"alive": False}, "return_package_status": "READY_FOR_REVIEW"}
                    for name in ("codex", "dsh")
                ]
            },
            review={"scenarios": []},
            tool_trace={"coding_task": {"events_include": ["TOOL_CALL_STARTED", "TOOL_CALL_FINISHED"]}},
        )
