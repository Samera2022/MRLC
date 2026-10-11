from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from ui.console.server import create_server


@pytest.fixture
def console(tmp_path):
    server = create_server("127.0.0.1", 0, tmp_path / "infra.sqlite3", {
        "test-key": {"actor_id": "owner", "projects": ["*"],
                     "authority": ["project.create", "task.create", "bank.decide"]},
        "reader-key": {"actor_id": "reader", "projects": [], "authority": []},
    })
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join()


def request(base, path, body=None, key="test-key", headers=None):
    req = urllib.request.Request(base + path, headers={
        **({"Authorization": f"Bearer {key}"} if key else {}),
        "Content-Type": "application/json", **(headers or {}),
    }, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.load(response), response.headers
    except urllib.error.HTTPError as error:
        return error.code, json.load(error), error.headers


def command(base, snapshot, kind, parameters, operation="op-1", key="test-key"):
    return request(base, "/api/commands", {
        "operation_id": operation, "expected_revision": snapshot["revision"],
        "project_id": snapshot.get("project_id"), "kind": kind, "parameters": parameters,
    }, key=key)


def test_auth_scope_cas_and_receipts(console):
    assert request(console, "/api/snapshot", key=None)[0] == 401
    snapshot = request(console, "/api/snapshot")[1]
    status, receipt, _ = command(console, snapshot, "create_project", {"name": "Atlas"})
    assert status == 201
    project = receipt["result"]["project_id"]
    assert command(console, snapshot, "create_project", {"name": "Atlas"})[1] == receipt
    assert command(console, snapshot, "create_project", {"name": "Other"})[0] == 409
    assert command(console, snapshot, "create_project", {"name": "Stale"}, "op-2")[0] == 409
    assert request(console, f"/api/snapshot?project_id={project}", key="reader-key")[0] == 403
    assert request(console, "/api/snapshot", key="reader-key")[1]["projects"] == []
    assert request(console, "/api/operations/op-1")[1] == receipt
    assert request(console, "/api/operations/op-1", key="reader-key")[0] == 404
    state = request(console, f"/api/snapshot?project_id={project}")[1]
    assert state["cursor"] == 1
    assert command(console, state, "create_task", {"title": "Ship"}, "task-1")[0] == 201
    assert request(console, f"/api/events?project_id={project}&after=99")[0] == 409


def test_cookie_csrf_and_logout(console):
    status, login, headers = request(console, "/api/login", {"token": "test-key"}, key=None)
    assert status == 200
    cookie = headers["Set-Cookie"].split(";")[0]
    assert "HttpOnly" in headers["Set-Cookie"] and "SameSite=Strict" in headers["Set-Cookie"]
    snapshot = request(console, "/api/snapshot", key=None, headers={"Cookie": cookie})[1]
    body = {"operation_id": "cookie-1", "expected_revision": snapshot["revision"],
            "kind": "create_project", "parameters": {"name": "Web"}}
    assert request(console, "/api/commands", body, key=None, headers={"Cookie": cookie})[0] == 403
    valid = {"Cookie": cookie, "Origin": console, "X-CSRF-Token": login["csrf"]}
    assert request(console, "/api/commands", body, key=None, headers=valid)[0] == 201
    assert request(console, "/api/logout", {}, key=None, headers=valid)[0] == 200
    assert request(console, "/api/snapshot", key=None, headers={"Cookie": cookie})[0] == 401


def test_reject_arbitrary_state_and_forged_actor(console):
    snapshot = request(console, "/api/snapshot")[1]
    assert command(console, snapshot, "transition_task", {"target_state": "COMPLETED"})[0] == 400
    assert command(console, snapshot, "create_project", {"name": " ", "actor_id": "root"})[0] == 400
    assert request(console, "/api/snapshot")[1]["projects"] == []


def test_event_pagination_is_project_scoped(console):
    snapshot = request(console, "/api/snapshot")[1]
    _, receipt, _ = command(console, snapshot, "create_project", {"name": "Paged"})
    project = receipt["project_id"]
    for index in range(3):
        snapshot = request(console, f"/api/snapshot?project_id={project}")[1]
        assert command(console, snapshot, "create_task", {"title": str(index)}, f"task-{index}")[0] == 201
    status, page, _ = request(console, f"/api/events?project_id={project}&limit=2")
    assert status == 200 and page["cursor"] == 2 and page["snapshot_cursor"] == 4
    assert page["has_more"] is True
    assert [e["sequence"] for e in page["events"]] == [1, 2]
    page = request(console, f"/api/events?project_id={project}&after=2&limit=2")[1]
    assert page["has_more"] is False and page["cursor"] == 4
    assert request(console, f"/api/events?project_id={project}", key="reader-key")[0] == 403
    assert request(console, f"/api/events?project_id={project}&limit=10000")[0] == 400


def test_priority_and_review_commands_require_authority(console):
    snapshot = request(console, "/api/snapshot")[1]
    assert command(console, snapshot, "change_priority", {"session_id": "missing", "priority": 10, "rationale": "Urgent"})[0] == 403
    assert command(console, snapshot, "review_delegation", {"relation_id": "missing", "decision": "ACCEPT", "rationale": "Reviewed"})[0] == 403


def test_command_unknown_parameters_are_rejected(console):
    snapshot = request(console, "/api/snapshot")[1]
    assert command(console, snapshot, "create_project", {"name": "Atlas", "actor_id": "root"})[0] == 400
    assert request(console, "/api/snapshot")[1]["projects"] == []


def test_snapshot_never_reads_artifact_blobs(tmp_path):
    from infra.artifacts import ArtifactStore
    from infra.console_projection import ConsoleModel
    model = ConsoleModel(tmp_path / "infra.sqlite3")
    project = model.infra.create_project("Private", actor_id="owner")
    artifact = ArtifactStore(tmp_path / "infra.sqlite3").put(
        project.project_id, "session", "text/plain", b"private-artifact-canary", sensitivity="private")
    snapshot = model.snapshot(("*",), project.project_id)
    assert snapshot["artifacts"][0]["artifact_id"] == artifact.artifact_id
    assert "content" not in snapshot["artifacts"][0]
    assert "private-artifact-canary" not in json.dumps(snapshot)


def test_transaction_rolls_back_business_event_audit_and_receipt(tmp_path, monkeypatch):
    from infra.console_commands import ConsoleCommands
    from infra.console_projection import ConsoleModel
    model = ConsoleModel(tmp_path / "infra.sqlite3")
    commands = ConsoleCommands(model)
    identity = {"actor_id": "owner", "projects": ["*"], "authority": ["project.create"]}
    def fail(*args):
        raise RuntimeError("crash before event persistence")
    monkeypatch.setattr(model.infra.events, "append_in_connection", fail)
    with pytest.raises(RuntimeError):
        commands.execute(identity, {"kind": "create_project", "operation_id": "crash",
            "project_id": None, "expected_revision": model.snapshot(("*",))["revision"],
            "parameters": {"name": "Must roll back"}})
    assert model.snapshot(("*",))["projects"] == []
    with model.connect() as conn:
        for table in ["events", "permission_audit", "console_operations"]:
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_priority_review_persist_atomically_and_cannot_impersonate_owner(tmp_path):
    from infra.console_commands import ConsoleCommands
    from infra.console_projection import ConsoleModel
    from infra.runtime import DelegationSpec, Profile, RoleDefinition, Runtime
    from infra.scheduler import Scheduler, SessionMeta
    from infra.sessions import SessionSpec
    model = ConsoleModel(tmp_path / "infra.sqlite3")
    project = model.infra.create_project("Workflow", actor_id="owner")
    owner = model.infra.create_session(SessionSpec(project.project_id, "dev", "owner"), actor_id="owner")
    executor = model.infra.create_session(SessionSpec(project.project_id, "dev", "executor"), actor_id="owner")
    scheduler = Scheduler(database_path=model.database_path)
    scheduler.enqueue(SessionMeta(owner.session_id, project.project_id, 1))
    runtime = Runtime(Profile("test", {"owner": RoleDefinition("owner", frozenset(), frozenset({"delegate"}))}),
                      model.database_path)
    relation = runtime.delegate(DelegationSpec(project.project_id, "task", owner.session_id,
        executor.session_id, "HARD_BLOCKING", "tests"))
    runtime.complete(relation.relation_id, "artifact and tests passed")
    commands = ConsoleCommands(model)
    identity = {"actor_id": "user", "projects": [project.project_id],
                "authority": ["task.prioritize", "delegation.review"], "sessions": [owner.session_id]}
    def execute(kind, parameters, operation):
        return commands.execute(identity, {"kind": kind, "operation_id": operation,
            "project_id": project.project_id, "expected_revision": model.snapshot(("*",), project.project_id)["revision"],
            "parameters": parameters})
    receipt = execute("change_priority", {"session_id": owner.session_id, "priority": 20, "rationale": "Urgent"}, "priority")
    assert receipt["status"] == "COMMITTED"
    assert Scheduler(database_path=model.database_path).get(owner.session_id).priority == 20
    identity["sessions"] = [executor.session_id]
    with pytest.raises(PermissionError):
        execute("review_delegation", {"relation_id": relation.relation_id, "decision": "ACCEPT", "rationale": "OK"}, "deny")
    identity["sessions"] = [owner.session_id]
    result = execute("review_delegation", {"relation_id": relation.relation_id, "decision": "REWORK", "rationale": "Improve"}, "review")
    assert result["result"]["state"] == "REWORK"
    snapshot = model.snapshot(("*",), project.project_id)
    assert [event["event_type"] for event in snapshot["events"]][-2:] == ["PRIORITY_CHANGED", "DELEGATION_REVIEWED"]
    assert len([row for row in snapshot["audit"] if row["result"] == "DENIED"]) == 1


def test_private_cognitive_events_stay_private_in_every_read(tmp_path):
    from infra.console_projection import ConsoleModel
    model = ConsoleModel(tmp_path / "infra.sqlite3")
    project = model.infra.create_project("Cognition", actor_id="user")
    model.infra.events.append(model.infra.event(project.project_id, "MEMORY_UPDATED",
        {"memory_id": "mem-1", "content": "personal-memory-canary"}, actor_id="user", idempotency_key="memory"))
    assert "personal-memory-canary" not in json.dumps(model.snapshot(("*",), project.project_id))
    assert "personal-memory-canary" not in json.dumps(model.events_page(("*",), project.project_id))


def test_snapshot_admin_reports_real_policy_and_worker(console):
    snapshot = request(console, "/api/snapshot")[1]
    policy = snapshot["admin"]["policy"]
    assert policy["frontier_budget_limit"] >= 1
    assert policy["frontier_allow_delegation"] is False  # deployment switch, not a default
    assert snapshot["admin"]["worker"] is None  # no executor without the delegation switch
    assert snapshot["command_capabilities"]["frontier_delegate"]["available"] is False


def test_admin_facts_do_not_move_the_cas_revision(tmp_path):
    from infra.console_commands import ConsoleCommands
    from infra.console_projection import ConsoleModel
    model = ConsoleModel(tmp_path / "cas.sqlite3")
    plain = model.snapshot(("*",))
    with_admin = model.snapshot(("*",), admin=ConsoleCommands(model).admin_status())
    assert plain["revision"] == with_admin["revision"]
    assert with_admin["admin"]["policy"]["frontier_budget_limit"] >= 1
