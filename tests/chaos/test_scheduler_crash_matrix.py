from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from infra.scheduler import Scheduler


ROOT = Path(__file__).parents[2]


def _run(database: Path, mode: str) -> subprocess.CompletedProcess[str]:
    script = """
import os, sys
from infra.scheduler import Scheduler, SessionMeta
database, mode = sys.argv[1:]
scheduler = Scheduler(capacity=1, lease_ttl_seconds=5, database_path=database)
if mode == 'dispatch':
    scheduler.enqueue(SessionMeta('ses-one', 'prj-one', priority=1))
    session = scheduler.dispatch(now=100)
    assert session is not None and session.fencing_token == 1
    os._exit(61)
if mode == 'recover':
    scheduler.watchdog(now=106)
    scheduler.enqueue(SessionMeta('ses-one', 'prj-one', priority=1))
    session = scheduler.dispatch(now=200)
    assert session is not None and session.fencing_token == 2
    os._exit(62)
raise SystemExit('unknown mode')
"""
    return subprocess.run(
        [sys.executable, "-c", script, str(database), mode],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_scheduler_recovers_active_slot_after_process_crash(tmp_path: Path) -> None:
    database = tmp_path / "scheduler-crash.sqlite3"

    first = _run(database, "dispatch")
    second = _run(database, "recover")

    assert first.returncode == 61
    assert second.returncode == 62
    scheduler = Scheduler(capacity=1, database_path=database)
    assert scheduler.get("ses-one").fencing_token == 2
