from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from infra.cutover import CutoverStage, CutoverStore, MigrationBatch
from scripts.writer_audit import audit_writers
from infra.contracts import load_contract_manifest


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
DEPLOYMENT_UNITS = ("ccr", "codex", "dsh", "a2cm")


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
                # A command bus method called "execute" is not database access; SQL execution is.
                or re.search(r"\.execute\(\s*[\"\']", content)
                or re.search(r"connect\(\)", content)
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


def verify_worker_metadata_ownership(root: Path) -> dict[str, Any]:
    """Assert the `adapters/worker_state.py -> infra worker registry` MOVE reached C6.

    The removal condition is concrete: adapters hold no formal workflow state and Infra owns the
    worker registry metadata. Both are checked by reading the source tree, not by trusting the
    migration plan, so a regression that reintroduces an adapter-owned store fails the gate.
    """
    shim = root / "adapters/worker_state.py"
    owner = root / "infra/worker_runtime_state.py"
    adapter_defines_store = any(
        re.search(r"class\s+WorkerRunStore\b", (root / relative).read_text(errors="ignore"))
        for relative in ("adapters/codex/adapter.py", "adapters/dsh/adapter.py")
    )
    adapters_import_infra = all(
        "from infra.worker_runtime_state import WorkerRunStore" in (root / relative).read_text()
        for relative in ("adapters/codex/adapter.py", "adapters/dsh/adapter.py")
    )
    shim_is_reexport = shim.is_file() and "from infra.worker_runtime_state import" in shim.read_text()
    infra_owns = owner.is_file() and "class WorkerRunStore" in owner.read_text()
    checks = {
        "infra_defines_worker_run_store": infra_owns,
        "adapters_do_not_define_store": not adapter_defines_store,
        "adapters_import_infra_store": adapters_import_infra,
        "compat_shim_is_reexport_only": shim_is_reexport,
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "owner": "infra/worker_runtime_state.py",
        "checks": checks,
    }


def validate_deployment_manifests(worktree_root: Path) -> dict[str, Any]:
    authority = load_contract_manifest(ROOT / "completion-evidence/contracts/manifest.json")
    units: dict[str, dict[str, object]] = {}
    for component in DEPLOYMENT_UNITS:
        path = worktree_root / component / "mrlc-contract.json"
        if not path.is_file():
            units[component] = {"status": "FAIL", "path": str(path), "reason": "missing"}
            continue
        payload = json.loads(path.read_text())
        expected = authority.components[component]
        matches = (
            payload.get("component") == component
            and payload.get("contract_version") == expected.contract_version
            and payload.get("schema_version") == expected.schema_version
            and payload.get("profile_version") == expected.profile_version
            and tuple(payload.get("compatible_with", ())) == expected.compatible_with
        )
        units[component] = {
            "status": "PASS" if matches else "FAIL",
            "path": str(path),
            "contract_version": payload.get("contract_version"),
            "schema_version": payload.get("schema_version"),
            "profile_version": payload.get("profile_version"),
        }
    return {
        "status": "PASS" if all(item["status"] == "PASS" for item in units.values()) else "FAIL",
        "units": units,
    }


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


def _run_command(
    command: list[str],
    *,
    cwd: Path,
    environment: dict[str, str] | None = None,
) -> dict[str, object]:
    result = subprocess.run(
        command,
        cwd=cwd,
        env={**os.environ, **(environment or {})},
        capture_output=True,
        text=True,
        check=False,
    )
    output = (result.stdout + result.stderr).strip()
    return {
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "command": " ".join(command),
        "result": output.splitlines()[-1] if output else "",
    }


