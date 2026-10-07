from __future__ import annotations

from infra.continuity import ContinuityStore
from infra.sessions import SessionRegistry, SessionSpec
from runtime.rollover import RuntimeRolloverService


def test_runtime_rollover_preserves_identity_context_and_versions(tmp_path) -> None:
    database = tmp_path / "runtime.sqlite"
    sessions = SessionRegistry(database)
    continuity = ContinuityStore(database)
    original = sessions.create(SessionSpec("prj_one", "core", "owner"))
    sessions.bind_runtime(original.session_id, "codex", "strata/local-176b")
    service = RuntimeRolloverService(sessions, continuity)

    result = service.rollover(
        original.session_id,
        profile_version="profile-v1",
        policy_version="policy-v1",
        context_delta={"task_id": "tsk_one", "decision_ids": ["DEC-1"]},
        project_directory=str(tmp_path),
        client="runtime",
        completed=("analysis",),
        blockers=("review",),
        next_steps=("resume",),
        modified_files=("result.txt",),
    )

    archived = sessions.get(original.session_id)
    restored = sessions.get(result.new_session.session_id)
    assert archived.lifecycle == "ARCHIVED"
    assert restored.project_id == original.project_id
    assert restored.role_id == original.role_id
    assert restored.runtime_adapter == "codex"
    assert restored.model_binding == "strata/local-176b"
    assert restored.snapshot == {
        "context_delta": {"decision_ids": ["DEC-1"], "task_id": "tsk_one"},
        "policy_version": "policy-v1",
        "profile_version": "profile-v1",
        "rollover_from": original.session_id,
    }
    assert continuity.latest("prj_one").session_id == original.session_id
