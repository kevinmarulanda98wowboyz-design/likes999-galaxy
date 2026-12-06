"""T-33 — el probe de re-like mide la API y falla en cerrado.

Se usa el Garena falso de T-16 (servidor HTTP en 127.0.0.1): ninguna peticion
sale a un servicio real y ningun token se imprime.
"""

from __future__ import annotations

import base64
import datetime as dt
import importlib.util
import json
import sys
import threading
from pathlib import Path

import pytest

from app.guests import counter as counter_mod, crypto, garena, store

ROOT = Path(__file__).resolve().parents[2]
KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
TARGET = "7340922937"
CONTROL = "7340922938"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def probe():
    return _load("re_like_probe", ROOT / "tools" / "re_like_probe.py")


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


@pytest.fixture()
def fake(monkeypatch):
    module = _load("fake_garena_t33", ROOT / "tools" / "fake_garena.py")
    module.COUNTERS.clear()
    module.OPTIONS.update(latencia=0.0, fallo_5xx=False, fallo_401=False, congelado=False)
    like_server = module.serve(0)
    profile_server = module.serve(0)
    for server in (like_server, profile_server):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    yield module, like_server.server_address[1], profile_server.server_address[1]
    for server in (like_server, profile_server):
        server.shutdown()
        server.server_close()


def _config(tmp_path: Path, like_port: int, profile_port: int) -> Path:
    data = {
        "version": 1,
        "endpoints": {
            "refresh": {
                "estado": "capturado",
                "host": f"http://127.0.0.1:{like_port}",
                "method": "POST",
                "path": "/refresh",
                "headers": {"Content-Type": "application/json"},
                "body": {"refresh_token": "{refresh_token}"},
                "response_fields": ["access_token"],
            },
            "like": {
                "estado": "capturado",
                "host": f"http://127.0.0.1:{like_port}",
                "method": "POST",
                "path": "/like",
                "headers": {"Authorization": "Bearer {access_token}"},
                "body": {"uid": "{target_uid}", "region": "{region}"},
                "response_fields": ["transaction_id"],
            },
            "profile": {
                "estado": "capturado",
                "host": f"http://127.0.0.1:{profile_port}",
                "method": "GET",
                "path": "/profile",
                "headers": {},
                "body": {"uid": "{uid}", "region": "{region}"},
                "response_fields": ["likes", "uid"],
            },
            "register": {"estado": "pendiente"},
        },
    }
    import yaml

    path = tmp_path / "garena.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _pool(tmp_path: Path, guests=("guest-0001", "guest-0002")) -> Path:
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    for uid in guests:
        store.insert_guest(
            conn,
            store.GuestRow(
                uid=uid,
                region="BR",
                access_token_cifrado=access,
                refresh_token_cifrado=refresh,
                key_version=version,
                creado_en="2026-02-01T00:00:00+00:00",
                state="libre",
                cooldown_until="",
                last_used_at="",
            ),
        )
    conn.close()
    return path


def _client(tmp_path, like_port, profile_port):
    return garena.GarenaClient(
        endpoints_path=_config(tmp_path, like_port, profile_port), timeout=5.0, retries=0
    )


def _counter(client, cfg):
    return counter_mod.IndependentCounter(client=client, endpoints_path=cfg)


def _no_wait(_seconds):
    return None


def _run_a(probe, client, db):
    state = probe.arm_a(
        client=client,
        counter=_counter(client, client._path),
        db_path=db,
        target=TARGET,
        control_target=CONTROL,
        region="BR",
        now=NOW,
        wait=_no_wait,
        wait_seconds=0,
    )
    state["db"] = str(db)
    return state


class TestArmA:
    def test_it_records_two_guests_and_both_counters(self, probe, fake, tmp_path):
        _, like_port, profile_port = fake
        client = _client(tmp_path, like_port, profile_port)
        db = _pool(tmp_path)
        state = _run_a(probe, client, db)
        assert state["primary"]["status"] == "aceptado"
        assert state["control"]["status"] == "aceptado"
        assert state["primary"]["delta"] == 1
        assert state["control"]["delta"] == 1
        assert state["primary"]["guest"] != state["control"]["guest"]
        # El probe mide la API: no deja filas en like_sent.
        conn = store.connect(db, create=False)
        try:
            assert conn.execute("SELECT COUNT(*) FROM like_sent").fetchone()[0] == 0
        finally:
            conn.close()

    def test_it_releases_both_guests(self, probe, fake, tmp_path):
        _, like_port, profile_port = fake
        client = _client(tmp_path, like_port, profile_port)
        db = _pool(tmp_path)
        _run_a(probe, client, db)
        conn = store.connect(db, create=False)
        try:
            states = [row[0] for row in conn.execute("SELECT state FROM guest")]
        finally:
            conn.close()
        assert states == ["libre", "libre"]


