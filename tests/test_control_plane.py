from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from infra.audit.policy import ActionRequest
from infra.events import Event
from infra.scheduler import Scheduler, SessionMeta
from ui.control_plane import ControlPlane


def test_control_plane_creates_and_observes_authoritative_project_state(tmp_path: Path) -> None:
    database = tmp_path / "mrlc.sqlite3"
    scheduler = Scheduler(capacity=2, database_path=database)
    control = ControlPlane(database, scheduler=scheduler)

    project = control.create_project("demo", actor_id="pm")
    session = control.create_session(project.project_id, "dev", "engineer", actor_id="pm")
    task = control.create_task(project.project_id, "implement feature", actor_id="engineer")
    control.transition_task(task.task_id, "CREATED", "RUNNABLE", actor_id="engineer", session_id=session.session_id)
    scheduler.enqueue(SessionMeta(session.session_id, project.project_id, priority=10))
    scheduler.dispatch(now=10)

    snapshot = control.snapshot(project.project_id)

    assert snapshot["project"]["project_id"] == project.project_id
    assert snapshot["sessions"][0]["role_id"] == "engineer"
    assert snapshot["tasks"][0]["task_state"] == "RUNNABLE"
    assert snapshot["sessions"][0]["slot_state"] == "ACTIVE"
    assert snapshot["events"][-1]["event_type"] == "TASK_STATE_CHANGED"


def test_control_plane_routes_priority_change_through_risk_policy(tmp_path: Path) -> None:
    database = tmp_path / "mrlc.sqlite3"
    scheduler = Scheduler(capacity=1, database_path=database)
    control = ControlPlane(database, scheduler=scheduler)
    project = control.create_project("demo", actor_id="pm")
    session = control.create_session(project.project_id, "dev", "engineer", actor_id="pm")
    scheduler.enqueue(SessionMeta(session.session_id, project.project_id, priority=1))

    denied = control.change_priority(
        project.project_id, session.session_id, 9, actor_id="pm", authority=()
    )
    allowed = control.change_priority(
        project.project_id,
        session.session_id,
        9,
        actor_id="pm",
        authority=("task.prioritize",),
    )

    assert denied.allowed is False
    assert scheduler.get(session.session_id).priority == 9
    assert allowed.allowed is True
    assert [item["result"] for item in control.snapshot(project.project_id)["permission_audit"]] == ["DENIED", "ALLOWED"]


def test_debug_trace_filters_correlation_and_redacts_secrets(tmp_path: Path) -> None:
    database = tmp_path / "mrlc.sqlite3"
    control = ControlPlane(database)
    project = control.create_project("demo", actor_id="pm")
    control.events.append(
        Event(
            event_id="evt-secret",
            project_id=project.project_id,
            event_type="PROVIDER_RESULT",
            payload={"output": "Authorization: Bearer secret-live-token"},
            occurred_at=datetime.now(UTC),
            idempotency_key="provider-secret",
            correlation_id="trace-1",
        )
    )

    trace = control.debug_trace(project.project_id, "trace-1")

    assert len(trace) == 1
    assert "secret-live-token" not in str(trace)
    assert "[REDACTED]" in str(trace)


def test_control_plane_exposes_metrics_and_actionable_alerts(tmp_path: Path) -> None:
    database = tmp_path / "mrlc.sqlite3"
    control = ControlPlane(database)
    project = control.create_project("demo", actor_id="pm")
    denied = control.authorize(
        ActionRequest(
            actor_id="engineer",
            profile_id="dev",
            project_id=project.project_id,
            action="publish",
            target="public-release",
            environment="production",
            authority=("code.write",),
            budget_cents=0,
        )
    )
    control.events.append(
        Event(
            event_id="evt-unknown",
            project_id=project.project_id,
            event_type="PROVIDER_UNKNOWN",
            payload={"invocation_id": "inv-1"},
            occurred_at=datetime.now(UTC),
            idempotency_key="provider-unknown",
        )
    )

    snapshot = control.snapshot(project.project_id)

    assert denied.allowed is False
    assert snapshot["metrics"]["permission_denied"] == 1
    assert snapshot["metrics"]["provider_unknown"] == 1
    assert {item["code"] for item in snapshot["alerts"]} == {
        "RISK_AUTHORIZATION_DENIED",
        "PROVIDER_UNKNOWN_PENDING",
    }


def test_ui_control_plane_has_no_direct_database_write_path() -> None:
    source = Path("ui/control_plane.py").read_text()

    assert "import sqlite3" not in source
    assert ".execute(" not in source
