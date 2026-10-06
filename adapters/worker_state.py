from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from adapters.contract import (
    AdapterResult,
    AttachResult,
    ReturnPackage,
    StandardWorkerEvent,
    TestResult,
    WorkerSessionSpec,
)


class FencingViolation(RuntimeError):
    pass


class CursorGap(RuntimeError):
    pass


class WorkerRunStore:
    def __init__(self, database: str | Path) -> None:
        self._database = Path(database)
        self._database.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS worker_runs (
                    handle TEXT PRIMARY KEY,
                    adapter TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    fencing_token INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS worker_events (
                    handle TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    fencing_token INTEGER NOT NULL,
                    PRIMARY KEY (handle, sequence),
                    FOREIGN KEY (handle) REFERENCES worker_runs(handle) ON DELETE CASCADE
                );
                """
            )

    def record(
        self,
        adapter: str,
        spec: WorkerSessionSpec,
        result: AdapterResult,
    ) -> None:
        if not result.handle:
            return
        expected_sequences = list(
            range(spec.event_cursor + 1, spec.event_cursor + len(result.events) + 1)
        )
        if [event.sequence for event in result.events] != expected_sequences:
            raise CursorGap(f"non-contiguous event sequence for {result.handle}")
        if any(event.fencing_token != spec.lease_token for event in result.events):
            raise FencingViolation(f"event fencing token mismatch for {result.handle}")
        package_json = json.dumps(asdict(result.return_package), sort_keys=True)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT fencing_token FROM worker_runs WHERE handle = ?",
                (result.handle,),
            ).fetchone()
            if existing is not None and int(existing[0]) > spec.lease_token:
                raise FencingViolation(f"stale worker result for {result.handle}")
            connection.execute(
                """
                INSERT INTO worker_runs(handle, adapter, session_id, task_id, fencing_token, status, result_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(handle) DO UPDATE SET
                    adapter = excluded.adapter,
                    session_id = excluded.session_id,
                    task_id = excluded.task_id,
                    fencing_token = excluded.fencing_token,
                    status = excluded.status,
                    result_json = excluded.result_json
                """,
                (
                    result.handle,
                    adapter,
                    spec.session_id,
                    spec.task_id,
                    spec.lease_token,
                    result.return_package.status,
                    package_json,
                ),
            )
            for event in result.events:
                payload_json = json.dumps(event.payload, sort_keys=True)
                stored = connection.execute(
                    """
                    SELECT event_id, event_type, payload_json, fencing_token
                    FROM worker_events WHERE handle = ? AND sequence = ?
                    """,
                    (result.handle, event.sequence),
                ).fetchone()
                expected = (event.event_id, event.event_type, payload_json, event.fencing_token)
                if stored is not None:
                    if tuple(stored) != expected:
                        raise CursorGap(
                            f"conflicting event at sequence {event.sequence} for {result.handle}"
                        )
                    continue
                try:
                    connection.execute(
                        """
                        INSERT INTO worker_events(
                            handle, sequence, event_id, event_type, payload_json, fencing_token
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (result.handle, event.sequence, *expected),
                    )
                except sqlite3.IntegrityError as error:
                    raise CursorGap(f"duplicate event id {event.event_id}") from error

    def attach(self, handle: str, fencing_token: int) -> AttachResult:
        row = self._run(handle, fencing_token)
        last_sequence = self._last_sequence(handle)
        return AttachResult(handle, str(row["status"]), last_sequence, fencing_token)

    def events(
        self,
        handle: str,
        cursor: int,
        fencing_token: int,
    ) -> tuple[StandardWorkerEvent, ...]:
        self._run(handle, fencing_token)
        last_sequence = self._last_sequence(handle)
        if cursor < 0 or cursor > last_sequence:
            raise CursorGap(f"cursor {cursor} outside 0..{last_sequence} for {handle}")
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM worker_events WHERE handle = ? AND sequence > ? ORDER BY sequence",
                (handle, cursor),
            ).fetchall()
        return tuple(
            StandardWorkerEvent(
                str(row["event_id"]),
                int(row["sequence"]),
                str(row["event_type"]),
                json.loads(str(row["payload_json"])),
                int(row["fencing_token"]),
            )
            for row in rows
        )

    def collect_result(self, handle: str, fencing_token: int) -> ReturnPackage:
        row = self._run(handle, fencing_token)
        payload = json.loads(str(row["result_json"]))
        return ReturnPackage(
            str(payload["status"]),
            str(payload["summary"]),
            tuple(payload["changed_files"]),
            tuple(TestResult(**item) for item in payload["tests"]),
            str(payload["log_ref"]),
        )

    def advance_fence(self, handle: str, fencing_token: int) -> None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT fencing_token FROM worker_runs WHERE handle = ?",
                (handle,),
            ).fetchone()
            if row is None:
                raise KeyError(handle)
            current = int(row[0])
            if fencing_token <= current:
                raise FencingViolation(
                    f"fencing token {fencing_token} must exceed {current} for {handle}"
                )
            connection.execute(
                "UPDATE worker_runs SET fencing_token = ? WHERE handle = ?",
                (fencing_token, handle),
            )

    def _run(self, handle: str, fencing_token: int) -> sqlite3.Row:
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT * FROM worker_runs WHERE handle = ?",
                (handle,),
            ).fetchone()
        if row is None:
            raise KeyError(handle)
        current = int(row["fencing_token"])
        if current != fencing_token:
            raise FencingViolation(
                f"fencing token {fencing_token} is stale; current token is {current}"
            )
        return row

    def _last_sequence(self, handle: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COALESCE(MAX(sequence), 0) FROM worker_events WHERE handle = ?",
                (handle,),
            ).fetchone()
        return int(row[0])

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection
