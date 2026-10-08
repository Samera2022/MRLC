from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from infra.code_coordination import ChangeRecord, Coordination, WriteIntent
from infra.cutover import CutoverStore
from infra.dev_plugin import AcceptanceContract, CodingTask, DevPlugin
from infra.persistence.backup import BackupError, create_backup, restore_backup

ROOT = Path(__file__).parents[2]


def test_worker_exit_after_edit_before_test_never_reaches_review(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    script = "from pathlib import Path; import os,sys; Path(sys.argv[1]).write_text('edited\\n'); os._exit(81)"

    result = subprocess.run(
        [sys.executable, "-c", script, str(workspace / "result.txt")],
        cwd=ROOT,
        check=False,
    )
    task = CodingTask(
        "tsk-crash",
        "edit before crash",
        ("result.txt",),
        (),
        "base",
        AcceptanceContract(("pytest",), ("edited",)),
        "ses-engineer",
    )
    acceptance = DevPlugin().technical_accept(task, (), "artifact://partial-edit")

    assert result.returncode == 81
    assert (workspace / "result.txt").read_text() == "edited\n"
    assert acceptance.accepted is False


def test_git_commit_before_change_record_can_be_reconciled(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "mrlc@example.test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "MRLC Test"], cwd=repo, check=True)
    (repo / "base.txt").write_text("base\n")
    subprocess.run(["git", "add", "base.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=repo, check=True)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    database = tmp_path / "coordination.sqlite3"
    child = r'''
+import os, subprocess, sys
+from pathlib import Path
+from infra.code_coordination import ChangeRecord, Coordination, WriteIntent
+database, repo, base = sys.argv[1:]
+coordination = Coordination(database)
+coordination.register_intent(WriteIntent('CHG-CRASH', 'tsk', 'ses-child', ('change.txt',), 'change', base))
+coordination.start_change(ChangeRecord('CHG-CRASH', 'tsk', 'ses-child', repo, 'feature', base, 'change', ('change.txt',), integrator_session_id='ses-engineer'))
+Path(repo, 'change.txt').write_text('change\n')
+subprocess.run(['git', 'add', 'change.txt'], cwd=repo, check=True)
+subprocess.run(['git', 'commit', '-qm', 'change'], cwd=repo, check=True)
+os._exit(82)
+'''.replace("\n+", "\n")
    crashed = subprocess.run(
        [sys.executable, "-c", child, str(database), str(repo), base],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        check=False,
    )
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

    restarted = Coordination(database)
    reconciled = restarted.integrate_change("CHG-CRASH", "ses-engineer", head, ("pytest",))

    assert crashed.returncode == 82
    assert reconciled.status == "integrated"
    assert restarted.get_change("CHG-CRASH").commit_sha == head


def test_corrupt_backup_restore_rejects_partial_destination(tmp_path: Path) -> None:
    database = tmp_path / "source.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE facts(value TEXT)")
        connection.execute("INSERT INTO facts VALUES ('ok')")
    backup = create_backup(tmp_path / "backup", databases={"infra": database}, artifact_dirs={})
    (backup / "databases/infra.sqlite").write_bytes(b"corrupt")
    destination = tmp_path / "restored"

    with pytest.raises(BackupError, match="checksum mismatch"):
        restore_backup(backup, destination)

    assert not destination.exists()


def test_migration_batch_crash_rolls_back(tmp_path: Path) -> None:
    database = tmp_path / "cutover.sqlite3"
    CutoverStore(database)
    child = r'''
+import os, sqlite3, sys
+connection = sqlite3.connect(sys.argv[1])
+connection.execute('BEGIN IMMEDIATE')
+connection.execute("INSERT INTO migration_batches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", ('op-crash','batch','component','mark',1,1,'a','a','cursor','[]','{}'))
+os._exit(83)
+'''.replace("\n+", "\n")

    crashed = subprocess.run([sys.executable, "-c", child, str(database)], check=False)

    with sqlite3.connect(database) as connection:
        count = connection.execute("SELECT COUNT(*) FROM migration_batches").fetchone()[0]
    assert crashed.returncode == 83
    assert count == 0
