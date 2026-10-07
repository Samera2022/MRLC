#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from infra.contracts import load_contract_manifest


def verify(root: Path = ROOT) -> dict[str, object]:
    manifest = load_contract_manifest(root / "completion-evidence/contracts/manifest.json")
    required = {"infra", "ccr", "codex", "dsh", "a2cm"}
    missing = sorted(required - set(manifest.components))
    if missing:
        raise ValueError(f"missing contract components: {missing}")
    return {
        "status": "PASS",
        "schema_version": manifest.schema_version,
        "components": sorted(manifest.components),
        "contract_versions": {
            name: component.contract_version
            for name, component in sorted(manifest.components.items())
        },
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
