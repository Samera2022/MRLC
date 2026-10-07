#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


_CHILD = r'''
import os
import sys

from infra.consistency import ConsistencyStore

database, mode = sys.argv[1:]
store = ConsistencyStore(database)
if mode == "prepare":
    store.create_saga("saga-1", "delegate", {"task_id": "task-1"})
    store.transition_saga("saga-1", "REQUESTED", "PREPARED", "op-prepare")
    os._exit(51)
if mode == "dispatch":
    store.transition_saga("saga-1", "PREPARED", "DISPATCHED", "op-dispatch")
    os._exit(52)
raise SystemExit(f"unknown mode: {mode}")
'''


def _crash(database: Path, mode: str) -> int:
    result = subprocess.run(
        [sys.executable, "-c", _CHILD, str(database), mode],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode < 0:
        raise RuntimeError(f"child terminated by signal: {result.returncode}")
    return result.returncode


def verify(database: Path) -> dict[str, object]:
    database.parent.mkdir(parents=True, exist_ok=True)
    exit_codes = [_crash(database, "prepare"), _crash(database, "dispatch")]
    from infra.consistency import ConsistencyStore

    store = ConsistencyStore(database)
    if store.get_saga("saga-1").state != "DISPATCHED":
        raise RuntimeError("committed Saga state was not recovered")
    store.transition_saga("saga-1", "DISPATCHED", "RUNNING", "op-run")
    store.transition_saga("saga-1", "RUNNING", "SUCCEEDED", "op-succeed")
    store.transition_saga("saga-1", "SUCCEEDED", "INTEGRATED", "op-integrate")
    store.transition_saga("saga-1", "SUCCEEDED", "INTEGRATED", "op-integrate")
    final_state = store.get_saga("saga-1").state
    if exit_codes != [51, 52] or final_state != "INTEGRATED":
        raise RuntimeError(f"unexpected Saga recovery: {exit_codes=} {final_state=}")
    return {
        "status": "PASS",
        "database": str(database),
        "crash_exit_codes": exit_codes,
        "final_state": final_state,
        "replayed_operations": 2,
        "idempotent_terminal_retry": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify multi-process Saga recovery")
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.db), sort_keys=True))
    except Exception as error:
        print(f"Saga recovery verification failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
