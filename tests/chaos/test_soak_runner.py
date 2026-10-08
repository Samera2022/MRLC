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
