from __future__ import annotations

import sqlite3

import pytest

from infra.console_projection import ConsoleModel
from infra.console_commands import Conflict, ConsoleCommands
from infra.frontier import FrontierMode, FrontierPolicy, FrontierService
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


def test_a2cm_candidates_stay_unavailable_until_plugin_initialized(tmp_path):
    model = ConsoleModel(tmp_path / "a2cm.sqlite3")
    project = model.infra.create_project("A2CM", actor_id="owner").project_id
    snapshot = model.snapshot((project,), project)
    assert snapshot["capabilities"]["candidates"]["available"] is False


def test_a2cm_candidates_are_project_scoped_and_private(tmp_path):
    from infra.a2cm_plugin import A2CMPlugin, Observation

    database = tmp_path / "a2cm.sqlite3"
    model = ConsoleModel(database)
    project = model.infra.create_project("A2CM", actor_id="owner").project_id
    other = model.infra.create_project("Other", actor_id="owner").project_id
    A2CMPlugin(database)
    with sqlite3.connect(database) as conn:
        conn.execute("INSERT INTO a2cm_candidates(candidate_id,actor_id,statement,evidence_refs_json,"
                     "confidence,status) VALUES('cand_legacy','actor','legacy','[\"e\"]',0.5,'CANDIDATE')")
    plugin = A2CMPlugin(database)
    mine = model.infra.observe_a2cm(plugin, Observation("obs-mine", "actor", "likes tea", "mem-1", 0.8),
                                    "fast_tool", project_id=project, actor_id="system")
    theirs = model.infra.observe_a2cm(plugin, Observation("obs-theirs", "actor", "secret", "mem-2", 0.7),
                                      "fast_tool", project_id=other, actor_id="system")
    snapshot = model.snapshot((project,), project)
    assert snapshot["capabilities"]["candidates"]["available"] is True
    assert [row["candidate_id"] for row in snapshot["candidates"]] == [mine.candidate_id]
    assert snapshot["candidates"][0]["statement"] == "[PRIVATE]"
    assert snapshot["candidates"][0]["evidence_refs_json"] == "[PRIVATE]"
    with pytest.raises(PermissionError):
        model.infra.promote_belief(plugin, theirs.candidate_id, project_id=project, actor_id="primary")
    with pytest.raises(PermissionError):
        model.infra.promote_belief(plugin, "cand_legacy", project_id=project, actor_id="primary")
    promoted = model.infra.promote_belief(plugin, mine.candidate_id, project_id=project, actor_id="primary")
    assert promoted.project_id == project
    assert A2CMPlugin(database)._candidates[mine.candidate_id].status == "PROMOTED"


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


def test_capabilities_report_does_not_move_the_revision(tmp_path):
    model = ConsoleModel(tmp_path / "cas.sqlite3")
    project = model.infra.create_project("CAS", actor_id="owner").project_id
    plain = model.snapshot((project,), project)
    with_report = model.snapshot((project,), project,
                                 capabilities={"frontier_consult": {"available": True, "risk": "R2"}})
    assert plain["revision"] == with_report["revision"]
    assert with_report["command_capabilities"]["frontier_consult"]["available"] is True
    assert plain["command_capabilities"]["frontier_consult"]["available"] is False


def test_frontier_consult_requires_bound_advisor(tmp_path):
    model = ConsoleModel(tmp_path / "frontier.sqlite3")
    project = model.infra.create_project("Frontier", actor_id="owner").project_id
    commands = ConsoleCommands(model)
    commands.frontier._advisor = None
    identity = {"actor_id": "owner", "projects": [project], "authority": ["frontier.consult"],
                "sessions": ["ses-owner"]}
    revision = model.snapshot((project,), project)["revision"]
    with pytest.raises(Conflict, match="advisor is not bound"):
        commands.execute(identity, {"operation_id": "f-1", "kind": "frontier_consult", "project_id": project,
                                    "expected_revision": revision,
                                    "parameters": {"capability": "research", "parent_task_id": "tsk-1",
                                                   "owner_session_id": "ses-owner", "budget": 5}})
    assert model.snapshot((project,), project)["frontier"] == []


