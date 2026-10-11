from __future__ import annotations

import pytest

from scripts.verify_provider import GATEWAY_BINDING_ENV, gateway_binding, validate_provider_gate


def _matrix(**overrides: dict) -> dict:
    values = {
        "local": {"content": "STRATA_176B_OK", "finish_reason": "stop", "usage_total": 10},
        "local_stream": {"content": "STRATA_STREAM_OK", "finish_reason": "stop", "usage_total": 8},
        "fast": {"content": "FAST_PROFILE_OK", "usage_total": 6},
        "consult": {"content": "CONSULT_OK", "usage_total": 7},
        "delegate": {"provider_content": "DELEGATE_RESULT_OK", "usage_total": 9, "review_state": "ACCEPTED", "child_session_id": "ses-child"},
        "consistency": {"fallback": True, "budget_rejected": True, "unknown_reconciled": True},
        "faults": {"rate_limited": True, "timeout_classified": True, "client_disconnect_cancelled": True},
    }
    values.update(overrides)
    return values


def test_validate_provider_gate_accepts_complete_matrix() -> None:
    result = validate_provider_gate(**_matrix())

    assert result["status"] == "PASS"
    assert result["assertions"]["fast"] == {
        "expected": "FAST_PROFILE_OK",
        "observed": "FAST_PROFILE_OK",
        "exact": True,
        "measured": True,
        "usage_total": 6,
        "finish_reason": None,
    }


def test_validate_provider_gate_rejects_missing_local_stream_completion() -> None:
    with pytest.raises(ValueError, match="local_stream"):
        validate_provider_gate(
            **_matrix(
                local_stream={"content": "STRATA", "finish_reason": "length", "usage_total": 8},
            )
        )


@pytest.mark.parametrize("observed", ["FAST_PRO", "FAST_PRO##_OK", "FAST_PRO\nPROFILE_OK", "FAST_PRO mirrored"])
def test_validate_provider_gate_rejects_truncated_or_spliced_replies(observed: str) -> None:
    """A relay that stops short of the token must fail: this is the ISS-0167 regression."""
    with pytest.raises(ValueError) as error:
        validate_provider_gate(**_matrix(fast={"content": observed, "usage_total": 6}))

    message = str(error.value)
    assert "fast" in message
    assert repr(observed) in message


def test_validate_provider_gate_rejects_unmeasured_reply() -> None:
    with pytest.raises(ValueError, match="consult"):
        validate_provider_gate(**_matrix(consult={"content": "CONSULT_OK", "usage_total": 0}))


def test_gateway_binding_defaults_to_router_managed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(GATEWAY_BINDING_ENV, raising=False)
    assert gateway_binding() == "router-managed"


def test_gateway_binding_honours_operator_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GATEWAY_BINDING_ENV, "  KDY Kimi/kimi-k3  ")
    assert gateway_binding() == "KDY Kimi/kimi-k3"


def test_gateway_binding_ignores_blank_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GATEWAY_BINDING_ENV, "   ")
    assert gateway_binding() == "router-managed"
