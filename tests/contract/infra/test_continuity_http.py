from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request

from infra.server import create_server


def request_json(url: str, *, method: str = "GET", payload: dict[str, object] | None = None) -> tuple[int, dict[str, object]]:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request) as response:
        return response.status, json.loads(response.read())


def test_continuity_http_appends_and_returns_latest_project_checkpoint(tmp_path) -> None:
    server = create_server("127.0.0.1", 0, tmp_path / "infra.sqlite3")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        for completed, created_at in ((["first"], "2026-10-06T01:00:00+00:00"), (["second"], "2026-10-06T02:00:00+00:00")):
            status, body = request_json(
                f"{base_url}/continuity/checkpoints",
                method="POST",
                payload={
                    "project_id": "prj_one",
                    "session_id": "ses_one",
                    "project_directory": "/tmp/project",
                    "client": "deepseek-harness",
                    "git_branch": "main",
                    "git_head_sha": "abc",
                    "git_dirty": False,
                    "objective": "continue work",
                    "completed": completed,
                    "blockers": [],
                    "next_steps": ["next"],
                    "modified_files": [],
                    "verification_status": "passed",
                    "created_at": created_at,
                },
            )
            assert status == 201
            assert str(body["checkpoint"]["checkpoint_id"]).startswith("chk_")

        query = urllib.parse.urlencode({"project_id": "prj_one", "git_branch": "main"})
        status, body = request_json(f"{base_url}/continuity/checkpoints/latest?{query}")
        assert status == 200
        assert body["checkpoint"]["completed"] == ["second"]

        isolated = urllib.parse.urlencode({"project_id": "prj_two"})
        _, body = request_json(f"{base_url}/continuity/checkpoints/latest?{isolated}")
        assert body["checkpoint"] is None
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
