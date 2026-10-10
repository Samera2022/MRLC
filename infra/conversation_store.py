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
"""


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
