from dataclasses import asdict, dataclass, replace

import pytest

from adapters.contract import AdapterResult, DispatchReceipt, TaskPackage, WorkerSessionSpec
from infra.scheduler import Scheduler, SessionMeta
from runtime.worker_integration import RuntimeWorkerBridge


@dataclass
class FakeAdapter:
    started: list[tuple[str, int]]
    sent: list[tuple[str, str, int]]
    fail_start: bool = False

    def start(self, spec: WorkerSessionSpec, task: TaskPackage | None = None) -> str:
        if self.fail_start:
            raise RuntimeError("worker start failed")
        handle = f"fake:{spec.session_id}:{spec.task_id}"
        self.started.append((handle, spec.lease_token))
        return handle

    def send_task(self, handle: str, task: TaskPackage, *, fencing_token: int) -> DispatchReceipt:
        self.sent.append((handle, task.objective, fencing_token))
        return DispatchReceipt(handle, True, 0)


def spec() -> WorkerSessionSpec:
    return WorkerSessionSpec(
        project_id="prj-one", session_id="ses-one", task_id="tsk-one",
        role_id="dev.engineer", profile_id="dev", cwd=".",
        model_binding="router-managed", context_ref="ctx-1", permissions=("read-only",),
        lease_token=7, event_cursor=0,
    )


def test_bridge_dispatches_only_after_scheduler_grants_slot() -> None:
    scheduler = Scheduler(capacity=1)
    adapter = FakeAdapter([], [])
    bridge = RuntimeWorkerBridge(scheduler, adapter)
    task = TaskPackage("implement", ())

    receipt = bridge.dispatch(SessionMeta("ses-one", "prj-one", priority=1), spec(), task)

    assert receipt == DispatchReceipt("fake:ses-one:tsk-one", True, 0)
    assert adapter.sent == [("fake:ses-one:tsk-one", "implement", 7)]
    assert scheduler.slot_state("ses-one") == "ACTIVE"


def test_bridge_does_not_start_queued_session_when_capacity_is_full() -> None:
    scheduler = Scheduler(capacity=1)
    adapter = FakeAdapter([], [])
    bridge = RuntimeWorkerBridge(scheduler, adapter)
    bridge.dispatch(SessionMeta("ses-one", "prj-one", priority=1), spec(), TaskPackage("one", ()))

    second = replace(spec(), session_id="ses-two", task_id="tsk-two")
    assert bridge.dispatch(SessionMeta("ses-two", "prj-one", priority=1), second, TaskPackage("two", ())) is None
    assert len(adapter.started) == 1


def test_bridge_parks_session_when_adapter_start_fails() -> None:
    scheduler = Scheduler(capacity=1)
    adapter = FakeAdapter([], [], fail_start=True)
    bridge = RuntimeWorkerBridge(scheduler, adapter)

    with pytest.raises(RuntimeError, match="worker start failed"):
        bridge.dispatch(SessionMeta("ses-one", "prj-one", priority=1), spec(), TaskPackage("one", ()))

    assert scheduler.slot_state("ses-one") == "PARKED"
