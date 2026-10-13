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


def test_web_browser_workflows(tmp_path, monkeypatch):
    import pytest
    if os.environ.get("MRLC_UI_BROWSER_TESTS") != "1":
        pytest.skip("set MRLC_UI_BROWSER_TESTS=1 to exercise real Chromium")
    from adapters.codex.adapter import CodexAdapter
    monkeypatch.setenv("MRLC_FRONTIER_ALLOW_DELEGATION", "true")
    monkeypatch.setenv("MRLC_DELEGATE_PERMISSION", "danger-full-access")
    server = create_server("127.0.0.1", 0, tmp_path / "browser.sqlite3", {
        "browser-test-key": {"actor_id": "browser-owner", "projects": ["*"],
                             "authority": ["project.create", "task.create", "session.create",
                                           "infra.backup", "infra.restore", "audit.export", "evidence.export",
                                           "frontier.consult", "belief.review", "frontier.delegate",
                                           "delegation.review", "role.configure", "role.grant"],
                             "sessions": ["ses-console", "ses-browser-primary"]}})
    server.commands.delegate.adapter = CodexAdapter(_fake_codex(tmp_path / "codex"))
    # Deterministic advisor: the browser scenario verifies the console contract,
    # not live model output. Real CCR CONSULT is covered by the contract suite.
    server.commands.frontier._advisor = lambda request: (
        f"console advisor advice for {request.capability}")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    stop = threading.Event()
    seeded = {}

    def seed_a2cm_review():
        # The browser creates its own project; seed the Primary session and a candidate into it.
        from infra.a2cm_plugin import A2CMPlugin, Observation
        from infra.sessions import Session
        while not stop.wait(.1):
            projects = server.model.snapshot(("*",))["projects"]
            if projects:
                project = projects[0]["project_id"]
                seeded["project"] = project
                with server.model.connect() as conn:
                    server.model.infra.sessions.create_in_connection(
                        conn, Session("ses-browser-primary", project, "a2cm", "a2cm.primary"))
                    server.model.infra.sessions.create_in_connection(
                        conn, Session("ses-console", project, "dev", "dev.engineer"))
                server.model.infra.observe_a2cm(
                    A2CMPlugin(tmp_path / "browser.sqlite3"),
                    Observation("obs-browser", "actor", "private browser statement", "mem-1", .7),
                    "fast_tool", project_id=project, actor_id="system")
                return

    seeder = threading.Thread(target=seed_a2cm_review, daemon=True)
    seeder.start()
    try:
        result = subprocess.run(["node", "tests/e2e/console_web.cjs"], cwd=ROOT, capture_output=True,
            text=True, timeout=120, env={**os.environ,
                "MRLC_UI_TEST_URL": f"http://127.0.0.1:{server.server_port}",
                "MRLC_UI_TEST_TOKEN": "browser-test-key"})
        assert result.returncode == 0, result.stdout + result.stderr
        from infra.a2cm_plugin import A2CMPlugin
        stored = A2CMPlugin(tmp_path / "browser.sqlite3")._candidates["cand_obs-browser"]
        assert (stored.status, stored.uncertainty) == ("PROMOTED", ("single source",))
        # The browser later creates a second (mobile) project; assert on the seeded one.
        project = seeded["project"]
        final = server.model.snapshot((project,), project)
        assert [row["state"] for row in final["delegate_runs"]] == ["ACCEPTED"]
        assert (server.commands.delegate.repository(project) / "hello.py").exists()
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
        thread.join()


