from __future__ import annotations

import copy
from urllib.error import HTTPError, URLError

from infra.console_resources import ConsoleResources, _StrataTelemetryClient


class Provider:
    base_url = "http://strata.invalid"
    api_key_env = None
    timeout_seconds = 1

    def __init__(self):
        self.available = True

    def models(self):
        if not self.available:
            raise RuntimeError("offline")
        return ("strata-model",)


def telemetry_client(responses):
    client = _StrataTelemetryClient("http://strata.invalid", None, 1)
    values = iter(responses)

    def get(_path):
        value = next(values)
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)

    client._get = get
    return client


def http_error(code):
    return HTTPError("http://strata.invalid", code, "error", {}, None)


def test_reads_native_slots_and_live_queue():
    client = telemetry_client([
        [{"id": 0, "is_processing": True}, {"id": 1, "is_processing": False}],
        {"time": 123, "live": {"state": "generating", "queued": 2,
                                 "running": 1, "outside_slots": 1, "parallel": 2,
                                 "slots": [{"state": "generating"}, {"state": "idle"}]}},
    ])
    result = client.snapshot()
    assert result["status"] == "ONLINE"
    assert (result["occupied"], result["capacity"], result["queued"]) == (1, 2, 2)
    assert (result["running_requests"], result["outside_slots"]) == (1, 1)
    assert result["metrics_state"] == "generating"


def test_partial_telemetry_keeps_confirmed_slot_occupancy():
    client = telemetry_client([[{"id": 0, "is_processing": True}], http_error(403)])
    result = client.snapshot()
    assert result["status"] == "DEGRADED"
    assert result["occupied"] == 1
    assert result["capacity"] == 1
    assert result["queued"] is None


def test_unknown_slot_fields_never_become_idle():
    client = telemetry_client([[{"id": 0}], http_error(404)])
    result = client.snapshot()
    assert result["status"] == "DEGRADED"
    assert result["occupied"] is None
    assert result["capacity"] is None


def test_both_missing_endpoints_are_unsupported():
    client = telemetry_client([http_error(404), http_error(404)])
    assert client.snapshot()["status"] == "UNSUPPORTED"


def test_network_failure_returns_stale_last_known_occupancy():
    client = telemetry_client([
        [{"id": 0, "is_processing": True}],
        {"time": 456, "live": {"state": "reading", "queued": 0, "running": 1, "outside_slots": 1}},
        URLError("offline"), URLError("offline"),
    ])
    first = client.snapshot()
    stale = client.snapshot()
    assert first["status"] == "ONLINE"
    assert stale["status"] == "STALE"
    assert stale["source_status"] == "OFFLINE"
    assert stale["occupied"] == 1
    assert stale["running_requests"] == 1
    assert stale["stale_age_seconds"] >= 0
    assert stale["collected_at"] == first["collected_at"]


def test_provider_failure_uses_stale_snapshot_without_secrets():
    provider = Provider()
    resources = ConsoleResources(provider, ttl=0, telemetry_client=None)
    first = resources.snapshot()
    provider.available = False
    stale = resources.snapshot()
    assert first["status"] == "ONLINE"
    assert stale["status"] == "STALE"
    assert stale["models"] == ["strata-model"]
    assert "offline" not in stale["reason"]


def test_strata_provider_always_references_the_credential_env(monkeypatch):
    monkeypatch.delenv("MRLC_STRATA_API_KEY", raising=False)
    resources = ConsoleResources(telemetry_client=telemetry_client([
        [{"id": 0, "is_processing": False}], {"live": {"state": "idle", "queued": 0}},
    ]))
    assert resources.provider.api_key_env == "MRLC_STRATA_API_KEY"


def test_strata_provider_sends_credential_when_configured(monkeypatch):
    monkeypatch.setenv("MRLC_STRATA_API_KEY", "probe-secret")
    resources = ConsoleResources(telemetry_client=telemetry_client([
        [{"id": 0, "is_processing": False}], {"live": {"state": "idle", "queued": 0}},
    ]))
    request = resources.provider._request("GET", "/v1/models")
    assert request.get_header("Authorization") == "Bearer probe-secret"


def test_strata_default_endpoint_is_loopback_not_a_site_address(monkeypatch):
    monkeypatch.delenv("MRLC_STRATA_URL", raising=False)
    resources = ConsoleResources(telemetry_client=telemetry_client([
        [{"id": 0, "is_processing": False}], {"live": {"state": "idle", "queued": 0}},
    ]))
    assert resources.provider.base_url == "http://127.0.0.1:18203"


def test_telemetry_failure_does_not_hide_model_discovery():
    class BrokenTelemetry:
        def snapshot(self):
            raise RuntimeError("telemetry failure")

    result = ConsoleResources(Provider(), telemetry_client=BrokenTelemetry()).snapshot()
    assert result["status"] == "DEGRADED"
    assert result["models"] == ["strata-model"]
    assert result["native_slots"]["status"] == "OFFLINE"
