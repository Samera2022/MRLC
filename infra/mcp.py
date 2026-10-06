from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    tool_id: str
    name: str
    allowed_roles: frozenset[str]
    allowed_projects: frozenset[str]


class McpRegistry:
    def __init__(self, database_path: str | Path) -> None:
        self._database_path = str(database_path)
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS mcp_tools "
                "(tool_id TEXT PRIMARY KEY, name TEXT NOT NULL, roles TEXT NOT NULL, projects TEXT NOT NULL)"
            )

    def register(self, tool: ToolDefinition) -> None:
        with sqlite3.connect(self._database_path) as connection:
            connection.execute(
                "INSERT OR REPLACE INTO mcp_tools (tool_id, name, roles, projects) VALUES (?, ?, ?, ?)",
                (tool.tool_id, tool.name, ",".join(sorted(tool.allowed_roles)), ",".join(sorted(tool.allowed_projects))),
            )

    def resolve(self, tool_id: str, role_id: str, project_id: str) -> ToolDefinition:
        with sqlite3.connect(self._database_path) as connection:
            row = connection.execute(
                "SELECT tool_id, name, roles, projects FROM mcp_tools WHERE tool_id = ?", (tool_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"unknown MCP tool: {tool_id}")
        tool = ToolDefinition(row[0], row[1], frozenset(filter(None, row[2].split(","))), frozenset(filter(None, row[3].split(","))))
        if role_id not in tool.allowed_roles or project_id not in tool.allowed_projects:
            raise PermissionError("MCP tool access denied")
        return tool

