"""ff_probe: modo directo (--token/--open-id/--uid/--region) y modo CSV.

El cliente se sustituye por uno falso: la sonda no abre sockets en pruebas.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def probe():
    return _load("ff_probe_cli", ROOT / "tools" / "ff_probe.py")


class _Session:
    def __init__(self, token="jwt", server_url="https://srv"):
        self.token = token
        self.server_url = server_url


class _Response:
    def __init__(self, status_code=200, data=None):
        self.status_code = status_code
        self.data = data or {}


class _FakeClient:
    def __init__(self):
        self.likes = []

    def major_login(self, *, open_id, login_token, access_token=""):
        return _Session()

    def read_profile(self, uid, region, access_token=""):
        return _Response(200, {"uid": uid, "likes": 10})

    def send_like(self, token, target, region):
        self.likes.append((target, region))
        return _Response(200, {"transaction_id": "tx"})


@pytest.fixture()
def fake(probe, monkeypatch):
    client = _FakeClient()
    monkeypatch.setattr(probe.garena, "GarenaClient", lambda: client)
    monkeypatch.setattr(probe, "_load_env", lambda: None)
    return client


def test_direct_dry_logs_in_and_skips_like(probe, fake, capsys):
    rc = probe.main(
        ["--dry", "--token", "tok", "--open-id", "oid", "--uid", "449151906", "--region", "US"]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "login ok" in out
    assert "profile antes: 200" in out
    assert "modo --dry activo" in out
    assert fake.likes == []


def test_direct_without_dry_sends_like(probe, fake, capsys):
    rc = probe.main(
        ["--token", "tok", "--open-id", "oid", "--uid", "449151906", "--region", "US"]
    )
    assert rc == 0
    assert fake.likes == [("449151906", "US")]
    assert "like: 200" in capsys.readouterr().out


def test_direct_requires_both_credentials(probe, capsys):
    rc = probe.main(["--dry", "--token", "tok"])
    assert rc == 2
    assert "requiere --token y --open-id" in capsys.readouterr().out


def test_login_config_error_returns_2(probe, monkeypatch, capsys):
    class _Bad(_FakeClient):
        def major_login(self, *, open_id, login_token, access_token=""):
            raise probe.login.LoginConfigError("endpoint pendiente")

    monkeypatch.setattr(probe.garena, "GarenaClient", lambda: _Bad())
    monkeypatch.setattr(probe, "_load_env", lambda: None)
    rc = probe.main(["--dry", "--token", "tok", "--open-id", "oid", "--uid", "1"])
    assert rc == 2
    assert "login: CONFIG" in capsys.readouterr().out


def test_login_auth_error_returns_3(probe, monkeypatch, capsys):
    class _Auth(_FakeClient):
        def major_login(self, *, open_id, login_token, access_token=""):
            raise probe.login.LoginAuthError("HTTP 401")

    monkeypatch.setattr(probe.garena, "GarenaClient", lambda: _Auth())
    monkeypatch.setattr(probe, "_load_env", lambda: None)
    rc = probe.main(["--dry", "--token", "tok", "--open-id", "oid", "--uid", "1"])
    assert rc == 3
    assert "login: AUTH" in capsys.readouterr().out


def test_csv_mode_still_works(probe, fake, tmp_path, capsys):
    csv_file = tmp_path / "guests.csv"
    csv_file.write_text("uid,region,access_token\no123,US,tok\n", encoding="utf-8")
    rc = probe.main([str(csv_file), "449151906", "--dry"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "login ok" in out


def test_no_inputs_returns_2(probe, capsys):
    rc = probe.main(["--dry"])
    assert rc == 2
    assert "falta csv_path" in capsys.readouterr().out
