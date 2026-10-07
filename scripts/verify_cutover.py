from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from infra.cutover import CutoverStage, CutoverStore, MigrationBatch
from scripts.writer_audit import audit_writers


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FIELDS = (
    "source_repo",
    "source_path",
    "capability",
    "current_owner",
    "current_store",
    "callers",
    "target_component",
    "action",
    "behavior_tests",
    "migration",
    "flag",
    "rollback",
    "removal_condition",
)
VALID_ACTIONS = {"KEEP", "HARDEN", "ADAPT", "MOVE", "FUSE", "REPLACE", "REMOVE"}
SCAN_ROOTS = ("infra", "runtime", "gateway", "adapters", "plugins", "ui")


def validate_source_target_map(path: str | Path) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text())
    if payload.get("schema_version") != "mrlc.source-target.v1":
        raise ValueError("unsupported source-target map schema")
    entries = payload.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("source-target map entries are required")
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"source-target entry must be an object: {index}")
        for field in REQUIRED_FIELDS:
            value = entry.get(field)
            if value is None or value == "" or value == []:
                raise ValueError(f"source-target entry missing {field}: {index}")
        if entry["action"] not in VALID_ACTIONS:
            raise ValueError(f"source-target entry has invalid action: {index}")
        if not isinstance(entry["callers"], list) or not isinstance(entry["behavior_tests"], list):
            raise ValueError(f"source-target callers and behavior_tests must be arrays: {index}")
    return {"status": "PASS", "entries": len(entries)}


def scan_legacy_paths(root: Path) -> list[str]:
    findings: list[str] = []
    for relative_root in SCAN_ROOTS:
        scan_root = root / relative_root
        if not scan_root.is_dir():
            continue
        for path in sorted(scan_root.rglob("*.py")):
            if any(part in {"__pycache__", ".pytest_cache", "tests"} for part in path.parts):
                continue
            relative = path.relative_to(root)
            content = path.read_text(errors="ignore")
            if relative.parts[0] == "ui" and (
                re.search(r"(^|\n)\s*(?:import|from)\s+sqlite3\b", content)
                or ".execute(" in content
            ):
                findings.append(f"ui direct database access: {relative}")
            if relative.parts[0] != "gateway" and "OpenAICompatibleProvider" in content:
                findings.append(f"provider bypass outside gateway: {relative}")
            if re.search(r"raise\s+NotImplementedError\b", content):
                findings.append(f"critical stub: {relative}")
            if re.search(
                r"(?:role|profile)[^\n=]{0,40}==[^\n]{0,40}(?:pm|engineer)[^\n]{0,80}(?:model|provider|harness)",
                content,
                re.IGNORECASE,
            ):
                findings.append(f"role binding hardcode: {relative}")
    return findings


def _run_cutover_drill() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="mrlc-cutover-") as directory:
        store = CutoverStore(Path(directory) / "cutover.sqlite3")
        plan = store.create_plan(
            "representative-legacy-writer",
            owner="infra",
            rollback_ref="backup://c0",
        )
        stages: list[str] = [plan.stage.name]
        for stage in tuple(CutoverStage)[1:]:
            plan = store.transition(
                plan.plan_id,
                stage,
                evidence_refs=(f"evidence://{stage.name.lower()}",),
                difference_count=0,
            )
            stages.append(plan.stage.name)
        store.assert_write_allowed(
            plan.plan_id, writer="infra", operation_id="op-infra"
        )
        legacy_rejected = False
        try:
            store.assert_write_allowed(
                plan.plan_id, writer="legacy", operation_id="op-legacy"
            )
        except PermissionError:
            legacy_rejected = True
        batch = store.record_batch(
            MigrationBatch(
                batch_id="batch-cutover",
                component=plan.component,
                source_high_water_mark="event-100",
                source_count=10,
                target_count=9,
                source_hash="sha256:source",
                target_hash="sha256:target",
                resumable_cursor="cursor-100",
                quarantine_refs=("quarantine://record-10",),
            ),
            operation_id="migration-cutover",
        )
        return {
            "status": "PASS" if plan.stage is CutoverStage.C6_REMOVAL and legacy_rejected else "FAIL",
            "stages": stages,
            "legacy_rejected": legacy_rejected,
            "quarantine_refs": list(batch.quarantine_refs),
        }


def _run_tests() -> dict[str, object]:
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "tests/test_cutover.py",
        "tests/test_cutover_verifier.py",
        "tests/test_contract_registry.py",
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    return {
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "command": " ".join(command),
        "result": (result.stdout + result.stderr).strip().splitlines()[-1],
    }


def verify(map_path: Path, output: Path) -> Path:
    source_map = validate_source_target_map(map_path)
    scan = scan_legacy_paths(ROOT)
    writers = audit_writers(
        ROOT, roots=("infra", "runtime", "gateway", "adapters", "plugins", "ui")
    )
    tests = _run_tests()
    drill = _run_cutover_drill()
    payload = {
        "gate": "G9-G10-IN_PROGRESS",
        "recorded_at": "2026-10-07",
        "requirements": ["R-029", "R-030"],
        "source_target_map": source_map,
        "contract_manifest": "completion-evidence/contracts/manifest.json",
        "tests": tests,
        "cutover_drill": drill,
        "writer_audit": {
            "status": writers.status,
            "legacy_writers": list(writers.legacy_writers),
            "approved_non_authoritative": list(writers.approved_non_authoritative),
        },
        "legacy_scan": {"status": "PASS" if not scan else "FAIL", "findings": scan},
        "remaining": [
            "publish and consume version manifests from each live deployment unit",
            "run C1-C4 with real Dev and A2CM traffic and record zero-diff comparison",
            "physically disable or remove legacy writers in dirty source repositories after their own review",
            "migrate WorkerRunStore formal metadata ownership into Infra before C6",
        ],
        "summary": "The versioned map, cutover state machine, migration batches, root writer audit and legacy scanner are executable. G9/G10 remain incomplete until real source repositories cross the authority switch and legacy paths are physically disabled.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify MRLC G9/G10 cutover inputs")
    parser.add_argument(
        "--map",
        type=Path,
        default=ROOT / "migrations/legacy/source-target-map.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "completion-evidence/migration/g9-g10-cutover-regression.json",
    )
    args = parser.parse_args()
    path = verify(args.map.resolve(), args.output.resolve())
    print(json.dumps({"status": "IN_PROGRESS", "evidence": str(path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
