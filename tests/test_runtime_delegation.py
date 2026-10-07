import pytest

from infra.runtime import (
    AgentToolRequest,
    DelegationSpec,
    Profile,
    RoleDefinition,
    Runtime,
)


def profile() -> Profile:
    return Profile(
        profile_id="dev.v1",
        roles={
            "owner": RoleDefinition("owner", frozenset({"plan"}), frozenset({"delegate", "review"})),
            "executor": RoleDefinition("executor", frozenset({"code"}), frozenset()),
        },
    )


def test_roles_are_model_and_runtime_agnostic() -> None:
    assert profile().roles["owner"].capabilities == frozenset({"plan"})
    assert not hasattr(profile().roles["owner"], "model")


def test_delegation_requires_owner_authority_and_return_contract() -> None:
    runtime = Runtime(profile())
    relation = runtime.delegate(
        DelegationSpec("prj_one", "tsk_parent", "ses_owner", "ses_child", "implement", "patch,test_results")
    )

    assert relation.state == "OPEN"
    runtime.complete(relation.relation_id, "patch only")
    with pytest.raises(ValueError, match="return contract"):
        runtime.review(relation.relation_id, "ses_owner", "ACCEPT")


def test_only_owner_can_accept_child_result() -> None:
    runtime = Runtime(profile())
    relation = runtime.delegate(
        DelegationSpec("prj_one", "tsk_parent", "ses_owner", "ses_child", "research", "report")
    )
    runtime.complete(relation.relation_id, "report")

    with pytest.raises(PermissionError):
        runtime.review(relation.relation_id, "ses_child", "ACCEPT")
    accepted = runtime.review(relation.relation_id, "ses_owner", "ACCEPT")

    assert accepted.state == "ACCEPTED"


def test_agent_tool_has_no_task_ownership_or_bank_write() -> None:
    runtime = Runtime(profile())
    result = runtime.invoke_agent_tool(AgentToolRequest("prj_one", "ses_owner", "memory_judge", {"query": "x"}))

    assert result.project_id == "prj_one"
    assert runtime.project_state_writes == []


def test_fast_cognition_tool_returns_untrusted_candidate_with_backend_trace() -> None:
    runtime = Runtime(profile())
    result = runtime.invoke_agent_tool(
        AgentToolRequest("prj_one", "ses_owner", "memory_judge", {"query": "x"})
    )

    assert result.output["candidate_only"] is True
    assert result.output["backend"] == "local_176b"
    assert result.output["resource_domain"] == "local_176b"
    assert result.output["writes_project_state"] is False


def test_delegation_survives_runtime_restart(tmp_path) -> None:
    database = tmp_path / "runtime.sqlite"
    first = Runtime(profile(), database_path=database)
    relation = first.delegate(
        DelegationSpec("prj_one", "tsk_parent", "ses_owner", "ses_child", "implement", "patch")
    )
    first.complete(relation.relation_id, "patch")

    restarted = Runtime(profile(), database_path=database)
    accepted = restarted.review(relation.relation_id, "ses_owner", "ACCEPT")

    assert accepted.state == "ACCEPTED"
