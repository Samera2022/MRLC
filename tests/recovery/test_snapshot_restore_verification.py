from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]


def test_snapshot_restore_verification_reports_replay_and_measured_rto(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            str(ROOT / "scripts" / "verify-infra" / "snapshot-restore"),
            "--workdir",
            str(tmp_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "PASS"
    assert report["rpo_events"] == 2
    assert report["restored_files"] == 2
    assert report["replay_equal"] is True
    assert report["rto_seconds"] >= 0
