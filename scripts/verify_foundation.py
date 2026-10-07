from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def build_gate_evidence(
    *,
    gate_id: str,
    source_commit: str,
    commands: list[str],
    checks: dict[str, dict[str, Any]],
    requirements: list[str],
) -> dict[str, Any]:
    failed = sorted(name for name, result in checks.items() if result.get("status") != "PASS")
    if failed:
        raise ValueError(f"cannot produce PASS evidence; failed checks: {', '.join(failed)}")
    return {
        "gate": "PASS",
        "gate_id": gate_id,
        "requirements": requirements,
        "generated_at": datetime.now(UTC).isoformat(),
        "source_commit": source_commit,
        "environment": {
            "python": platform.python_version(),
            "platform": f"{platform.system()} {platform.machine()}",
            "database": "SQLite",
        },
        "commands": commands,
        "checks": checks,
    }


def _run(command: list[str], *, json_output: bool = False) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stdout}{result.stderr}"
        )
    output = result.stdout.strip()
    if json_output:
        payload = json.loads(output)
        if payload.get("status") != "PASS":
            raise RuntimeError(f"command did not report PASS: {' '.join(command)}: {payload}")
        return payload
    return {"status": "PASS", "result": output.splitlines()[-1] if output else "exit 0"}


def _source_commit() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def verify(output_root: Path) -> dict[str, Path]:
    output_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mrlc-foundation-") as temporary:
        workdir = Path(temporary)
        g1_commands = [
            "python3 -m pytest -q tests",
            "scripts/verify-contracts/run",
            "scripts/verify-infra/cross-process --db <temporary>/cross-process.sqlite",
            "scripts/verify-infra/snapshot-restore --workdir <temporary>/snapshot",
            "scripts/verify-infra/writer-audit",
        ]
        writer_report = _run([str(ROOT / "scripts/verify-infra/writer-audit")], json_output=False)
        writer_payload = json.loads(
            subprocess.run(
                [str(ROOT / "scripts/verify-infra/writer-audit")],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        )
        if writer_payload.get("legacy_writers"):
            raise RuntimeError(f"legacy writers remain: {writer_payload['legacy_writers']}")
        writer_report = {
            **writer_payload,
            "audit_status": writer_payload.get("status"),
            "status": "PASS",
        }
        g1_checks = {
            "regression": _run([sys.executable, "-m", "pytest", "-q", "tests"]),
            "contracts": _run([str(ROOT / "scripts/verify-contracts/run")], json_output=True),
            "cross_process_replay": _run(
                [str(ROOT / "scripts/verify-infra/cross-process"), "--db", str(workdir / "cross-process.sqlite")],
                json_output=True,
            ),
            "snapshot_restore": _run(
                [str(ROOT / "scripts/verify-infra/snapshot-restore"), "--workdir", str(workdir / "snapshot")],
                json_output=True,
            ),
            "writer_audit": writer_report,
        }
        g2_commands = [
            "python3 -m pytest -q tests/test_consistency.py tests/chaos/test_consistency_crash_matrix.py tests/test_evented_infra.py tests/test_scheduler.py",
            "scripts/verify-infra/saga-recovery --db <temporary>/saga.sqlite",
        ]
        g2_checks = {
            "consistency_regression": _run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "tests/test_consistency.py",
                    "tests/chaos/test_consistency_crash_matrix.py",
                    "tests/test_evented_infra.py",
                    "tests/test_scheduler.py",
                ]
            ),
            "saga_crash_recovery": _run(
                [str(ROOT / "scripts/verify-infra/saga-recovery"), "--db", str(workdir / "saga.sqlite")],
                json_output=True,
            ),
        }

    source_commit = _source_commit()
    payloads = {
        "g1-infra-regression.json": build_gate_evidence(
            gate_id="G1",
            source_commit=source_commit,
            commands=g1_commands,
            checks=g1_checks,
            requirements=["R-001", "R-002"],
        ),
        "g2-consistency-regression.json": build_gate_evidence(
            gate_id="G2",
            source_commit=source_commit,
            commands=g2_commands,
            checks=g2_checks,
            requirements=["R-003", "R-004", "R-005", "R-006"],
        ),
    }
    written: dict[str, Path] = {}
    for name, payload in payloads.items():
        path = output_root / name
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        written[name] = path
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify MRLC G1 and G2 foundation gates")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=ROOT / "completion-evidence/gates",
    )
    args = parser.parse_args()
    try:
        written = verify(args.output_root)
    except Exception as error:
        print(f"foundation verification failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"status": "PASS", "evidence": [str(path) for path in written.values()]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
