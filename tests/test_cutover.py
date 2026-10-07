from __future__ import annotations

from pathlib import Path

import pytest

from infra.cutover import CutoverStage, CutoverStore, MigrationBatch


def test_cutover_requires_sequential_evidenced_transitions(tmp_path: Path) -> None:
    store = CutoverStore(tmp_path / "cutover.sqlite3")
    plan = store.create_plan("ccr-history", owner="infra", rollback_ref="backup://c0")

    with pytest.raises(ValueError, match="sequential"):
        store.transition(plan.plan_id, CutoverStage.C2_CANARY, evidence_refs=("art-1",))
    with pytest.raises(ValueError, match="evidence"):
        store.transition(plan.plan_id, CutoverStage.C1_OBSERVE, evidence_refs=())

    observed = store.transition(
        plan.plan_id,
        CutoverStage.C1_OBSERVE,
        evidence_refs=("trace://shadow",),
        difference_count=2,
    )

    assert observed.stage is CutoverStage.C1_OBSERVE
    assert observed.difference_count == 2


def test_authority_switch_requires_zero_diff_and_rejects_legacy_writes(tmp_path: Path) -> None:
    store = CutoverStore(tmp_path / "cutover.sqlite3")
    plan = store.create_plan("a2cm-memory", owner="infra", rollback_ref="backup://c0")
    store.transition(plan.plan_id, CutoverStage.C1_OBSERVE, evidence_refs=("trace://observe",), difference_count=0)
    store.transition(plan.plan_id, CutoverStage.C2_CANARY, evidence_refs=("trace://canary",), difference_count=0)

    switched = store.transition(
        plan.plan_id,
        CutoverStage.C3_AUTHORITY_SWITCH,
        evidence_refs=("trace://authority",),
        difference_count=0,
    )

    assert switched.stage is CutoverStage.C3_AUTHORITY_SWITCH
    store.assert_write_allowed(plan.plan_id, writer="infra", operation_id="op-new")
    with pytest.raises(PermissionError, match="legacy writer"):
        store.assert_write_allowed(plan.plan_id, writer="a2cm-legacy", operation_id="op-old")


def test_authority_switch_rejects_nonzero_difference(tmp_path: Path) -> None:
    store = CutoverStore(tmp_path / "cutover.sqlite3")
    plan = store.create_plan("worker-state", owner="infra", rollback_ref="backup://c0")
    store.transition(plan.plan_id, CutoverStage.C1_OBSERVE, evidence_refs=("trace://observe",), difference_count=1)
    store.transition(plan.plan_id, CutoverStage.C2_CANARY, evidence_refs=("trace://canary",), difference_count=1)

    with pytest.raises(ValueError, match="zero difference"):
        store.transition(
            plan.plan_id,
            CutoverStage.C3_AUTHORITY_SWITCH,
            evidence_refs=("trace://authority",),
            difference_count=1,
        )


def test_migration_batch_is_idempotent_and_quarantines_unmapped_records(tmp_path: Path) -> None:
    store = CutoverStore(tmp_path / "cutover.sqlite3")
    batch = MigrationBatch(
        batch_id="batch-1",
        component="a2cm-memory",
        source_high_water_mark="event-42",
        source_count=3,
        target_count=2,
        source_hash="sha256:source",
        target_hash="sha256:target",
        resumable_cursor="cursor-42",
        quarantine_refs=("quarantine://record-3",),
    )

    first = store.record_batch(batch, operation_id="migrate-1")
    second = store.record_batch(batch, operation_id="migrate-1")

    assert first == second
    assert first.quarantine_refs == ("quarantine://record-3",)
    with pytest.raises(ValueError, match="operation id conflict"):
        store.record_batch(
            MigrationBatch(
                batch_id="batch-2",
                component="a2cm-memory",
                source_high_water_mark="event-43",
                source_count=1,
                target_count=1,
                source_hash="sha256:a",
                target_hash="sha256:a",
                resumable_cursor="cursor-43",
            ),
            operation_id="migrate-1",
        )
