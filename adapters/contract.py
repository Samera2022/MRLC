from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class WorkerSessionSpec:
    project_id: str
    session_id: str
    task_id: str
    role_id: str
    profile_id: str
    cwd: Path
    model_binding: str
    context_ref: str
    permissions: tuple[str, ...]
    lease_token: int
    event_cursor: int


@dataclass(frozen=True, slots=True)
class TaskPackage:
    objective: str
    acceptance_commands: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StandardWorkerEvent:
    event_id: str
    sequence: int
    event_type: str
    payload: dict[str, Any]
    fencing_token: int


@dataclass(frozen=True, slots=True)
class TestResult:
    __test__ = False
    command: str
    passed: bool
    output: str = ""


@dataclass(frozen=True, slots=True)
class ReturnPackage:
    status: str
    summary: str
    changed_files: tuple[str, ...]
    tests: tuple[TestResult, ...]
    log_ref: str


@dataclass(frozen=True, slots=True)
class AdapterResult:
    handle: str
    events: tuple[StandardWorkerEvent, ...]
    return_package: ReturnPackage


@dataclass(frozen=True, slots=True)
class AttachResult:
    handle: str
    status: str
    last_sequence: int
    fencing_token: int


@dataclass(frozen=True, slots=True)
class WorkerHealth:
    handle: str
    status: str
    alive: bool
    last_sequence: int


@dataclass(frozen=True, slots=True)
class ParkResult:
    disposition: str
    checkpoint_ref: str | None = None
    until_event: str | None = None
    reason: str | None = None
    estimated_duration_seconds: int | None = None


@dataclass(frozen=True, slots=True)
class CancelResult:
    status: str
    reason: str
