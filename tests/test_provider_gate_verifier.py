from __future__ import annotations

import pytest

from scripts.verify_provider import validate_provider_gate


def test_validate_provider_gate_accepts_complete_matrix() -> None:
    result = validate_provider_gate(
        local={"content": "STRATA_176B_OK", "finish_reason": "stop", "usage_total": 10},
        local_stream={"content": "STRATA_STREAM_OK", "finish_reason": "stop", "usage_total": 8},
        fast={"content": "FAST_PROFILE_OK", "usage_total": 6},
        consult={"content": "CONSULT_OK", "usage_total": 7},
        delegate={"provider_content": "DELEGATE_RESULT_OK", "review_state": "ACCEPTED", "child_session_id": "ses-child"},
        consistency={"fallback": True, "budget_rejected": True, "unknown_reconciled": True},
        faults={"rate_limited": True, "timeout_classified": True, "client_disconnect_cancelled": True},
    )

    assert result["status"] == "PASS"


def test_validate_provider_gate_rejects_missing_local_stream_completion() -> None:
    with pytest.raises(ValueError, match="local_stream"):
        validate_provider_gate(
            local={"content": "STRATA_176B_OK", "finish_reason": "stop", "usage_total": 10},
            local_stream={"content": "STRATA", "finish_reason": "length", "usage_total": 8},
            fast={"content": "FAST_PROFILE_OK", "usage_total": 6},
            consult={"content": "CONSULT_OK", "usage_total": 7},
            delegate={"provider_content": "DELEGATE_RESULT_OK", "review_state": "ACCEPTED", "child_session_id": "ses-child"},
            consistency={"fallback": True, "budget_rejected": True, "unknown_reconciled": True},
            faults={"rate_limited": True, "timeout_classified": True, "client_disconnect_cancelled": True},
        )
