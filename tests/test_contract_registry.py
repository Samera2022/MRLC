from pathlib import Path

from infra.contracts import load_contract_manifest


def test_contract_manifest_covers_all_cross_repo_components() -> None:
    manifest = load_contract_manifest(Path("completion-evidence/contracts/manifest.json"))

    assert manifest.schema_version == "mrlc.contracts.v1"
    assert set(manifest.components) == {"infra", "ccr", "codex", "dsh", "a2cm"}
    assert all(component.contract_version.startswith("1.") for component in manifest.components.values())
    assert all(component.compatible_with for component in manifest.components.values())
