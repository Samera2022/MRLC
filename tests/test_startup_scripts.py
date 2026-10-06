from __future__ import annotations

import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_startup_scripts_exist_and_show_help() -> None:
    for name in (
        "start-cli-proxy",
        "start-codex",
        "start-ccr",
        "start-dsh",
        "start-infra",
        "start-platform",
    ):
        script = ROOT / "scripts" / name
        assert script.is_file()
        assert os.access(script, os.X_OK)
        result = subprocess.run([str(script), "--help"], capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
        assert "Usage" in result.stdout


def test_platform_dry_run_lists_required_components() -> None:
    result = subprocess.run(
        [str(ROOT / "scripts" / "start-platform"), "--dry-run", "--worker", "none"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    for launcher in ("start-infra", "start-cli-proxy", "start-ccr"):
        assert launcher in result.stdout


def test_infra_server_health_endpoint(tmp_path) -> None:
    process = subprocess.Popen(
        [str(ROOT / "scripts" / "start-infra"), "--host", "127.0.0.1", "--port", "0", "--db", str(tmp_path / "infra.sqlite3")],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        line = process.stdout.readline().strip()
        assert line.startswith("infra listening on http://127.0.0.1:")
        port = int(line.rsplit(":", 1)[1])
        response = subprocess.run(
            ["curl", "-fsS", f"http://127.0.0.1:{port}/health"],
            capture_output=True,
            text=True,
            check=True,
        )
        assert '"status": "ok"' in response.stdout
    finally:
        process.terminate()
        process.wait(timeout=5)
