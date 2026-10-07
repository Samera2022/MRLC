from datetime import datetime, timezone

import pytest

from infra.artifacts import ArtifactStore
from infra.history import HistoryStore, HistoryEntry
from infra.mcp import McpRegistry, ToolDefinition
from infra.model_gateway import ModelGateway, ModelRequest
from infra.skills import SkillRegistry, SkillVersion
from infra.workers import WorkerEvent, is_workflow_event


def test_history_orders_messages_and_filters_session(tmp_path) -> None:
    history = HistoryStore(tmp_path / "infra.sqlite3")
    history.append(
        HistoryEntry("prj_one", "ses_one", "user", "second", datetime(2026, 1, 2, tzinfo=timezone.utc))
    )
    history.append(
        HistoryEntry("prj_one", "ses_one", "user", "first", datetime(2026, 1, 1, tzinfo=timezone.utc))
    )

    assert [entry.content for entry in history.query("prj_one", "ses_one")] == ["first", "second"]
    assert history.query("prj_two", "ses_one") == []


def test_mcp_resolution_enforces_role_and_project_acl(tmp_path) -> None:
    registry = McpRegistry(tmp_path / "infra.sqlite3")
    registry.register(ToolDefinition(
        "tool.search", "search", frozenset({"dev.engineer"}), frozenset({"prj_one"}),
        version="2.1.0", credential_ref="credential://search/main",
    ))

    resolved = registry.resolve("tool.search", "dev.engineer", "prj_one")
    assert resolved.name == "search"
    assert resolved.version == "2.1.0"
    assert resolved.credential_ref == "credential://search/main"
    with pytest.raises(PermissionError):
        registry.resolve("tool.search", "dev.pm", "prj_one")
    with pytest.raises(PermissionError):
        registry.resolve("tool.search", "dev.engineer", "prj_two")
    assert [entry.result for entry in registry.access_log("prj_one")] == ["ALLOWED", "DENIED"]
    with pytest.raises(ValueError, match="credential reference"):
        registry.register(ToolDefinition(
            "tool.bad", "bad", frozenset({"dev.engineer"}), frozenset({"prj_one"}),
            credential_ref="sk-live-secret",
        ))


def test_skill_resolution_chooses_latest_compatible_version(tmp_path) -> None:
    registry = SkillRegistry(tmp_path / "infra.sqlite3")
    registry.register(SkillVersion(
        "rust-debug", "1.0.0", frozenset({"debugging"}),
        allowed_roles=frozenset({"dev.engineer"}), allowed_projects=frozenset({"prj_one"}),
    ))
    registry.register(SkillVersion(
        "rust-debug", "1.2.0", frozenset({"debugging"}),
        allowed_roles=frozenset({"dev.engineer"}), allowed_projects=frozenset({"prj_one"}),
    ))

    assert registry.resolve("debugging", "dev.engineer", "prj_one").version == "1.2.0"
    with pytest.raises(PermissionError):
        registry.resolve("debugging", "dev.pm", "prj_one")


def test_artifacts_are_content_addressed(tmp_path) -> None:
    store = ArtifactStore(tmp_path / "infra.sqlite3")
    artifact = store.put(
        "prj_one", "ses_one", "text/plain", b"report", sensitivity="private"
    )
    duplicate = store.put(
        "prj_one", "ses_one", "text/plain", b"report", sensitivity="private"
    )

    assert duplicate.artifact_id == artifact.artifact_id
    assert artifact.sensitivity == "private"
    assert store.read_content("prj_one", artifact.artifact_id) == b"report"
    assert store.get_for_project("prj_one", artifact.artifact_id) == artifact
    with pytest.raises(PermissionError):
        store.get_for_project("prj_two", artifact.artifact_id)


def test_artifact_reference_protects_gc(tmp_path) -> None:
    store = ArtifactStore(tmp_path / "infra.sqlite3")
    artifact = store.put("prj_one", "ses_one", "text/plain", b"report")
    store.add_reference("prj_one", artifact.artifact_id, "review:rev-1")

    assert store.garbage_collect("prj_one") == ()
    store.release_reference("prj_one", artifact.artifact_id, "review:rev-1")
    assert store.garbage_collect("prj_one") == (artifact.artifact_id,)
    with pytest.raises(KeyError):
        store.get_for_project("prj_one", artifact.artifact_id)


def test_worker_contract_distinguishes_local_tools_from_workflow_events() -> None:
    assert not is_workflow_event(WorkerEvent("TOOL_CALL", {"tool": "shell"}))
    assert is_workflow_event(WorkerEvent("TASK_BLOCKED", {"reason": "issue"}))


def test_model_gateway_returns_route_without_project_state_write() -> None:
    gateway = ModelGateway({"deep_reasoning": ["local_176b", "frontier"]})
    result = gateway.invoke(ModelRequest("deep_reasoning", "consult", "prj_one", "idem-1"))

    assert result.model == "local_176b"
    assert result.project_id == "prj_one"
    assert gateway.project_state_writes == []


def test_model_gateway_is_idempotent_across_restart_and_records_fallback(tmp_path) -> None:
    database = tmp_path / "gateway.sqlite"
    first = ModelGateway(
        {"fast": ["fast_backend", "local_176b"]},
        unavailable_models={"fast_backend"},
        database_path=database,
    )
    request = ModelRequest("fast", "consult", "prj_one", "idem-restart")

    result = first.invoke(request)
    restarted = ModelGateway(
        {"fast": ["fast_backend", "local_176b"]},
        unavailable_models={"fast_backend"},
        database_path=database,
    )
    replay = restarted.invoke(request)

    assert result == replay
    assert result.model == "local_176b"
    assert result.fallback_reason == "fast_backend unavailable"


def test_model_gateway_rejects_hard_budget_before_invocation() -> None:
    gateway = ModelGateway({"fast": ["local_176b"]}, hard_budget=1)

    with pytest.raises(RuntimeError, match="budget"):
        gateway.invoke(ModelRequest("fast", "consult", "prj_one", "idem-budget", estimated_cost=2))


def test_model_gateway_unknown_outcome_is_frozen_until_reconciled(tmp_path) -> None:
    database = tmp_path / "gateway.sqlite"
    gateway = ModelGateway({"fast": ["local_176b"]}, database_path=database)
    gateway.mark_unknown("idem-unknown", provider_request_id="provider-42", reason="stream interrupted")

    restarted = ModelGateway({"fast": ["local_176b"]}, database_path=database)
    with pytest.raises(RuntimeError, match="reconciliation"):
        restarted.invoke(ModelRequest("fast", "consult", "prj_one", "idem-unknown"))

    reconciled = restarted.reconcile(
        "idem-unknown", status="COMPLETED", usage_input=12, usage_output=4,
        provider_request_id="provider-42",
    )
    assert reconciled.status == "COMPLETED"
    assert reconciled.usage_input == 12
    assert reconciled.usage_output == 4
    assert restarted.invoke(ModelRequest("fast", "consult", "prj_one", "idem-unknown")) == reconciled
