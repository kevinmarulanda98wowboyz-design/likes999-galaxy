"""T-11 — el despacho entrega ``amount`` likes y reporta faltantes."""

from __future__ import annotations

import base64
import datetime as dt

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
    data = {
        "version": 1,
        "endpoints": {
            "refresh": {
                "estado": "capturado",
                "host": "https://gw.example.test",
                "method": "POST",
                "path": "/refresh",
                "headers": {"Authorization": "Bearer {refresh_token}"},
                "body": {"refresh_token": "{refresh_token}"},
                "response_fields": ["access_token"],
            },
            "like": {
                "estado": "capturado",
                "host": "https://gw.example.test",
                "method": "POST",
                "path": "/like",
                "headers": {"Authorization": "Bearer {access_token}"},
                "body": {"uid": "{target_uid}", "region": "{region}"},
                "response_fields": ["transaction_id"],
            },
            "profile": {"estado": "pendiente"},
        },
    }
    path = tmp_path / "garena.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _pool(tmp_path, count):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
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
                state="libre",
                cooldown_until="",
                last_used_at="2026-03-31T00:00:00+00:00",
            ),
        )
    conn.close()
    return path


def _handler(counter):
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/refresh":
            return httpx.Response(200, json={"access_token": "AT"})
        counter.append(request.url.path)
        return httpx.Response(200, json={"ok": True, "transaction_id": f"tx-{len(counter)}"})

    return handle


def _guard(tmp_path, *, count=5, pause=0.8, sleeps=None, calls=None):
    endpoints = _endpoints(tmp_path)
    sent: list[str] = calls if calls is not None else []
    client = garena.GarenaClient(
        endpoints_path=endpoints,
        transport=httpx.MockTransport(_handler(sent)),
        retries=0,
    )
    pool = _pool(tmp_path, count)
    guard = adapter.GuestPoolAdapter(
        client=client, db_path=pool, endpoints_path=endpoints
    )
    guard._worker = worker.GuestPoolWorker(
        client=client,
        db_path=pool,
        pause_seconds=pause,
        sleep=(sleeps.append if sleeps is not None else (lambda seconds: None)),
    )
    return guard, pool


class TestAmount:
    def test_pedido_de_tres_con_cinco_guests_entrega_tres(self, tmp_path):
        sleeps: list[float] = []
        guard, pool = _guard(tmp_path, count=5, sleeps=sleeps)
        result = guard.dispatch(
            order_id="o-3", uid="999888777", region="BR", amount=3, now=NOW
        )
        assert result.status == "aceptado"
        assert (result.solicitados, result.entregados, result.faltantes) == (3, 3, 0)
        # Pausa de 800 ms entre envios: dos pausas para tres likes.
        assert sleeps == [0.8, 0.8]
        conn = store.connect(pool)
        try:
            rows = conn.execute(
                "SELECT state FROM like_sent WHERE target_uid='999888777'"
            ).fetchall()
        finally:
            conn.close()
        assert len(rows) == 3
        assert all(row["state"] == "enviado" for row in rows)

    def test_pedido_de_ochenta_con_tres_guests_es_parcial(self, tmp_path):
        guard, _ = _guard(tmp_path, count=3)
        result = guard.dispatch(
            order_id="o-80", uid="999888777", region="BR", amount=80, now=NOW
        )
        assert result.status == "parcial"
        assert (result.entregados, result.faltantes) == (3, 77)
        # Un parcial nunca se presenta como confirmado.
        assert result.confirmed is False
        assert result.request_status == "no_confirmado"

    def test_amount_cero_o_negativo_es_rechazo_de_validacion(self, tmp_path):
        guard, _ = _guard(tmp_path, count=2)
        for amount in (0, -5):
            result = guard.dispatch(
                order_id="o", uid="999888777", region="BR", amount=amount, now=NOW
            )
            assert result.status == "rechazado"
            assert result.detail == "amount_invalido"

    def test_tope_duro_por_pedido(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GUESTS_MAX_LIKES_PER_ORDER", "10")
        guard, _ = _guard(tmp_path, count=2)
        result = guard.dispatch(
            order_id="o", uid="999888777", region="BR", amount=11, now=NOW
        )
        assert result.status == "rechazado"
        assert result.detail == "amount_excede_max:10"

    def test_el_tope_por_defecto_es_ciento_veinte(self, monkeypatch):
        monkeypatch.delenv("GUESTS_MAX_LIKES_PER_ORDER", raising=False)
        assert adapter.max_likes_per_order() == 120