def verify_legacy_guards(worktree_root: Path) -> dict[str, object]:
    root_contracts = _run_command(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/test_startup_scripts.py",
            "tests/contract/codex/test_adapter.py",
            "tests/contract/dsh/test_adapter.py",
            "tests/contract/test_worker_adapter_contract.py",
            "tests/contract/test_worker_recovery.py",
        ],
        cwd=ROOT,
    )
    dsh_config = _run_command(
        [
            "node",
            "Harness/deepseek-harness/apps/cli/lib/bin.js",
            "--profile",
            "headless",
            "--patch",
            "operations/config/dsh-mrlc-ccr.patch.yml",
            "--dump-config",
        ],
        cwd=ROOT,
    )
    dsh_dump = subprocess.run(
        [
            "node",
            "Harness/deepseek-harness/apps/cli/lib/bin.js",
            "--profile",
            "headless",
            "--patch",
            "operations/config/dsh-mrlc-ccr.patch.yml",
            "--dump-config",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    dsh_disabled = (
        dsh_dump.returncode == 0
        and re.search(
            r"id:\s*session-persistence-jsonl[\s\S]{0,240}?disabled:\s*true",
            dsh_dump.stdout,
        )
        is not None
    )
    ccr_root = worktree_root / "ccr"
    ccr_compile = _run_command(
        ["node", "build/test.mjs", "core", "--scope", "unit"], cwd=ccr_root
    )
    ccr_test = _run_command(
        [
            "node",
            "--test",
            ".test-dist/core/test/gateway/history-service.test.js",
        ],
        cwd=ccr_root,
    )
    a2cm_root = worktree_root / "a2cm"
    a2cm_test = _run_command(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-o",
            "addopts=",
            "backend/tests/infra/test_sqlite_event_store.py",
        ],
        cwd=a2cm_root,
        environment={"PYTHONPATH": str(a2cm_root / "backend")},
    )
    checks: dict[str, object] = {
        "root_worker_contracts": root_contracts,
        "codex_ephemeral": {
            "status": "PASS"
            if '"--ephemeral"' in (ROOT / "adapters/codex/adapter.py").read_text()
            and "ephemeral=true" in (ROOT / "scripts/cxa").read_text()
            else "FAIL"
        },
        "dsh_persistence_disabled": {
            **dsh_config,
            "status": "PASS" if dsh_disabled else "FAIL",
        },
        "ccr_history_write_guard": {
            "status": "PASS"
            if ccr_compile["status"] == ccr_test["status"] == "PASS"
            else "FAIL",
            "compile": ccr_compile,
            "test": ccr_test,
        },
        "a2cm_generic_write_guard": a2cm_test,
        "cliproxy_removed": {
            "status": "PASS"
            if not (ROOT / "scripts/start-cli-proxy").exists()
            and "CLIProxyAPI" not in (ROOT / "scripts/start-platform").read_text()
            else "FAIL"
        },
    }
    return {
        "status": "PASS"
        if all(item.get("status") == "PASS" for item in checks.values())
        else "FAIL",
        "checks": checks,
    }


def verify(
    map_path: Path,
    output: Path,
    *,
    worktree_root: Path | None = None,
    g9_output: Path | None = None,
    g10_output: Path | None = None,
) -> Path:
    source_map = validate_source_target_map(map_path)
    scan = scan_legacy_paths(ROOT)
    writers = audit_writers(
        ROOT, roots=("infra", "runtime", "gateway", "adapters", "plugins", "ui")
    )
    tests = _run_tests()
    drill = _run_cutover_drill()
    resolved_worktrees = worktree_root or ROOT / ".mrlc/worktrees"
    deployment_manifests = validate_deployment_manifests(resolved_worktrees)
    legacy_guards = verify_legacy_guards(resolved_worktrees)
    worker_metadata = verify_worker_metadata_ownership(ROOT)
    product_traffic = {
        gate: json.loads((ROOT / path).read_text())
        for gate, path in {
            "G6": "completion-evidence/gates/g6-dev-regression.json",
            "G7": "completion-evidence/gates/g7-a2cm-regression.json",
        }.items()
    }
    g9_pass = (
        source_map["status"] == "PASS"
        and tests["status"] == "PASS"
        and deployment_manifests["status"] == "PASS"
        and drill["status"] == "PASS"
        and all(item.get("gate") == "PASS" for item in product_traffic.values())
    )
    g10_pass = (
        g9_pass
        and legacy_guards["status"] == "PASS"
        and writers.status == "INFRA_ONLY"
        and not scan
        and drill["status"] == "PASS"
        and worker_metadata["status"] == "PASS"
    )
    payload = {
        "gate": "PASS" if g10_pass else ("G9-PASS-G10-IN_PROGRESS" if g9_pass else "G9-G10-IN_PROGRESS"),
        "gates": {
            "G9": "PASS" if g9_pass else "IN_PROGRESS",
            "G10": "PASS" if g10_pass else "IN_PROGRESS",
        },
        "recorded_at": "2026-10-07",
        "requirements": ["R-029", "R-030"],
        "source_target_map": source_map,
        "contract_manifest": "completion-evidence/contracts/manifest.json",
        "tests": tests,
        "deployment_manifests": deployment_manifests,
        "real_product_traffic": {gate: item.get("gate") for gate, item in product_traffic.items()},
        "cutover_drill": drill,
        "legacy_guards": legacy_guards,
        "worker_metadata_ownership": worker_metadata,
        "writer_audit": {
            "status": writers.status,
            "legacy_writers": list(writers.legacy_writers),
            "approved_non_authoritative": list(writers.approved_non_authoritative),
        },
        "legacy_scan": {"status": "PASS" if not scan else "FAIL", "findings": scan},
        "remaining": [] if g10_pass else [
            "physically disable or remove legacy writers in dirty source repositories after their own review",
        ] + ([] if worker_metadata["status"] == "PASS" else
             ["migrate WorkerRunStore formal metadata ownership into Infra before C6"]),
        "summary": "G9/G10 pass: deployment contracts are versioned, real product traffic is validated, WorkerRun metadata is Infra-owned, and MRLC-managed Codex, DSH, CCR, and A2CM legacy generic writes are physically rejected or disabled." if g10_pass else "G9 contract publication and real product-line traffic validation pass from isolated source worktrees. G10 remains incomplete until legacy writers are physically disabled and WorkerRun metadata ownership moves into Infra.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    if g9_pass:
        contract_evidence = {
            "gate": "PASS",
            "gate_id": "G9",
            "recorded_at": "2026-10-07",
            "requirements": ["R-029"],
            "contract_manifest": payload["contract_manifest"],
            "deployment_manifests": deployment_manifests,
            "real_product_traffic": payload["real_product_traffic"],
            "source_target_map": source_map,
            "tests": tests,
            "summary": "All deployment units publish the authoritative contract versions and the passed Dev/A2CM traffic consumes the versioned platform contracts.",
        }
        target = g9_output or ROOT / "completion-evidence/contracts/g9-cross-repo-contracts.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(contract_evidence, indent=2, sort_keys=True) + "\n")
    if g10_pass:
        removal_evidence = {
            "gate": "PASS",
            "gate_id": "G10",
            "recorded_at": "2026-10-07",
            "requirements": ["R-030"],
            "writer_audit": payload["writer_audit"],
            "legacy_scan": payload["legacy_scan"],
            "legacy_guards": legacy_guards,
            "worker_metadata_ownership": worker_metadata,
            "cutover_drill": drill,
            "summary": payload["summary"],
        }
        target = g10_output or ROOT / "completion-evidence/migration/g10-legacy-removal.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(removal_evidence, indent=2, sort_keys=True) + "\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify MRLC G9/G10 cutover inputs")
    parser.add_argument(
        "--map",
        type=Path,
        default=ROOT / "migrations/legacy/source-target-map.json",
    )
    parser.add_argument(
        "--g10-output",
        type=Path,
        default=ROOT / "completion-evidence/migration/g10-legacy-removal.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "completion-evidence/migration/g9-g10-cutover-regression.json",
    )
    parser.add_argument("--worktree-root", type=Path, default=ROOT / ".mrlc/worktrees")
    parser.add_argument(
        "--g9-output",
        type=Path,
        default=ROOT / "completion-evidence/contracts/g9-cross-repo-contracts.json",
    )
    args = parser.parse_args()
    path = verify(
        args.map.resolve(),
        args.output.resolve(),
        worktree_root=args.worktree_root.resolve(),
        g9_output=args.g9_output.resolve(),
        g10_output=args.g10_output.resolve(),
    )
    payload = json.loads(path.read_text())
    print(json.dumps({"status": payload["gates"], "evidence": str(path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
