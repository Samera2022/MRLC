from __future__ import annotations

import os

import pytest

from infra.credentials import CredentialFileError, credentials_path, load_credentials


def write(path, text, mode=0o600):
    path.write_text(text, encoding="utf-8")
    os.chmod(path, mode)
    return path


def test_default_path_is_user_config_outside_repository(monkeypatch, tmp_path):
    monkeypatch.delenv("MRLC_CREDENTIALS_FILE", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert credentials_path() == tmp_path / "mrlc" / "credentials.env"


def test_missing_file_loads_nothing(tmp_path):
    assert load_credentials(tmp_path / "absent.env", environ={}) == []


def test_loads_allowed_values_without_overriding_environment(tmp_path):
    path = write(tmp_path / "c.env", "# local\nCCR_API_KEY='ccr-secret'\nMRLC_STRATA_API_KEY=strata-secret\n"
                                     "MRLC_STRATA_URL=\n")
    environ = {"MRLC_STRATA_API_KEY": "from-env"}
    assert load_credentials(path, environ) == ["CCR_API_KEY"]
    assert environ == {"CCR_API_KEY": "ccr-secret", "MRLC_STRATA_API_KEY": "from-env"}


def test_rejects_group_or_world_readable_file(tmp_path):
    path = write(tmp_path / "c.env", "CCR_API_KEY=x\n", mode=0o640)
    with pytest.raises(CredentialFileError, match="0600"):
        load_credentials(path, environ={})


def test_rejects_unknown_entries_without_echoing_values(tmp_path):
    path = write(tmp_path / "c.env", "PATH=/tmp/evil\n")
    with pytest.raises(CredentialFileError) as error:
        load_credentials(path, environ={})
    assert "/tmp/evil" not in str(error.value)
