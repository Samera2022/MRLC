from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.verify_completion import E2E_MATRIX, audit_completion


def _write_manifest(root: Path, *, gate_status: str = "PASS") -> None:
    evidence = root / "completion-evidence" / "gates" / "g0.json"
    evidence.parent.mkdir(parents=True)
    evidence.write_text(
        json.dumps(
            {
                "gate": gate_status,
                "requirements": [f"R-{i:03d}" for i in range(1, 37)],
            }
        )
    )
    manifest = {
        "prd_version": "2.0",
        "commit": "abc123",
        "gates": {f"G{i}": "PASS" for i in range(13)},
        "requirements": {
            f"R-{i:03d}": {
                "gate": "G0",
                "evidence": ["completion-evidence/gates/g0.json"],
                "sha256": {
                    "completion-evidence/gates/g0.json": hashlib.sha256(
                        evidence.read_bytes()
                    ).hexdigest()
                },
            }
            for i in range(1, 37)
        },
    }
    (root / "completion-evidence" / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n"
    )
    # A complete manifest also implies every PRD E2E chain resolves to a passing artifact.
    for ref in {ref for ref, _ in E2E_MATRIX.values()}:
        target = root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"gate": "PASS", "requirements": []}) + "\n")


def test_audit_rejects_partial_gate_evidence(tmp_path: Path) -> None:
    _write_manifest(tmp_path, gate_status="G0-partial-pass")

    result = audit_completion(tmp_path)

    assert result.status == "FAIL"
    assert any("partial" in failure for failure in result.failures)


def test_audit_accepts_complete_manifest_with_matching_evidence(tmp_path: Path) -> None:
    _write_manifest(tmp_path)

    result = audit_completion(tmp_path)

    assert result.status == "COMPLETE"
    assert result.failures == ()


def test_audit_reports_missing_manifest_as_in_progress(tmp_path: Path) -> None:
    result = audit_completion(tmp_path)

    assert result.status == "IN_PROGRESS"
    assert "completion-evidence/manifest.json is missing" in result.failures


def test_audit_rejects_missing_evidence_hash(tmp_path: Path) -> None:
    _write_manifest(tmp_path)
    path = tmp_path / "completion-evidence" / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["requirements"]["R-001"].pop("sha256")
    path.write_text(json.dumps(manifest))

    result = audit_completion(tmp_path)

    assert any("evidence hash is missing" in failure for failure in result.failures)


def test_audit_rejects_evidence_without_requirement_declaration(tmp_path: Path) -> None:
    _write_manifest(tmp_path)
    evidence = tmp_path / "completion-evidence" / "gates" / "g0.json"
    evidence.write_text(json.dumps({"gate": "PASS", "requirements": ["R-001"]}))
    manifest_path = tmp_path / "completion-evidence" / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
    for entry in manifest["requirements"].values():
        entry["sha256"]["completion-evidence/gates/g0.json"] = digest
    manifest_path.write_text(json.dumps(manifest))

    result = audit_completion(tmp_path)

    assert any("R-002 is not declared by evidence" in failure for failure in result.failures)


def test_audit_rejects_secret_canary_in_release_scope(tmp_path: Path) -> None:
    _write_manifest(tmp_path)
    (tmp_path / "operations").mkdir()
    (tmp_path / "operations" / "config.txt").write_text("token=sk-test-secret-value\n")

    result = audit_completion(tmp_path)

    assert result.status == "FAIL"
    assert any("secret" in failure for failure in result.failures)


def test_audit_rejects_missing_e2e_chain(tmp_path: Path) -> None:
    """The PRD E2E matrix is a contract: a missing chain must fail the audit."""

    _write_manifest(tmp_path)
    (tmp_path / "completion-evidence/e2e/dev_codex/g6-dev-e2e-live-20261007.json").unlink()

    result = audit_completion(tmp_path)

    assert result.status == "FAIL"
    assert any("E2E-01" in failure for failure in result.failures)
