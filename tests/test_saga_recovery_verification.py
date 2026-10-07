from pathlib import Path

from scripts.verify_infra.saga_recovery import verify


def test_saga_recovery_verification_reaches_integrated_after_process_crashes(tmp_path: Path) -> None:
    result = verify(tmp_path / "saga.sqlite3")

    assert result["status"] == "PASS"
    assert result["crash_exit_codes"] == [51, 52]
    assert result["final_state"] == "INTEGRATED"
    assert result["replayed_operations"] == 2
