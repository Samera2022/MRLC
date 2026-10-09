from __future__ import annotations

import sqlite3

import pytest

from infra.console_projection import ConsoleModel
from infra.frontier import FrontierPolicy, FrontierService
from infra.runtime import DelegationSpec, Profile, RoleDefinition, Runtime
from infra.scheduler import Scheduler, SessionMeta
from infra.sessions import SessionSpec


DOMAIN_TABLES = ("runtime_delegations", "frontier_requests", "a2cm_candidates", "artifacts",
                 "memories", "permission_audit", "gateway_invocations", "console_jobs",
                 "conversation_messages", "conversation_members")


@pytest.fixture
def seeded(tmp_path):
    database = tmp_path / "infra.sqlite3"
    model = ConsoleModel(database)
    project = model.infra.create_project("Domains", actor_id="owner").project_id
    # Frontier and Runtime own their tables; touch them so the schema exists.
    FrontierService(FrontierPolicy(allow_delegation=True, budget=1000), database_path=database)
    Runtime(Profile("test", {"owner": RoleDefinition("owner", frozenset(), frozenset({"delegate"}))}),
            database_path=database)
    Scheduler(database_path=database).enqueue(SessionMeta("sess-owner", project, 0))
    return model, project, database


def create_delegation(database, project, relation_id, state):
    with sqlite3.connect(database) as conn:
        conn.execute(
            "INSERT INTO runtime_delegations(relation_id,project_id,parent_task_id,owner_session_id,"
            "executor_session_id,relation_type,return_contract,state,result) VALUES(?,?,?,?,?,?,?,?,?)",
            (relation_id, project, "task-1", "sess-owner", "sess-child", "DELEGATE",
             "contract-text", state, "contract-text satisfied"))


def test_domain_rows_appear_in_project_snapshot(seeded):
    model, project, database = seeded
    create_delegation(database, project, "rel-1", "WAIT_OWNER_REVIEW")
    snapshot = model.snapshot((project,), project)
    assert snapshot["capabilities"]["delegations"]["available"] is True
    assert [row["relation_id"] for row in snapshot["delegations"]] == ["rel-1"]
    assert snapshot["delegations"][0]["state"] == "WAIT_OWNER_REVIEW"


def test_snapshot_reports_persisted_capacity_without_domain_services(seeded):
    model, project, _ = seeded
    snapshot = model.snapshot((project,), project)
    assert snapshot["scheduler"]["status"] == "AVAILABLE"
    assert snapshot["scheduler"]["capacity"] == 2
    assert snapshot["scheduler"]["reason"] is None


def test_capacity_is_honest_before_any_scheduler_persistence(tmp_path):
    model = ConsoleModel(tmp_path / "bare.sqlite3")
    project = model.infra.create_project("Bare", actor_id="owner").project_id
    snapshot = model.snapshot((project,), project)
    assert snapshot["scheduler"]["status"] == "UNKNOWN"
    assert snapshot["scheduler"]["capacity"] is None
    assert snapshot["scheduler"]["global_active"] is None


def test_project_scoped_domains_read_empty_not_unavailable(tmp_path):
    model = ConsoleModel(tmp_path / "fresh.sqlite3")
    project = model.infra.create_project("Fresh", actor_id="owner").project_id
    snapshot = model.snapshot((project,), project)
    for key in ("delegations", "frontier", "artifacts", "memory", "usage"):
        assert snapshot["capabilities"][key]["available"] is True, key
        assert snapshot[key] == [], key
        assert snapshot["capabilities"][key]["total"] == 0, key


def test_a2cm_candidates_stay_unavailable_until_project_scoped(tmp_path):
    # ISS-0146: a2cm_candidates has no project_id column, so the console must not
    # present another project's cognitive candidates as this project's data.
    model = ConsoleModel(tmp_path / "a2cm.sqlite3")
    project = model.infra.create_project("A2CM", actor_id="owner").project_id
    snapshot = model.snapshot((project,), project)
    assert snapshot["capabilities"]["candidates"]["available"] is False
    assert "项目隔离" in snapshot["capabilities"]["candidates"]["reason"]


def test_delegations_do_not_leak_across_projects(seeded):
    model, project, database = seeded
    other = model.infra.create_project("Other", actor_id="owner").project_id
    create_delegation(database, other, "rel-other", "ACCEPTED")
    create_delegation(database, project, "rel-mine", "ACCEPTED")
    snapshot = model.snapshot((project,), project)
    assert [row["relation_id"] for row in snapshot["delegations"]] == ["rel-mine"]


def test_frontier_rows_are_project_scoped(seeded):
    model, project, database = seeded
    with sqlite3.connect(database) as conn:
        conn.execute(
            "INSERT INTO frontier_requests(request_id,project_id,mode,owner_session_id,"
            "task_owner_session_id,child_session_id,advice,return_contract,review_state,budget_used)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("req-1", project, "CONSULT", "sess-owner", "sess-owner", None,
             "advice", None, "PENDING", 120))
    snapshot = model.snapshot((project,), project)
    assert snapshot["capabilities"]["frontier"]["available"] is True
    assert snapshot["frontier"][0]["request_id"] == "req-1"
    assert snapshot["frontier"][0]["budget_used"] == 120
