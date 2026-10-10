from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from infra import endpoints


LAN_ADDRESS = re.compile(r"\b(?:192\.168|10\.|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
SOURCE_ROOTS = ("infra", "runtime", "gateway", "adapters", "plugins", "ui", "scripts", "operations")


def test_defaults_are_loopback():
    assert endpoints.DEFAULT_STRATA_URL.startswith("http://127.0.0.1:")
    assert endpoints.DEFAULT_CCR_BASE_URL.startswith("http://127.0.0.1:")


def test_environment_overrides_win(monkeypatch):
    monkeypatch.setenv(endpoints.STRATA_URL_ENV, "http://198.51.100.7:18203/")
    monkeypatch.setenv(endpoints.CCR_BASE_URL_ENV, "http://127.0.0.1:3999")
    assert endpoints.strata_url() == "http://198.51.100.7:18203"
    assert endpoints.ccr_base_url() == "http://127.0.0.1:3999"


def test_blank_environment_falls_back_to_default(monkeypatch):
    monkeypatch.setenv(endpoints.STRATA_URL_ENV, "   ")
    assert endpoints.strata_url() == endpoints.DEFAULT_STRATA_URL


@pytest.mark.parametrize("relative", SOURCE_ROOTS)
def test_no_hardcoded_site_local_address_in_source(relative):
    directory = ROOT / relative
    if not directory.is_dir():
        pytest.skip(f"{relative} is absent")
    offenders = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.suffix not in {".py", ".js", ".ts", ".json", ".md", ".service", ".caddy", ".toml", ".yaml", ".yml"}:
            continue
        if "__pycache__" in path.parts or path.name == "package-lock.json":
            continue
        if LAN_ADDRESS.search(path.read_text(encoding="utf-8", errors="ignore")):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_safe_value_redacts_whole_tokens_only():
    from infra.console_projection import safe_value

    assert safe_value({"note": "use k now"}, ("k",)) == {"note": "use [REDACTED] now"}
    assert safe_value({"x": "ABCD"}, ("ABC",)) == {"x": "ABCD"}
    # A CSRF token that merely contains a short identity key must survive intact,
    # otherwise every authenticated write would fail its own comparison.
    assert safe_value({"csrf": "prefix-k-suffix"}, ("k",)) == {"csrf": "prefix-k-suffix"}
    assert safe_value({"token": "anything"}, ()) == {"token": "[REDACTED]"}
