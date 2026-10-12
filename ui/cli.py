from __future__ import annotations

import argparse
import json
from dataclasses import asdict, is_dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from ui.control_plane import ControlPlane


ROOT = Path(__file__).resolve().parents[1]


def _json_default(value: object) -> object:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    raise TypeError(f"unsupported JSON value: {type(value).__name__}")


def _print(payload: Any) -> None:
    print(json.dumps(payload, default=_json_default, sort_keys=True))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MRLC unified control plane CLI")
    parser.add_argument("--db", default=".mrlc/infra.sqlite3")
    commands = parser.add_subparsers(dest="command", required=True)

    project = commands.add_parser("project")
    project_commands = project.add_subparsers(dest="project_command", required=True)
    project_create = project_commands.add_parser("create")
    project_create.add_argument("--name", required=True)
    project_create.add_argument("--actor", required=True)

    session = commands.add_parser("session")
    session_commands = session.add_subparsers(dest="session_command", required=True)
    session_create = session_commands.add_parser("create")
    session_create.add_argument("--project", required=True)
    session_create.add_argument("--application", required=True)
    session_create.add_argument("--role", required=True)
    session_create.add_argument("--actor", required=True)

    task = commands.add_parser("task")
    task_commands = task.add_subparsers(dest="task_command", required=True)
    task_create = task_commands.add_parser("create")
    task_create.add_argument("--project", required=True)
    task_create.add_argument("--title", required=True)
    task_create.add_argument("--actor", required=True)
    task_transition = task_commands.add_parser("transition")
    task_transition.add_argument("--task", required=True)
    task_transition.add_argument("--from-state", required=True)
    task_transition.add_argument("--to-state", required=True)
    task_transition.add_argument("--actor", required=True)
    task_transition.add_argument("--session")

    status = commands.add_parser("status")
    status.add_argument("--project", required=True)

    trace = commands.add_parser("trace")
    trace.add_argument("--project", required=True)
    trace.add_argument("--correlation", required=True)

    priority = commands.add_parser("priority")
    priority_commands = priority.add_subparsers(dest="priority_command", required=True)
    priority_set = priority_commands.add_parser("set")
    priority_set.add_argument("--project", required=True)
    priority_set.add_argument("--session", required=True)
    priority_set.add_argument("--priority", type=int, required=True)
    priority_set.add_argument("--actor", required=True)
    priority_set.add_argument("--authority", action="append", default=[])
    priority_set.add_argument("--authorization")

    audit = commands.add_parser("audit")
    audit_commands = audit.add_subparsers(dest="audit_command", required=True)
    audit_export = audit_commands.add_parser("export")
    audit_export.add_argument("--project", required=True)

    acceptance = commands.add_parser("acceptance")
    acceptance.add_argument("product", choices=("dev", "a2cm", "control-plane"))
    # Evidence is written under this root. Defaults to the repository's completion-evidence so
    # the real acceptance entrypoint is unchanged, while tests can point it at a temporary
    # directory instead of mutating committed evidence.
    acceptance.add_argument("--evidence-dir", default=str(ROOT / "completion-evidence"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "acceptance":
        from infra.credentials import load_credentials

        load_credentials()
    database = Path(args.db).expanduser()
    database.parent.mkdir(parents=True, exist_ok=True)
    control = ControlPlane(database)
    try:
        if args.command == "project" and args.project_command == "create":
            _print(control.create_project(args.name, actor_id=args.actor))
        elif args.command == "session" and args.session_command == "create":
            _print(
                control.create_session(
                    args.project,
                    args.application,
                    args.role,
                    actor_id=args.actor,
                )
            )
        elif args.command == "task" and args.task_command == "create":
            _print(control.create_task(args.project, args.title, actor_id=args.actor))
        elif args.command == "task" and args.task_command == "transition":
            _print(
                control.transition_task(
                    args.task,
                    args.from_state,
                    args.to_state,
                    actor_id=args.actor,
                    session_id=args.session,
                )
            )
        elif args.command == "status":
            _print(control.snapshot(args.project))
        elif args.command == "trace":
            _print(control.debug_trace(args.project, args.correlation))
        elif args.command == "priority" and args.priority_command == "set":
            decision = control.change_priority(
                args.project,
                args.session,
                args.priority,
                actor_id=args.actor,
                authority=tuple(args.authority),
                user_authorization=args.authorization,
            )
            _print(decision)
            return 0 if decision.allowed else 3
        elif args.command == "audit" and args.audit_command == "export":
            _print(control.snapshot(args.project)["permission_audit"])
        elif args.command == "acceptance" and args.product == "dev":
            from scripts.verify_dev import build_evidence

            evidence_dir = Path(args.evidence_dir)
            (evidence_dir / "gates").mkdir(parents=True, exist_ok=True)
            path = build_evidence(
                ROOT,
                evidence_dir / "gates/g6-dev-regression.json",
                user_entrypoint=True,
            )
            payload = json.loads(path.read_text())
            _print({"status": payload["gate"], "evidence": str(path)})
            return 0 if payload["gate"] == "PASS" else 1
        elif args.command == "acceptance" and args.product == "a2cm":
            from scripts.verify_a2cm import build_evidence

            evidence_dir = Path(args.evidence_dir)
            (evidence_dir / "gates").mkdir(parents=True, exist_ok=True)
            path = build_evidence(
                evidence_dir / "gates/g7-a2cm-regression.json",
                root=ROOT,
                user_entrypoint=True,
            )
            payload = json.loads(path.read_text())
            _print({"status": payload["gate"], "evidence": str(path)})
            return 0 if payload["gate"] == "PASS" else 1
        elif args.command == "acceptance" and args.product == "control-plane":
            from scripts.verify_control_plane import verify

            evidence_dir = Path(args.evidence_dir)
            (evidence_dir / "gates").mkdir(parents=True, exist_ok=True)
            path = verify(
                evidence_dir / "gates/g8-control-plane-regression.json",
                user_entrypoint=True,
            )
            payload = json.loads(path.read_text())
            _print({"status": payload["gate"], "evidence": str(path)})
            return 0 if payload["gate"] == "PASS" else 1
        else:  # pragma: no cover
            raise ValueError("unsupported control-plane command")
    except (KeyError, ValueError, PermissionError, RuntimeError) as error:
        _print({"error": str(error), "type": type(error).__name__})
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
