"""T-15 — kill switch, cortacircuitos, guardia de pool y dry_run."""

from __future__ import annotations

import base64
import datetime as dt

import httpx
import pytest
import yaml

from app.guests import adapter, crypto, garena, store

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 4, 1, 9, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _canary_verde(monkeypatch):
    monkeypatch.setattr("app.guests.adapter.canary_green", lambda **kwargs: True)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _endpoints(tmp_path):
    captured = {
        "estado": "capturado",
        "host": "https://gw.example.test",
        "method": "POST",
        "path": "/like",
        "headers": {"Authorization": "Bearer {access_token}"},
        "body": {"uid": "{target_uid}", "region": "{region}"},
        "response_fields": ["transaction_id"],
    }
    data = {
        "version": 1,
        "endpoints": {
            "refresh": {
                **captured,
                "path": "/refresh",
                "body": {"refresh_token": "{refresh_token}"},
                "headers": {"Authorization": "Bearer {refresh_token}"},
                "response_fields": ["access_token"],
            },
            "like": captured,
            "profile": {"estado": "pendiente"},
        },
    }
    path = tmp_path / "garena.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _pool(tmp_path, count=3, *, busy=0):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    for index in range(count):
        access, version = crypto.encrypt(f"ACCESS-{index}")
        refresh, _ = crypto.encrypt(f"REFRESH-{index}", version=version)
        state = "ocupada" if index < busy else "libre"
        store.insert_guest(
            conn,
            store.GuestRow(
                uid=f"1000000{index:02d}",
                region="BR",
                access_token_cifrado=access,
                refresh_token_cifrado=refresh,
                key_version=version,
                creado_en="2026-03-01T00:00:00+00:00",
                state=state,
                cooldown_until="",
                last_used_at="2026-03-31T00:00:00+00:00",
            ),
        )
    conn.close()
    return path


def _guard(tmp_path, *, count=3, busy=0, calls=None):
    endpoints = _endpoints(tmp_path)
    sent = calls if calls is not None else []

    def handler(request):
        if request.url.path == "/refresh":
            return httpx.Response(200, json={"access_token": "AT"})
        sent.append(request.url.path)
        return httpx.Response(200, json={"ok": True, "transaction_id": "tx-1"})

    client = garena.GarenaClient(
        endpoints_path=endpoints, transport=httpx.MockTransport(handler), retries=0
    )
    pool = _pool(tmp_path, count, busy=busy)
    guard = adapter.GuestPoolAdapter(
        client=client, db_path=pool, endpoints_path=endpoints
    )
    return guard, pool


class TestKillSwitch:
    def test_en_cero_apaga_el_despacho(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GUESTS_DISPATCH_ENABLED", "0")
        calls: list[str] = []
        guard, _ = _guard(tmp_path, calls=calls)
        assert guard.dispatch_allowed() == (False, "despacho_deshabilitado")
        result = guard.dispatch(order_id="o", uid="999888777", region="BR", now=NOW)
        assert result.status == "deshabilitado"
        assert calls == []

    def test_un_valor_raro_no_apaga(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GUESTS_DISPATCH_ENABLED", "si")
        guard, _ = _guard(tmp_path)
        assert guard.dispatch_allowed()[0] is True


class TestBreaker:
    def test_cinco_fallos_pausan_quince_minutos(self, tmp_path):
        guard, pool = _guard(tmp_path)
        conn = store.connect(pool)
        try:
            for _ in range(5):
                state = store.record_dispatch_result(conn, ok=False, now=NOW)
            assert state["consecutive_failures"] == 5
            assert store.breaker_open(conn, now=NOW) is True
            assert store.breaker_open(conn, now=NOW + dt.timedelta(minutes=16)) is False
        finally:
            conn.close()

    def test_el_primer_exito_reinicia_el_contador(self, tmp_path):
        guard, pool = _guard(tmp_path)
        conn = store.connect(pool)
        try:
            for _ in range(4):
                store.record_dispatch_result(conn, ok=False, now=NOW)
            assert store.breaker_state(conn)[0] == 4
            store.record_dispatch_result(conn, ok=True, now=NOW)
            assert store.breaker_state(conn) == (0, "")
        finally:
            conn.close()

    def test_con_la_pausa_abierta_no_se_despacha(self, tmp_path):
        guard, pool = _guard(tmp_path)
        conn = store.connect(pool)
        try:
            for _ in range(5):
                store.record_dispatch_result(
                    conn, ok=False, now=dt.datetime.now(dt.timezone.utc)
                )
        finally:
            conn.close()
        assert guard.dispatch_allowed() == (False, "cortacircuitos")
        assert (
            guard.dispatch(order_id="o", uid="999888777", region="BR").status
            == "pausado"
        )


class TestPoolGuard:
    def test_menos_del_veinte_por_ciento_bloquea_pedidos_nuevos(self, tmp_path):
        # 1 reclamable de 5 vivas = 20 % -> permitido; 1 de 6 = 16 % -> bloqueado.
        guard, _ = _guard(tmp_path, count=6, busy=5)
        assert guard.dispatch_allowed() == (False, "pool_bajo")

    def test_un_pedido_ya_aceptado_se_sigue_intentando(self, tmp_path):
        guard, _ = _guard(tmp_path, count=6, busy=5)
        result = guard.dispatch(
            order_id="o-viejo", uid="999888777", region="BR", now=NOW
        )
        assert result.status == "aceptado"
        assert result.entregados == 1


class TestDryRun:
    def test_no_escribe_ni_llama(self, tmp_path):
        calls: list[str] = []
        guard, pool = _guard(tmp_path, count=3, calls=calls)
        plan = guard.dry_run(order_id="o", uid="999888777", region="BR", amount=2)
        assert plan["dry_run"] is True
        assert plan["mode"] == "medicion"
        assert plan["entregables"] == 2
        assert len(plan["would_claim"]) == 2
        assert calls == []
        conn = store.connect(pool)
        try:
            assert conn.execute("SELECT COUNT(*) FROM like_sent").fetchone()[0] == 0
            assert (
                conn.execute(
                    "SELECT COUNT(*) FROM guest WHERE state='ocupada'"
                ).fetchone()[0]
                == 0
            )
        finally:
            conn.close()

    def test_sin_pool_el_modo_es_simulado(self, tmp_path):
        guard, _ = _guard(tmp_path, count=0)
        plan = guard.dry_run(order_id="o", uid="999888777", region="BR", amount=2)
        assert plan["mode"] == "simulado"
        assert plan["entregables"] == 0
