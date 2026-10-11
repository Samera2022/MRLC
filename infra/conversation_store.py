from __future__ import annotations

import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversation_members (
    project_id TEXT NOT NULL, role_id TEXT NOT NULL, module TEXT NOT NULL,
    responsibility TEXT NOT NULL, keywords TEXT NOT NULL, session_id TEXT NOT NULL,
    profile_version TEXT NOT NULL, coordinator INTEGER NOT NULL,
    PRIMARY KEY(project_id,role_id)
);
CREATE TABLE IF NOT EXISTS conversation_messages (
    message_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, actor_id TEXT NOT NULL,
    content TEXT NOT NULL, role_id TEXT NOT NULL, session_id TEXT NOT NULL,
    task_id TEXT NOT NULL, state TEXT NOT NULL, reply TEXT, error TEXT,
    reply_to TEXT, created_at REAL NOT NULL, started_at REAL,
    invocation_id TEXT, provider_request_id TEXT, model TEXT, usage_total INTEGER,
    fencing_token INTEGER, route_reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversation_role_overrides (
    project_id TEXT NOT NULL, role_id TEXT NOT NULL, origin TEXT NOT NULL,
    status TEXT NOT NULL, schema_version TEXT NOT NULL, definition_json TEXT NOT NULL,
    base_profile_version TEXT, created_by TEXT NOT NULL, updated_by TEXT NOT NULL,
    created_at REAL NOT NULL, updated_at REAL NOT NULL,
    PRIMARY KEY(project_id,role_id)
);
CREATE TABLE IF NOT EXISTS conversation_role_grants (
    project_id TEXT NOT NULL, role_id TEXT NOT NULL, authority TEXT NOT NULL,
    granted_by TEXT NOT NULL, granted_at REAL NOT NULL,
    PRIMARY KEY(project_id,role_id,authority)
);
"""

ROLE_ORIGINS = frozenset({"override", "custom"})
ROLE_STATUSES = frozenset({"ACTIVE", "DISABLED"})


class ConversationStore:
    """Infra-owned writer for project conversation state; callers pass their transaction."""

    @staticmethod
    def initialize(connection) -> None:
        connection.executescript(SCHEMA)

    @staticmethod
    def add_member(connection, project_id, role, session_id, profile_version, coordinator) -> None:
        connection.execute("INSERT INTO conversation_members VALUES(?,?,?,?,?,?,?,?)", (
            project_id, role["role_id"], role["module"], role["responsibility"],
            json.dumps(role["keywords"]), session_id, profile_version, int(coordinator)))

    @staticmethod
    def remove_member(connection, project_id, role_id) -> None:
        """Drop one member row; role definitions stay authoritative elsewhere."""
        connection.execute("DELETE FROM conversation_members WHERE project_id=? AND role_id=?",
                           (project_id, role_id))

    @staticmethod
    def members(connection, project_id) -> list:
        return list(connection.execute(
            "SELECT * FROM conversation_members WHERE project_id=? ORDER BY role_id", (project_id,)))

    @staticmethod
    def update_member(connection, project_id, role, coordinator) -> None:
        """Refresh the routing fields of an existing member without changing its session."""
        connection.execute(
            "UPDATE conversation_members SET module=?,responsibility=?,keywords=?,coordinator=? "
            "WHERE project_id=? AND role_id=?",
            (role["module"], role["responsibility"], json.dumps(role["keywords"]), int(coordinator),
             project_id, role["role_id"]))

    @staticmethod
    def add_message(connection, message_id, project_id, actor_id, content, role_id, session_id,
                    task_id, reply_to, route_reason) -> None:
        connection.execute(
            "INSERT INTO conversation_messages(message_id,project_id,actor_id,content,role_id,"
            "session_id,task_id,state,reply_to,created_at,route_reason) VALUES(?,?,?,?,?,?,?,'QUEUED',?,?,?)",
            (message_id, project_id, actor_id, content, role_id, session_id, task_id, reply_to,
             time.time(), route_reason))

    @staticmethod
    def mark_running(connection, message_id, invocation_id, fencing_token) -> None:
        connection.execute(
            "UPDATE conversation_messages SET state='RUNNING',started_at=?,invocation_id=?,"
            "fencing_token=? WHERE message_id=?", (time.time(), invocation_id, fencing_token, message_id))

    @staticmethod
    def mark_unknown(connection, message_id, error) -> None:
        connection.execute("UPDATE conversation_messages SET state='UNKNOWN',error=? WHERE message_id=?",
                           (error, message_id))

    @staticmethod
    def finish(connection, message_id, state, *, reply=None, error=None, provider_request_id=None,
               model=None, usage_total=None) -> None:
        connection.execute(
            "UPDATE conversation_messages SET state=?,reply=?,error=?,provider_request_id=?,"
            "model=?,usage_total=? WHERE message_id=?",
            (state, reply, error, provider_request_id, model, usage_total, message_id))


    # -- project role overrides -------------------------------------------------

    @staticmethod
    def role_overrides(connection, project_id) -> list:
        return list(connection.execute(
            "SELECT * FROM conversation_role_overrides WHERE project_id=? ORDER BY role_id", (project_id,)))

    @staticmethod
    def role_override(connection, project_id, role_id):
        return connection.execute(
            "SELECT * FROM conversation_role_overrides WHERE project_id=? AND role_id=?",
            (project_id, role_id)).fetchone()

    @staticmethod
    def set_role_override(connection, project_id, *, role_id, origin, status, schema_version,
                          definition_json, base_profile_version, created_by, updated_by, now) -> None:
        existing = ConversationStore.role_override(connection, project_id, role_id)
        created_at = existing["created_at"] if existing else now
        connection.execute(
            "INSERT INTO conversation_role_overrides(project_id,role_id,origin,status,schema_version,"
            "definition_json,base_profile_version,created_by,updated_by,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(project_id,role_id) DO UPDATE SET "
            "origin=excluded.origin,status=excluded.status,schema_version=excluded.schema_version,"
            "definition_json=excluded.definition_json,base_profile_version=excluded.base_profile_version,"
            "updated_by=excluded.updated_by,updated_at=excluded.updated_at",
            (project_id, role_id, origin, status, schema_version, definition_json,
             base_profile_version, created_by, updated_by, created_at, now))

    # -- project role grants ----------------------------------------------------

    @staticmethod
    def role_grants(connection, project_id) -> list:
        return list(connection.execute(
            "SELECT * FROM conversation_role_grants WHERE project_id=? ORDER BY role_id,authority",
            (project_id,)))

    @staticmethod
    def grant_role(connection, project_id, *, role_id, authority, granted_by, now) -> None:
        connection.execute(
            "INSERT INTO conversation_role_grants(project_id,role_id,authority,granted_by,granted_at) "
            "VALUES(?,?,?,?,?) ON CONFLICT(project_id,role_id,authority) DO UPDATE SET "
            "granted_by=excluded.granted_by,granted_at=excluded.granted_at",
            (project_id, role_id, authority, granted_by, now))
