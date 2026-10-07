from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_g0_has_canonical_reports_and_minimum_memory_dataset() -> None:
    discovery = ROOT / "pros_docs" / "epic-0"
    for name in ("baseline_report.md", "source_target_map.md", "risk_register.md"):
        text = (discovery / name).read_text()
        assert len(text.splitlines()) >= 10

    records = json.loads((discovery / "memory-bakeoff-dataset.json").read_text())
    layers = Counter(record["layer"] for record in records)
    assert layers["raw_history"] >= 10
    assert layers["project_bank"] >= 8
    assert layers["long_term_memory"] >= 8
    assert len({record["project_id"] for record in records}) >= 3
    assert len({record["role_scope"] for record in records}) >= 4
    assert all(record["synthetic"] is True for record in records)
    assert all(record["source_event_refs"] for record in records)
