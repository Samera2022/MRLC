"""Compatibility exports; authoritative projection implementation belongs to Infra."""

from infra.console_projection import (
    TASK_STATE_LABELS, SLOT_STATE_LABELS, LIFECYCLE_LABELS,
    ConsoleModel, project_overview, workspace_snapshot,
)

SLOT_STATE_LABELS["NONE"] = "资源状态未确认"

__all__ = ["TASK_STATE_LABELS", "SLOT_STATE_LABELS", "LIFECYCLE_LABELS",
           "ConsoleModel", "project_overview", "workspace_snapshot"]
