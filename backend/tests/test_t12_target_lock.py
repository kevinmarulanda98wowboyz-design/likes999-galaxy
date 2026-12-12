"""T-12 — lock por target y reserva previa: sin dobles likes."""

from __future__ import annotations

import base64
import datetime as dt
import threading

import httpx
import pytest
import yaml

from app.guests import adapter, crypto, garena, store, worker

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


def _pool(tmp_path, count=2):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    if conn.execute("SELECT COUNT(*) FROM guest").fetchone()[0]:
        conn.close()
        return path
    for index in range(count):
        access, version = crypto.encrypt(f"ACCESS-{index}")
        refresh, _ = crypto.encrypt(f"REFRESH-{index}", version=version)
        store.insert_guest(
            conn,
            store.GuestRow(
                uid=f"1000000{index:02d}",
                region="BR",
                access_token_cifrado=access,
                refresh_token_cifrado=refresh,
                key_version=version,
                creado_en="2026-03-01T00:00:00+00:00",
                caduca_en="2026-04-02T00:00:00+00:00",
                state="libre",
                cooldown_until="",
                last_used_at="2026-03-31T00:00:00+00:00",
            ),
        )
    conn.close()
    return path


def _guard(tmp_path, handler, *, count=2):
    endpoints = _endpoints(tmp_path)
    client = garena.GarenaClient(
        endpoints_path=endpoints, transport=httpx.MockTransport(handler), retries=0
    )
    pool = _pool(tmp_path, count)
    guard = adapter.GuestPoolAdapter(
        client=client, db_path=pool, endpoints_path=endpoints
    )
    guard._worker = worker.GuestPoolWorker(
        client=client, db_path=pool, sleep=lambda seconds: None
    )
    return guard, pool


def _ok(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/refresh":
        return httpx.Response(200, json={"access_token": "AT"})
    return httpx.Response(200, json={"ok": True, "transaction_id": "tx-1"})


class TestTargetLock:
    def test_dos_workers_al_mismo_target_solo_uno_despacha(self, tmp_path):
        started = threading.Event()
        release = threading.Event()

        def slow(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/refresh":
                return httpx.Response(200, json={"access_token": "AT"})
            started.set()
            assert release.wait(5), "el primer envio no se libero"
            return httpx.Response(200, json={"ok": True, "transaction_id": "tx-1"})

        first, _ = _guard(tmp_path, slow, count=2)
        second, _ = _guard(tmp_path, slow, count=2)
        results: dict[str, object] = {}

        def run(name, guard):
            results[name] = guard.dispatch(
                order_id=f"order-{name}", uid="999888777", region="BR", now=NOW
            )

        thread = threading.Thread(target=run, args=("a", first))
        thread.start()
        assert started.wait(5), "el primer worker no arranco"
        try:
            results["b"] = second.dispatch(
                order_id="order-b", uid="999888777", region="BR", now=NOW
            )
        finally:
            release.set()
            thread.join(5)

        assert results["a"].status == "aceptado"
        assert results["b"].status == "ocupado"
        assert results["b"].detail == "target_en_proceso"
        assert results["b"].entregados == 0

    def test_el_lock_se_libera_al_terminar(self, tmp_path):
        guard, pool = _guard(tmp_path, _ok, count=2)
        assert guard.dispatch(
            order_id="o-1", uid="999888777", region="BR", now=NOW
        ).status == "aceptado"
        conn = store.connect(pool)
        try:
            left = conn.execute("SELECT COUNT(*) FROM like_target_lock").fetchone()[0]
        finally:
            conn.close()
        assert left == 0


class TestReservation:
    def test_timeout_pendiente_libera_la_reserva_y_permite_reintento(self, tmp_path):
        calls: list[str] = []

        def broken(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/refresh":
                return httpx.Response(200, json={"access_token": "AT"})
            calls.append(request.url.path)
            raise httpx.ConnectTimeout("timeout")

        guard, pool = _guard(tmp_path, broken, count=1)
        first = guard.dispatch(
            order_id="o-1", uid="999888777", region="BR", now=NOW
        )
        assert first.status == "pendiente"
        conn = store.connect(pool)
        try:
            row = conn.execute("SELECT state FROM like_sent").fetchone()
        finally:
            conn.close()
        assert row is None

        second = guard.dispatch(
            order_id="o-1-retry", uid="999888777", region="BR", now=NOW
        )
        assert second.status == "pendiente"
        assert second.entregados == 0
        assert len(calls) == 2  # el contrato actual reintenta tras liberar

    def test_2xx_promueve_la_reserva_a_enviado(self, tmp_path):
        guard, pool = _guard(tmp_path, _ok, count=1)
        assert guard.dispatch(
            order_id="o-1", uid="999888777", region="BR", now=NOW
        ).status == "aceptado"
        conn = store.connect(pool)
        try:
            row = conn.execute("SELECT state, order_id FROM like_sent").fetchone()
        finally:
            conn.close()
        assert row["state"] == "enviado"
        assert row["order_id"] == "o-1"

    def test_un_401_retira_la_reserva_y_quema_el_guest(self, tmp_path):
        def unauthorized(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/refresh":
                return httpx.Response(200, json={"access_token": "AT"})
            return httpx.Response(401, json={})

        guard, pool = _guard(tmp_path, unauthorized, count=1)
        result = guard.dispatch(
            order_id="o-1", uid="999888777", region="BR", now=NOW
        )
        assert result.status == "fallido"
        conn = store.connect(pool)
        try:
            rows = conn.execute("SELECT COUNT(*) FROM like_sent").fetchone()[0]
            state = conn.execute("SELECT state FROM guest").fetchone()["state"]
        finally:
            conn.close()
        assert rows == 0
        assert state == "quemada"
