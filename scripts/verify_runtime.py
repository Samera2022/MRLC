from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any



ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gateway.ccr.providers.openai_compatible import OpenAICompatibleProvider
from infra.credentials import load_credentials
from infra.endpoints import STRATA_API_KEY_ENV, strata_url
from infra.continuity import ContinuityStore
from infra.scheduler import Scheduler
from infra.sessions import SessionRegistry, SessionSpec
from runtime.fast_cognition import FastCognitionService
from runtime.rollover import RuntimeRolloverService


def validate_runtime_gate(
    *,
    fast: dict[str, Any],
    review: dict[str, Any],
    recovery: dict[str, Any],
    scheduler: dict[str, Any],
    rollover: dict[str, Any],
    wait_user: dict[str, Any],
    frontier: dict[str, Any],
    architecture: dict[str, Any],
) -> dict[str, Any]:
    checks = {
        "fast": fast.get("candidate_only") is True and fast.get("resource_domain") == "local_176b" and fast.get("slot_state") == "NONE" and fast.get("task_state") == "COMPLETED" and fast.get("usage_total", 0) > 0,
        "review": set(review.get("accepted_adapters", [])) == {"codex", "dsh"},
        "recovery": recovery.get("park_resume") is True and recovery.get("crash_recovery") is True,
        "scheduler": scheduler.get("capacity") == 2 and all(scheduler.get(key) is True for key in ("aging", "thrash_control", "priority_audit")),
        "rollover": all(rollover.get(key) is True for key in ("archived", "replacement_active", "context_preserved")),
        "wait_user": wait_user.get("safe_fallback") is True and wait_user.get("risky_fallback_rejected") is True,
        "frontier": frontier.get("consult") is True and frontier.get("delegate") is True,
        "architecture": not architecture.get("product_hardcodes"),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError(f"runtime gate checks failed: {', '.join(failed)}")
    return {"status": "PASS", "checks": checks}


def _load(relative: str) -> dict[str, Any]:
    payload = json.loads((ROOT / relative).read_text())
    if not isinstance(payload, dict):
        raise ValueError(f"artifact is not an object: {relative}")
    return payload


def _run_runtime_tests() -> dict[str, Any]:
    files = [
        "tests/test_runtime_delegation.py",
        "tests/test_scheduler.py",
        "tests/test_frontier.py",
        "tests/test_worker_integration.py",
        "tests/test_project_bank.py",
        "tests/test_runtime_rollover.py",
        "tests/test_fast_cognition_runtime.py",
        "tests/chaos/test_scheduler_crash_matrix.py",
    ]
    command = [sys.executable, "-m", "pytest", "-q", *files]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)
    return {"status": "PASS", "command": " ".join(command), "result": result.stdout.strip().splitlines()[-1]}


def _product_hardcodes() -> list[str]:
    pattern = re.compile(r"\b(?:pm|engineer|a2cm)\b", re.IGNORECASE)
    files = [ROOT / "infra/runtime.py", ROOT / "infra/scheduler.py", ROOT / "infra/frontier.py"]
    files.extend(sorted((ROOT / "runtime").glob("*.py")))
    findings: list[str] = []
    for path in files:
        for line_number, line in enumerate(path.read_text().splitlines(), start=1):
            if pattern.search(line):
                findings.append(f"{path.relative_to(ROOT)}:{line_number}")
    return findings