def test_chat_row_model_keeps_user_rows_distinct(tmp_path):
    """A persisted user message carries the requester identity, not the literal "user".

    The web row model must classify it as a user row: a classifier that denies on actor_id
    alone reads every human message as a role reply and collapses the whole turn. This drives
    the real snapshot through the real row model (app.js + timeline.js) in node.
    """
    from infra.conversation_store import ConversationStore
    from infra.sessions import Session

    database = tmp_path / "chat.sqlite3"
    server = create_server("127.0.0.1", 0, database, {
        "chat-key": {"actor_id": "local-owner", "projects": ["*"], "authority": []}})
    project = server.model.infra.create_project("Chat", actor_id="local-owner").project_id
    with server.model.connect() as conn:
        server.model.infra.sessions.create_in_connection(
            conn, Session("ses-pm", project, "dev", "dev.pm"))
        now = time.time()
        ConversationStore.open_turn(conn, turn_id="turn-1", project_id=project,
                                    message_id="msg-u", requester_id="local-owner", routing={}, now=now)
        # The requester row: real actor id, no reply, no role. It must never look like a role.
        ConversationStore.add_message(conn, "msg-u", project, "local-owner", "请梳理重点", "",
                                      "", "", None, "职责匹配", turn_id="turn-1", state="COMPLETED")
        ConversationStore.add_message(conn, "msg-s", project, "system", "已分派给 @dev.pm",
                                      "", "", "", None, "职责匹配", turn_id="turn-1", actor_type="system")
        ConversationStore.add_message(conn, "msg-r", project, "dev.pm", "", "dev.pm",
                                      "ses-pm", "", None, "职责匹配", turn_id="turn-1",
                                      state="COMPLETED", actor_type="role")
        ConversationStore.finish(conn, "msg-r", "COMPLETED", reply="先收敛动力学约化定理。")
    snapshot = server.model.snapshot(("*",), project)
    (tmp_path / "snapshot.json").write_text(json.dumps(snapshot))
    result = subprocess.run(["node", "tests/e2e/consoleRows.cjs", str(tmp_path / "snapshot.json")],
                            cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    rows = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    kinds = [row["kind"] for row in rows]
    assert kinds.count("user") == 1, kinds
    assert kinds.count("role") == 1, kinds
    user = next(row for row in rows if row["kind"] == "user")
    assert user["content"] == "请梳理重点"
    role = next(row for row in rows if row["kind"] == "role")
    assert role["role_id"] == "dev.pm" and role["reply"] == "先收敛动力学约化定理。"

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
        # Tab to the Roles section and confirm the project role background is rendered. The
        # number of Tab presses is derived from the real section list so this test cannot drift
        # out of sync with ui/console/tui.py.
        from ui.console.tui import SECTIONS
        before_roles = [key for key, _ in SECTIONS].index("roles")
        for _ in range(before_roles):
            os.write(master, b"\t")
        transcript += read_pty(master, .4)
        os.write(master, b"\n")
        transcript += read_pty(master, .3)
        os.write(master, b"\x1b")
        transcript += read_pty(master, .2)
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


def test_real_pty_primary_review_promotes_candidate(tmp_path):
    from infra.a2cm_plugin import A2CMPlugin, Observation
    from infra.sessions import Session

    database = tmp_path / "review.sqlite3"
    server = create_server("127.0.0.1", 0, database, {
        "pty-review-key": {"actor_id": "pty-owner", "projects": ["*"], "authority": ["belief.review"],
                           "sessions": ["ses-primary"]}})
    project = server.model.infra.create_project("Review", actor_id="pty-owner").project_id
    candidate = server.model.infra.observe_a2cm(
        A2CMPlugin(database), Observation("obs-pty", "actor", "private statement", "mem-1", 0.8),
        "fast_tool", project_id=project, actor_id="system")
    with server.model.connect() as conn:
        server.model.infra.sessions.create_in_connection(conn, Session("ses-primary", project, "a2cm", "a2cm.primary"))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 120, 0, 0))
    process = subprocess.Popen(["python3", "-m", "ui.console.tui", "--url", f"http://127.0.0.1:{server.server_port}"],
        cwd=ROOT, stdin=slave, stdout=slave, stderr=slave,
        env={**os.environ, "TERM": "xterm-256color", "NO_COLOR": "1", "MRLC_UI_TOKEN": "pty-review-key"})
    transcript = b""
    try:
        transcript += read_pty(master, .7)
        os.write(master, b"\n")
        transcript += read_pty(master, .6)
        for _ in range(9):
            os.write(master, b"\x1b[Z")
            transcript += read_pty(master, .15)
        transcript += read_pty(master, .4)
        for text in (b"a", b"PROMOTE\n", b"a2cm.policy.v1\n", b"one contrary episode;another\n", b"-\n",
                     "证据一致\n".encode()):
            os.write(master, text)
            transcript += read_pty(master, .4)
        os.write(master, b"q")
        transcript += read_pty(master, .3)
        assert process.wait(timeout=5) == 0
        stored = A2CMPlugin(database)._candidates[candidate.candidate_id]
        assert (stored.status, stored.counterevidence, stored.uncertainty) == (
            "PROMOTED", ("one contrary episode", "another"), ())
        assert b"private statement" not in transcript and b"pty-review-key" not in transcript
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        os.close(master)
        os.close(slave)
        server.shutdown()
        server.server_close()
        thread.join()


