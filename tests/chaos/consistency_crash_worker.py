from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from infra.consistency import ConsistencyStore


def main(mode: str, database: Path) -> None:
    store = ConsistencyStore(database)
    if mode == "before_business":
        os._exit(41)
    if mode == "after_commit":
        store.create_aggregate("task", "tsk-1", "prj-1", "QUEUED", {})
        store.transition("task", "tsk-1", 0, "QUEUED", "RUNNING", "op-1", "TASK_STARTED", {})
        os._exit(42)
    if mode == "after_publish":
        with sqlite3.connect(database) as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS external_effects (message_id TEXT PRIMARY KEY)")
        message = store.claim_outbox("publisher-a", now=0, lease_seconds=1)[0]
        with sqlite3.connect(database) as connection:
            connection.execute("INSERT OR IGNORE INTO external_effects(message_id) VALUES (?)", (message.message_id,))
        os._exit(43)
    if mode in {"during_consume", "after_inbox"}:
        with sqlite3.connect(database) as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS consumer_effects (message_id TEXT PRIMARY KEY)")

        def apply(connection: sqlite3.Connection, payload: dict[str, object]) -> dict[str, object]:
            connection.execute("INSERT INTO consumer_effects(message_id) VALUES (?)", (payload["id"],))
            if mode == "during_consume":
                os._exit(44)
            return {"applied": True}

        store.consume("worker", "msg-1", {"id": "msg-1"}, apply)
        os._exit(45)
    raise ValueError(f"unknown crash mode: {mode}")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
