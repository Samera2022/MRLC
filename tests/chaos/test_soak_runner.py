from __future__ import annotations

from operations.monitoring.soak import run_soak


def test_soak_runner_reports_stable_iterations_and_memory() -> None:
    values: list[int] = []

    report = run_soak(
        duration_seconds=0.05,
        operation=lambda iteration: values.append(iteration),
        sample_interval_seconds=0.01,
        max_memory_growth_bytes=2_000_000,
    )

    assert report.iterations > 0
    assert report.errors == 0
    assert report.peak_memory_bytes >= report.start_memory_bytes
    assert report.unbounded_growth is False
    assert len(report.samples) >= 2


def test_soak_runner_records_operation_errors_without_stopping() -> None:
    def operation(iteration: int) -> None:
        if iteration % 2 == 0:
            raise RuntimeError("injected")

    report = run_soak(
        duration_seconds=0.03,
        operation=operation,
        sample_interval_seconds=0.01,
        max_memory_growth_bytes=2_000_000,
    )

    assert report.iterations > report.errors > 0


def test_infra_soak_workload_drives_authoritative_writes(tmp_path) -> None:
    """The G11 soak workload must exercise real Infra write paths, not a timer."""

    import sqlite3

    from operations.monitoring.workload import InfraSoakWorkload

    database = tmp_path / "soak.sqlite3"
    workload = InfraSoakWorkload(database)
    for iteration in range(3):
        workload(iteration)

    report = workload.report()
    assert report.iterations == 3
    assert report.business_writes > 0
    assert report.events_appended > 0
    assert report.scheduler_cycles == 3

    # The soak must have persisted authoritative state, not just burned wall clock.
    with sqlite3.connect(database) as connection:
        projects = connection.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        events = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    assert projects == 3
    assert events > 0
