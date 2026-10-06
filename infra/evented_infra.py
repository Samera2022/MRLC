from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any

from .events import Event, EventStore
from .projects import Project, ProjectRegistry
from .sessions import Session, SessionRegistry, SessionSpec
from .tasks import Task, TaskRegistry, TaskSpec


class EventedInfra:
    def __init__(self, database_path: str | Path) -> None:
        self.events = EventStore(database_path)
        self.projects = ProjectRegistry(database_path)
        self.sessions = SessionRegistry(database_path)
        self.tasks = TaskRegistry(database_path)

    def event(
        self,
        project_id: str,
        event_type: str,
        payload: dict[str, Any],
        *,
        actor_id: str,
        idempotency_key: str,
        actor_type: str = "role",
        session_id: str | None = None,
        task_id: str | None = None,
        causation_id: str | None = None,
    ) -> Event:
        return Event(
            event_id=f"evt_{sha256(idempotency_key.encode()).hexdigest()[:32]}",
            project_id=project_id,
            event_type=event_type,
            payload=payload,
            occurred_at=datetime.now(timezone.utc),
            idempotency_key=idempotency_key,
            actor_type=actor_type,
            actor_id=actor_id,
            session_id=session_id,
            task_id=task_id,
            correlation_id=idempotency_key,
            causation_id=causation_id,
        )

    def create_project(self, name: str, *, actor_id: str, idempotency_key: str | None = None) -> Project:
        project = self.projects.create(name)
        self.events.append(
            self.event(
                project.project_id,
                "PROJECT_CREATED",
                {"project_id": project.project_id, "name": project.name},
                actor_id=actor_id,
                idempotency_key=idempotency_key or f"project:{project.project_id}:created",
            )
        )
        return project

    def create_session(self, spec: SessionSpec, *, actor_id: str) -> Session:
        session = self.sessions.create(spec)
        self.events.append(
            self.event(
                session.project_id,
                "SESSION_CREATED",
                {"session_id": session.session_id, "role_id": session.role_id},
                actor_id=actor_id,
                session_id=session.session_id,
                idempotency_key=f"session:{session.session_id}:created",
            )
        )
        return session

    def bind_session(self, session_id: str, runtime_adapter: str, model_binding: str, *, actor_id: str) -> Session:
        session = self.sessions.bind_runtime(session_id, runtime_adapter, model_binding)
        self.events.append(
            self.event(
                session.project_id,
                "SESSION_BOUND",
                {"runtime_adapter": runtime_adapter, "model_binding": model_binding},
                actor_id=actor_id,
                session_id=session.session_id,
                idempotency_key=f"session:{session.session_id}:bound:{runtime_adapter}:{model_binding}",
            )
        )
        return session

    def create_task(self, spec: TaskSpec, *, actor_id: str) -> Task:
        task = self.tasks.create(spec)
        self.events.append(
            self.event(
                task.project_id,
                "TASK_CREATED",
                {"task_id": task.task_id, "title": task.title},
                actor_id=actor_id,
                task_id=task.task_id,
                idempotency_key=f"task:{task.task_id}:created",
            )
        )
        return task

    def transition_task(
        self,
        task_id: str,
        expected_state: str,
        target_state: str,
        *,
        actor_id: str,
        session_id: str | None = None,
    ) -> Task:
        task = self.tasks.transition(task_id, expected_state, target_state)
        self.events.append(
            self.event(
                task.project_id,
                "TASK_STATE_CHANGED",
                {"from": expected_state, "to": target_state},
                actor_id=actor_id,
                session_id=session_id,
                task_id=task.task_id,
                idempotency_key=f"task:{task.task_id}:state:{target_state}",
            )
        )
        return task
