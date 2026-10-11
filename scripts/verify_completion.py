from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Allow `python3 scripts/verify_completion.py` to import the repository packages.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


GATES = tuple(f"G{i}" for i in range(13))
REQUIREMENTS = tuple(f"R-{i:03d}" for i in range(1, 37))
SECRET_PATTERNS = (
    re.compile(r"(?:^|\b)(?:sk|rk)-[A-Za-z0-9][A-Za-z0-9_-]{8,}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
)
SCAN_ROOTS = ("infra", "runtime", "gateway", "adapters", "plugins", "ui", "operations", "scripts", "completion-evidence")
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".mrlc", "node_modules", "target"}


@dataclass(frozen=True)
class AuditResult:
    status: str
    failures: tuple[str, ...]
    passed_gates: tuple[str, ...] = ()


def audit_completion(root: Path) -> AuditResult:
    evidence_root = root / "completion-evidence"
    manifest_path = evidence_root / "manifest.json"
    if not manifest_path.is_file():
        return AuditResult("IN_PROGRESS", ("completion-evidence/manifest.json is missing",))

    failures: list[str] = []
    try:
        manifest = json.loads(manifest_path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        return AuditResult("FAIL", (f"invalid manifest: {error}",))
    if not isinstance(manifest, dict):
        return AuditResult("FAIL", ("manifest must be a JSON object",))

    if manifest.get("prd_version") != "2.0":
        failures.append("manifest prd_version must be 2.0")
    gate_map = manifest.get("gates")
    if not isinstance(gate_map, dict):
        failures.append("manifest gates must be an object")
        gate_map = {}
    passed_gates: list[str] = []
    for gate in GATES:
        status = gate_map.get(gate)
        if status != "PASS":
            failures.append(f"{gate} is not PASS: {status!r}")
        else:
            passed_gates.append(gate)

    requirement_map = manifest.get("requirements")
    if not isinstance(requirement_map, dict):
        failures.append("manifest requirements must be an object")
        requirement_map = {}
    for requirement in REQUIREMENTS:
        entry = requirement_map.get(requirement)
        if not isinstance(entry, dict):
            failures.append(f"{requirement} is missing from manifest")
            continue
        refs = entry.get("evidence")
        if not isinstance(refs, list) or not refs:
            failures.append(f"{requirement} has no evidence references")
            continue
        for ref in refs:
            _verify_evidence(root, requirement, ref, entry, failures)

    failures.extend(scan_secrets(root))

    if any("BLOCKED_EXTERNAL" in failure for failure in failures):
        status = "BLOCKED_EXTERNAL"
    elif failures:
        status = "FAIL"
    else:
        status = "COMPLETE"
    return AuditResult(status, tuple(failures), tuple(passed_gates))


def scan_secrets(root: Path) -> list[str]:
    failures: list[str] = []
    for relative_root in SCAN_ROOTS:
        scan_root = root / relative_root
        if not scan_root.exists():
            continue
        for path in scan_root.rglob("*"):
            if not path.is_file() or any(part in SKIP_PARTS for part in path.parts):
                continue
            try:
                content = path.read_text(errors="ignore")
            except OSError:
                continue
            if any(pattern.search(content) for pattern in SECRET_PATTERNS):
                failures.append(f"secret pattern detected: {path.relative_to(root)}")
    return failures


def _verify_evidence(
    root: Path,
    requirement: str,
    ref: Any,
    manifest_entry: dict[str, Any],
    failures: list[str],
) -> None:
    if not isinstance(ref, str):
        failures.append(f"{requirement} has a non-string evidence reference")
        return
    path = root / ref
    if not path.is_file():
        failures.append(f"{requirement} evidence is missing: {ref}")
        return
    digest_map = manifest_entry.get("sha256", {})
    expected = digest_map.get(ref) if isinstance(digest_map, dict) else None
    if not isinstance(expected, str) or not expected:
        failures.append(f"{requirement} evidence hash is missing: {ref}")
    else:
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            failures.append(f"{requirement} evidence hash mismatch: {ref}")
    try:
        payload = json.loads(path.read_text())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return
    if not isinstance(payload, dict):
        failures.append(f"{requirement} evidence is not an object: {ref}")
        return
    declared_requirements = payload.get("requirements")
    if not isinstance(declared_requirements, list) or requirement not in declared_requirements:
        failures.append(f"{requirement} is not declared by evidence: {ref}")
    gate = payload.get("gate")
    if isinstance(gate, str) and gate != "PASS":
        failures.append(f"{requirement} evidence gate is not PASS: {gate} ({ref})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify MRLC PRD v2.0 completion evidence")
    parser.add_argument("--environment", default="acceptance")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args(argv)
    if args.refresh:
        from scripts.final_acceptance import refresh_final_acceptance, regenerate_all_gates

        # Re-derive every gate's evidence first: a manifest hash must describe bytes that were
        # just measured, not a snapshot from an older commit.
        regenerate_all_gates()
        refresh_final_acceptance()
    result = audit_completion(Path(__file__).resolve().parents[1])
    print(json.dumps({"environment": args.environment, "status": result.status,
                      "passed_gates": list(result.passed_gates),
                      "failures": list(result.failures)}, indent=2))
    return 0 if result.status == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
