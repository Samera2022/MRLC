from __future__ import annotations

from dataclasses import dataclass, field

from infra.events import Event


@dataclass(frozen=True, slots=True)
class ReplayState:
    projects: dict[str, str]
    sessions: dict[str, str]
    tasks: dict[str, str]
    dependencies: tuple[tuple[str, str], ...]
    delegations: dict[str, str] = field(default_factory=dict)
    leases: dict[str, int] = field(default_factory=dict)
    issues: dict[str, str] = field(default_factory=dict)
    decisions: dict[str, str | None] = field(default_factory=dict)
    artifacts: dict[str, str] = field(default_factory=dict)
    memories: dict[str, str] = field(default_factory=dict)


def replay_project(events: list[Event]) -> ReplayState:
    projects: dict[str, str] = {}
    sessions: dict[str, str] = {}
    tasks: dict[str, str] = {}
    dependencies: set[tuple[str, str]] = set()
    delegations: dict[str, str] = {}
    leases: dict[str, int] = {}
    issues: dict[str, str] = {}
    decisions: dict[str, str | None] = {}
    artifacts: dict[str, str] = {}
    memories: dict[str, str] = {}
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
        elif event.event_type == "DELEGATION_CREATED":
            delegations[str(payload["relation_id"])] = "OPEN"
        elif event.event_type == "CHILD_COMPLETE":
            delegations[str(payload["relation_id"])] = "WAIT_OWNER_REVIEW"
        elif event.event_type == "REVIEW_ACCEPTED":
            delegations[str(payload["relation_id"])] = "ACCEPTED"
        elif event.event_type == "REVIEW_REWORK":
            delegations[str(payload["relation_id"])] = "REWORK"
        elif event.event_type == "LEASE_ACQUIRED":
            leases[str(payload["resource_id"])] = int(payload["fencing_token"])
        elif event.event_type == "LEASE_EXPIRED":
            leases.pop(str(payload["resource_id"]), None)
        elif event.event_type == "ISSUE_CREATED":
            issues[str(payload["issue_id"])] = "OPEN"
        elif event.event_type == "ISSUE_RESOLVED":
            issues[str(payload["issue_id"])] = "RESOLVED"
        elif event.event_type == "DECISION_RECORDED":
            decisions[str(payload["decision_id"])] = payload.get("supersedes")
        elif event.event_type == "ARTIFACT_RECORDED":
            artifacts[str(payload["artifact_id"])] = str(payload["content_hash"])
        elif event.event_type == "MEMORY_RECORDED":
            memories[str(payload["memory_id"])] = str(payload.get("status", "ACTIVE"))
    return ReplayState(
        projects=projects,
        sessions=sessions,
        tasks=tasks,
        dependencies=tuple(sorted(dependencies)),
        delegations=delegations,
        leases=leases,
        issues=issues,
        decisions=decisions,
        artifacts=artifacts,
        memories=memories,
    )
