from __future__ import annotations

import os
import subprocess
import json
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_official_scripts_exist_and_show_help() -> None:
    for name in (
        "ccr",
        "cxa",
        "dsh",
        "inf",
        "bccr",
        "bcxa",
        "bdsh",
        "binf",
    ):
        script = ROOT / "scripts" / name
        assert script.is_file()
        assert os.access(script, os.X_OK)
        result = subprocess.run([str(script), "--help"], capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
        assert "Usage" in result.stdout


def test_legacy_root_component_launchers_are_removed() -> None:
    for name in ("start-codex", "start-ccr", "start-dsh", "start-infra"):
        assert not (ROOT / "scripts" / name).exists()


def test_platform_dry_run_lists_required_components() -> None:
    result = subprocess.run(
    [str(ROOT / "scripts" / "start-platform"), "--dry-run", "--worker", "none"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "start-cli-proxy" not in result.stdout
    for launcher in ("inf", "ccr"):
        assert launcher in result.stdout


def test_cli_proxy_is_not_an_official_runtime_launcher() -> None:
    assert not (ROOT / "scripts" / "start-cli-proxy").exists()


def test_dsh_uses_the_mrlc_ccr_patch() -> None:
    launcher = (ROOT / "scripts" / "dsh").read_text()
    patch = ROOT / "operations" / "config" / "dsh-mrlc-ccr.patch.yml"
    assert patch.is_file()
    assert "--patch" in launcher
    assert "--profile web" in launcher
    assert "HAS_PORT=0" in launcher
    assert 'CCR_BASE_URL="${MRLC_CCR_BASE_URL:-http://127.0.0.1:${CCR_PORT}}"' in launcher
    assert 'DSH_CCR_LLM_ADAPTER="${DSH_CCR_LLM_ADAPTER:-pi-ai}"' in launcher
    assert 'export CCR_TOKEN="$CCR_API_KEY"' in launcher
    assert "http://127.0.0.1:3456/v1" in patch.read_text()
    assert "Boolean(process.env.CCR_BASE_URL)" not in patch.read_text()
    assert "provider: ccr" in patch.read_text()
    assert "model: router-managed" in patch.read_text()
    assert "- id: session-persistence-jsonl\n  disabled: true" in patch.read_text()


def test_ccr_starts_the_gateway_surface() -> None:
    launcher = (ROOT / "scripts" / "ccr").read_text()
    assert "serve --gateway --no-open" in launcher
    assert 'CCR_WEB_PORT="${MRLC_CCR_WEB_PORT:-3467}"' in launcher
    assert "port 3456" in launcher
    assert "CCR_GATEWAY_PORT" not in launcher


def test_official_workers_disable_legacy_persistence() -> None:
    cxa = (ROOT / "scripts" / "cxa").read_text()
    dsh = (ROOT / "scripts" / "dsh").read_text()
    assert "ephemeral=true" in cxa
    assert 'MRLC_INFRA_AUTHORITY="${MRLC_INFRA_AUTHORITY:-required}"' in dsh


def test_infra_server_health_endpoint(tmp_path) -> None:
    process = subprocess.Popen(
        [str(ROOT / "scripts" / "inf"), "--host", "127.0.0.1", "--port", "0", "--db", str(tmp_path / "infra.sqlite3")],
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
        assert json.loads(response.stdout) == {
            "api_version": "v1",
            "contract_version": "1.0.0",
            "profile_version": "infra.profile.v1",
            "schema_version": "infra.events.v1",
            "service": "infra",
            "status": "ok",
        }
    finally:
        process.terminate()
        process.wait(timeout=5)
