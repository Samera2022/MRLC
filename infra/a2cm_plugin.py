from __future__ import annotations

from dataclasses import dataclass, replace
import sqlite3
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Observation:
    observation_id: str
    actor_id: str
    content: str
    evidence_ref: str
    confidence: float


@dataclass(frozen=True, slots=True)
class BeliefCandidate:
    candidate_id: str
    actor_id: str
    statement: str
    evidence_refs: tuple[str, ...]
    confidence: float
    status: str = "CANDIDATE"

    def __post_init__(self) -> None:
        if not self.evidence_refs:
            raise ValueError("belief candidate requires evidence")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("belief confidence must be between zero and one")


@dataclass(frozen=True, slots=True)
class DecisionPacket:
    current_observation: str
    relevant_memory_refs: tuple[str, ...]
    self_state_ref: str | None
    other_state_ref: str | None
    relationship_state_ref: str | None
    candidate_hypotheses: tuple[str, ...]
    candidate_actions: tuple[str, ...]
    known_uncertainty: tuple[str, ...]
    question: str
    desired_output: str


@dataclass(frozen=True, slots=True)
class RolloverState:
    identity_version: str
    current_goals: tuple[str, ...]
    relationship_state_refs: tuple[str, ...]
    unresolved_candidates: tuple[str, ...]
    recent_episodes: tuple[str, ...]
    policy_version: str


class A2CMPlugin:
    def __init__(self, database_path: str | Path | None = None) -> None:
        self._database_path = str(database_path) if database_path is not None else None
        self._candidates: dict[str, BeliefCandidate] = {}
        if self._database_path is not None:
            self._initialize_persistence()
            self._load_candidates()

    def observe(self, observation: Observation, source: str) -> BeliefCandidate:
        if source not in {"fast_tool", "primary", "frontier"}:
            raise ValueError(f"unsupported observation source: {source}")
        candidate = BeliefCandidate(
            candidate_id=f"cand_{observation.observation_id}",
            actor_id=observation.actor_id,
            statement=observation.content,
            evidence_refs=(observation.evidence_ref,),
            confidence=observation.confidence,
        )
        self._candidates[candidate.candidate_id] = candidate
        self._persist(candidate)
        return candidate

    def promote(self, candidate_id: str, actor: str) -> BeliefCandidate:
        if actor != "primary":
            raise PermissionError("only Primary may promote belief candidates")
        try:
            candidate = self._candidates[candidate_id]
        except KeyError as error:
            raise KeyError(f"unknown belief candidate: {candidate_id}") from error
        promoted = replace(candidate, status="PROMOTED")
        self._candidates[candidate_id] = promoted
        self._persist(promoted)
        return promoted

    @staticmethod
    def prepare_frontier_packet(packet: DecisionPacket) -> DecisionPacket:
        return replace(packet, self_state_ref=None, other_state_ref=None, relationship_state_ref=None)

    @staticmethod
    def rollover(state: RolloverState) -> RolloverState:
        return state

    def _connect(self) -> sqlite3.Connection:
        if self._database_path is None:
            raise RuntimeError("A2CM persistence is not configured")
        connection = sqlite3.connect(self._database_path, timeout=30.0)
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def _initialize_persistence(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS a2cm_candidates (
                    candidate_id TEXT PRIMARY KEY,
                    actor_id TEXT NOT NULL,
                    statement TEXT NOT NULL,
                    evidence_refs_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    status TEXT NOT NULL
                )
                """
            )

    def _persist(self, candidate: BeliefCandidate) -> None:
        if self._database_path is None:
            return
        import json

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO a2cm_candidates(
                    candidate_id, actor_id, statement, evidence_refs_json, confidence, status
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(candidate_id) DO UPDATE SET
                    status = excluded.status
                """,
                (
                    candidate.candidate_id, candidate.actor_id, candidate.statement,
                    json.dumps(candidate.evidence_refs), candidate.confidence, candidate.status,
                ),
            )

    def _load_candidates(self) -> None:
        import json

        with self._connect() as connection:
            rows = connection.execute(
                "SELECT candidate_id, actor_id, statement, evidence_refs_json, confidence, status "
                "FROM a2cm_candidates"
            ).fetchall()
        self._candidates = {
            str(row[0]): BeliefCandidate(
                candidate_id=str(row[0]), actor_id=str(row[1]), statement=str(row[2]),
                evidence_refs=tuple(json.loads(str(row[3]))), confidence=float(row[4]),
                status=str(row[5]),
            )
            for row in rows
        }
