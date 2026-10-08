from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.verify_cutover import (
    REQUIRED_FIELDS,
    scan_legacy_paths,
    validate_deployment_manifests,
    validate_source_target_map,
)


def entry() -> dict[str, object]:
    return {
        "source_repo": "Harness/codex",
        "source_path": "codex-rs/history",
        "capability": "history",
        "current_owner": "codex",
        "current_store": "local sqlite",
        "callers": ["codex runtime"],
        "target_component": "infra/history",
        "action": "ADAPT",
        "behavior_tests": ["tests/contract/codex/test_adapter.py"],
        "migration": "shadow read then authority switch",
        "flag": "cutover.codex_history",
        "rollback": "restore c0 snapshot",
        "removal_condition": "C5 legacy read-only verified",
    }


def test_source_target_map_requires_full_machine_readable_contract(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    path.write_text(json.dumps({"schema_version": "mrlc.source-target.v1", "entries": [entry()]}))

    result = validate_source_target_map(path)

    assert result["status"] == "PASS"
    assert result["entries"] == 1
    assert set(REQUIRED_FIELDS) <= set(entry())


def test_source_target_map_rejects_missing_removal_condition(tmp_path: Path) -> None:
    value = entry()
    value.pop("removal_condition")
    path = tmp_path / "map.json"
    path.write_text(json.dumps({"schema_version": "mrlc.source-target.v1", "entries": [value]}))

    with pytest.raises(ValueError, match="removal_condition"):
        validate_source_target_map(path)


def test_legacy_scanner_detects_ui_sql_and_provider_bypass(tmp_path: Path) -> None:
    (tmp_path / "ui").mkdir()
    (tmp_path / "runtime").mkdir()
    (tmp_path / "gateway").mkdir()
    (tmp_path / "ui/direct.py").write_text("import sqlite3\nconnection.execute('UPDATE tasks SET state=1')\n")
    (tmp_path / "runtime/bypass.py").write_text("from gateway.ccr.providers import OpenAICompatibleProvider\n")
    (tmp_path / "gateway/allowed.py").write_text("OpenAICompatibleProvider('id', 'http://local')\n")

    findings = scan_legacy_paths(tmp_path)

    assert "ui direct database access: ui/direct.py" in findings
    assert "provider bypass outside gateway: runtime/bypass.py" in findings
    assert not any("gateway/allowed.py" in finding for finding in findings)


def test_deployment_manifests_match_authority(tmp_path: Path) -> None:
    root = Path(__file__).parents[1]
    authority = json.loads((root / "completion-evidence/contracts/manifest.json").read_text())
    for component in ("ccr", "codex", "dsh", "a2cm"):
        target = tmp_path / component
        target.mkdir()
        component_contract = authority["components"][component]
        payload = {
            "component": component,
            **{
                key: component_contract[key]
                for key in (
                    "contract_version",
                    "schema_version",
                    "profile_version",
                    "compatible_with",
                )
            },
        }
        (target / "mrlc-contract.json").write_text(json.dumps(payload))

    assert validate_deployment_manifests(tmp_path)["status"] == "PASS"