def _fake_codex(path):
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import json, pathlib, sys\n"
        "args = sys.argv\n"
        "pathlib.Path('hello.py').write_text(\"def greet(name):\\n    return 'Hello, ' + name\\n\")\n"
        "claimed = [line[2:] for line in args[-1].splitlines() if line.startswith('- ')]\n"
        "pathlib.Path(args[args.index('-o') + 1]).write_text(json.dumps({'summary': 'greet added', "
        "'tests': [{'command': c, 'passed': True, 'output': ''} for c in claimed]}))\n"
        "print(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 9, 'output_tokens': 3}}))\n")
    path.chmod(0o755)
    return path


def test_real_pty_frontier_delegate_and_parent_review(tmp_path, monkeypatch):
    from adapters.codex.adapter import CodexAdapter
    from infra.sessions import Session
    from infra.tasks import Task

    monkeypatch.setenv("MRLC_FRONTIER_ALLOW_DELEGATION", "true")
    monkeypatch.setenv("MRLC_DELEGATE_PERMISSION", "danger-full-access")
    database = tmp_path / "delegate.sqlite3"
    server = create_server("127.0.0.1", 0, database, {
        "pty-delegate-key": {"actor_id": "pty-owner", "projects": ["*"],
                             "authority": ["frontier.delegate", "delegation.review"], "sessions": ["ses-owner"]}})
    server.commands.delegate.adapter = CodexAdapter(_fake_codex(tmp_path / "codex"))
    project = server.model.infra.create_project("Delegate", actor_id="pty-owner").project_id
    with server.model.connect() as conn:
        server.model.infra.sessions.create_in_connection(conn, Session("ses-owner", project, "dev", "dev.engineer"))
        server.model.infra.tasks.create_in_connection(conn, Task("tsk-parent", project, "Parent", "CREATED"))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 120, 0, 0))
    process = subprocess.Popen(["python3", "-m", "ui.console.tui", "--url", f"http://127.0.0.1:{server.server_port}"],
        cwd=ROOT, stdin=slave, stdout=slave, stderr=slave,
        env={**os.environ, "TERM": "xterm-256color", "NO_COLOR": "1", "MRLC_UI_TOKEN": "pty-delegate-key"})
    transcript = b""

    def snapshot():
        return server.model.snapshot((project,), project)
    try:
        transcript += read_pty(master, .7)
        os.write(master, b"\n")
        transcript += read_pty(master, .6)
        for _ in range(11):
            os.write(master, b"\x1b[Z")
            transcript += read_pty(master, .15)
        os.write(master, b"d")
        transcript += read_pty(master, .5)
        for text in (b"implementation\n", b"Create hello.py\n",
                     b"python3 -c 'import hello; assert hello.greet(\"A\") == \"Hello, A\"'\n",
                     b"ses-owner\n", b"300\n", b"delegate it\n", b"tsk-parent\n"):
            os.write(master, text)
            transcript += read_pty(master, .4)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not any(
                row["state"] == "WAIT_OWNER_REVIEW" for row in snapshot()["delegate_runs"]):
            transcript += read_pty(master, .3)
        assert [row["state"] for row in snapshot()["delegate_runs"]] == ["WAIT_OWNER_REVIEW"], [(r["error"], r["acceptance_commands_json"]) for r in snapshot()["delegate_runs"]]
        os.write(master, b"r")
        transcript += read_pty(master, .5)
        os.write(master, b"\x1b[Z")
        transcript += read_pty(master, .4)
        for text in (b"a", b"ACCEPT\n", b"diff and tests verified\n"):
            os.write(master, text)
            transcript += read_pty(master, .5)
        os.write(master, b"q")
        transcript += read_pty(master, .3)
        assert process.wait(timeout=5) == 0
        final = snapshot()
        assert final["delegations"][0]["state"] == "ACCEPTED"
        assert final["delegate_runs"][0]["merge_sha"]
        assert (server.commands.delegate.repository(project) / "hello.py").exists()
        assert b"pty-delegate-key" not in transcript
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        os.close(master)
        os.close(slave)
        server.shutdown()
        server.server_close()
        thread.join()


