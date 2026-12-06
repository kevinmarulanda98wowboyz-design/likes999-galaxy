"""T-42 — el techo real de una cuenta dadora se mide, no se asume."""

from __future__ import annotations

import base64
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from app.guests import crypto, garena, store

ROOT = Path(__file__).resolve().parents[2]
KEY = base64.b64encode(b"k" * 32).decode()


def _load():
    spec = importlib.util.spec_from_file_location(
        "giver_limit_probe", ROOT / "tools" / "giver_limit_probe.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["giver_limit_probe"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def probe():
    return _load()


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


class Client:
    def __init__(self, *, accept: int = 99, error=None):
        self.accept = accept
        self.error = error
        self.calls = 0

    def send_like(self, token, target, region):
        self.calls += 1
        if self.calls > self.accept:
            raise self.error
        return type("R", (), {"data": {}})()


def test_it_stops_at_the_first_limit_and_reports_the_count(probe):
    client = Client(
        accept=5, error=garena.GarenaRejectedError("HTTP 429", status_code=429)
    )
    report = probe.run(
        client,
        access_token="at",
        region="BR",
        targets=[str(i) for i in range(1, 13)],
        max_likes=12,
    )
    assert report == {"aceptados": 5, "corte": True, "motivo": "limite", "codigo": 429}


def test_without_a_rejection_it_reports_max_alcanzado(probe):
    client = Client(accept=99)
    report = probe.run(
        client,
        access_token="at",
        region="BR",
        targets=[str(i) for i in range(1, 13)],
        max_likes=12,
    )
    assert report["aceptados"] == 12
    assert report["motivo"] == "max_alcanzado"
    assert report["corte"] is False


def test_a_401_is_credentials_not_a_limit(probe):
    client = Client(accept=2, error=garena.GarenaAuthError("HTTP 401", status_code=401))
    report = probe.run(
        client, access_token="at", region="BR", targets=["1", "2", "3"], max_likes=3
    )
    assert report["motivo"] == "credenciales"
    assert report["aceptados"] == 2


def test_it_does_not_write_like_sent(probe, tmp_path, monkeypatch):
    db = tmp_path / "guests.db"
    conn = store.connect(db, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid="giver0001",
            region="BR",
            access_token_cifrado=access,
            refresh_token_cifrado=refresh,
            key_version=version,
            creado_en="2026-01-01T00:00:00+00:00",
            state="libre",
            cooldown_until="",
        ),
    )
    conn.commit()

    class StubClient:
        def __init__(self, **kwargs):
            pass

        def send_like(self, token, target, region):
            return type("R", (), {"data": {}})()

    monkeypatch.setattr(garena, "GarenaClient", StubClient)
    code = probe.main(
        ["--uid", "giver0001", "--targets", "1,2,3", "--max", "3", "--db", str(db)]
    )
    assert code == 0
    assert conn.execute("SELECT COUNT(*) FROM like_sent").fetchone()[0] == 0
    assert store.state_of(conn, "giver0001") == "libre"
    conn.close()


def test_an_empty_target_list_is_a_usage_error(probe, capsys):
    assert probe.main(["--uid", "x", "--targets", " , "]) == 2
    assert "vacio" in capsys.readouterr().err
