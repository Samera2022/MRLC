from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from infra.console_commands import Conflict, ConsoleCommands
from infra.console_projection import ConsoleModel, safe_value
from infra.console_resources import ConsoleResources, GatewayCatalog
from infra.credentials import CredentialFileError, credentials_path, load_credentials

ASSETS = Path(__file__).parent / "web"


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, database_path, identities, *, secure=False, session_ttl=28800):
        super().__init__(address, ConsoleHandler)
        self.model = ConsoleModel(database_path)
        self.commands = ConsoleCommands(self.model)
        self.commands.operations.start()
        self.commands.conversation.start()
        if self.commands.delegate is not None:
            self.commands.delegate.start()
        self.resources = ConsoleResources()
        self.gateway_catalog = GatewayCatalog()
        self.identities = identities
        self.sessions = {}
        self.session_lock = threading.Lock()
        self.secure = secure
        self.session_ttl = session_ttl

    def authenticate_token(self, token):
        if not isinstance(token, str):
            return None
        for key, identity in self.identities.items():
            if hmac.compare_digest(key.encode(), token.encode()):
                if identity.get("expires_at", float("inf")) <= time.time():
                    return None
                return identity
        return None

    def server_close(self):
        self.commands.conversation.close()
        if self.commands.delegate is not None:
            self.commands.delegate.close()
        self.commands.operations.close()
        super().server_close()


