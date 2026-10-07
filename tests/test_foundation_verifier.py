from __future__ import annotations

from scripts.verify_foundation import build_gate_evidence


def test_build_gate_evidence_marks_only_complete_checks_pass() -> None:
    evidence = build_gate_evidence(
        gate_id="G1",
        source_commit="abc123",
        commands=["python3 -m pytest -q tests"],
        checks={
            "regression": {"status": "PASS", "result": "184 passed"},
            "cross_process": {"status": "PASS", "replay_equal": True},
        },
        requirements=["R-001", "R-002"],
    )

    assert evidence["gate"] == "PASS"
    assert evidence["gate_id"] == "G1"
    assert evidence["requirements"] == ["R-001", "R-002"]
    assert evidence["source_commit"] == "abc123"


def test_build_gate_evidence_rejects_non_pass_check() -> None:
    try:
        build_gate_evidence(
            gate_id="G2",
            source_commit="abc123",
            commands=["python3 -m pytest -q tests/test_consistency.py"],
            checks={"consistency": {"status": "FAIL"}},
            requirements=["R-003"],
        )
    except ValueError as error:
        assert "consistency" in str(error)
    else:
        raise AssertionError("non-PASS checks must not produce PASS evidence")


def test_build_gate_evidence_accepts_normalized_writer_audit() -> None:
    evidence = build_gate_evidence(
        gate_id="G1",
        source_commit="abc123",
        commands=["scripts/verify-infra/writer-audit"],
        checks={
            "writer_audit": {
                "status": "PASS",
                "audit_status": "APPROVED_ADAPTER_WRITERS",
                "legacy_writers": [],
            }
        },
        requirements=["R-001"],
    )

    assert evidence["checks"]["writer_audit"]["status"] == "PASS"
    assert evidence["checks"]["writer_audit"]["legacy_writers"] == []
