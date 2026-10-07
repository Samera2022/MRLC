#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def verify(workdir: Path) -> dict[str, object]:
    from infra.evented_infra import EventedInfra
    from infra.persistence.backup import create_backup, restore_backup
    from infra.replay import replay_project
    from infra.tasks import TaskSpec

    workdir.mkdir(parents=True, exist_ok=True)
    database = workdir / "source" / "infra.sqlite3"
    artifacts = workdir / "source" / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    (artifacts / "return-package.json").write_text('{"status":"READY_FOR_REVIEW"}\n')

    infra = EventedInfra(database)
    project = infra.create_project("snapshot verification", actor_id="verify")
    infra.create_task(TaskSpec(project.project_id, "restore task"), actor_id="verify")
    source_events = infra.events.read(project.project_id)
    first = replay_project(source_events)

    backup = workdir / "backup"
    create_backup(backup, databases={"infra": database}, artifact_dirs={"artifacts": artifacts})
    destination = workdir / "restored"
    started = time.monotonic()
    restored = restore_backup(backup, destination)
    rto_seconds = time.monotonic() - started

    restored_database = destination / "databases" / "infra.sqlite"
    from infra.events import EventStore

    second = replay_project(EventStore(restored_database).read(project.project_id))
    restored_artifact = destination / "artifacts" / "artifacts" / "return-package.json"
    if first != second or not restored_artifact.is_file():
        raise RuntimeError("restored ReplayState or artifact does not match source")
    return {
        "status": "PASS",
        "workdir": str(workdir),
        "rpo_events": len(source_events),
        "restored_files": restored.files,
        "replay_equal": first == second,
        "rto_seconds": round(rto_seconds, 6),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Infra snapshot and restore")
    parser.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.workdir), sort_keys=True))
    except Exception as error:
        print(f"snapshot restore verification failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
