from __future__ import annotations

import json
import sqlite3
import threading
import time

import pytest

from infra.console_commands import Conflict, ConsoleCommands
from infra.console_projection import ConsoleModel
from ui.console.server import create_server


@pytest.fixture
def operations(tmp_path):
    server = create_server("127.0.0.1", 0, tmp_path / "infra.sqlite3", {})
    project = server.model.infra.create_project("Operations", actor_id="owner")
    identity = {"actor_id": "owner", "projects": ["*"], "authority": [
        "infra.backup", "infra.restore", "audit.export", "evidence.export"]}
    yield server, project.project_id, identity
    server.server_close()


def prepare(server, project, identity, kind="create_backup", target="infra", op="backup-1"):
    snapshot = server.model.snapshot(tuple(identity["projects"]), project)
    grant = server.commands.operations.challenge(identity, {"kind": kind, "target": target,
        "project_id": project, "expected_revision": snapshot["revision"]})
    return {"kind": kind, "operation_id": op, "project_id": project,
        "expected_revision": snapshot["revision"], "parameters": {
            "authorization_ref": grant["authorization_ref"], "target": target,
            "confirmation": target, "rationale": "Local acceptance drill"}}


def wait_job(server, identity, operation):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        receipt = server.commands.receipt(identity, operation)
        if receipt["status"] not in {"QUEUED", "RUNNING"}:
            return receipt
        time.sleep(.05)
    raise AssertionError("operation did not finish")


def test_backup_restore_new_instance_and_receipt_replay(operations):
    server, project, identity = operations
    command = prepare(server, project, identity)
    receipt = server.commands.execute(identity, command)
    assert receipt["status"] == "QUEUED" and receipt["event_id"]
    backup = wait_job(server, identity, "backup-1")
    assert backup["status"] == "SUCCEEDED"
    assert server.commands.execute(identity, command) == backup
    restore = prepare(server, project, identity, "restore_drill", backup["result"]["job_id"], "restore-1")
    server.commands.execute(identity, restore)
    restored = wait_job(server, identity, "restore-1")
    assert restored["status"] == "SUCCEEDED"
    assert restored["result"]["active_database_unchanged"] is True
    root = server.commands.operations.root
    db = root / restored["result"]["job_id"] / "databases" / "infra.sqlite"
    with sqlite3.connect(db) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT name FROM projects WHERE project_id=?", (project,)).fetchone()[0] == "Operations"
    assert server.model.snapshot(("*",), project)["project"]["name"] == "Operations"
    assert root.stat().st_mode & 0o777 == 0o700


def test_forged_expired_reused_and_cross_actor_grants_denied(operations):
    server, project, identity = operations
    command = prepare(server, project, identity)
    original = command["parameters"]["authorization_ref"]
    command["parameters"]["authorization_ref"] = "I approve"
    with pytest.raises(PermissionError):
        server.commands.execute(identity, command)
    # Denial audit changes the snapshot: authorizations cannot silently survive a CAS conflict.
    with pytest.raises(Conflict):
        server.commands.execute(identity, {**command, "parameters": {**command["parameters"], "authorization_ref": original}})
    command = prepare(server, project, identity, op="other-actor")
    with pytest.raises(PermissionError):
        server.commands.execute({**identity, "actor_id": "other"}, command)
    command = prepare(server, project, identity, op="expired")
    with server.model.connect() as conn:
        conn.execute("UPDATE console_grants SET expires_at=0")
    with pytest.raises(PermissionError):
        server.commands.execute(identity, command)
    assert server.commands.audit.list(project)[-1].risk == 3


def test_project_identity_cannot_backup_other_projects(operations):
    server, project, identity = operations
    scoped = {**identity, "projects": [project]}
    with pytest.raises(PermissionError, match="whole-workspace"):
        prepare(server, project, scoped)


def test_exports_are_scoped_redacted_and_not_copied_to_events(operations):
    server, project, identity = operations
    server.model.infra.create_project("Other private project", actor_id="owner")
    snapshot = server.model.snapshot((project,), project)
    scoped = {**identity, "projects": [project]}
    result = server.commands.execute(scoped, {"kind": "export_evidence", "operation_id": "export-1",
        "project_id": project, "expected_revision": snapshot["revision"], "parameters": {"rationale": "Review"}})
    assert len(result["result"]["snapshot"]["projects"]) == 1
    event = server.model.infra.events.read(project)[-1]
    assert "snapshot" not in event.payload
    assert result["audit_ref"]


def test_interrupted_filesystem_job_stays_unknown(operations):
    server, project, identity = operations
    server.commands.operations.close()
    command = prepare(server, project, identity)
    server.commands.execute(identity, command)
    with server.model.connect() as conn:
        conn.execute("UPDATE console_jobs SET state='RUNNING'")
    server.commands.operations.stop.clear()
    server.commands.operations.start()
    receipt = wait_job(server, identity, "backup-1")
    assert receipt["status"] == "UNKNOWN"
    assert not (server.commands.operations.root / receipt["result"]["job_id"]).exists()
