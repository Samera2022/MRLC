from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class SkillVersion:
    skill_id: str
    version: str
    capabilities: frozenset[str]


class SkillRegistry:
    def __init__(self, database_path: str | Path) -> None:
        self._database_path = str(database_path)
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS skills "
                "(skill_id TEXT NOT NULL, version TEXT NOT NULL, capabilities TEXT NOT NULL, "
                "PRIMARY KEY (skill_id, version))"
            )

    def register(self, skill: SkillVersion) -> None:
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "INSERT OR REPLACE INTO skills (skill_id, version, capabilities) VALUES (?, ?, ?)",
                (skill.skill_id, skill.version, ",".join(sorted(skill.capabilities))),
            )

    def resolve(self, capability: str) -> SkillVersion:
        with sqlite3.connect(self._database_path) as connection:
            rows = connection.execute(
                "SELECT skill_id, version, capabilities FROM skills"
            ).fetchall()
        candidates = [
            SkillVersion(row[0], row[1], frozenset(filter(None, row[2].split(","))))
            for row in rows
            if capability in row[2].split(",")
        ]
        if not candidates:
            raise KeyError(f"no skill provides capability: {capability}")
        return max(candidates, key=lambda skill: tuple(int(part) for part in skill.version.split(".")))

