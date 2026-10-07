from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_cross_process_verification_script_replays_persistent_infra(tmp_path: Path) -> None:
    database = tmp_path / "infra.sqlite3"
    result = subprocess.run(
        [str(ROOT / "scripts" / "verify-infra" / "cross-process"), "--db", str(database)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "PASS"
    assert report["processes"] == 2
    assert report["event_types"] == [
        "PROJECT_CREATED",
        "SESSION_CREATED",
        "SESSION_BOUND",
        "TASK_CREATED",
    ]
    assert report["replay_equal"] is True
    assert report["database"] == str(database)


def test_cross_process_script_uses_repo_imports_without_pythonpath(tmp_path: Path) -> None:
    database = tmp_path / "infra.sqlite3"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify-infra" / "cross_process.py"), "--db", str(database)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