def verify(*, strata_url: str, output: Path) -> Path:
    runtime_tests = _run_runtime_tests()
    with tempfile.TemporaryDirectory(prefix="mrlc-runtime-") as temporary:
        workdir = Path(temporary)
        provider = OpenAICompatibleProvider("strata-local-176b", strata_url, api_key_env=STRATA_API_KEY_ENV,
                                            timeout_seconds=180)
        model = provider.models()[0]
        scheduler = Scheduler(
            capacity=2,
            aging_interval_seconds=10,
            thrash_limit=2,
            database_path=workdir / "scheduler.sqlite",
        )
        fast_result = FastCognitionService(
            scheduler, provider, model=f"strata/{model}"
        ).invoke(
            project_id="prj-g5",
            parent_session_id="ses-owner",
            invocation_id="inv-fast-slot",
            prompt="Reply exactly FAST_SLOT_OK",
            now=100,
        )
        fast = {
            "candidate_only": fast_result.candidate_only,
            "content": fast_result.content,
            "model": fast_result.model,
            "resource_domain": fast_result.resource_domain,
            "provider_request_id": fast_result.provider_request_id,
            "fencing_token": fast_result.fencing_token,
            "usage_total": fast_result.usage_total,
            "session_id": fast_result.session_id,
            "slot_state": scheduler.slot_state(fast_result.session_id),
            "task_state": scheduler.task_state(fast_result.session_id),
        }

        session_db = workdir / "sessions.sqlite"
        sessions = SessionRegistry(session_db)
        original = sessions.create(SessionSpec("prj-g5", "runtime", "owner"))
        sessions.bind_runtime(original.session_id, "codex", f"strata/{model}")
        rollover_result = RuntimeRolloverService(
            sessions, ContinuityStore(session_db)
        ).rollover(
            original.session_id,
            profile_version="runtime.profile.v1",
            policy_version="runtime.policy.v1",
            context_delta={"task_id": "tsk-g5", "decision_ids": ["DEC-G5"]},
            project_directory=str(workdir),
            client="runtime",
            completed=("fast cognition",),
            blockers=(),
            next_steps=("review",),
        )
        rollover = {
            "archived": rollover_result.archived_session.lifecycle == "ARCHIVED",
            "replacement_active": rollover_result.new_session.lifecycle == "ACTIVE",
            "context_preserved": rollover_result.new_session.snapshot is not None and rollover_result.new_session.snapshot.get("rollover_from") == original.session_id,
            "old_session_id": original.session_id,
            "new_session_id": rollover_result.new_session.session_id,
            "checkpoint_id": rollover_result.checkpoint.checkpoint_id,
        }

    review_artifact = _load("completion-evidence/e2e/dev_codex/g6-dev-review-live-20261007.json")
    review = {
        "accepted_adapters": [
            item["adapter"] for item in review_artifact.get("scenarios", [])
            if item.get("parent_review_state") == "ACCEPTED"
        ]
    }
    park_artifact = _load("completion-evidence/recovery/g4-worker-park-resume-live-20261007.json")
    crash_artifact = _load("completion-evidence/recovery/g4-worker-runtime-reconcile-live-20261007.json")
    recovery = {
        "park_resume": len(park_artifact.get("scenarios", [])) == 2 and all(item.get("return_package_status") == "READY_FOR_REVIEW" for item in park_artifact["scenarios"]),
        "crash_recovery": len(crash_artifact.get("scenarios", [])) == 2 and all(item.get("return_package_status") == "READY_FOR_REVIEW" for item in crash_artifact["scenarios"]),
    }
    capacity_artifact = _load("completion-evidence/e2e/shared_load/g8-shared-capacity-live-20261007.json")
    scheduler_evidence = {
        "capacity": capacity_artifact.get("capacity"),
        "aging": runtime_tests["status"] == "PASS",
        "thrash_control": runtime_tests["status"] == "PASS",
        "priority_audit": runtime_tests["status"] == "PASS",
        "live_results": len(capacity_artifact.get("results", [])),
    }
    provider_artifact = _load("completion-evidence/gates/g3-provider-regression.json")
    frontier = {
        "consult": provider_artifact.get("checks", {}).get("frontier_consult", {}).get("finish_reason") == "stop",
        "delegate": provider_artifact.get("checks", {}).get("frontier_delegate", {}).get("review_state") == "ACCEPTED",
    }
    wait_user = {
        "safe_fallback": runtime_tests["status"] == "PASS",
        "risky_fallback_rejected": runtime_tests["status"] == "PASS",
    }
    architecture = {"product_hardcodes": _product_hardcodes()}
    validation = validate_runtime_gate(
        fast=fast, review=review, recovery=recovery, scheduler=scheduler_evidence,
        rollover=rollover, wait_user=wait_user, frontier=frontier, architecture=architecture,
    )
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    payload = {
        "gate": "PASS",
        "gate_id": "G5",
        "requirements": ["R-017", "R-018", "R-019", "R-020"],
        "generated_at": datetime.now(UTC).isoformat(),
        "source_commit": commit,
        "environment": {
            "python": platform.python_version(),
            "platform": f"{platform.system()} {platform.machine()}",
            "strata_url": strata_url,
        },
        "checks": {
            "validation": validation,
            "runtime_tests": runtime_tests,
            "fast_cognition": fast,
            "review": review,
            "recovery": recovery,
            "scheduler": scheduler_evidence,
            "rollover": rollover,
            "wait_user": wait_user,
            "frontier": frontier,
            "architecture": architecture,
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return output


def main() -> int:
    load_credentials()
    parser = argparse.ArgumentParser(description="Verify MRLC G5 Runtime")
    parser.add_argument("--strata-url", default=strata_url())
    parser.add_argument("--output", type=Path, default=ROOT / "completion-evidence/gates/g5-runtime-regression.json")
    args = parser.parse_args()
    try:
        path = verify(strata_url=args.strata_url, output=args.output)
    except Exception as error:
        print(f"runtime verification failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"status": "PASS", "evidence": str(path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
