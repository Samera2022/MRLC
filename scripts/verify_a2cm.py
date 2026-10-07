from __future__ import annotations

import argparse
import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from infra.a2cm_plugin import A2CMPlugin, DecisionPacket, Observation, RolloverState
from infra.continuity import ContinuityStore
from infra.frontier import FrontierMode, FrontierPolicy, FrontierRequest, FrontierService
from infra.memory import EvidenceItem, MemoryItem, MemoryStore
from infra.retrieval.pipeline import RetrievalDocument, RetrievalPipeline
from infra.scheduler import Scheduler, SessionMeta
from infra.sessions import SessionRegistry, SessionSpec
from runtime.rollover import RuntimeRolloverService

REQUIRED_SCENARIOS = (
    "history_cross_session_retrieval", "fast_need_judge", "temporal_expiry", "disputed_evidence",
    "candidate_state_boundary", "promotion_provenance", "frontier_consult_review", "frontier_delegate_review",
    "privacy_minimization", "primary_park_resume", "identity_rollover", "safe_degradation",
    "shared_capacity_two", "plugin_removal_boundary",
)


def run_a2cm_scenarios(workdir: Path) -> dict[str, dict[str, object]]:
    workdir.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict[str, object]] = {}

    def record(name: str, callback: Any) -> None:
        try:
            callback()
        except Exception as error:
            results[name] = {"status": "FAIL", "evidence": [f"local://g7/{name}"], "error": str(error)}
        else:
            results[name] = {"status": "PASS", "evidence": [f"local://g7/{name}"]}

    now = datetime(2026, 10, 7, tzinfo=UTC)

    def history_retrieval() -> None:
        store = MemoryStore(workdir / "memory.sqlite3")
        store.put(MemoryItem("mem-session", "prj-g7", "shared", "episode", "user likes tea", ("evt-1",), now, .8), (EvidenceItem("ev-1", "evt-1", "supports", "history", .8),))
        assert store.query("prj-g7", "tea", "a2cm.primary", now)[0].memory_id == "mem-session"

    def fast_need_judge() -> None:
        plugin = A2CMPlugin(workdir / "a2cm.sqlite3")
        candidate = plugin.observe(Observation("obs-fast", "actor", "tea preference", "memory:1", .7), "fast_tool")
        assert candidate.status == "CANDIDATE"
        assert plugin.prepare_frontier_packet(DecisionPacket("tea", (), "self", None, None, (), (), (), "?", "answer")).self_state_ref is None

    def temporal_expiry() -> None:
        store = MemoryStore(workdir / "temporal.sqlite3")
        store.put(MemoryItem("expired", "prj-g7", "shared", "fact", "old fact", ("evt",), now - timedelta(days=2), .8, valid_to=now - timedelta(days=1)), (EvidenceItem("ev", "evt", "supports", "history", .8),))
        assert store.query("prj-g7", "old", "primary", now) == []

    def disputed() -> None:
        store = MemoryStore(workdir / "disputed.sqlite3")
        for memory_id, stance in (("m1", "supports"), ("m2", "contradicts")):
            store.put(MemoryItem(memory_id, "prj-g7", "shared", "fact", "disputed fact", (f"evt-{memory_id}",), now, .5), (EvidenceItem(f"e-{memory_id}", f"evt-{memory_id}", stance, "history", .5),))
        assert {item.memory_id for item in store.query("prj-g7", "disputed", "primary", now)} == {"m1", "m2"}

    def candidate_boundary() -> None:
        plugin = A2CMPlugin()
        candidate = plugin.observe(Observation("obs-boundary", "actor", "candidate", "evt", .6), "frontier")
        assert candidate.status == "CANDIDATE"

    def promotion() -> None:
        plugin = A2CMPlugin(workdir / "promotion.sqlite3")
        candidate = plugin.observe(Observation("obs-promote", "actor", "promote", "evt", .9), "primary")
        promoted = plugin.promote(candidate.candidate_id, "primary", policy_version="a2cm.v1", counterevidence=("evt-2",), uncertainty=("limited",))
        assert promoted.status == "PROMOTED" and promoted.reviewer == "primary" and promoted.evidence_refs

    def consult() -> None:
        service = FrontierService(FrontierPolicy(True, 10), workdir / "frontier.sqlite3")
        result = service.execute(FrontierRequest("prj-g7", "tsk", "ses-primary", "belief", FrontierMode.CONSULT, 2))
        assert result.advice and result.child_session_id is None

    def delegate() -> None:
        service = FrontierService(FrontierPolicy(True, 10), workdir / "frontier-delegate.sqlite3")
        result = service.execute(FrontierRequest("prj-g7", "tsk", "ses-primary", "belief", FrontierMode.DELEGATE, 2))
        assert result.child_session_id
        assert service.review(result.request_id, "ses-primary", "ACCEPT", True).review_state == "ACCEPTED"

    def privacy() -> None:
        packet = A2CMPlugin.prepare_frontier_packet(DecisionPacket("obs", ("mem",), "self", "other", "relationship", (), (), ("unknown",), "?", "answer"))
        assert packet.self_state_ref is None and packet.other_state_ref is None and packet.relationship_state_ref is None

    def park_resume() -> None:
        scheduler = Scheduler(capacity=1)
        scheduler.enqueue(SessionMeta("ses-primary", "prj-g7", 10))
        assert scheduler.dispatch(now=1)
        scheduler.park("ses-primary", "PARK_ACCEPT", "user turn")
        scheduler.enqueue(SessionMeta("ses-primary", "prj-g7", 10))
        assert scheduler.dispatch(now=2)

    def rollover() -> None:
        database = workdir / "rollover.sqlite3"
        sessions = SessionRegistry(database)
        continuity = ContinuityStore(database)
        original = sessions.create(SessionSpec("prj-g7", "a2cm", "primary"))
        result = RuntimeRolloverService(sessions, continuity).rollover(original.session_id, profile_version="a2cm.v1", policy_version="a2cm.p1", context_delta={"candidate": "cand"}, project_directory=str(workdir), client="verify-a2cm", completed=("observe",), blockers=("expert",), next_steps=("review",))
        assert sessions.get(result.new_session.session_id).project_id == "prj-g7"
        assert A2CMPlugin.rollover(RolloverState("identity", ("goal",), ("rel",), ("cand",), ("episode",), "p1")).unresolved_candidates == ("cand",)

    def degradation() -> None:
        service = FrontierService(FrontierPolicy(False, 1))
        try:
            service.execute(FrontierRequest("prj-g7", "tsk", "ses", "belief", FrontierMode.DELEGATE, 1))
        except PermissionError:
            return
        raise AssertionError("disabled delegation was accepted")

    def shared_capacity() -> None:
        scheduler = Scheduler(capacity=2)
        scheduler.enqueue(SessionMeta("ses-dev", "prj-g7", 10))
        scheduler.enqueue(SessionMeta("ses-a2cm", "prj-g7", 9))
        assert {scheduler.dispatch(now=1).session_id, scheduler.dispatch(now=1).session_id} == {"ses-dev", "ses-a2cm"}

    def removal_boundary() -> None:
        assert "infra" in __import__("infra").__name__
        assert A2CMPlugin().prepare_frontier_packet(DecisionPacket("obs", (), "self", None, None, (), (), (), "?", "answer")).self_state_ref is None

    callbacks = (history_retrieval, fast_need_judge, temporal_expiry, disputed, candidate_boundary, promotion, consult, delegate, privacy, park_resume, rollover, degradation, shared_capacity, removal_boundary)
    for name, callback in zip(REQUIRED_SCENARIOS, callbacks):
        record(name, callback)
    return results


def build_evidence(output: Path) -> Path:
    with tempfile.TemporaryDirectory(prefix="mrlc-g7-") as directory:
        scenarios = run_a2cm_scenarios(Path(directory))
    payload = {
        "gate": "G7-IN_PROGRESS", "gate_id": "G7", "recorded_at": "2026-10-07", "requirements": ["R-022", "R-023", "R-024", "R-025"],
        "environment": {"local_scenario_runner": "real Infra Memory, A2CM, Runtime and Scheduler modules", "real_model_session": False},
        "scenarios": scenarios,
        "remaining": ["14 real A2CM E2E scenarios from user-facing entry", "real model multi-turn memory and promotion trace", "shared Dev/A2CM load with real workers", "plugin-removal proof from clean import boundary"],
        "summary": "The local A2CM matrix exercises persistent Infra Memory and domain promotion boundaries. It is a gap-closure slice and not a complete G7 E2E pass.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify MRLC G7 A2CM scenarios")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "completion-evidence/gates/g7-a2cm-regression.json")
    args = parser.parse_args()
    path = build_evidence(args.output.resolve())
    print(json.dumps({"status": "IN_PROGRESS", "evidence": str(path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