class ConsoleHandler(BaseHTTPRequestHandler):
    server_version = "MRLC-Console/1"

    def log_message(self, *_):
        pass

    def do_GET(self):
        self._route(False)

    def do_POST(self):
        self._route(True)

    def _route(self, write):
        try:
            parsed = urlparse(self.path)
            path = parsed.path
            if path.startswith("/api/v1/"):
                path = "/api/" + path[len("/api/v1/"):]
            query = parse_qs(parsed.query)
            # Static shell: an explicit allowlist, never a path join on the raw URL. The font
            # route exists so the UI can use one variable font without reaching the network.
            static_names = {"/", "/app.js", "/mark.svg", "/lucide.min.js", "/timeline.js",
                            "/tokens.css", "/components.css", "/layout.css"}
            if not write and (path in static_names or path.startswith("/fonts/")):
                name = "index.html" if path == "/" else path[1:]
                target = (ASSETS / name).resolve()
                if ASSETS.resolve() not in target.parents or not target.is_file():
                    self._json({"error": "not found"}, 404)
                    return
                types = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml",
                         ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}
                self._respond(target.read_bytes(), 200, types[target.suffix])
                return
            if not write and path == "/health":
                self._json({"service": "mrlc-console", "status": "ok"})
                return
            body = self._body() if write else None
            if write and path == "/api/login":
                if self.headers.get("Origin") and not self._same_origin():
                    raise PermissionError("cross-origin login denied")
                token = body.get("token")
                identity = self.server.authenticate_token(token)
                if identity is None:
                    self._json({"error": "invalid credentials"}, 401)
                    return
                session_id = secrets.token_urlsafe(32)
                csrf = secrets.token_urlsafe(32)
                with self.server.session_lock:
                    now = time.time()
                    self.server.sessions = {key: value for key, value in self.server.sessions.items()
                                            if value["expires"] > now}
                    if len(self.server.sessions) >= 1000:
                        self._json({"error": "session limit reached"}, 429)
                        return
                    self.server.sessions[session_id] = {
                        "key_hash": hashlib.sha256(token.encode()).hexdigest(), "csrf": csrf,
                        "expires": now + self.server.session_ttl}
                self._json({"csrf": csrf, "actor_id": identity["actor_id"]}, cookie=self._cookie(session_id))
                return
            identity, session = self._identity()
            if identity is None:
                self._json({"error": "authentication required"}, 401)
                return
            if write and session:
                if not self._same_origin() or not hmac.compare_digest(
                    self.headers.get("X-CSRF-Token", ""), session["csrf"]
                ):
                    raise PermissionError("same-origin CSRF proof required")
            if not write and path == "/api/me":
                self._json({"actor_id": identity["actor_id"], "projects": identity["projects"],
                            "authority": identity["authority"], "sessions": identity.get("sessions", []),
                            "csrf": session["csrf"] if session else None})
            elif not write and path == "/api/snapshot":
                self._json(self.server.model.snapshot(tuple(identity["projects"]), query.get("project_id", [None])[0],
                                    capabilities=self.server.commands.capabilities(),
                                    admin=self.server.commands.admin_status()))
            elif not write and path == "/api/resources":
                project_id = query.get("project_id", [None])[0]
                if not project_id:
                    raise ValueError("project required")
                # Same authorisation scope as the snapshot the UI shows, so the scheduler view
                # matches the revision the owner is working from (workspace-wide occupancy only
                # for identities authorised across projects).
                scope = ("*",) if "*" in identity["projects"] else identity["projects"]
                snapshot = self.server.model.snapshot(tuple(scope), project_id,
                                            capabilities=self.server.commands.capabilities())
                self._json({"strata": self.server.resources.snapshot(),
                            "gateway": self.server.gateway_catalog.snapshot(),
                            "scheduler": snapshot["scheduler"]})
            elif not write and path == "/api/events":
                project_id = query.get("project_id", [None])[0]
                if not project_id:
                    raise ValueError("project_id required")
                after = int(query.get("after", ["0"])[0])
                try:
                    page = self.server.model.events_page(tuple(identity["projects"]), project_id, after,
                                                         int(query.get("limit", ["100"])[0]))
                except ValueError as error:
                    if "cursor" in str(error):
                        raise Conflict(str(error)) from error
                    raise
                self._json(page)
            elif not write and path == "/api/evidence":
                self._json(self.server.model.evidence_graph(tuple(identity["projects"]),
                                                            query.get("project_id", [None])[0]))
            elif not write and path == "/api/rows":
                self._json(self.server.model.rows_page(tuple(identity["projects"]),
                    query.get("project_id", [None])[0], query.get("kind", [None])[0],
                    int(query.get("after", ["0"])[0]), int(query.get("limit", ["100"])[0])))
            elif not write and path == "/api/stream":
                project_id = query.get("project_id", [None])[0]
                self.server.model.snapshot(tuple(identity["projects"]), project_id)
                after = int(self.headers.get("Last-Event-ID") or query.get("after", ["0"])[0])
                if project_id:
                    try:
                        self.server.model.events_page(tuple(identity["projects"]), project_id, after)
                    except ValueError as error:
                        raise Conflict("invalid cursor; resnapshot required") from error
                self._stream(project_id, after)
            elif not write and path.startswith("/api/operations/"):
                self._json(self.server.commands.receipt(identity, path.rsplit("/", 1)[1]))
            elif write and path == "/api/commands":
                self._json(self.server.commands.execute(identity, body), 201)
            elif write and path == "/api/authorizations":
                self._json(self.server.commands.operations.challenge(identity, body), 201)
            elif write and path == "/api/logout":
                cookies = SimpleCookie(self.headers.get("Cookie", ""))
                with self.server.session_lock:
                    if "mrlc_session" in cookies:
                        self.server.sessions.pop(cookies["mrlc_session"].value, None)
                self._json({"status": "logged_out"}, cookie=self._cookie("", 0))
            else:
                self._json({"error": "not found"}, 404)
        except Conflict as error:
            self._json({"error": str(error), "resync": True}, 409)
        except PermissionError as error:
            self._json({"error": str(error)}, 403)
        except KeyError:
            self._json({"error": "not found"}, 404)
        except (ValueError, TypeError, json.JSONDecodeError):
            self._json({"error": "invalid request"}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            # Never return arbitrary exceptions: database paths and secrets may be included.
            self._json({"error": "service unavailable; retry read or reconcile operation"}, 503)

    def _body(self):
        if self.headers.get("Transfer-Encoding"):
            raise ValueError("unsupported transfer encoding")
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 65536:
            raise ValueError("invalid body length")
        self.connection.settimeout(10)
        body = json.loads(self.rfile.read(length))
        if not isinstance(body, dict):
            raise ValueError("JSON object required")
        return body

    def _identity(self):
        authorization = self.headers.get("Authorization", "")
        if authorization.startswith("Bearer "):
            return self.server.authenticate_token(authorization[7:]), None
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        session_id = cookies["mrlc_session"].value if "mrlc_session" in cookies else None
        with self.server.session_lock:
            session = self.server.sessions.get(session_id)
        if not session or session["expires"] <= time.time():
            return None, None
        for key in self.server.identities:
            if hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), session["key_hash"]):
                return self.server.authenticate_token(key), session
        return None, None

    def _same_origin(self):
        origin = urlparse(self.headers.get("Origin", ""))
        return origin.scheme == ("https" if self.server.secure else "http") and origin.netloc == self.headers.get("Host")

    def _cookie(self, value, max_age=None):
        return (f"mrlc_session={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age="
                f"{self.server.session_ttl if max_age is None else max_age}" + ("; Secure" if self.server.secure else ""))

    def _json(self, body, status=200, cookie=None):
        self._respond(json.dumps(safe_value(body, tuple(self.server.identities)), ensure_ascii=True).encode(),
                      status, "application/json; charset=utf-8", cookie)

    def _respond(self, data, status, content_type, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def _event(self, event):
        return {"sequence": event.sequence, "event_type": event.event_type,
                "payload": event.payload, "actor_id": event.actor_id}

    def _stream(self, project_id, after=0):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        previous = None
        # Bounded connections force reauthentication even when infrastructure buffers SSE.
        for _ in range(20):
            identity, _ = self._identity()
            if identity is None:
                break
            snapshot = self.server.model.snapshot(tuple(identity["projects"]), project_id,
                                        capabilities=self.server.commands.capabilities())
            if project_id:
                page = self.server.model.events_page(tuple(identity["projects"]), project_id, after)
                for event in page["events"]:
                    data = json.dumps(safe_value(event, tuple(self.server.identities)))
                    self.wfile.write(f"id: {event['sequence']}\nevent: domain\ndata: {data}\n\n".encode())
                after = page["cursor"]
            if snapshot["revision"] != previous:
                data = json.dumps({"revision": snapshot["revision"], "cursor": snapshot["cursor"]})
                self.wfile.write(f"event: change\ndata: {data}\n\n".encode())
                previous = snapshot["revision"]
            else:
                self.wfile.write(b": heartbeat\n\n")
            self.wfile.flush()
            time.sleep(1)


def create_server(host, port, database_path, identities, **kwargs):
    return ConsoleServer((host, port), database_path, identities, **kwargs)


def main():
    parser = argparse.ArgumentParser(description="MRLC authenticated Web/API console")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--db", default=".mrlc/infra.sqlite3")
    parser.add_argument("--identities", default=".mrlc/ui-identities.json")
    parser.add_argument("--behind-tls", action="store_true")
    args = parser.parse_args()
    if not ipaddress.ip_address(args.host).is_loopback and not args.behind_tls:
        parser.error("remote binding requires --behind-tls and a trusted TLS reverse proxy")
    path = Path(args.identities)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as file:
            json.dump({secrets.token_urlsafe(32): {
                "actor_id": "local-owner", "projects": ["*"],
                "authority": ["project.create", "task.create", "bank.decide", "conversation.send",
                              "frontier.consult", "role.configure", "role.grant"]}}, file)
    identities = json.loads(path.read_text())
    if not identities or any(not isinstance(k, str) or len(k) < 8 or not isinstance(v, dict)
                             or not isinstance(v.get("actor_id"), str)
                             or not isinstance(v.get("projects"), list)
                             or not isinstance(v.get("authority"), list) for k, v in identities.items()):
        parser.error("invalid identity configuration")
    try:
        loaded = load_credentials()
    except CredentialFileError as error:
        parser.error(str(error))
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    server = create_server(args.host, args.port, args.db, identities, secure=args.behind_tls)
    print(f"MRLC console: http://{args.host}:{server.server_port}/", flush=True)
    print(f"UI identities: {path} (local file only)", flush=True)
    missing = [name for name in ("CCR_API_KEY", "MRLC_STRATA_API_KEY") if not os.environ.get(name)]
    print(f"Gateway credentials: {credentials_path()} loaded={','.join(loaded) or 'none'} "
          f"missing={','.join(missing) or 'none'}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
