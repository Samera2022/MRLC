from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]
CLI = ROOT / "scripts/mrlc"


def run_cli(database: Path, *args: str) -> dict[str, object]:
    result = subprocess.run(
        [str(CLI), "--db", str(database), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_unified_cli_creates_and_observes_project_session_task(tmp_path: Path) -> None:
    database = tmp_path / "control.sqlite3"
    project = run_cli(database, "project", "create", "--name", "demo", "--actor", "pm")
    project_id = str(project["project_id"])
    session = run_cli(
        database,
        "session",
        "create",
        "--project",
        project_id,
        "--application",
        "dev",
        "--role",
        "engineer",
        "--actor",
        "pm",
    )
    task = run_cli(
        database,
        "task",
        "create",
        "--project",
        project_id,
        "--title",
        "implement",
        "--actor",
        "engineer",
    )
    run_cli(
        database,
        "task",
        "transition",
        "--task",
        str(task["task_id"]),
        "--from-state",
        "CREATED",
        "--to-state",
        "RUNNABLE",
        "--actor",
        "engineer",
        "--session",
        str(session["session_id"]),
    )

    status = run_cli(database, "status", "--project", project_id)

    assert status["project"]["name"] == "demo"
    assert status["sessions"][0]["role_id"] == "engineer"
    assert status["tasks"][0]["task_state"] == "RUNNABLE"


def test_unified_cli_returns_nonzero_for_unauthorized_priority_change(tmp_path: Path) -> None:
    database = tmp_path / "control.sqlite3"
    project = run_cli(database, "project", "create", "--name", "demo", "--actor", "pm")
    session = run_cli(
        database,
        "session",
        "create",
        "--project",
        str(project["project_id"]),
        "--application",
        "dev",
        "--role",
        "engineer",
        "--actor",
        "pm",
    )

    result = subprocess.run(
        [
            str(CLI), "--db", str(database), "priority", "set",
            "--project", str(project["project_id"]),
            "--session", str(session["session_id"]),
            "--priority", "9", "--actor", "pm",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 3
    assert json.loads(result.stdout)["allowed"] is False


def test_unified_cli_runs_dev_acceptance(tmp_path: Path) -> None:
    # Write evidence to a temporary root: the acceptance entrypoint must not mutate the
    # committed completion-evidence tree as a side effect of running the test suite.
    result = subprocess.run(
        [str(CLI), "--db", str(tmp_path / "control.sqlite3"), "acceptance", "dev",
         "--evidence-dir", str(tmp_path / "evidence")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "PASS"
