import pytest

from infra.frontier import (
    FrontierAdvisorUnavailable,
    FrontierMode,
    FrontierPolicy,
    FrontierRequest,
    FrontierService,
)


def consult_service(**kwargs) -> FrontierService:
    return FrontierService(
        FrontierPolicy(allow_delegation=False, budget=10),
        advisor=lambda request: f"advisor answer for {request.capability}",
        **kwargs,
    )


def test_consult_preserves_owner_and_returns_advice() -> None:
    result = consult_service().execute(
        FrontierRequest("prj_one", "tsk_parent", "ses_owner", "deep_reasoning", FrontierMode.CONSULT, 2)
    )

    assert result.mode is FrontierMode.CONSULT
    assert result.owner_session_id == "ses_owner"
    assert result.child_session_id is None
    assert result.advice == "advisor answer for deep_reasoning"


def test_consult_without_bound_advisor_is_not_fabricated() -> None:
    service = FrontierService(FrontierPolicy(allow_delegation=False, budget=10))

    with pytest.raises(FrontierAdvisorUnavailable, match="requires a bound advisor"):
        service.execute(
            FrontierRequest("prj_one", "tsk_parent", "ses_owner", "deep_reasoning", FrontierMode.CONSULT, 2)
        )


def test_consult_rejects_blank_advisor_output() -> None:
    service = FrontierService(FrontierPolicy(allow_delegation=False, budget=10),
                              advisor=lambda request: "   ")

    with pytest.raises(FrontierAdvisorUnavailable, match="returned no advice"):
        service.execute(
            FrontierRequest("prj_one", "tsk_parent", "ses_owner", "deep_reasoning", FrontierMode.CONSULT, 2)
        )


def test_delegation_is_rejected_when_global_switch_is_off() -> None:
    service = FrontierService(FrontierPolicy(allow_delegation=False, budget=10))

    with pytest.raises(PermissionError, match="delegation disabled"):
        service.execute(
            FrontierRequest("prj_one", "tsk_parent", "ses_owner", "deep_reasoning", FrontierMode.DELEGATE, 2)
        )


def test_delegation_creates_child_and_requires_review() -> None:
    service = FrontierService(FrontierPolicy(allow_delegation=True, budget=10, max_depth=1))
    result = service.execute(
        FrontierRequest("prj_one", "tsk_parent", "ses_owner", "deep_reasoning", FrontierMode.DELEGATE, 3)
    )

    assert result.child_session_id is not None
    assert result.return_contract == "artifact,tests,risks"
    assert result.review_state == "WAIT_OWNER_REVIEW"
    assert result.task_owner_session_id == "ses_owner"


def test_delegation_budget_and_recursive_depth_are_enforced() -> None:
    service = FrontierService(FrontierPolicy(allow_delegation=True, budget=2, max_depth=1))

    with pytest.raises(RuntimeError, match="budget"):
        service.execute(
            FrontierRequest("prj_one", "tsk_parent", "ses_owner", "deep_reasoning", FrontierMode.DELEGATE, 3)
        )
    with pytest.raises(PermissionError, match="depth"):
        service.execute(
            FrontierRequest("prj_one", "tsk_parent", "ses_child", "deep_reasoning", FrontierMode.DELEGATE, 1, depth=1)
        )


def test_review_accepts_only_owner_and_completed_return() -> None:
    service = FrontierService(FrontierPolicy(allow_delegation=True, budget=10))
    result = service.execute(
        FrontierRequest("prj_one", "tsk_parent", "ses_owner", "deep_reasoning", FrontierMode.DELEGATE, 2)
    )

    with pytest.raises(PermissionError):
        service.review(result.request_id, "ses_other", "ACCEPT", completed=True)
    with pytest.raises(ValueError, match="completed"):
        service.review(result.request_id, "ses_owner", "ACCEPT", completed=False)
    accepted = service.review(result.request_id, "ses_owner", "ACCEPT", completed=True)

    assert accepted.review_state == "ACCEPTED"


def test_frontier_review_survives_service_restart(tmp_path) -> None:
    database = tmp_path / "frontier.sqlite"
    first = FrontierService(FrontierPolicy(allow_delegation=True, budget=10), database_path=database)
    result = first.execute(
        FrontierRequest("prj_one", "tsk_parent", "ses_owner", "deep_reasoning", FrontierMode.DELEGATE, 2)
    )

    restarted = FrontierService(FrontierPolicy(allow_delegation=True, budget=10), database_path=database)
    accepted = restarted.review(result.request_id, "ses_owner", "ACCEPT", completed=True)

    assert accepted.review_state == "ACCEPTED"
