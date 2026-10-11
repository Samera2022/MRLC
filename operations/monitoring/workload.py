from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from infra.evented_infra import EventedInfra
from infra.scheduler import Scheduler, SessionMeta
from infra.sessions import SessionSpec
from infra.tasks import TaskSpec


@dataclass(frozen=True, slots=True)
class SoakWorkloadReport:
    """Aggregate result of one real Infra soak workload cycle."""

    iterations: int
    business_writes: int
    scheduler_cycles: int
    events_appended: int


class InfraSoakWorkload:
    """Drive the authoritative Infra/Runtime write paths during a soak window.

    A soak window only proves stability of the paths it actually exercises. Sleeping
    in a loop measures the scheduler, not the product, so this workload replays a
    complete project/session/task/slot lifecycle on every iteration and reports the
    resulting business writes so the evidence can prove Infra was really used.
    """

    def __init__(self, database: Path) -> None:
        self._database = Path(database)
        self.iterations = 0
        self.business_writes = 0
        self.scheduler_cycles = 0
        self.events_appended = 0
        self._scheduler = Scheduler(capacity=2, database_path=self._database)

    def __call__(self, iteration: int) -> None:
        infra = EventedInfra(self._database)
        actor = "soak"
        project = infra.create_project(f"soak-{iteration}", actor_id=actor)
        session = infra.create_session(
            SessionSpec(project.project_id, application_id="soak", role_id="soak"),
            actor_id=actor,
        )
        before_events = len(infra.events.read(project.project_id))
        task = infra.create_task(
            TaskSpec(project.project_id, f"soak task {iteration}"), actor_id=actor
        )
        for expected, target in (
            ("CREATED", "RUNNABLE"),
            ("RUNNABLE", "RUNNING"),
            ("RUNNING", "COMPLETED"),
        ):
            infra.transition_task(
                task.task_id,
                expected,
                target,
                actor_id=actor,
                session_id=session.session_id,
            )
        infra.enqueue_session(
            self._scheduler,
            SessionMeta(session.session_id, project.project_id, priority=1),
            actor_id=actor,
        )
        dispatched = infra.dispatch_session(self._scheduler, now=iteration + 1, actor_id=actor)
        if dispatched is None:
            raise RuntimeError("soak workload could not dispatch a queued session")
        self._scheduler.finish(session.session_id)
        self.iterations += 1
        self.business_writes += 4
        self.scheduler_cycles += 1
        self.events_appended += len(infra.events.read(project.project_id)) - before_events

    def report(self) -> SoakWorkloadReport:
        return SoakWorkloadReport(
            iterations=self.iterations,
            business_writes=self.business_writes,
            scheduler_cycles=self.scheduler_cycles,
            events_appended=self.events_appended,
        )
