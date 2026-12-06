"""T-41 — ¿el token del invitado sobrevive al cierre de sesión del operador?"""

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
        "token_survives_logout", ROOT / "tools" / "token_survives_logout.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["token_survives_logout"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def tool():
    return _load()


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


class Stub:
    def __init__(self, results):
        self.results = list(results)

    def read_profile(self, uid, region):  # noqa: ARG002
        item = self.results.pop(0)
        if isinstance(item, Exception):
            raise item
        return type("R", (), {"data": {"likes": 10}})()


def test_200_and_200_means_it_survives(tool):
    stub = Stub([None, None])
    before = tool.read_once(stub, uid="1", region="BR", access_token="at")
    after = tool.read_once(stub, uid="1", region="BR", access_token="at")
    assert (before, after) == ("200", "200")
    assert tool.verdict(before, after) == "si"


def test_200_and_401_means_it_does_not(tool):
    stub = Stub([None, garena.GarenaAuthError("401", status_code=401)])
    before = tool.read_once(stub, uid="1", region="BR", access_token="at")
    after = tool.read_once(stub, uid="1", region="BR", access_token="at")
    assert after == "401"
    assert tool.verdict(before, after) == "no"


def test_a_network_failure_is_unknown(tool):
    stub = Stub([garena.GarenaTransportError("timeout")])
    after = tool.read_once(stub, uid="1", region="BR", access_token="at")
    assert after == "incierto"
    assert tool.verdict("200", after) == "incierto"


def test_a_guest_that_is_not_in_the_pool_exits_3(tool, tmp_path, capsys):
    db = tmp_path / "guests.db"
    conn = store.connect(db, create=True)
    store.ensure_schema(conn)
    conn.close()
    assert tool.main(["--uid", "nadie0001", "--db", str(db)]) == 3
    assert "no esta en el pool" in capsys.readouterr().err


def test_it_masks_the_guest_and_never_prints_the_token(tool, tmp_path, capsys):
    db = tmp_path / "guests.db"
    conn = store.connect(db, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS-SECRETO-NO-SALE")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid="abcdef1234567890",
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
    conn.close()
    state = tmp_path / "probe.json"
    state.write_text(json.dumps({"uid": "ab...90", "antes": "200"}), encoding="utf-8")

    import app.guests.garena as garena_module

    class Client:
        def __init__(self, **kwargs):
            pass

        def read_profile(self, uid, region):
            return type("R", (), {"data": {}})()

    original = garena_module.GarenaClient
    garena_module.GarenaClient = Client
    try:
        code = tool.main(
            ["--uid", "abcdef1234567890", "--db", str(db), "--state", str(state), "--after"]
        )
    finally:
        garena_module.GarenaClient = original
    out = capsys.readouterr()
    assert code == 0
    assert "ab...90" in out.out
    assert "abcdef1234567890" not in out.out
    assert "ACCESS-SECRETO-NO-SALE" not in out.out + out.err
