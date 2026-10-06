from infra.evented_infra import EventedInfra
from infra.sessions import SessionSpec
from infra.tasks import TaskSpec


def test_registry_operations_publish_project_scoped_events(tmp_path) -> None:
    infra = EventedInfra(tmp_path / "infra.sqlite3")
    project = infra.create_project("demo", actor_id="engineer")
    session = infra.create_session(SessionSpec(project.project_id, "dev", "owner"), actor_id="owner")
    infra.bind_session(session.session_id, "codex", "local_176b", actor_id="owner")
    task = infra.create_task(TaskSpec(project.project_id, "implement"), actor_id="owner")
    infra.transition_task(task.task_id, "CREATED", "RUNNABLE", actor_id="owner", session_id=session.session_id)

    events = infra.events.read(project.project_id)

    assert [event.event_type for event in events] == [
        "PROJECT_CREATED",
        "SESSION_CREATED",
        "SESSION_BOUND",
        "TASK_CREATED",
        "TASK_STATE_CHANGED",
    ]
    assert events[-1].actor_id == "owner"
    assert events[-1].session_id == session.session_id
    assert events[-1].task_id == task.task_id


def test_evented_infra_reuses_idempotency_key_without_duplicate_fact(tmp_path) -> None:
    infra = EventedInfra(tmp_path / "infra.sqlite3")
    project = infra.create_project("demo", actor_id="owner", idempotency_key="project-1")

    same = infra.events.append(
        infra.event(
            project.project_id,
            "PROJECT_CREATED",
            {"project_id": project.project_id, "name": "demo"},
            actor_id="owner",
            idempotency_key="project-1",
        )
    )

    assert same.sequence == 1
    assert len(infra.events.read(project.project_id)) == 1
