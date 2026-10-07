from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
import json
import sqlite3
from pathlib import Path


class ParkDecision(StrEnum):
    ACCEPT = "PARK_ACCEPT"
    DEFER = "PARK_DEFER"
    DENY = "PARK_DENY"


@dataclass(frozen=True, slots=True)
class SessionMeta:
    session_id: str
    project_id: str
    priority: int
    task_state: str = "RUNNABLE"
    slot_state: str = "NONE"
    yieldability: str = "after_turn"
    lease_started: int | None = None
    park_requested: bool = False
    family_parent: str | None = None
    fencing_token: int = 0


class Scheduler:
    def __init__(
        self,
        capacity: int = 2,
        lease_ttl_seconds: int = 300,
        database_path: str | Path | None = None,
    ) -> None:
        if capacity < 1:
            raise ValueError("scheduler capacity must be positive")
        self.capacity = capacity
        self.lease_ttl_seconds = lease_ttl_seconds
        self._database_path = str(database_path) if database_path is not None else None
        self._sessions: dict[str, SessionMeta] = {}
        self._queue: list[str] = []
        if self._database_path is not None:
            self._initialize_persistence()
            self._load()

    def enqueue(self, session: SessionMeta) -> None:
        if session.session_id in self._sessions:
            current = self._sessions[session.session_id]
            if current.slot_state in {"PARKED", "NONE"}:
                if session.session_id not in self._queue:
                    self._queue.append(session.session_id)
                self._sessions[session.session_id] = replace(
                    session,
                    slot_state="QUEUED",
                    fencing_token=current.fencing_token,
                )
            else:
                self._sessions[session.session_id] = replace(
                    session,
                    slot_state=current.slot_state,
                    fencing_token=current.fencing_token,
                )
            self._persist()
            return
        self._sessions[session.session_id] = replace(session, slot_state="QUEUED")
        self._queue.append(session.session_id)
        self._persist()

    def dispatch(self, now: int = 0) -> SessionMeta | None:
        if self._active_count() >= self.capacity:
            return None
        candidates = [
            session
            for session in self._sessions.values()
            if self._eligible(session.session_id)
            and (session.session_id in self._queue or session.slot_state == "RESERVED_FAMILY")
        ]
        if not candidates:
            return None
        family_candidates = [session for session in candidates if session.slot_state == "RESERVED_FAMILY"]
        selected = max(family_candidates or candidates, key=lambda session: session.priority)
        if selected.session_id in self._queue:
            self._queue.remove(selected.session_id)
        selected = replace(
            selected,
            slot_state="ACTIVE",
            lease_started=now,
            fencing_token=selected.fencing_token + 1,
        )
        self._sessions[selected.session_id] = selected
        self._persist()
        return selected

    def turn_end(self, session_id: str) -> None:
        session = self._get(session_id)
        if session.park_requested:
            self._sessions[session_id] = replace(session, slot_state="PARKED", lease_started=None, park_requested=False)
            self._persist()

    def park(self, session_id: str, decision: ParkDecision | str, reason: str) -> None:
        try:
            decision = ParkDecision(decision)
        except ValueError as error:
            raise ValueError(f"unknown park decision: {decision}") from error
        session = self._get(session_id)
        if decision is ParkDecision.ACCEPT:
            self._sessions[session_id] = replace(session, slot_state="PARKED", lease_started=None)
        elif decision is ParkDecision.DEFER:
            self._sessions[session_id] = replace(session, park_requested=True)
        elif decision is ParkDecision.DENY:
            self._sessions[session_id] = replace(session, park_requested=False)
        self._persist()

    def complete_child(self, child_session_id: str, parent_session_id: str) -> None:
        parent = self._get(parent_session_id)
        self._sessions[parent_session_id] = replace(parent, slot_state="RESERVED_FAMILY", family_parent=parent_session_id)
        if child_session_id in self._sessions:
            child = self._sessions[child_session_id]
            self._sessions[child_session_id] = replace(child, slot_state="PARKED", lease_started=None)
        self._persist()

    def watchdog(self, now: int) -> None:
        for session_id, session in tuple(self._sessions.items()):
            if session.slot_state == "ACTIVE" and session.lease_started is not None:
                if now - session.lease_started > self.lease_ttl_seconds:
                    self._sessions[session_id] = replace(session, slot_state="PARKED", lease_started=None)
        self._persist()

    def task_state(self, session_id: str) -> str:
        return self._get(session_id).task_state

    def slot_state(self, session_id: str) -> str:
        return self._get(session_id).slot_state

    def get(self, session_id: str) -> SessionMeta:
        return self._get(session_id)

    def _eligible(self, session_id: str) -> bool:
        return self._sessions[session_id].slot_state in {"QUEUED", "RESERVED_FAMILY"}

    def _active_count(self) -> int:
        return sum(session.slot_state in {"ACTIVE", "DRAINING"} for session in self._sessions.values())

    def _get(self, session_id: str) -> SessionMeta:
        try:
            return self._sessions[session_id]
        except KeyError as error:
            raise KeyError(f"unknown session: {session_id}") from error

    def _initialize_persistence(self) -> None:
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS scheduler_state (id INTEGER PRIMARY KEY CHECK (id = 1), state_json TEXT NOT NULL)"
            )

    def _connect(self) -> sqlite3.Connection:
        if self._database_path is None:
            raise RuntimeError("scheduler persistence is not configured")
        connection = sqlite3.connect(self._database_path, timeout=30.0)
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def _persist(self) -> None:
        if self._database_path is None:
            return
        state = {
            "sessions": {
                session_id: {
                    "session_id": session.session_id,
                    "project_id": session.project_id,
                    "priority": session.priority,
                    "task_state": session.task_state,
                    "slot_state": session.slot_state,
                    "yieldability": session.yieldability,
                    "lease_started": session.lease_started,
                    "park_requested": session.park_requested,
                    "family_parent": session.family_parent,
                    "fencing_token": session.fencing_token,
                }
                for session_id, session in self._sessions.items()
            },
            "queue": self._queue,
        }
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO scheduler_state(id, state_json) VALUES (1, ?) "
                "ON CONFLICT(id) DO UPDATE SET state_json = excluded.state_json",
                (json.dumps(state, sort_keys=True),),
            )

    def _load(self) -> None:
        with self._connect() as connection:
            row = connection.execute("SELECT state_json FROM scheduler_state WHERE id = 1").fetchone()
        if row is None:
            return
        state = json.loads(str(row[0]))
        sessions = state.get("sessions", {})
        self._sessions = {
            session_id: SessionMeta(**dict(value))
            for session_id, value in sessions.items()
        }
        self._queue = [str(session_id) for session_id in state.get("queue", [])]
