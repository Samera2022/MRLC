"""Shared read-model for the MRLC unified console surfaces."""

from .model import (
    TASK_STATE_LABELS,
    SLOT_STATE_LABELS,
    LIFECYCLE_LABELS,
    ConsoleModel,
    project_overview,
    workspace_snapshot,
)

__all__ = [
    "TASK_STATE_LABELS",
    "SLOT_STATE_LABELS",
    "LIFECYCLE_LABELS",
    "ConsoleModel",
    "project_overview",
    "workspace_snapshot",
]
