from __future__ import annotations

import fcntl
import json
import os
import pty
import select
import signal
import struct
import subprocess
import termios
import threading
import time
from pathlib import Path

from ui.console.server import create_server
from ui.console.tui import cell_width, fit, safe_text

ROOT = Path(__file__).resolve().parents[2]


def test_web_browser_workflows(tmp_path):
    import pytest
    if os.environ.get("MRLC_UI_BROWSER_TESTS") != "1":
        pytest.skip("set MRLC_UI_BROWSER_TESTS=1 to exercise real Chromium")
    server = create_server("127.0.0.1", 0, tmp_path / "browser.sqlite3", {
        "browser-test-key": {"actor_id": "browser-owner", "projects": ["*"],
                             "authority": ["project.create", "task.create", "session.create",
                                           "infra.backup", "infra.restore", "audit.export", "evidence.export",
                                           "frontier.consult"],
                             "sessions": ["ses-console"]}})
    # Deterministic advisor: the browser scenario verifies the console contract,
    # not live model output. Real CCR CONSULT is covered by the contract suite.
    server.commands.frontier._advisor = lambda request: (
        f"console advisor advice for {request.capability}")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = subprocess.run(["node", "tests/e2e/console_web.cjs"], cwd=ROOT, capture_output=True,
            text=True, timeout=120, env={**os.environ,
                "MRLC_UI_TEST_URL": f"http://127.0.0.1:{server.server_port}",
                "MRLC_UI_TEST_TOKEN": "browser-test-key"})
        assert result.returncode == 0, result.stdout + result.stderr
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_terminal_injection_and_chinese_width():
    assert safe_text("OK\x1b]52;c;evil\x07\x1b[2J\x00") == "OK"
    assert fit("中文ABC", 5) == "中文A"
    assert cell_width("中文A") == 5


def test_non_tty_has_no_escape_sequences():
    result = subprocess.run(["python3", "-m", "ui.console.tui"], cwd=ROOT,
                            capture_output=True, text=True)
    assert result.returncode == 2
    assert "requires a terminal" in result.stderr
    assert "\x1b" not in result.stdout + result.stderr


def read_pty(master, wait=.3):
    data = b""
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if select.select([master], [], [], .05)[0]:
            try:
                data += os.read(master, 65536)
            except OSError:
                break
    return data


def test_real_pty_navigation_form_resize_and_exit(tmp_path):
    server = create_server("127.0.0.1", 0, tmp_path / "infra.sqlite3", {
        "pty-test-key": {"actor_id": "pty-owner", "projects": ["*"], "authority": ["project.create", "task.create"]}})
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    before = termios.tcgetattr(slave)
    process = subprocess.Popen(["python3", "-m", "ui.console.tui", "--url", f"http://127.0.0.1:{server.server_port}"],
        cwd=ROOT, stdin=slave, stdout=slave, stderr=slave,
        env={**os.environ, "TERM": "xterm-256color", "NO_COLOR": "1", "MRLC_UI_TOKEN": "pty-test-key"})
    transcript = b""
    try:
        transcript += read_pty(master, .7)
        os.write(master, b"n")
        transcript += read_pty(master)
        os.write(master, "PTY中文验收\n".encode())
        transcript += read_pty(master, .6)
        os.write(master, b"\n")
        transcript += read_pty(master, .4)
        os.write(master, b"nPTY task\n")
        transcript += read_pty(master, .6)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 120, 0, 0))
        process.send_signal(signal.SIGWINCH)
        transcript += read_pty(master, .3)
        os.write(master, b"\n\x1b")
        transcript += read_pty(master, .3)
        os.write(master, b"q")
        transcript += read_pty(master, .3)
        assert process.wait(timeout=5) == 0
        assert termios.tcgetattr(slave) == before
        snapshot = server.model.snapshot(("*",))
        assert snapshot["projects"][0]["name"] == "PTY中文验收"
        project = snapshot["projects"][0]["project_id"]
        assert server.model.snapshot(("*",), project)["tasks"][0]["title"] == "PTY task"
        assert b"MRLC" in transcript and b"pty-test-key" not in transcript
        evidence = os.environ.get("MRLC_UI_EVIDENCE")
        if evidence:
            directory = Path(evidence)
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "terminal-pty.txt").write_text(safe_text(transcript.decode(errors="replace")))
            (directory / "terminal-report.json").write_text(json.dumps({
                "status": "PASS", "sizes": ["80x24", "120x32"], "no_color": True,
                "checks": ["create-project", "create-task", "Chinese", "resize", "terminal-restore", "exit-keeps-data"],
            }, indent=2) + "\n")
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        os.close(master)
        os.close(slave)
        server.shutdown()
        server.server_close()
        thread.join()
