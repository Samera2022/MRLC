from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from collections.abc import Callable
from typing import Any


@dataclass(frozen=True, slots=True)
class Event:
    event_id: str
    project_id: str
    event_type: str
    payload: dict[str, Any]
    occurred_at: datetime
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class AppendReceipt:
    event_id: str
    sequence: int


class EventStore:
    def __init__(self, database_path: str | Path) -> None:
        self._database_path = str(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    project_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    PRIMARY KEY (project_id, sequence),
                    UNIQUE (project_id, idempotency_key)
                )
                """
            )

    def append(self, event: Event) -> AppendReceipt:
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT event_id, sequence, event_type, payload FROM events "
                "WHERE project_id = ? AND idempotency_key = ?",
                (event.project_id, event.idempotency_key),
            ).fetchone()
            if existing is not None:
                if (
                    existing["event_id"] != event.event_id
                    or existing["event_type"] != event.event_type
                    or json.loads(existing["payload"]) != event.payload
                ):
                    raise ValueError("idempotency key conflicts with an existing event")
                return AppendReceipt(event_id=event.event_id, sequence=existing["sequence"])

            row = connection.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence "
                "FROM events WHERE project_id = ?",
                (event.project_id,),
            ).fetchone()
            sequence = int(row["next_sequence"])
            connection.execute(
                "INSERT INTO events "
                "(project_id, sequence, event_id, event_type, payload, occurred_at, idempotency_key) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    event.project_id,
                    sequence,
                    event.event_id,
                    event.event_type,
                    json.dumps(event.payload, sort_keys=True),
                    event.occurred_at.isoformat(),
                    event.idempotency_key,
                ),
            )
            return AppendReceipt(event_id=event.event_id, sequence=sequence)

    def read(self, project_id: str, after_sequence: int = 0) -> list[Event]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT event_id, project_id, event_type, payload, occurred_at, idempotency_key "
                "FROM events WHERE project_id = ? AND sequence > ? ORDER BY sequence",
                (project_id, after_sequence),
            ).fetchall()
        return [
            Event(
                event_id=row["event_id"],
                project_id=row["project_id"],
                event_type=row["event_type"],
                payload=json.loads(row["payload"]),
                occurred_at=datetime.fromisoformat(row["occurred_at"]),
                idempotency_key=row["idempotency_key"],
            )
            for row in rows
        ]

    def replay(self, project_id: str, apply: Callable[[Event], None], after_sequence: int = 0) -> None:
        for event in self.read(project_id, after_sequence):
            apply(event)
