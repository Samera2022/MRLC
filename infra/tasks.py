from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .identity import new_id


@dataclass(frozen=True, slots=True)
class TaskSpec:
    project_id: str
    title: str


@dataclass(frozen=True, slots=True)
class Task:
    task_id: str
    project_id: str
    title: str
    state: str


class TaskRegistry:
    def __init__(self, database_path: str | Path) -> None:
        self._database_path = str(database_path)
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS tasks "
                "(task_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, title TEXT NOT NULL, state TEXT NOT NULL)"
            )

    def create(self, spec: TaskSpec) -> Task:
        if not spec.title.strip():
            raise ValueError("task title must not be empty")
        task = Task(new_id("task"), spec.project_id, spec.title, "CREATED")
        with sqlite3.connect(self._database_path) as connection:
            self.create_in_connection(connection, task)
        return task

    def create_in_connection(self, connection: sqlite3.Connection, task: Task) -> Task:
        connection.execute(
            "INSERT INTO tasks (task_id, project_id, title, state) VALUES (?, ?, ?, ?)",
            (task.task_id, task.project_id, task.title, task.state),
        )
        return task

    def transition(self, task_id: str, expected_state: str, target_state: str) -> Task:
        with sqlite3.connect(self._database_path) as connection:
            return self.transition_in_connection(connection, task_id, expected_state, target_state)

    def transition_in_connection(
        self,
        connection: sqlite3.Connection,
        task_id: str,
        expected_state: str,
        target_state: str,
    ) -> Task:
        row = connection.execute(
            "SELECT task_id, project_id, title, state FROM tasks WHERE task_id = ?", (task_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"unknown task: {task_id}")
        if row[3] != expected_state:
            raise ValueError(f"expected state {expected_state}, found {row[3]}")
        connection.execute("UPDATE tasks SET state = ? WHERE task_id = ?", (target_state, task_id))
        return Task(row[0], row[1], row[2], target_state)
