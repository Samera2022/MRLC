from __future__ import annotations

import pytest

from scripts.verify_recovery import (
    REQUIRED_CRASH_POINTS,
    REQUIRED_SOAK_SECONDS,
    validate_recovery_gate,
)


def passing_report() -> dict[str, object]:
    return {
        "regression": {"status": "PASS"},
        "crash_points": {name: True for name in REQUIRED_CRASH_POINTS},
        "restore": {"new_instance": True, "rpo_seconds": 30.0, "rto_seconds": 120.0},
        "soak": {
            "duration_seconds": float(REQUIRED_SOAK_SECONDS),
            "errors": 0,
            "unbounded_growth": False,
        },
        "runbooks": {"count": 14, "drilled": 14},
        "reconnect": {"worker": True, "provider": True},
    }


def test_recovery_gate_requires_full_chaos_restore_soak_and_runbooks() -> None:
    result = validate_recovery_gate(passing_report())

    assert result["status"] == "PASS"
    assert result["crash_point_count"] == 12


def test_recovery_gate_rejects_short_soak() -> None:
    report = passing_report()
    report["soak"] = {"duration_seconds": 60.0, "errors": 0, "unbounded_growth": False}

    with pytest.raises(ValueError, match="30-minute soak"):
        validate_recovery_gate(report)
