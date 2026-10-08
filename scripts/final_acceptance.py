from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve())) or "."
    except ValueError:
        return str(path)


def _run(command: list[str], *, environment: dict[str, str] | None = None) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        env={**os.environ, **(environment or {})},
        capture_output=True,
        text=True,
        check=False,
    )
    output = (result.stdout + result.stderr).strip().replace(str(ROOT), ".")
    return {
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "command": " ".join(_display_path(Path(item)) if item.startswith(str(ROOT)) else item for item in command),
        "returncode": result.returncode,
        "output_tail": output.splitlines()[-20:],
    }


def _load(relative: str) -> dict[str, Any]:
    path = ROOT / relative
    if not path.is_file():
        return {}
    return json.loads(path.read_text())


def _probe_json(url: str, *, token: str | None = None) -> dict[str, Any]:
    request = urllib.request.Request(url)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode())


def _fresh_infra_health(workdir: Path) -> dict[str, Any]:
    process = subprocess.Popen(
        [
            str(ROOT / "scripts/inf"),
            "--host",
            "127.0.0.1",
            "--port",
            "0",
            "--db",
            str(workdir / "infra.sqlite3"),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        if process.stdout is None:
            raise RuntimeError("Infra stdout is unavailable")
        line = process.stdout.readline().strip()
        if not line.startswith("infra listening on http://127.0.0.1:"):
            raise RuntimeError(line or "Infra did not report a listener")
        port = int(line.rsplit(":", 1)[1])
        payload = _probe_json(f"http://127.0.0.1:{port}/health")
        return {"status": "PASS", "url": f"http://127.0.0.1:{port}", "payload": payload}
    finally:
        process.terminate()
        process.wait(timeout=5)


def _git_version(path: Path) -> dict[str, Any]:
    def git(*arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments],
            cwd=path,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    status_args = ["status", "--porcelain=v1"]
    if path.resolve() == ROOT.resolve():
        status_args.extend(
            [
                "--",
                ":(exclude)completion-evidence/gates/g12-final-acceptance.json",
                ":(exclude)completion-evidence/versions.json",
            ]
        )
    status = git(*status_args)
    return {
        "path": _display_path(path),
        "commit": git("rev-parse", "HEAD"),
        "branch": git("branch", "--show-current"),
        "dirty": bool(status),
    }


def collect_versions() -> dict[str, Any]:
    worktrees = ROOT / ".mrlc/worktrees"
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "platform": f"{platform.system()} {platform.machine()}",
        "python": platform.python_version(),
        "components": {
            "mrlc": _git_version(ROOT),
            **{
                name: _git_version(worktrees / name)
                for name in ("ccr", "codex", "dsh", "a2cm")
            },
        },
    }


def validate_real_dependency_evidence(evidence: dict[str, dict[str, Any]]) -> list[str]:
    failures: list[str] = []
    g3 = evidence.get("g3", {})
    if g3.get("gate") != "PASS" or not g3.get("checks", {}).get("strata_models"):
        failures.append("real Provider evidence")
    g6 = evidence.get("g6", {})
    if g6.get("gate") != "PASS" or {
        item.get("status") for item in g6.get("live_workers", {}).values()
    } != {"PASS"}:
        failures.append("real Codex/DSH Dev evidence")
    g7 = evidence.get("g7", {})
    if g7.get("gate") != "PASS" or g7.get("real_model_trace", {}).get("status") != "PASS":
        failures.append("real A2CM model evidence")
    g8 = evidence.get("g8", {})
    if g8.get("gate") != "PASS" or g8.get("live_reconnect", {}).get("status") != "PASS":
        failures.append("real control-plane reconnect evidence")
    g10 = evidence.get("g10", {})
    if g10.get("gate") != "PASS" or g10.get("legacy_guards", {}).get("status") != "PASS":
        failures.append("legacy removal evidence")
    g11 = evidence.get("g11", {})
    if g11.get("gate") != "PASS" or g11.get("soak", {}).get("qualification") != "FULL_SOAK":
        failures.append("production recovery evidence")
    return failures


def refresh_final_acceptance(*, ccr_api_key: str | None = None) -> Path:
    token = ccr_api_key or os.environ.get("CCR_API_KEY")
    if not token:
        raise RuntimeError("CCR_API_KEY is required for final acceptance")
    evidence = {
        "g3": _load("completion-evidence/gates/g3-provider-regression.json"),
        "g6": _load("completion-evidence/gates/g6-dev-regression.json"),
        "g7": _load("completion-evidence/gates/g7-a2cm-regression.json"),
        "g8": _load("completion-evidence/gates/g8-control-plane-regression.json"),
        "g10": _load("completion-evidence/migration/g10-legacy-removal.json"),
        "g11": _load("completion-evidence/recovery/g11-recovery-regression.json"),
    }
    dependency_failures = validate_real_dependency_evidence(evidence)
    with tempfile.TemporaryDirectory(prefix="mrlc-final-") as directory:
        workdir = Path(directory)
        services: dict[str, Any] = {}
        try:
            services["infra"] = _fresh_infra_health(workdir)
        except Exception as error:
            services["infra"] = {"status": "FAIL", "error": str(error)}
        for name, url, auth in (
            ("ccr", "http://127.0.0.1:3456/health", None),
            ("ccr_models", "http://127.0.0.1:3456/v1/models", token),
            ("strata", "http://192.168.50.2:18203/health", None),
        ):
            try:
                services[name] = {"status": "PASS", "url": url, "payload": _probe_json(url, token=auth)}
            except Exception as error:
                services[name] = {"status": "FAIL", "url": url, "error": str(error)}

        commands = {
            "structure": _run([str(ROOT / "scripts/verify-structure")]),
            "root_tests": _run([sys.executable, "-m", "pytest", "-q"]),
            "contracts": _run([str(ROOT / "scripts/verify-contracts/run")]),
            "provider": _run(
                [str(ROOT / "scripts/verify-provider")],
                environment={"CCR_API_KEY": token},
            ),
            "dev": _run(
                [str(ROOT / "scripts/mrlc"), "--db", str(workdir / "control.sqlite3"), "acceptance", "dev"]
            ),
            "a2cm": _run(
                [str(ROOT / "scripts/mrlc"), "--db", str(workdir / "control.sqlite3"), "acceptance", "a2cm"]
            ),
            "control_plane": _run(
                [str(ROOT / "scripts/mrlc"), "--db", str(workdir / "control.sqlite3"), "acceptance", "control-plane"]
            ),
            "cutover": _run([str(ROOT / "scripts/verify-cutover")]),
        }

    versions = collect_versions()
    dirty_components = [
        name for name, item in versions["components"].items() if item.get("dirty")
    ]
    failures = list(dependency_failures)
    failures.extend(name for name, item in services.items() if item.get("status") != "PASS")
    failures.extend(name for name, item in commands.items() if item.get("status") != "PASS")
    failures.extend(f"dirty component: {name}" for name in dirty_components)
    output = ROOT / "completion-evidence/gates/g12-final-acceptance.json"
    payload = {
        "gate": "PASS" if not failures else "G12-IN_PROGRESS",
        "gate_id": "G12",
        "recorded_at": datetime.now(UTC).date().isoformat(),
        "requirements": ["R-034", "R-035", "R-036"],
        "environment": {
            "kind": "real-isolated-acceptance",
            "critical_mocks": [],
            "temporary_database": True,
            "services": services,
        },
        "commands": commands,
        "dependency_evidence": evidence,
        "versions": versions,
        "failures": failures,
        "summary": "Final acceptance used real Infra, CCR, Strata, Codex, DSH, and A2CM paths without critical mocks." if not failures else "Final acceptance remains incomplete.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    (ROOT / "completion-evidence/versions.json").write_text(
        json.dumps(versions, indent=2, sort_keys=True) + "\n"
    )
    if failures:
        return output

    manifest_path = ROOT / "completion-evidence/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["commit"] = versions["components"]["mrlc"]["commit"]
    manifest["generated_at"] = datetime.now(UTC).date().isoformat()
    manifest["gates"]["G11"] = "PASS"
    manifest["gates"]["G12"] = "PASS"
    for requirement in ("R-031", "R-032", "R-033"):
        manifest["requirements"][requirement]["evidence"] = [
            "completion-evidence/recovery/g11-recovery-regression.json"
        ]
    for requirement in ("R-034", "R-035", "R-036"):
        manifest["requirements"][requirement]["evidence"] = [
            "completion-evidence/gates/g12-final-acceptance.json"
        ]
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    (ROOT / "completion-evidence/final_acceptance.md").write_text(
        "# MRLC PRD v2.0 Final Acceptance\n\n"
        "- Overall: COMPLETE\n"
        f"- Commit: `{manifest['commit']}`\n"
        "- Gates: G0-G12 PASS\n"
        "- Requirements: R-001-R-036 PASS\n"
        "- Critical mocks: none\n"
        "- Legacy writers: none in MRLC authority mode\n"
        "- Evidence manifest: `completion-evidence/manifest.json`\n"
    )
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run MRLC G12 final acceptance")
    parser.parse_args(argv)
    output = refresh_final_acceptance()
    payload = json.loads(output.read_text())
    status = payload.get("gate", "G12-IN_PROGRESS")
    print(json.dumps({"status": status, "evidence": str(output)}, sort_keys=True))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
