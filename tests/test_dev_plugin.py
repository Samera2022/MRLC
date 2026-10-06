import pytest

from infra.dev_plugin import (
    AcceptanceContract,
    CodingTask,
    DevPlugin,
    HarnessEvent,
    TestEvidence,
)


def task() -> CodingTask:
    return CodingTask(
        task_id="tsk_code",
        objective="add replay endpoint",
        include_paths=("infra/events.py",),
        exclude_paths=("secrets/",),
        base_revision="abc123",
        acceptance=AcceptanceContract(("python3 -m pytest -q",), ("replay works",)),
        owner_session_id="ses_engineer",
    )


def test_coding_task_requires_objective_and_acceptance() -> None:
    assert task().acceptance.commands == ("python3 -m pytest -q",)
    with pytest.raises(ValueError, match="objective"):
        CodingTask("tsk_bad", "", (), (), "abc", AcceptanceContract((), ()), "ses")


def test_dev_plugin_separates_technical_and_functional_acceptance() -> None:
    plugin = DevPlugin()
    technical = plugin.technical_accept(task(), (TestEvidence("pytest", True, "15 passed"),), "hash")
    functional = plugin.functional_accept(task(), ("replay works",))

    assert technical.accepted is True
    assert functional.accepted is True
    assert technical.provenance == "hash"


def test_functional_acceptance_rejects_missing_behavior() -> None:
    with pytest.raises(ValueError, match="acceptance"):
        DevPlugin().functional_accept(task(), ())


def test_harness_adapter_exposes_standard_events_only() -> None:
    plugin = DevPlugin()
    event = plugin.normalize_harness_event(HarnessEvent("TASK_BLOCKED", {"reason": "issue", "codex_private": True}))

    assert event.event_type == "TASK_BLOCKED"
    assert event.payload == {"reason": "issue"}
