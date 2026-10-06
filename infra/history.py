from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    project_id: str
    session_id: str
    actor: str
    content: str
    occurred_at: datetime


class HistoryStore:
    def __init__(self, database_path: str | Path) -> None:
        self._database_path = str(database_path)
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS history "
                "(project_id TEXT NOT NULL, session_id TEXT NOT NULL, actor TEXT NOT NULL, "
                "content TEXT NOT NULL, occurred_at TEXT NOT NULL)"
            )

    def append(self, entry: HistoryEntry) -> None:
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "INSERT INTO history (project_id, session_id, actor, content, occurred_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (entry.project_id, entry.session_id, entry.actor, entry.content, entry.occurred_at.isoformat()),
            )

    def query(self, project_id: str, session_id: str) -> list[HistoryEntry]:
        with sqlite3.connect(self._database_path) as connection:
            rows = connection.execute(
                "SELECT project_id, session_id, actor, content, occurred_at FROM history "
                "WHERE project_id = ? AND session_id = ? ORDER BY occurred_at",
                (project_id, session_id),
            ).fetchall()
        return [HistoryEntry(row[0], row[1], row[2], row[3], datetime.fromisoformat(row[4])) for row in rows]

