from __future__ import annotations

from infra.evented_infra import EventedInfra
from infra.replay import replay_project
from infra.sessions import SessionSpec
from infra.tasks import TaskSpec


def test_replay_reconstructs_project_session_task_and_dependencies(tmp_path) -> None:
    infra = EventedInfra(tmp_path / "infra.sqlite3")
    project = infra.create_project("demo", actor_id="owner")
    session = infra.create_session(
        SessionSpec(project.project_id, "dev", "dev.engineer"), actor_id="owner"
    )
    infra.bind_session(session.session_id, "codex", "router-managed", actor_id="owner")
    dependency = infra.create_task(TaskSpec(project.project_id, "dependency"), actor_id="owner")
    dependent = infra.create_task(TaskSpec(project.project_id, "dependent"), actor_id="owner")
    infra.add_task_dependency(dependent.task_id, dependency.task_id, actor_id="owner")
    infra.transition_task(dependency.task_id, "CREATED", "COMPLETED", actor_id="owner")
    infra.transition_task(dependent.task_id, "CREATED", "RUNNABLE", actor_id="owner")

    first = replay_project(infra.events.read(project.project_id))
    second = replay_project(infra.events.read(project.project_id))

    assert first == second
    assert first.projects[project.project_id] == "demo"
    assert first.sessions[session.session_id] == "dev.engineer"
    assert first.tasks[dependency.task_id] == "COMPLETED"
    assert first.tasks[dependent.task_id] == "RUNNABLE"
    assert first.dependencies == ((dependent.task_id, dependency.task_id),)