def test_frontier_consult_executes_and_persists_advice(tmp_path):
    model = ConsoleModel(tmp_path / "frontier-ok.sqlite3")
    project = model.infra.create_project("FrontierOK", actor_id="owner").project_id
    commands = ConsoleCommands(model)
    commands.frontier._advisor = lambda request: f"real advice for {request.capability}"
    identity = {"actor_id": "owner", "projects": [project], "authority": ["frontier.consult"],
                "sessions": ["ses-owner"]}
    revision = model.snapshot((project,), project)["revision"]
    receipt = commands.execute(identity, {"operation_id": "f-2", "kind": "frontier_consult",
                                         "project_id": project, "expected_revision": revision,
                                         "parameters": {"capability": "research", "parent_task_id": "tsk-1",
                                                        "owner_session_id": "ses-owner", "budget": 5}})
    assert receipt["status"] == "COMMITTED"
    assert receipt["result"]["advice"] == "real advice for research"
    assert receipt["result"]["child_session_id"] is None
    rows = model.snapshot((project,), project)["frontier"]
    assert [row["review_state"] for row in rows] == ["ADVICE_RETURNED"]
    assert [row["mode"] for row in rows] == ["CONSULT"]


def test_frontier_consult_authority_and_session_binding(tmp_path):
    model = ConsoleModel(tmp_path / "frontier-auth.sqlite3")
    project = model.infra.create_project("FrontierAuth", actor_id="owner").project_id
    commands = ConsoleCommands(model)
    commands.frontier._advisor = lambda request: "advice"
    def attempt(authority, sessions, budget=5, operation="f-auth"):
        revision = model.snapshot((project,), project)["revision"]
        return commands.execute({"actor_id": "owner", "projects": [project], "authority": authority,
                                 "sessions": sessions},
                                {"operation_id": operation, "kind": "frontier_consult", "project_id": project,
                                 "expected_revision": revision,
                                 "parameters": {"capability": "research", "parent_task_id": "tsk-1",
                                                "owner_session_id": "ses-owner", "budget": budget}})
    with pytest.raises(PermissionError):
        attempt([], ["ses-owner"])
    with pytest.raises(PermissionError, match="not bound to the owner session"):
        attempt(["frontier.consult"], ["ses-stranger"])
    with pytest.raises(ValueError, match="budget"):
        attempt(["frontier.consult"], ["ses-owner"], budget=0)
    with pytest.raises(ValueError, match="budget"):
        attempt(["frontier.consult"], ["ses-owner"], budget=10_000)
    assert model.snapshot((project,), project)["frontier"] == []


def test_frontier_consult_records_gateway_usage_ledger(tmp_path):
    model = ConsoleModel(tmp_path / "usage.sqlite3")
    project = model.infra.create_project("Usage", actor_id="owner").project_id
    commands = ConsoleCommands(model)

    from gateway.ccr.providers.openai_compatible import ProviderResponse
    from infra.model_gateway import ModelGateway
    from runtime.frontier_advisor import FrontierAdvisor

    ledger = ModelGateway({}, database_path=model.database_path)

    class Provider:
        def invoke(self, request):
            return ProviderResponse(request.invocation_id, "prov-1", "router-managed",
                                    "advice", None, "stop", 120, 340, 460)

    advisor = FrontierAdvisor(provider=Provider(), gateway=ledger)
    commands.frontier._advisor = advisor
    identity = {"actor_id": "owner", "projects": [project], "authority": ["frontier.consult"],
                "sessions": ["ses-owner"]}
    receipt = commands.execute(identity, {
        "operation_id": "f-usage", "kind": "frontier_consult", "project_id": project,
        "expected_revision": model.snapshot((project,), project)["revision"],
        "parameters": {"capability": "research", "parent_task_id": "tsk-1",
                       "owner_session_id": "ses-owner", "budget": 500}})
    assert receipt["result"]["advice"] == "advice"
    rows = model.snapshot((project,), project)["usage"]
    assert [(row["mode"], row["status"], row["usage_input"], row["usage_output"]) for row in rows] == [
        ("CONSULT", "COMPLETED", 120, 340)]
    assert rows[0]["project_id"] == project


def test_frontier_consult_without_gateway_ledger_is_refused(tmp_path):
    from runtime.frontier_advisor import FrontierAdvisor
    from infra.frontier import FrontierAdvisorUnavailable, FrontierRequest

    advisor = FrontierAdvisor(provider=object(), gateway=None)
    assert advisor.gateway is None
    request = FrontierRequest("prj", "tsk", "ses", "research", FrontierMode.CONSULT, 1)
    with pytest.raises(FrontierAdvisorUnavailable, match="requires the model gateway ledger"):
        advisor.consult(request)


