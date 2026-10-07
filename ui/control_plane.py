from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from infra.audit.policy import ActionRequest, AuditStore, PermissionDecision, RiskPolicy
from infra.audit.redaction import redact_value
from infra.evented_infra import EventedInfra
from infra.events import Event, EventStore
from infra.project_bank import Bank
from infra.projects import Project
from infra.scheduler import Scheduler
from infra.sessions import Session, SessionRegistry, SessionSpec
from infra.tasks import Task, TaskRegistry, TaskSpec


class ControlPlane:
    def __init__(
        self,
        database_path: str | Path,
        *,
        scheduler: Scheduler | None = None,
    ) -> None:
        self._database_path = Path(database_path)
        self._infra = EventedInfra(self._database_path)
        self.events = EventStore(self._database_path)
        self._sessions = SessionRegistry(self._database_path)
        self._tasks = TaskRegistry(self._database_path)
        self._bank = Bank(self._database_path)
        self._audit = AuditStore(self._database_path)
        self._policy = RiskPolicy(self._audit)
        self._scheduler = scheduler or Scheduler(capacity=2, database_path=self._database_path)

    def create_project(self, name: str, *, actor_id: str) -> Project:
        return self._infra.create_project(name, actor_id=actor_id)

    def create_session(
        self,
        project_id: str,
        application_id: str,
        role_id: str,
        *,
        actor_id: str,
    ) -> Session:
        self._infra.projects.get(project_id)
        return self._infra.create_session(
            SessionSpec(project_id, application_id, role_id), actor_id=actor_id
        )

    def create_task(self, project_id: str, title: str, *, actor_id: str) -> Task:
        self._infra.projects.get(project_id)
        return self._infra.create_task(TaskSpec(project_id, title), actor_id=actor_id)

    def transition_task(
        self,
        task_id: str,
        expected_state: str,
        target_state: str,
        *,
        actor_id: str,
        session_id: str | None = None,
    ) -> Task:
        return self._infra.transition_task(
            task_id,
            expected_state,
            target_state,
            actor_id=actor_id,
            session_id=session_id,
        )

    def authorize(
        self,
        request: ActionRequest,
        *,
        user_authorization: str | None = None,
    ) -> PermissionDecision:
        self._infra.projects.get(request.project_id)
        return self._policy.authorize(
            request, user_authorization=user_authorization
        )

    def change_priority(
        self,
        project_id: str,
        session_id: str,
        priority: int,
        *,
        actor_id: str,
        authority: tuple[str, ...],
        user_authorization: str | None = None,
    ) -> PermissionDecision:
        self._sessions.get_for_project(project_id, session_id)
        request = ActionRequest(
            actor_id=actor_id,
            profile_id="control-plane",
            project_id=project_id,
            action="change_priority",
            target=session_id,
            environment="local",
            authority=authority,
            budget_cents=0,
        )
        decision = self.authorize(
            request, user_authorization=user_authorization
        )
        if decision.allowed:
            self._scheduler.adjust_priority(
                session_id,
                priority,
                actor=actor_id,
                reason=f"authorized by {decision.decision_id}",
            )
        return decision

    def snapshot(self, project_id: str) -> dict[str, Any]:
        project = self._infra.projects.get(project_id)
        sessions = self._sessions.list_project(project_id)
        tasks = self._tasks.list_project(project_id)
        events = self.events.read(project_id)
        audit = self._audit.list(project_id)
        session_payloads: list[dict[str, Any]] = []
        for session in sessions:
            try:
                slot_state = self._scheduler.get(session.session_id).slot_state
            except KeyError:
                slot_state = "NONE"
            session_payloads.append({**asdict(session), "slot_state": slot_state})
        metrics = self._metrics(events, audit, session_payloads)
        return {
            "project": asdict(project),
            "sessions": session_payloads,
            "tasks": [
                {
                    "task_id": task.task_id,
                    "project_id": task.project_id,
                    "title": task.title,
                    "task_state": task.state,
                    "block_reason": task.block_reason,
                }
                for task in tasks
            ],
            "issues": [asdict(issue) for issue in self._bank.open_issues(project_id)],
            "events": [self._event_payload(event) for event in events],
            "permission_audit": [
                {
                    **asdict(entry),
                    "risk": int(entry.risk),
                    "recorded_at": entry.recorded_at.isoformat(),
                }
                for entry in audit
            ],
            "metrics": metrics,
            "alerts": self._alerts(metrics),
        }

    def debug_trace(self, project_id: str, correlation_id: str) -> list[dict[str, Any]]:
        self._infra.projects.get(project_id)
        return [
            self._event_payload(event)
            for event in self.events.read(project_id)
            if event.correlation_id == correlation_id
        ]

    @staticmethod
    def _event_payload(event: Event) -> dict[str, Any]:
        return redact_value(
            {
                "sequence": event.sequence,
                "event_id": event.event_id,
                "event_type": event.event_type,
                "payload": event.payload,
                "actor_id": event.actor_id,
                "session_id": event.session_id,
                "task_id": event.task_id,
                "correlation_id": event.correlation_id,
                "causation_id": event.causation_id,
                "occurred_at": event.occurred_at.isoformat(),
            }
        )

    @staticmethod
    def _metrics(
        events: list[Event],
        audit: list[Any],
        sessions: list[dict[str, Any]],
    ) -> dict[str, int]:
        return {
            "event_count": len(events),
            "permission_denied": sum(entry.result == "DENIED" for entry in audit),
            "provider_unknown": sum(
                event.event_type == "PROVIDER_UNKNOWN" for event in events
            ),
            "active_slots": sum(
                session["slot_state"] in {"ACTIVE", "DRAINING"}
                for session in sessions
            ),
        }

    @staticmethod
    def _alerts(metrics: dict[str, int]) -> list[dict[str, str]]:
        alerts: list[dict[str, str]] = []
        if metrics["permission_denied"]:
            alerts.append(
                {
                    "code": "RISK_AUTHORIZATION_DENIED",
                    "severity": "warning",
                    "action": "review permission audit and authorization scope",
                }
            )
        if metrics["provider_unknown"]:
            alerts.append(
                {
                    "code": "PROVIDER_UNKNOWN_PENDING",
                    "severity": "critical",
                    "action": "run provider reconciliation before retrying",
                }
            )
        return alerts