class TestArmB:
    def test_a_full_re_like_is_si(self, probe, fake, tmp_path):
        _, like_port, profile_port = fake
        client = _client(tmp_path, like_port, profile_port)
        db = _pool(tmp_path)
        state = _run_a(probe, client, db)
        result = probe.arm_b(
            client=client,
            counter=_counter(client, client._path),
            state=state,
            now=NOW,
            wait=_no_wait,
            wait_seconds=0,
        )
        assert result["re_like"] == "si"
        assert result["motivo"] == ""
        assert result["brazo1"]["delta"] == 1
        assert result["brazo2"]["status"] == "aceptado"

    def test_a_business_4xx_is_limite(self, probe, tmp_path):
        db = _pool(tmp_path)

        class Stub:
            def refresh(self, token):
                return type("R", (), {"data": {"access_token": "at-stub"}})()

            def send_like(self, token, target, region):
                raise garena.GarenaAuthError("like: HTTP 429", status_code=429)

        class StubCounter:
            def read(self, uid, region, now=None):
                return type("R", (), {"likes": 100})()

        state = {
            "region": "BR",
            "db": str(db),
            "primary": {"guest": "guest-0001", "target": TARGET},
            "control": {"guest": "guest-0002", "target": CONTROL},
        }
        result = probe.arm_b(
            client=Stub(),
            counter=StubCounter(),
            state=state,
            now=NOW,
            wait=_no_wait,
            wait_seconds=0,
        )
        assert result["re_like"] == "no"
        assert result["motivo"] == "limite"

    def test_a_401_is_credenciales(self, probe, fake, tmp_path):
        module, like_port, profile_port = fake
        client = _client(tmp_path, like_port, profile_port)
        db = _pool(tmp_path)
        state = _run_a(probe, client, db)
        module.OPTIONS["fallo_401"] = True
        result = probe.arm_b(
            client=client,
            counter=_counter(client, client._path),
            state=state,
            now=NOW,
            wait=_no_wait,
            wait_seconds=0,
        )
        assert result["re_like"] == "no"
        assert result["motivo"] == "credenciales"

    def test_a_frozen_counter_is_sin_cambio(self, probe, fake, tmp_path):
        module, like_port, profile_port = fake
        client = _client(tmp_path, like_port, profile_port)
        db = _pool(tmp_path)
        state = _run_a(probe, client, db)
        module.OPTIONS["congelado"] = True
        result = probe.arm_b(
            client=client,
            counter=_counter(client, client._path),
            state=state,
            now=NOW,
            wait=_no_wait,
            wait_seconds=0,
        )
        assert result["re_like"] == "no"
        assert result["motivo"] == "sin_cambio"

    def test_a_5xx_is_incierto(self, probe, fake, tmp_path):
        module, like_port, profile_port = fake
        client = _client(tmp_path, like_port, profile_port)
        db = _pool(tmp_path)
        state = _run_a(probe, client, db)
        module.OPTIONS["fallo_5xx"] = True
        result = probe.arm_b(
            client=client,
            counter=_counter(client, client._path),
            state=state,
            now=NOW,
            wait=_no_wait,
            wait_seconds=0,
        )
        assert result["re_like"] == "no"
        assert result["motivo"] == "incierto"


class TestCli:
    def test_arm_b_without_state_exits_2(self, probe, tmp_path):
        code = probe.main(["--arm", "b", "--state", str(tmp_path / "nada.json")])
        assert code == 2

    def test_the_output_masks_the_guest_and_prints_no_tokens(self, probe, fake, tmp_path, capsys):
        _, like_port, profile_port = fake
        client = _client(tmp_path, like_port, profile_port)
        db = _pool(tmp_path)
        state_path = tmp_path / "probe.json"
        probe.save_state(state_path, _run_a(probe, client, db))
        code = probe.main(
            [
                "--arm",
                "b",
                "--state",
                str(state_path),
                "--db",
                str(db),
                "--config",
                str(_config(tmp_path, like_port, profile_port)),
                "--wait",
                "0",
            ]
        )
        out = capsys.readouterr().out
        payload = json.loads(out)
        assert code in (0, 1)
        assert payload["guests"] == ["gu...01", "gu...02"]
        assert "guest-0001" not in out
        assert "ACCESS" not in out and "REFRESH" not in out
