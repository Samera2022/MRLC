from __future__ import annotations

import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from gateway.ccr.budget.meter import BudgetMeter


class _Upstream:
    """Minimal OpenAI-compatible upstream that reports usage and records calls."""

    def __init__(self, usage_tokens: int = 30, status: int = 200):
        self.calls: list[dict] = []
        self.usage_tokens = usage_tokens
        self.status = status
        upstream = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("content-length") or 0)
                self.rfile.read(length)
                upstream.calls.append({"path": self.path, "authorization": self.headers.get("authorization")})
                if upstream.status != 200:
                    body = json.dumps({"error": {"message": "upstream failed"}}).encode()
                    self.send_response(upstream.status)
                    self.send_header("content-type", "application/json")
                    self.send_header("content-length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                payload = json.dumps({"type": "response.completed", "response": {"usage": {
                    "input_tokens": upstream.usage_tokens // 3,
                    "output_tokens": upstream.usage_tokens // 3 * 2}}})
                chunk = (f"data: {payload}\n\ndata: [DONE]\n\n").encode()
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.send_header("transfer-encoding", "chunked")
                self.end_headers()
                self.wfile.write(b"%x\r\n" % (len(chunk)) + chunk + b"\r\n0\r\n\r\n")

            def do_GET(self):
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _post(url: str, payload: dict, token: str | None = None) -> tuple[int, bytes]:
    request = subprocess.run([
        "curl", "-s", "-o", "-", "-w", "\n%{http_code}", "-m", "20", "-X", "POST",
        url + "/responses", "-H", "content-type: application/json",
        *(["-H", f"authorization: Bearer {token}"] if token else []),
        "-d", json.dumps(payload)], capture_output=True, text=True)
    body, _, code = request.stdout.rpartition("\n")
    return int(code), body.encode()


@pytest.fixture
def upstream():
    server = _Upstream()
    yield server
    server.close()


def test_meter_rejects_before_reaching_provider(upstream):
    meter = BudgetMeter(upstream.url, api_key="secret-key")
    try:
        url = meter.open_run(10)
        status, body = _post(url, {"input": "x" * 4000, "model": "router-managed"})
        assert status == 402 and json.loads(body)["error"]["code"] == "BUDGET_REJECTED"
        assert upstream.calls == []  # the provider was never contacted
        usage = meter.usage(url)
        assert usage["rejected_calls"] == 1 and usage["total"] == 0 and usage["calls"] == 0
    finally:
        meter.close()


def test_meter_injects_credential_and_meters_provider_usage(upstream):
    meter = BudgetMeter(upstream.url, api_key="secret-key")
    try:
        url = meter.open_run(10000)
        status, body = _post(url, {"input": "hi", "model": "router-managed"}, token="stolen")
        assert status == 200 and b"response.completed" in body
        assert upstream.calls[0]["authorization"] == "Bearer secret-key"  # caller token replaced
        usage = meter.usage(url)
        assert usage["calls"] == 1 and usage["total"] == 30 and usage["observed"] is True
        assert usage["input"] == 10 and usage["output"] == 20
    finally:
        meter.close()


def test_meter_charges_estimate_when_usage_is_missing():
    server = _Upstream(status=500)
    meter = BudgetMeter(server.url, api_key=None)
    try:
        url = meter.open_run(10**6)
        status, _ = _post(url, {"input": "y" * 400, "model": "router-managed"})
        assert status == 500
        usage = meter.usage(url)
        assert usage["unobserved_calls"] == 1 and usage["observed"] is False
        assert usage["total"] == usage["estimated"] > 0
    finally:
        meter.close()
        server.close()


def test_meter_rejects_unknown_run_path(upstream):
    meter = BudgetMeter(upstream.url, api_key=None)
    try:
        status, _ = _post(f"http://127.0.0.1:{meter.port}/run/nope/v1", {"input": "hi"})
        assert status == 404 and upstream.calls == []
    finally:
        meter.close()


def test_meter_reports_provider_unavailable_without_hanging(upstream):
    meter = BudgetMeter("http://127.0.0.1:1", api_key=None)
    try:
        url = meter.open_run(100)
        status, body = _post(url, {"input": "hi"})
        assert status == 502 and json.loads(body)["error"]["code"] == "PROVIDER_UNAVAILABLE"
        assert meter.usage(url)["observed"] is False
    finally:
        meter.close()
