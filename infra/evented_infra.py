from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any

from .events import Event, EventStore
from .project_bank import Bank, Decision, Issue, Lesson, Progress
from .projects import Project, ProjectRegistry
from .sessions import Session, SessionRegistry, SessionSpec
from .tasks import Task, TaskRegistry, TaskSpec


class EventedInfra:
    def __init__(self, database_path: str | Path) -> None:
        self.events = EventStore(database_path)
        self.projects = ProjectRegistry(database_path)
        self.sessions = SessionRegistry(database_path)
        self.tasks = TaskRegistry(database_path)
        self.bank = Bank(database_path)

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

    def create_issue(self, issue: Issue, *, actor_id: str) -> Issue:
        created = self.bank.create_issue(issue)
        self.events.append(
            self.event(
                issue.project_id,
                "ISSUE_CREATED",
                {"issue_id": issue.issue_id, "title": issue.title, "blocking": issue.blocking},
                actor_id=actor_id,
                idempotency_key=f"issue:{issue.issue_id}:created",
            )
        )
        return created

    def record_decision(self, decision: Decision, *, actor_id: str) -> Decision:
        recorded = self.bank.record_decision(decision)
        self.events.append(
            self.event(
                decision.project_id,
                "DECISION_RECORDED",
                {"decision_id": decision.decision_id, "title": decision.title, "supersedes": decision.supersedes},
                actor_id=actor_id,
                idempotency_key=f"decision:{decision.decision_id}:recorded",
            )
        )
        return recorded

    def resolve_issue(self, issue_id: str, decision_id: str, *, actor_id: str) -> Issue:
        issue = self.bank.get_issue_by_id(issue_id)
        resolved = self.bank.resolve_issue(issue_id, decision_id)
        self.events.append(
            self.event(
                issue.project_id,
                "ISSUE_RESOLVED",
                {"issue_id": issue_id, "decision_id": decision_id},
                actor_id=actor_id,
                idempotency_key=f"issue:{issue_id}:resolved:{decision_id}",
            )
        )
        return resolved

    def record_lesson(self, lesson: Lesson, *, actor_id: str) -> Lesson:
        recorded = self.bank.record_lesson(lesson)
        self.events.append(
            self.event(
                lesson.project_id,
                "LESSON_RECORDED",
                {"lesson_id": lesson.lesson_id, "title": lesson.title},
                actor_id=actor_id,
                idempotency_key=f"lesson:{lesson.lesson_id}:recorded",
            )
        )
        return recorded

    def record_progress(self, progress: Progress, *, actor_id: str) -> Progress:
        recorded = self.bank.record_progress(progress)
        self.events.append(
            self.event(
                progress.project_id,
                "PROGRESS_RECORDED",
                {"progress_id": progress.progress_id, "milestone": progress.milestone, "status": progress.status},
                actor_id=actor_id,
                idempotency_key=f"progress:{progress.progress_id}:recorded",
            )
        )
        return recorded
