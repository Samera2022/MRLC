import sqlite3

import pytest

from infra.a2cm_plugin import (
    A2CMPlugin,
    BeliefCandidate,
    DecisionPacket,
    Observation,
    RolloverState,
)


def test_fast_observation_stays_candidate_until_primary_review() -> None:
    plugin = A2CMPlugin()
    candidate = plugin.observe(
        Observation("obs_1", "actor_1", "I prefer tea", "memory:mem_1", 0.8),
        source="fast_tool",
    )

    assert candidate.status == "CANDIDATE"
    with pytest.raises(PermissionError, match="Primary"):
        plugin.promote(candidate.candidate_id, "fast_tool")
    promoted = plugin.promote(
        candidate.candidate_id,
        "primary",
        policy_version="belief-policy-v2",
        counterevidence=("memory:mem-contradiction",),
        uncertainty=("single observation",),
    )
    assert promoted.status == "PROMOTED"
    assert promoted.reviewer == "primary"
    assert promoted.policy_version == "belief-policy-v2"
    assert promoted.counterevidence == ("memory:mem-contradiction",)
    assert promoted.uncertainty == ("single observation",)


def test_frontier_packet_minimizes_context_and_keeps_uncertainty() -> None:
    packet = DecisionPacket(
        current_observation="user asks about tea",
        relevant_memory_refs=("mem_1",),
        self_state_ref="self_v1",
        other_state_ref=None,
        relationship_state_ref=None,
        candidate_hypotheses=("preference",),
        candidate_actions=("answer",),
        known_uncertainty=("low confidence",),
        question="what should be said?",
        desired_output="recommendation",
    )
    filtered = A2CMPlugin().prepare_frontier_packet(packet)

    assert filtered.self_state_ref is None
    assert filtered.relevant_memory_refs == ("mem_1",)
    assert filtered.known_uncertainty == ("low confidence",)


def test_primary_rollover_preserves_identity_goals_and_candidates() -> None:
    plugin = A2CMPlugin()
    state = RolloverState("identity_v1", ("goal_1",), ("rel_1",), ("cand_1",), ("episode_1",), "policy_v1")

    restored = plugin.rollover(state)

    assert restored == state


def test_belief_candidate_requires_evidence() -> None:
    with pytest.raises(ValueError, match="evidence"):
        BeliefCandidate("cand_1", "actor_1", "likes tea", (), 0.7)


def test_belief_candidate_survives_plugin_restart(tmp_path) -> None:
    database = tmp_path / "a2cm.sqlite"
    first = A2CMPlugin(database_path=database)
    candidate = first.observe(
        Observation("obs_restart", "actor_1", "I prefer coffee", "memory:mem_2", 0.7),
        source="fast_tool",
    )

    restarted = A2CMPlugin(database_path=database)
    promoted = restarted.promote(
        candidate.candidate_id,
        "primary",
        policy_version="belief-policy-v1",
        uncertainty=("needs more sessions",),
    )

    assert promoted.status == "PROMOTED"
    assert promoted.reviewer == "primary"
    assert promoted.policy_version == "belief-policy-v1"
    assert promoted.uncertainty == ("needs more sessions",)


def test_promotion_provenance_migrates_legacy_candidate_schema(tmp_path) -> None:
    database = tmp_path / "legacy-a2cm.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE a2cm_candidates ("
            "candidate_id TEXT PRIMARY KEY, actor_id TEXT NOT NULL, statement TEXT NOT NULL, "
            "evidence_refs_json TEXT NOT NULL, confidence REAL NOT NULL, status TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO a2cm_candidates VALUES (?, ?, ?, ?, ?, ?)",
            ("cand_legacy", "actor_1", "likes tea", '["memory:1"]', 0.6, "CANDIDATE"),
        )

    plugin = A2CMPlugin(database_path=database)
    promoted = plugin.promote(
        "cand_legacy", "primary", policy_version="policy-v2", uncertainty=("legacy evidence",)
    )
    restarted = A2CMPlugin(database_path=database)

    assert promoted.reviewer == "primary"
    assert restarted._candidates["cand_legacy"].policy_version == "policy-v2"
    assert restarted._candidates["cand_legacy"].uncertainty == ("legacy evidence",)
