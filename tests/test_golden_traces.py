from datetime import datetime, timezone

from infra.events import Event, EventStore
from infra.artifacts import ArtifactStore
from infra.dev_plugin import AcceptanceContract, CodingTask, DevPlugin, TestEvidence
from infra.frontier import FrontierMode, FrontierPolicy, FrontierRequest, FrontierService
from infra.model_gateway import ModelGateway, ModelRequest
from infra.project_bank import Bank, Decision, Issue
from infra.projects import ProjectRegistry
from infra.scheduler import ParkDecision, Scheduler, SessionMeta
from infra.sessions import SessionRegistry, SessionSpec


def test_gt01_project_session_and_idempotent_event(tmp_path) -> None:
    database = tmp_path / "infra.sqlite3"
    project = ProjectRegistry(database).create("trace project")
    sessions = SessionRegistry(database)
    session = sessions.create(SessionSpec(project.project_id, "dev", "owner"))
    bound = sessions.bind_runtime(session.session_id, "worker", "model/default")
    events = EventStore(database)
    event = Event("evt-1", project.project_id, "SESSION_BOUND", {"session_id": session.session_id}, datetime.now(timezone.utc), "bind-1")

    first = events.append(event)
    second = events.append(event)

    assert bound.runtime_adapter == "worker"
    assert first == second
    assert [item.event_type for item in events.read(project.project_id)] == ["SESSION_BOUND"]


def test_gt04_consult_preserves_owner_without_child() -> None:
    service = FrontierService(FrontierPolicy(allow_delegation=False, budget=2),
                         advisor=lambda request: f"advisor:{request.capability}")
    result = service.execute(
        FrontierRequest("prj-1", "tsk-1", "ses-owner", "research", FrontierMode.CONSULT, 1)
    )

    assert result.task_owner_session_id == "ses-owner"
    assert result.child_session_id is None
    assert result.review_state == "ADVICE_RETURNED"


def test_gt05_delegate_requires_parent_review() -> None:
    service = FrontierService(FrontierPolicy(allow_delegation=True, budget=2))
    result = service.execute(
        FrontierRequest("prj-1", "tsk-1", "ses-owner", "patch", FrontierMode.DELEGATE, 2)
    )

    assert result.child_session_id is not None
    assert result.review_state == "WAIT_OWNER_REVIEW"
    assert service.review(result.request_id, "ses-owner", "ACCEPT", True).review_state == "ACCEPTED"


def test_gt06_park_releases_slot_and_preserves_task() -> None:
    scheduler = Scheduler(capacity=2, lease_ttl_seconds=10)
    scheduler.enqueue(SessionMeta("ses-parent", "prj-1", 10))
    assert scheduler.dispatch(now=1).session_id == "ses-parent"

    scheduler.park("ses-parent", ParkDecision.ACCEPT, "waiting for child")

    assert scheduler.slot_state("ses-parent") == "PARKED"
    assert scheduler.task_state("ses-parent") == "RUNNABLE"


def test_gt07_issue_decision_unblocks_open_view(tmp_path) -> None:
    bank = Bank(tmp_path / "bank.sqlite3")
    issue = bank.create_issue(Issue("ISS-TRACE", "prj-1", "choose adapter", "soft", "engineer", True, True))
    decision = bank.record_decision(Decision("DEC-TRACE", "prj-1", "use adapter", "engineer", "low", "reversible"))

    bank.resolve_issue(issue.issue_id, decision.decision_id)

    assert bank.open_issues("prj-1") == []
    assert bank.get_issue("prj-1", issue.issue_id).resolved_by == decision.decision_id


def test_gt08_replay_reconstructs_state_after_snapshot_boundary(tmp_path) -> None:
    events = EventStore(tmp_path / "events.sqlite3")
    occurred = datetime.now(timezone.utc)
    for index, event_type in enumerate(("TASK_CREATED", "TASK_STATE_CHANGED"), start=1):
        events.append(Event(f"evt-{index}", "prj-1", event_type, {"index": index}, occurred, f"key-{index}"))

    replayed: list[str] = []
    events.replay("prj-1", lambda event: replayed.append(event.event_type), after_sequence=0)

    assert replayed == ["TASK_CREATED", "TASK_STATE_CHANGED"]


def test_gt02_dev_worker_artifact_and_acceptance(tmp_path) -> None:
    artifacts = ArtifactStore(tmp_path / "artifacts.sqlite3")
    artifact = artifacts.put("prj-1", "ses-worker", "text/plain", b"patch")
    task = CodingTask(
        "tsk-1",
        "implement patch",
        ("infra/",),
        (),
        "abc",
        AcceptanceContract(("pytest",), ("patch-ready",)),
        "ses-owner",
    )

    result = DevPlugin().technical_accept(task, (TestEvidence("pytest", True, "passed"),), artifact.artifact_id)

    assert result.accepted
    assert artifacts.get_for_project("prj-1", artifact.artifact_id) == artifact


def test_gt03_model_gateway_keeps_selection_traceable() -> None:
    gateway = ModelGateway({"deep_reasoning": ["local_176b", "frontier"]})
    request = ModelRequest("deep_reasoning", "consult", "prj-1", "idem-1")

    result = gateway.invoke(request)

    assert result.model == "local_176b"
    assert result.invocation_id == request.idempotency_key
    assert gateway.project_state_writes == []
