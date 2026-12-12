"""T-08 — adaptador ff-guests: fail-closed, reintentos y estados honestos."""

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
    """El canario tiene su propia suite (T-09); aqui se da por verde."""
    monkeypatch.setattr("app.guests.adapter.canary_green", lambda **kwargs: True)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _endpoints(tmp_path, *, like=True, refresh=True):
    def captured(path, method="POST", body=None, fields=None, headers=None):
        return {
            "estado": "capturado",
            "host": "https://gw.example.test",
            "method": method,
            "path": path,
            "headers": headers or {"Authorization": "Bearer {access_token}"},
            "body": body or {"uid": "{target_uid}", "region": "{region}"},
            "response_fields": fields or [],
        }

    data = {
        "version": 1,
        "endpoints": {
            "refresh": (
                captured(
                    "/refresh",
                    body={"refresh_token": "{refresh_token}"},
                    headers={"Authorization": "Bearer {refresh_token}"},
                    fields=["access_token"],
                )
                if refresh
                else {"estado": "pendiente"}
            ),
            "like": captured("/like", fields=["transaction_id"]) if like else {"estado": "pendiente"},
            "profile": {"estado": "pendiente"},
        },
    }
    path = tmp_path / "garena.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _pool(tmp_path, count=1):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    for index in range(count):
        access, version = crypto.encrypt(f"ACCESS-{index}")
        refresh, _ = crypto.encrypt(f"REFRESH-{index}", version=version)
        store.insert_guest(
            conn,
            store.GuestRow(
                uid=f"10000000{index}",
                region="BR",
                access_token_cifrado=access,
                refresh_token_cifrado=refresh,
                key_version=version,
                creado_en="2026-03-01T00:00:00+00:00",
                caduca_en="2026-05-02T00:00:00+00:00",
                state="libre",
                cooldown_until="",
                last_used_at="2026-03-31T00:00:00+00:00",
            ),
        )
    conn.close()
    return path


def _adapter(tmp_path, handler, *, like=True, refresh=True, count=1):
    endpoints = _endpoints(tmp_path, like=like, refresh=refresh)
    client = garena.GarenaClient(
        endpoints_path=endpoints, transport=httpx.MockTransport(handler), retries=2
    )
    return adapter.GuestPoolAdapter(
        client=client, db_path=_pool(tmp_path, count), endpoints_path=endpoints
    )


class TestGate:
    def test_endpoint_pendiente_no_despacha(self, tmp_path):
        calls = []

        def handler(request):  # pragma: no cover - no debe llamarse
            calls.append(request)

        guard = _adapter(tmp_path, handler, like=False)
        allowed, reason = guard.dispatch_allowed()
        assert allowed is False
        assert reason.startswith("endpoint_pendiente")
        result = guard.dispatch(order_id="o", uid="999888777", region="BR", now=NOW)
        assert result.status == "pendiente"
        assert calls == []

    def test_sin_clave_falla_cerrado(self, tmp_path, monkeypatch):
        guard = _adapter(tmp_path, lambda request: httpx.Response(200, json={}))
        monkeypatch.delenv("GUEST_TOKEN_KEY", raising=False)
        allowed, reason = guard.dispatch_allowed()
        assert allowed is False
        assert reason == "sin_clave_de_pool"

    def test_sin_guests_no_despacha(self, tmp_path):
        guard = _adapter(tmp_path, lambda request: httpx.Response(200, json={}), count=0)
        allowed, reason = guard.dispatch_allowed()
        assert allowed is False
        assert reason == "sin_guests"
        assert guard.dispatch(order_id="o", uid="1", region="BR", now=NOW).status == "sin_capacidad"

    def test_la_declaracion_del_proveedor_es_honesta(self, tmp_path):
        guard = _adapter(tmp_path, lambda request: httpx.Response(200, json={}))
        provider = guard.as_internal_provider()
        assert provider.kind == "guest_pool"
        assert provider.authorization == "tolerated"
        assert provider.real_capacity is True
        assert provider.authorized is False
        assert guard.performs_real_side_effects is True
        assert guard.requires_player_password is False


class TestValidation:
    def test_uid_no_numerico_se_rechaza_antes_de_la_red(self, tmp_path):
        calls = []
        guard = _adapter(tmp_path, lambda request: calls.append(request))
        result = guard.dispatch(order_id="o", uid="abc", region="BR", now=NOW)
        assert result.status == "fallido"
        assert result.detail == "uid_no_numerico"
        assert calls == []

    def test_region_fuera_de_lista_se_rechaza(self, tmp_path):
        calls = []
        guard = _adapter(tmp_path, lambda request: calls.append(request))
        result = guard.dispatch(order_id="o", uid="123456789", region="XX", now=NOW)
        assert result.status == "fallido"
        assert result.detail == "region_no_permitida"
        assert calls == []


class TestDispatch:
    def test_200_es_aceptacion_con_transaction_id_y_nunca_confirmacion(self, tmp_path):
        guard = _adapter(
            tmp_path, lambda request: httpx.Response(200, json={"transaction_id": "txn-9"})
        )
        result = guard.dispatch(order_id="o", uid="123456789", region="BR", now=NOW)
        assert result.status == "aceptado"
        assert result.transaction_id == "txn-9"
        assert result.confirmed is False
        conn = store.connect(tmp_path / "guests.db")
        assert conn.execute("SELECT COUNT(*) FROM like_sent").fetchone()[0] == 1
        conn.close()

    def test_401_quema_el_guest_sin_reintentar(self, tmp_path):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            if request.url.path == "/refresh":
                return httpx.Response(200, json={"access_token": "new"})
            return httpx.Response(401, json={})

        guard = _adapter(tmp_path, handler)
        result = guard.dispatch(order_id="o", uid="123456789", region="BR", now=NOW)
        assert result.status == "fallido"
        assert calls.count("/like") == 1
        conn = store.connect(tmp_path / "guests.db")
        assert conn.execute("SELECT state FROM guest").fetchone()[0] == "quemada"
        conn.close()

    def test_timeout_es_pendiente_y_reintenta_dos_veces(self, tmp_path):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            if request.url.path == "/refresh":
                return httpx.Response(200, json={"access_token": "new"})
            raise httpx.ConnectTimeout("boom")

        guard = _adapter(tmp_path, handler)
        result = guard.dispatch(order_id="o", uid="123456789", region="BR", now=NOW)
        assert result.status == "pendiente"
        assert result.uncertain is False
        assert calls.count("/like") == 3  # intento + 2 reintentos

    def test_500_tras_reintentos_es_pendiente(self, tmp_path):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            if request.url.path == "/refresh":
                return httpx.Response(200, json={"access_token": "new"})
            return httpx.Response(503, json={})

        guard = _adapter(tmp_path, handler)
        result = guard.dispatch(order_id="o", uid="123456789", region="BR", now=NOW)
        assert result.status == "pendiente"
        assert calls.count("/like") == 3

    def test_200_sin_transaction_id_declarado_devuelve_none(self, tmp_path):
        endpoints = _endpoints(tmp_path)
        data = yaml.safe_load(endpoints.read_text())
        data["endpoints"]["like"]["response_fields"] = ["ok"]
        endpoints.write_text(yaml.safe_dump(data), encoding="utf-8")
        client = garena.GarenaClient(
            endpoints_path=endpoints,
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True})),
        )
        guard = adapter.GuestPoolAdapter(
            client=client, db_path=_pool(tmp_path), endpoints_path=endpoints
        )
        result = guard.dispatch(order_id="o", uid="123456789", region="BR", now=NOW)
        assert result.status == "aceptado"
        assert result.transaction_id is None
