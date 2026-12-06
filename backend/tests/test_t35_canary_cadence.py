"""T-35 — el canario no se come el pool: coste medido y cadencia mínima."""

from __future__ import annotations

import base64
import datetime as dt
import importlib.util
import json
import sys
import threading
from pathlib import Path

import pytest

from app.config import settings
from app.guests import canary, counter, crypto, garena, importer, pool, store
from app.supply.store import reset_supply_store_for_tests
from scripts.canary_job import run_job

ROOT = Path(__file__).resolve().parents[2]
KEY = base64.b64encode(b"k" * 32).decode()
# El importador fija el cooldown con el reloj real: el probe usa el mismo.
NOW = dt.datetime.now(dt.timezone.utc)
CANARY_UID = "777000999"


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path):
    """``supply.db`` (donde vive el canario verde) va a un tmp, no al cwd."""
    object.__setattr__(settings, "state_home", str(tmp_path))
    reset_supply_store_for_tests()
    yield
    reset_supply_store_for_tests()


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")
    monkeypatch.setenv("LIKES999_GUEST_REGIONS", "BR")


def _load_fake():
    spec = importlib.util.spec_from_file_location(
        "fake_garena_t35", ROOT / "tools" / "fake_garena.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def fake():
    module = _load_fake()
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


def _config(tmp_path, like_port, profile_port):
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
    path = tmp_path / "garena.yaml"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _pool(tmp_path, guests=6):
    path = tmp_path / "guests.db"
    text = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
    for index in range(guests):
        text += (
            f"9100000{index},BR,ACCESS-{index},REFRESH-{index},H{index},emu,"
            "2026-03-01T00:00:00+00:00,test,\n"
        )
    importer.import_csv(text, db_path=path, cooldown_hours=0)
    return path


def _rows(db):
    conn = store.connect(db, create=False)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM like_sent WHERE target_uid=?", (CANARY_UID,)
        ).fetchone()[0]
    finally:
        conn.close()


def test_canary_cost_counts_spent_pairs_and_fresh_guests(tmp_path):
    path = _pool(tmp_path, guests=3)
    conn = store.connect(path, create=False)
    store.ensure_schema(conn)
    conn.execute(
        "INSERT INTO like_sent (guest_uid, target_uid, order_id, sent_at, state)"
        " VALUES ('91000000', ?, 'c1', ?, 'enviado')",
        (CANARY_UID, NOW.isoformat()),
    )
    conn.commit()
    conn.close()
    cost = pool.canary_cost(CANARY_UID, path=path, now=NOW)
    assert cost["pares_gastados"] == 1
    assert cost["frescos"] == 2
    assert cost["aviso"] is True  # 2 < 5


def test_the_interval_defaults_to_360_and_rejects_garbage(monkeypatch):
    monkeypatch.delenv("LIKES999_CANARY_MIN_INTERVAL_MINUTES", raising=False)
    assert canary.min_interval_minutes() == 360
    monkeypatch.setenv("LIKES999_CANARY_MIN_INTERVAL_MINUTES", "basura")
    assert canary.min_interval_minutes() == 360
    monkeypatch.setenv("LIKES999_CANARY_MIN_INTERVAL_MINUTES", "0")
    assert canary.min_interval_minutes() == 0


def test_without_a_green_record_it_runs(temp_db):
    assert canary.should_run(now=NOW, interval_minutes=360) == (True, "")


def test_two_runs_in_a_row_skip_the_second(tmp_path, fake, temp_db):
    module, like_port, profile_port = fake
    config = _config(tmp_path, like_port, profile_port)
    db = _pool(tmp_path)
    client = garena.GarenaClient(endpoints_path=config, retries=0)
    reader = counter.IndependentCounter(client=client, endpoints_path=config)
    worker = canary.GuestPoolWorker(client=client, db_path=db, sleep=lambda s: None)
    now = dt.datetime.now(dt.timezone.utc)

    code, first = run_job(
        counter=reader,
        uid=CANARY_UID,
        region="BR",
        worker=worker,
        now=now,
        wait=lambda s: None,
        min_interval_minutes=360,
    )
    assert code == 0 and first["green"] is True
    code, second = run_job(
        counter=reader,
        uid=CANARY_UID,
        region="BR",
        worker=worker,
        now=now + dt.timedelta(minutes=5),
        wait=lambda s: None,
        min_interval_minutes=360,
    )
    assert code == 0
    assert second["skipped"] is True
    assert second["detail"] == "omitido:intervalo"
    assert _rows(db) == 1  # el segundo no quemo nada


def test_after_the_interval_it_runs_again(tmp_path, fake, temp_db):
    module, like_port, profile_port = fake
    config = _config(tmp_path, like_port, profile_port)
    db = _pool(tmp_path)
    client = garena.GarenaClient(endpoints_path=config, retries=0)
    reader = counter.IndependentCounter(client=client, endpoints_path=config)
    worker = canary.GuestPoolWorker(client=client, db_path=db, sleep=lambda s: None)
    now = dt.datetime.now(dt.timezone.utc)
    run_job(
        counter=reader, uid=CANARY_UID, region="BR", worker=worker, now=now,
        wait=lambda s: None, min_interval_minutes=360,
    )
    code, again = run_job(
        counter=reader,
        uid=CANARY_UID,
        region="BR",
        worker=worker,
        now=now + dt.timedelta(minutes=361),
        wait=lambda s: None,
        min_interval_minutes=360,
    )
    assert code == 0
    assert again.get("skipped") is not True
    assert again["green"] is True
    assert _rows(db) == 2


def test_go_live_warns_below_five_fresh_guests():
    text = (ROOT / "tools" / "go_live.sh").read_text(encoding="utf-8")
    assert "canary_cost" in text
    assert '"$CANARY_FRESCOS" -lt 5' in text
    assert "T-38" in text
