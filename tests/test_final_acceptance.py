from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts import final_acceptance
from scripts.final_acceptance import (
    find_open_project_bank_issues,
    run_static_acceptance_audit,
    validate_real_dependency_evidence,
)


def _evidence() -> dict[str, dict[str, object]]:
    return {
        "g3": {"gate": "PASS", "checks": {"strata_models": ["model"]}},
        "g6": {"gate": "PASS", "live_workers": {"codex": {"status": "PASS"}, "dsh": {"status": "PASS"}}},
        "g7": {"gate": "PASS", "real_model_trace": {"status": "PASS"}},
        "g8": {"gate": "PASS", "live_reconnect": {"status": "PASS"}},
        "g10": {"gate": "PASS", "legacy_guards": {"status": "PASS"}},
        "g11": {"gate": "PASS", "soak": {"qualification": "FULL_SOAK"}},
    }


def test_final_acceptance_requires_real_dependencies_and_full_soak() -> None:
    assert validate_real_dependency_evidence(_evidence()) == []

    evidence = _evidence()
    evidence["g11"] = {"gate": "G11-IN_PROGRESS", "soak": {"qualification": "PRECHECK_ONLY"}}
    assert validate_real_dependency_evidence(evidence) == ["production recovery evidence"]


def test_final_acceptance_cli_reports_incomplete_gate(
    tmp_path, monkeypatch, capsys
) -> None:
    evidence = tmp_path / "g12.json"
    evidence.write_text(json.dumps({"gate": "G12-IN_PROGRESS"}))
    monkeypatch.setattr(final_acceptance, "refresh_final_acceptance", lambda: evidence)

    assert final_acceptance.main([]) == 1
    assert json.loads(capsys.readouterr().out) == {
        "evidence": str(evidence),
        "status": "G12-IN_PROGRESS",
    }


def test_final_acceptance_cli_returns_success_only_for_pass(
    tmp_path, monkeypatch
) -> None:
    evidence = tmp_path / "g12.json"
    evidence.write_text(json.dumps({"gate": "PASS"}))
    monkeypatch.setattr(final_acceptance, "refresh_final_acceptance", lambda: evidence)

    assert final_acceptance.main([]) == 0


def test_final_acceptance_uses_running_python_interpreter() -> None:
    assert final_acceptance.sys.executable


def test_final_acceptance_script_direct_execution_resolves_repo_modules() -> None:
    result = subprocess.run(
        [sys.executable, str(Path("scripts/final_acceptance.py")), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "Run MRLC G12 final acceptance" in result.stdout


def test_project_bank_open_issues_block_final_acceptance(tmp_path) -> None:
    bank = tmp_path / "bank"
    bank.mkdir()
    issues = bank / "未决.md"
    issues.write_text("# Issues\n\n## ISS-1: open\n\n- 状态：OPEN\n")

    assert find_open_project_bank_issues(issues) == ["ISS-1: open"]
    assert run_static_acceptance_audit(tmp_path)["status"] == "FAIL"


def test_static_acceptance_audit_passes_without_open_or_critical_paths(tmp_path) -> None:
    bank = tmp_path / "bank"
    bank.mkdir()
    (bank / "未决.md").write_text(
        "# Issues\n\n## ISS-1: closed\n\n- 状态：RESOLVED\n"
    )

    assert run_static_acceptance_audit(tmp_path)["status"] == "PASS"
