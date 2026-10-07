from __future__ import annotations

from pathlib import Path

from scripts.writer_audit import audit_writers


def test_writer_audit_accepts_infra_authority_and_reports_legacy_writers(tmp_path: Path) -> None:
    infra = tmp_path / "infra"
    legacy = tmp_path / "legacy"
    infra.mkdir()
    legacy.mkdir()
    (infra / "events.py").write_text("connection.execute('INSERT INTO events VALUES (?)', (1,))\n")
    (legacy / "cache.py").write_text("connection.execute('UPDATE tasks SET state = ?', ('DONE',))\n")

    report = audit_writers(tmp_path, roots=("infra", "legacy"))

    assert report.authoritative_root == "infra"
    assert report.writers == ("infra/events.py", "legacy/cache.py")
    assert report.legacy_writers == ("legacy/cache.py",)
    assert report.approved_non_authoritative == ()
    assert report.status == "LEGACY_WRITERS_FOUND"


def test_worker_state_is_explicitly_approved_as_adapter_metadata(tmp_path: Path) -> None:
    infra = tmp_path / "infra"
    adapter = tmp_path / "adapters"
    infra.mkdir()
    adapter.mkdir()
    (infra / "events.py").write_text("connection.execute('INSERT INTO events VALUES (?)', (1,))\n")
    (adapter / "worker_state.py").write_text("connection.execute('UPDATE worker_runs SET status = ?', ('DONE',))\n")

    report = audit_writers(tmp_path, roots=("infra", "adapters"))

    assert report.legacy_writers == ()
    assert report.approved_non_authoritative == ("adapters/worker_state.py",)
    assert report.status == "APPROVED_ADAPTER_WRITERS"
