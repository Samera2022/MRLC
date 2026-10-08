from __future__ import annotations

import time
import tracemalloc
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True, slots=True)
class SoakSample:
    elapsed_seconds: float
    iterations: int
    errors: int
    current_memory_bytes: int
    peak_memory_bytes: int


@dataclass(frozen=True, slots=True)
class SoakReport:
    duration_seconds: float
    iterations: int
    errors: int
    start_memory_bytes: int
    end_memory_bytes: int
    peak_memory_bytes: int
    unbounded_growth: bool
    samples: tuple[SoakSample, ...]


def run_soak(
    *,
    duration_seconds: float,
    operation: Callable[[int], None],
    sample_interval_seconds: float = 1.0,
    max_memory_growth_bytes: int = 32 * 1024 * 1024,
) -> SoakReport:
    if duration_seconds <= 0:
        raise ValueError("soak duration must be positive")
    if sample_interval_seconds <= 0:
        raise ValueError("soak sample interval must be positive")
    if max_memory_growth_bytes < 0:
        raise ValueError("soak memory growth limit cannot be negative")
    started_tracing = not tracemalloc.is_tracing()
    if started_tracing:
        tracemalloc.start()
    start_memory, _ = tracemalloc.get_traced_memory()
    start = time.monotonic()
    deadline = start + duration_seconds
    next_sample = start
    iterations = 0
    errors = 0
    samples: list[SoakSample] = []
    try:
        while time.monotonic() < deadline:
            iterations += 1
            try:
                operation(iterations)
            except Exception:
                errors += 1
            now = time.monotonic()
            if now >= next_sample:
                current, peak = tracemalloc.get_traced_memory()
                samples.append(
                    SoakSample(now - start, iterations, errors, current, peak)
                )
                next_sample = now + sample_interval_seconds
        current, peak = tracemalloc.get_traced_memory()
        samples.append(
            SoakSample(time.monotonic() - start, iterations, errors, current, peak)
        )
        return SoakReport(
            duration_seconds=time.monotonic() - start,
            iterations=iterations,
            errors=errors,
            start_memory_bytes=start_memory,
            end_memory_bytes=current,
            peak_memory_bytes=peak,
            unbounded_growth=current - start_memory > max_memory_growth_bytes,
            samples=tuple(samples),
        )
    finally:
        if started_tracing:
            tracemalloc.stop()
