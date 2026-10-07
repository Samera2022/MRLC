from __future__ import annotations

import pytest

from scripts.verify_runtime import validate_runtime_gate


def test_validate_runtime_gate_accepts_complete_matrix() -> None:
    result = validate_runtime_gate(
        fast={"candidate_only": True, "resource_domain": "local_176b", "slot_state": "NONE", "task_state": "COMPLETED", "usage_total": 8},
        review={"accepted_adapters": ["codex", "dsh"]},
        recovery={"park_resume": True, "crash_recovery": True},
        scheduler={"capacity": 2, "aging": True, "thrash_control": True, "priority_audit": True},
        rollover={"archived": True, "replacement_active": True, "context_preserved": True},
        wait_user={"safe_fallback": True, "risky_fallback_rejected": True},
        frontier={"consult": True, "delegate": True},
        architecture={"product_hardcodes": []},
    )

    assert result["status"] == "PASS"


def test_validate_runtime_gate_rejects_fast_candidate_authority() -> None:
    with pytest.raises(ValueError, match="fast"):
        validate_runtime_gate(
            fast={"candidate_only": False, "resource_domain": "local_176b", "slot_state": "NONE", "task_state": "COMPLETED", "usage_total": 8},
            review={"accepted_adapters": ["codex", "dsh"]},
            recovery={"park_resume": True, "crash_recovery": True},
            scheduler={"capacity": 2, "aging": True, "thrash_control": True, "priority_audit": True},
            rollover={"archived": True, "replacement_active": True, "context_preserved": True},
            wait_user={"safe_fallback": True, "risky_fallback_rejected": True},
            frontier={"consult": True, "delegate": True},
            architecture={"product_hardcodes": []},
        )
