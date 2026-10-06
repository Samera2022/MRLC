from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request

from infra.server import create_server


def request_json(url: str, *, method: str = "GET", payload: dict[str, object] | None = None) -> tuple[int, dict[str, object]]:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        return response.status, json.loads(response.read())


def test_history_http_appends_orders_and_isolates_projects(tmp_path) -> None:
    server = create_server("127.0.0.1", 0, tmp_path / "infra.sqlite3")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        for content, occurred_at in (("second", "2026-10-06T02:00:00+00:00"), ("first", "2026-10-06T01:00:00+00:00")):
            status, body = request_json(
                f"{base_url}/history",
                method="POST",
                payload={
                    "project_id": "prj_one",
                    "session_id": "ses_one",
                    "actor": "user",
                    "content": content,
                    "occurred_at": occurred_at,
                },
            )
            assert status == 201
            assert body["stored"] is True

        query = urllib.parse.urlencode({"project_id": "prj_one", "session_id": "ses_one"})
        status, body = request_json(f"{base_url}/history?{query}")
        assert status == 200
        assert [entry["content"] for entry in body["entries"]] == ["first", "second"]

        isolated = urllib.parse.urlencode({"project_id": "prj_two", "session_id": "ses_one"})
        _, body = request_json(f"{base_url}/history?{isolated}")
        assert body["entries"] == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
