from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from infra.consistency import ConsistencyStore


ROOT = Path(__file__).parents[2]
WORKER = Path(__file__).with_name("consistency_crash_worker.py")


def crash(mode: str, database: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(WORKER), mode, str(database)],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_business_write_before_and_after_commit_crashes(tmp_path) -> None:
    before_db = tmp_path / "before.sqlite3"
    assert crash("before_business", before_db).returncode == 41
    with pytest.raises(KeyError):
        ConsistencyStore(before_db).get_aggregate("tsk-1")

    after_db = tmp_path / "after.sqlite3"
    assert crash("after_commit", after_db).returncode == 42
    store = ConsistencyStore(after_db)
    assert store.get_aggregate("tsk-1").state == "RUNNING"
    assert [(message.event_type, message.published_at) for message in store.list_outbox()] == [("TASK_STARTED", None)]


def test_publish_before_mark_is_redelivered_without_duplicate_effect(tmp_path) -> None:
    database = tmp_path / "publish.sqlite3"
    store = ConsistencyStore(database)
    store.create_aggregate("task", "tsk-1", "prj-1", "QUEUED", {})
    store.transition("task", "tsk-1", 0, "QUEUED", "RUNNING", "op-1", "TASK_STARTED", {})

    assert crash("after_publish", database).returncode == 43
    assert store.list_outbox()[0].published_at is None
    messages = store.claim_outbox("publisher-b", now=2, lease_seconds=1)
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT OR IGNORE INTO external_effects(message_id) VALUES (?)", (messages[0].message_id,))
    store.mark_published(messages[0].message_id, "publisher-b", now=2)
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM external_effects").fetchone()[0] == 1
    assert store.list_outbox()[0].published_at == 2


def test_inbox_crashes_roll_back_or_replay_receipt(tmp_path) -> None:
    during_db = tmp_path / "during-consume.sqlite3"
    assert crash("during_consume", during_db).returncode == 44
    with sqlite3.connect(during_db) as connection:
        assert connection.execute("SELECT COUNT(*) FROM consumer_effects").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM consistency_inbox").fetchone()[0] == 0

    store = ConsistencyStore(during_db)

    def apply(connection: sqlite3.Connection, payload: dict[str, object]) -> dict[str, object]:
        connection.execute("INSERT INTO consumer_effects(message_id) VALUES (?)", (payload["id"],))
        return {"applied": True}

    assert store.consume("worker", "msg-1", {"id": "msg-1"}, apply) == {"applied": True}

    after_db = tmp_path / "after-inbox.sqlite3"
    assert crash("after_inbox", after_db).returncode == 45
    store = ConsistencyStore(after_db)

    def must_not_repeat(*_args, **_kwargs):
        raise AssertionError("committed inbox effect repeated")

    assert store.consume("worker", "msg-1", {"id": "msg-1"}, must_not_repeat) == {"applied": True}
    with sqlite3.connect(after_db) as connection:
        assert connection.execute("SELECT COUNT(*) FROM consumer_effects").fetchone()[0] == 1