def test_failed_frontier_consult_leaves_unknown_ledger_entry(tmp_path):
    model = ConsoleModel(tmp_path / "unknown.sqlite3")
    project = model.infra.create_project("Unknown", actor_id="owner").project_id
    commands = ConsoleCommands(model)

    from infra.frontier import FrontierAdvisorUnavailable
    from infra.model_gateway import ModelGateway
    from runtime.frontier_advisor import FrontierAdvisor

    class Provider:
        def invoke(self, request):
            raise TimeoutError("gateway timed out")

    commands.frontier._advisor = FrontierAdvisor(
        provider=Provider(), gateway=ModelGateway({}, database_path=model.database_path))
    identity = {"actor_id": "owner", "projects": [project], "authority": ["frontier.consult"],
                "sessions": ["ses-owner"]}
    with pytest.raises(FrontierAdvisorUnavailable):
        commands.execute(identity, {
            "operation_id": "f-fail", "kind": "frontier_consult", "project_id": project,
            "expected_revision": model.snapshot((project,), project)["revision"],
            "parameters": {"capability": "research", "parent_task_id": "tsk-1",
                           "owner_session_id": "ses-owner", "budget": 500}})
    snapshot = model.snapshot((project,), project)
    assert [(row["mode"], row["status"]) for row in snapshot["usage"]] == [("CONSULT", "UNKNOWN")]
    assert snapshot["frontier"] == []


def _review_workspace(tmp_path):
    from infra.a2cm_plugin import A2CMPlugin, Observation
    from infra.sessions import Session

    database = tmp_path / "review.sqlite3"
    model = ConsoleModel(database)
    commands = ConsoleCommands(model)
    project = model.infra.create_project("Review", actor_id="owner").project_id
    plugin = A2CMPlugin(database)
    candidate = model.infra.observe_a2cm(plugin, Observation("obs-r", "actor", "likes tea", "mem-1", 0.8),
                                         "fast_tool", project_id=project, actor_id="system")
    with model.connect() as conn:
        model.infra.sessions.create_in_connection(conn, Session("ses-primary", project, "a2cm", "a2cm.primary"))
        model.infra.sessions.create_in_connection(conn, Session("ses-dev", project, "dev", "dev.pm"))
    identity = {"actor_id": "owner", "projects": [project], "authority": ["belief.review"],
                "sessions": ["ses-primary", "ses-dev"]}
    return model, commands, project, candidate.candidate_id, identity


def _review(model, commands, project, identity, candidate_id, operation, *, decision="PROMOTE",
            primary="ses-primary"):
    return commands.execute(identity, {
        "operation_id": operation, "kind": "review_candidate", "project_id": project,
        "expected_revision": model.snapshot(tuple(identity["projects"]), project)["revision"],
        "parameters": {"candidate_id": candidate_id, "decision": decision, "rationale": "consistent evidence",
                       "policy_version": "a2cm.policy.v1", "primary_session_id": primary,
                       "counterevidence": ["one contrary episode"], "uncertainty": []}})


def test_primary_review_promotes_candidate_with_audit_and_event(tmp_path):
    from infra.a2cm_plugin import A2CMPlugin

    model, commands, project, candidate_id, identity = _review_workspace(tmp_path)
    receipt = _review(model, commands, project, identity, candidate_id, "rev-1", decision="DEFER")
    assert receipt["result"]["status"] == "DEFERRED"
    receipt = _review(model, commands, project, identity, candidate_id, "rev-2")
    assert receipt["result"] == {**receipt["result"], "previous_status": "DEFERRED", "status": "PROMOTED",
                                 "reviewer": "primary", "counterevidence_count": 1}
    stored = A2CMPlugin(model.database_path)._candidates[candidate_id]
    assert (stored.status, stored.counterevidence, stored.policy_version) == (
        "PROMOTED", ("one contrary episode",), "a2cm.policy.v1")
    snapshot = model.snapshot((project,), project)
    assert snapshot["events"][-1]["event_type"] == "BELIEF_CANDIDATE_REVIEWED"
    assert "likes tea" not in str(snapshot)
    with pytest.raises(ValueError, match="not awaiting review"):
        _review(model, commands, project, identity, candidate_id, "rev-3")


def test_primary_review_requires_bound_primary_session(tmp_path):
    model, commands, project, candidate_id, identity = _review_workspace(tmp_path)
    with pytest.raises(PermissionError, match="A2CM Primary"):
        _review(model, commands, project, identity, candidate_id, "rev-dev", primary="ses-dev")
    with pytest.raises(PermissionError, match="not bound"):
        _review(model, commands, project, {**identity, "sessions": []}, candidate_id, "rev-unbound")
    with pytest.raises(PermissionError, match="missing console authority"):
        _review(model, commands, project, {**identity, "authority": []}, candidate_id, "rev-noauth")
    with pytest.raises(ValueError, match="PROMOTE, REJECT or DEFER"):
        _review(model, commands, project, identity, candidate_id, "rev-bad", decision="ACCEPT")
    other = model.infra.create_project("Other", actor_id="owner").project_id
    with pytest.raises(PermissionError):
        _review(model, commands, other, {**identity, "projects": [project, other]}, candidate_id, "rev-cross")
    assert model.snapshot((project,), project)["candidates"][0]["status"] == "CANDIDATE"
