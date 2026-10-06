from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .events import EventStore


class InfraHandler(BaseHTTPRequestHandler):
    server_version = "MRLC-Infra/0.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._write_json({"status": "ok", "service": "infra"})
            return
        if parsed.path == "/events":
            project_id = parse_qs(parsed.query).get("project_id", [None])[0]
            if not project_id:
                self._write_json({"error": "project_id is required"}, status=400)
                return
            events = self.server.event_store.read(project_id)  # type: ignore[attr-defined]
            self._write_json(
                {
                    "project_id": project_id,
                    "events": [
                        {
                            "event_id": event.event_id,
                            "event_type": event.event_type,
                            "payload": event.payload,
                            "occurred_at": event.occurred_at.isoformat(),
                        }
                        for event in events
                    ],
                }
            )
            return
        self._write_json({"error": "not found"}, status=404)

    def log_message(self, format: str, *args: object) -> None:
        return

    def _write_json(self, payload: dict[str, object], status: int = 200) -> None:
        body = json.dumps(payload, sort_keys=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(host: str, port: int, database_path: str | Path) -> None:
    server = ThreadingHTTPServer((host, port), InfraHandler)
    server.event_store = EventStore(database_path)  # type: ignore[attr-defined]
    actual_port = server.server_address[1]
    print(f"infra listening on http://{host}:{actual_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Start the MRLC Infra bootstrap service.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--db", default=".mrlc/infra.sqlite3")
    args = parser.parse_args()
    Path(args.db).expanduser().parent.mkdir(parents=True, exist_ok=True)
    serve(args.host, args.port, args.db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
