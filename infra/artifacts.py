from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .identity import new_id


@dataclass(frozen=True, slots=True)
class Artifact:
    artifact_id: str
    project_id: str
    session_id: str
    media_type: str
    content_hash: str


class ArtifactStore:
    def __init__(self, database_path: str | Path) -> None:
        self._database_path = str(database_path)
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS artifacts "
                "(artifact_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, session_id TEXT NOT NULL, "
                "media_type TEXT NOT NULL, content_hash TEXT NOT NULL, content BLOB NOT NULL)"
            )

    def put(self, project_id: str, session_id: str, media_type: str, content: bytes) -> Artifact:
        artifact = Artifact(new_id("artifact"), project_id, session_id, media_type, hashlib.sha256(content).hexdigest())
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "INSERT INTO artifacts (artifact_id, project_id, session_id, media_type, content_hash, content) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (artifact.artifact_id, artifact.project_id, artifact.session_id, artifact.media_type, artifact.content_hash, content),
            )
        return artifact

    def get_for_project(self, project_id: str, artifact_id: str) -> Artifact:
        with sqlite3.connect(self._database_path) as connection:
            row = connection.execute(
                "SELECT artifact_id, project_id, session_id, media_type, content_hash "
                "FROM artifacts WHERE artifact_id = ?", (artifact_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"unknown artifact: {artifact_id}")
        if row[1] != project_id:
            raise PermissionError("artifact access crosses project boundary")
        return Artifact(*row)

