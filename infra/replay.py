from __future__ import annotations

from dataclasses import dataclass

from infra.events import Event


@dataclass(frozen=True, slots=True)
class ReplayState:
    projects: dict[str, str]
    sessions: dict[str, str]
    tasks: dict[str, str]
    dependencies: tuple[tuple[str, str], ...]


def replay_project(events: list[Event]) -> ReplayState:
    projects: dict[str, str] = {}
    sessions: dict[str, str] = {}
    tasks: dict[str, str] = {}
    dependencies: set[tuple[str, str]] = set()
    for event in sorted(events, key=lambda item: (item.sequence, item.occurred_at, item.event_id)):
        payload = event.payload
        if event.event_type == "PROJECT_CREATED":
            projects[str(payload["project_id"])] = str(payload["name"])
        elif event.event_type == "SESSION_CREATED":
            sessions[str(payload["session_id"])] = str(payload["role_id"])
        elif event.event_type == "TASK_CREATED":
            tasks[str(payload["task_id"])] = "CREATED"
        elif event.event_type == "TASK_STATE_CHANGED":
            if event.task_id is None:
                raise ValueError("task state event has no task_id")
            tasks[event.task_id] = str(payload["to"])
        elif event.event_type == "TASK_DEPENDENCY_ADDED":
            dependencies.add((str(payload["task_id"]), str(payload["dependency_task_id"])))
    return ReplayState(
        projects=projects,
        sessions=sessions,
        tasks=tasks,
        dependencies=tuple(sorted(dependencies)),
    )