def test_real_pty_cancel_running_child(tmp_path, monkeypatch):
    from adapters.codex.adapter import CodexAdapter
    from infra.sessions import Session
    from infra.tasks import Task

    monkeypatch.setenv("MRLC_FRONTIER_ALLOW_DELEGATION", "true")
    monkeypatch.setenv("MRLC_DELEGATE_PERMISSION", "danger-full-access")
    slow = tmp_path / "slow-codex"
    slow.write_text("#!/usr/bin/env python3\nimport json, time\n"
                    "print(json.dumps({'type': 'thread.started', 'thread_id': 'slow'}), flush=True)\ntime.sleep(60)\n")
    slow.chmod(0o755)
    database = tmp_path / "cancel.sqlite3"
    server = create_server("127.0.0.1", 0, database, {
        "pty-cancel-key": {"actor_id": "pty-owner", "projects": ["*"],
                           "authority": ["frontier.delegate", "task.cancel"], "sessions": ["ses-owner"]}})
    server.commands.delegate.adapter = CodexAdapter(slow)
    project = server.model.infra.create_project("Cancel", actor_id="pty-owner").project_id
    with server.model.connect() as conn:
        server.model.infra.sessions.create_in_connection(conn, Session("ses-owner", project, "dev", "dev.engineer"))
        server.model.infra.tasks.create_in_connection(conn, Task("tsk-parent", project, "Parent", "CREATED"))
    revision = server.model.snapshot((project,), project)["revision"]
    identity = server.identities["pty-cancel-key"]
    grant = server.commands.operations.challenge(identity, {"project_id": project, "kind": "frontier_delegate",
                                                            "target": "tsk-parent", "expected_revision": revision})
    server.commands.execute(identity, {"operation_id": "seed", "kind": "frontier_delegate", "project_id": project,
        "expected_revision": revision, "parameters": {"capability": "impl", "objective": "slow work",
            "acceptance_commands": ["true"], "owner_session_id": "ses-owner", "budget": 10, "target": "tsk-parent",
            "authorization_ref": grant["authorization_ref"], "confirmation": "tsk-parent", "rationale": "seed"}})

    def runs():
        return server.model.snapshot((project,), project)["delegate_runs"]
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and not runs()[0]["worker_handle"]:
        time.sleep(.2)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 120, 0, 0))
    process = subprocess.Popen(["python3", "-m", "ui.console.tui", "--url", f"http://127.0.0.1:{server.server_port}"],
        cwd=ROOT, stdin=slave, stdout=slave, stderr=slave,
        env={**os.environ, "TERM": "xterm-256color", "NO_COLOR": "1", "MRLC_UI_TOKEN": "pty-cancel-key"})
    transcript = b""
    try:
        transcript += read_pty(master, .7)
        os.write(master, b"\n")
        transcript += read_pty(master, .6)
        for _ in range(10):
            os.write(master, b"\x1b[Z")
            transcript += read_pty(master, .15)
        for text in (b"c", b"stop it\n"):
            os.write(master, text)
            transcript += read_pty(master, .5)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and runs()[0]["state"] != "CANCELLED":
            transcript += read_pty(master, .3)
        os.write(master, b"q")
        transcript += read_pty(master, .3)
        assert process.wait(timeout=5) == 0
        assert runs()[0]["state"] == "CANCELLED", runs()[0]["state"]
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        os.close(master)
        os.close(slave)
        server.shutdown()
        server.server_close()
        thread.join()


def test_tui_covers_web_sections():
    """UI-029b: the TUI must expose every capability the Web does, under some section key."""

    import re

    from ui.console.tui import SECTIONS

    web = (ROOT / "ui/console/web/app.js").read_text()
    start = web.index("const sections = [")
    web_keys = set(re.findall(r'\["([a-z_]+)"', web[start:web.index("];", start)]))
    tui_keys = {key for key, _ in SECTIONS}
    # The terminal uses flatter names, so map the aliases before comparing.
    aliases = {"conversation": "messages", "overview": "overview", "decisions": "decisions"}
    missing = {aliases.get(key, key) for key in web_keys} - tui_keys
    assert missing == set(), f"TUI is missing Web sections: {sorted(missing)}"
