#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


_CHILD = r'''
import json
import sys

from infra.evented_infra import EventedInfra
from infra.sessions import SessionSpec
from infra.tasks import TaskSpec

database, mode, project_id = sys.argv[1:]
infra = EventedInfra(database)
if mode == "project":
    project = infra.create_project("cross-process verification", actor_id="verify-process-1")
    print(json.dumps({"project_id": project.project_id}))
elif mode == "domain":
    session = infra.create_session(
        SessionSpec(project_id=project_id, application_id="dev", role_id="dev.engineer"),
        actor_id="verify-process-2",
    )
    infra.bind_session(session.session_id, "codex", "router-managed", actor_id="verify-process-2")
    task = infra.create_task(
        TaskSpec(project_id=project_id, title="cross-process task"),
        actor_id="verify-process-2",
    )
    print(json.dumps({"session_id": session.session_id, "task_id": task.task_id}))
else:
    raise SystemExit(f"unknown mode: {mode}")
'''


def _run_child(database: Path, mode: str, project_id: str = "") -> dict[str, str]:
    result = subprocess.run(
        [sys.executable, "-c", _CHILD, str(database), mode, project_id],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return json.loads(result.stdout)


def verify(database: Path) -> dict[str, object]:
    database.parent.mkdir(parents=True, exist_ok=True)
    project = _run_child(database, "project")
    _run_child(database, "domain", project["project_id"])

    from infra.events import EventStore
    from infra.replay import replay_project

    events = EventStore(database).read(project["project_id"])
    first = replay_project(events)
    second = replay_project(EventStore(database).read(project["project_id"]))
    expected = [
        "PROJECT_CREATED",
        "SESSION_CREATED",
        "SESSION_BOUND",
        "TASK_CREATED",
    ]
    actual = [event.event_type for event in events]
    if actual != expected or first != second:
        raise RuntimeError(f"verification mismatch: event_types={actual!r}, replay_equal={first == second}")
    return {
        "status": "PASS",
        "database": str(database),
        "processes": 2,
        "event_types": actual,
        "replay_equal": first == second,
        "project_id": project["project_id"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify cross-process Infra persistence and Replay")
    parser.add_argument("--db", type=Path, required=True, help="SQLite database path")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.db), sort_keys=True))
    except Exception as error:
        print(f"cross-process verification failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
