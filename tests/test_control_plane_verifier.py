from __future__ import annotations

from pathlib import Path

import pytest

from scripts.verify_control_plane import REQUIRED_RUNBOOKS, validate_control_plane_gate


def passing_runbooks() -> dict[str, dict[str, object]]:
    return {
        name: {"status": "PASS", "sections": 9, "drilled": True}
        for name in REQUIRED_RUNBOOKS
    }


def test_g8_verifier_requires_control_plane_security_alerts_and_runbooks() -> None:
    result = validate_control_plane_gate(
        cli={"status": "PASS", "write_path": "domain-services"},
        trace={"status": "PASS", "redacted": True},
        security={"permission_negative": True, "secret_canary": True, "cross_project": True},
        alerts={"injected": 2, "recovered": 2},
        runbooks=passing_runbooks(),
    )

    assert result["status"] == "PASS"
    assert result["runbook_count"] == len(REQUIRED_RUNBOOKS)


def test_g8_verifier_rejects_undrilled_runbook() -> None:
    runbooks = passing_runbooks()
    runbooks["provider-unavailable"]["drilled"] = False

    with pytest.raises(ValueError, match="provider-unavailable"):
        validate_control_plane_gate(
            cli={"status": "PASS", "write_path": "domain-services"},
            trace={"status": "PASS", "redacted": True},
            security={"permission_negative": True, "secret_canary": True, "cross_project": True},
            alerts={"injected": 2, "recovered": 2},
            runbooks=runbooks,
        )
