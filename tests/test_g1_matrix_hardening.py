import json
from datetime import UTC, datetime, timedelta

import pytest

from infra.audit.policy import ActionRequest, AuditStore, PermissionDecision, RiskLevel
from infra.consistency import ConsistencyStore, StaleFence
from infra.events import Event, EventStore
from infra.history import HistoryEntry, HistoryStore


def _event(event_id: str, sequence: int) -> Event:
    return Event(
        event_id=event_id,
        project_id="prj-one",
        event_type="OBSERVED",
        payload={"sequence": sequence},
        occurred_at=datetime(2026, 10, 7, tzinfo=UTC),
        idempotency_key=event_id,
    )


def test_event_subscription_resumes_from_durable_checkpoint(tmp_path) -> None:
    database = tmp_path / "infra.sqlite3"
    store = EventStore(database)
    store.append(_event("evt-1", 1))
    store.append(_event("evt-2", 2))

    first = store.poll_subscription("prj-one", "projection-a", limit=1)
    store.ack_subscription("prj-one", "projection-a", first[-1].sequence)

    restarted = EventStore(database)
    second = restarted.poll_subscription("prj-one", "projection-a", limit=10)

    assert [event.event_id for event in first] == ["evt-1"]
    assert [event.event_id for event in second] == ["evt-2"]


def test_history_supports_pagination_and_project_scoped_retention(tmp_path) -> None:
    store = HistoryStore(tmp_path / "infra.sqlite3")
    base = datetime(2026, 10, 7, tzinfo=UTC)
    for index in range(4):
        store.append(HistoryEntry("prj-one", "ses-one", "user", str(index), base + timedelta(minutes=index)))
    store.append(HistoryEntry("prj-two", "ses-two", "user", "private", base))

    page = store.query("prj-one", "ses-one", limit=2, offset=1)
    removed = store.enforce_retention("prj-one", before=base + timedelta(minutes=2))

    assert [entry.content for entry in page] == ["1", "2"]
    assert removed == 2
    assert [entry.content for entry in store.query("prj-one", "ses-one")] == ["2", "3"]
    assert [entry.content for entry in store.query("prj-two", "ses-two")] == ["private"]


def test_lease_can_renew_and_expire_without_reusing_fence(tmp_path) -> None:
    store = ConsistencyStore(tmp_path / "infra.sqlite3")
    lease = store.acquire_lease("slot-1", "worker-a", now=10, ttl=5)

    renewed = store.renew_lease("slot-1", "worker-a", lease.fencing_token, now=12, ttl=10)
    assert renewed.fencing_token == lease.fencing_token
    assert renewed.expires_at == 22
    assert store.expire_leases(now=21) == []
    assert store.expire_leases(now=22) == ["slot-1"]

    with pytest.raises(StaleFence):
        store.assert_fence("slot-1", "worker-a", lease.fencing_token, now=22)
    next_lease = store.acquire_lease("slot-1", "worker-b", now=22, ttl=5)
    assert next_lease.fencing_token > lease.fencing_token


def test_audit_export_is_ordered_project_scoped_and_append_only(tmp_path) -> None:
    store = AuditStore(tmp_path / "infra.sqlite3")
    request = ActionRequest(
        actor_id="engineer", profile_id="dev.engineer", project_id="prj-one",
        action="write", target="artifact", environment="test",
        authority=("artifact.write",), budget_cents=0,
    )
    store.append(request, PermissionDecision("dec-1", RiskLevel.R1, True, "allowed", None))

    exported = [json.loads(line) for line in store.export_jsonl("prj-one").splitlines()]

    assert [entry["decision_id"] for entry in exported] == ["dec-1"]
    assert exported[0]["actor_id"] == "engineer"
    assert exported[0]["action"] == "write"
    assert exported[0]["result"] == "ALLOWED"
    with pytest.raises(RuntimeError, match="append-only"):
        store.delete("dec-1")
