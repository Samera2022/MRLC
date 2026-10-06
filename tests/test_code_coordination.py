import pytest

from infra.code_coordination import (
    ChangeRecord,
    ConflictPackage,
    Coordination,
    SpawnContract,
    WriteIntent,
)


def spawn() -> SpawnContract:
    return SpawnContract("ses_parent", "tsk_parent", "engineer", "implement adapter", "HARD_BLOCKING", "patch,tests")


def test_child_requires_scoped_return_contract() -> None:
    coordination = Coordination()
    child = coordination.spawn(spawn())

    assert child.state == "CREATED"
    assert child.context_policy == "task_scoped"
    with pytest.raises(ValueError, match="return contract"):
        coordination.spawn(SpawnContract("ses", "tsk", "role", "task", "ASYNC", ""))


def test_complete_claimed_waits_for_parent_review() -> None:
    coordination = Coordination()
    child = coordination.spawn(spawn())
    coordination.complete(child.child_id, {"artifact_refs": ["art_1"], "tests": ["passed"]})

    assert coordination.get(child.child_id).state == "WAIT_PARENT_REVIEW"
    assert coordination.review(child.child_id, "ses_parent", "ACCEPT").state == "ACCEPTED"


def test_write_intent_detects_stale_base_and_provenance() -> None:
    coordination = Coordination()
    intent = WriteIntent("CHG-1", "tsk_parent", "ses_child", ("infra/events.py",), "add replay", "abc")
    coordination.register_intent(intent)
    record = coordination.start_change(ChangeRecord("CHG-1", "tsk_parent", "ses_child", "wt/one", "agent/one", "abc", "add replay"))

    assert record.status == "active"
    with pytest.raises(RuntimeError, match="stale"):
        coordination.check_target("CHG-1", "def")


def test_semantic_conflict_requires_arbiter_after_original_agent() -> None:
    coordination = Coordination()
    conflict = ConflictPackage("CON-1", "CHG-1", "CHG-2", "same behavior", "5.1", False)
    assert coordination.resolve_conflict(conflict, "original agent unavailable") == "5.2"
    assert coordination.resolve_conflict(conflict, "original agent says compatible") == "5.1"


def test_change_provenance_links_decisions_and_integrates_with_commit() -> None:
    coordination = Coordination()
    coordination.register_intent(
        WriteIntent(
            "CHG-2",
            "tsk_parent",
            "ses_child",
            ("infra/code_coordination.py",),
            "add commit provenance",
            "abc",
        )
    )
    active = coordination.start_change(
        ChangeRecord(
            "CHG-2",
            "tsk_parent",
            "ses_child",
            "wt/one",
            "agent/one",
            "abc",
            "add commit provenance",
            integrator_session_id="ses_integrator",
            implements=("DEC-1",),
            resolves=("ISS-1",),
        )
    )

    integrated = coordination.integrate_change(
        "CHG-2", "ses_integrator", "0123456", ("python3 -m pytest -q",)
    )

    assert active.status == "active"
    assert integrated.status == "integrated"
    assert integrated.commit_sha == "0123456"
    assert integrated.tests == ("python3 -m pytest -q",)


def test_only_declared_integrator_can_enter_mainline() -> None:
    coordination = Coordination()
    intent = WriteIntent("CHG-3", "tsk", "ses_child", ("a.py",), "change", "abc")
    coordination.register_intent(intent)
    coordination.start_change(
        ChangeRecord(
            "CHG-3",
            "tsk",
            "ses_child",
            "wt/one",
            "agent/one",
            "abc",
            "change",
            integrator_session_id="ses_parent",
        )
    )

    with pytest.raises(PermissionError, match="integrator"):
        coordination.integrate_change("CHG-3", "ses_child", "0123456", ("passed",))
