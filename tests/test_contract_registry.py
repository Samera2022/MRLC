from pathlib import Path

import pytest

from infra.contracts import load_contract_manifest, validate_health_payload


def test_contract_manifest_covers_all_cross_repo_components() -> None:
    manifest = load_contract_manifest(Path("completion-evidence/contracts/manifest.json"))

    assert manifest.schema_version == "mrlc.contracts.v1"
    assert set(manifest.components) == {"infra", "ccr", "codex", "dsh", "a2cm"}
    assert all(component.contract_version.startswith("1.") for component in manifest.components.values())
    assert all(component.compatible_with for component in manifest.components.values())


def test_health_payload_must_match_manifest_component_versions() -> None:
    manifest = load_contract_manifest(Path("completion-evidence/contracts/manifest.json"))

    payload = {
        "status": "ok",
        "service": "infra",
        "api_version": "v1",
        "contract_version": "1.0.0",
        "schema_version": "infra.events.v1",
        "profile_version": "infra.profile.v1",
    }

    assert validate_health_payload(manifest, payload) is True
    with pytest.raises(ValueError, match="schema_version"):
        validate_health_payload(manifest, {**payload, "schema_version": "wrong"})
