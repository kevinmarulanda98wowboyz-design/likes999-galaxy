"""T-09 — contador por via independiente y canario horario."""

from __future__ import annotations

import datetime as dt

import httpx
import pytest
import yaml

from app import plans, provider_authorization
from app.guests import canary, counter
from app.guests.counter import CounterReading
from app.guests.worker import DispatchOutcome

NOW = dt.datetime.now(dt.timezone.utc)


@pytest.fixture()
def state_home(tmp_path, monkeypatch):
    from app.config import settings
    from app.supply.store import reset_supply_store_for_tests

    object.__setattr__(settings, "state_home", str(tmp_path))
    reset_supply_store_for_tests()
    yield tmp_path
    reset_supply_store_for_tests()


def _endpoints(tmp_path, *, profile_path="/profile", like_path="/like", fields=("likes",)):
    def ep(path, method, body, response_fields):
        return {
            "estado": "capturado",
            "host": "https://gw.example.test",
            "method": method,
            "path": path,
            "headers": {},
            "body": body,
            "response_fields": response_fields,
        }

    data = {
        "version": 1,
        "endpoints": {
            "refresh": {
                "estado": "capturado",
                "host": "https://gw.example.test",
                "method": "POST",
                "path": "/refresh",
                "headers": {},
                "body": {"refresh_token": "{refresh_token}"},
                "response_fields": ["access_token"],
            },
            "like": ep(like_path, "POST", {"uid": "{target_uid}"}, ["transaction_id"]),
            "profile": ep(profile_path, "GET", {"uid": "{uid}"}, list(fields)),
        },
    }
    path = tmp_path / "garena.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _counter(tmp_path, handler, **kwargs):
    from app.guests.garena import GarenaClient

    endpoints = _endpoints(tmp_path, **kwargs)
    client = GarenaClient(
        endpoints_path=endpoints, transport=httpx.MockTransport(handler)
    )
    return counter.IndependentCounter(client=client, endpoints_path=endpoints)


class TestIndependentCounter:
    def test_lee_por_el_perfil_y_no_cachea(self, tmp_path):
        calls = []
        values = iter([100, 101])

        def handler(request):
            calls.append(str(request.url))
            return httpx.Response(200, json={"likes": next(values)})

        reader = _counter(tmp_path, handler)
        first = reader.read("123", "BR", now=NOW)
        second = reader.read("123", "BR", now=NOW)
        assert (first.likes, second.likes) == (100, 101)
        assert len(calls) == 2  # dos lecturas, dos peticiones: sin cache
        assert first.route == "profile"

    def test_rechaza_la_misma_ruta_que_el_despacho(self, tmp_path):
        reader = _counter(
            tmp_path, lambda request: httpx.Response(200, json={"likes": 1}),
            profile_path="/like",
        )
        with pytest.raises(counter.NotIndependentRoute):
            reader.read("123", "BR", now=NOW)

    def test_rechaza_perfil_pendiente(self, tmp_path):
        endpoints = _endpoints(tmp_path)
        data = yaml.safe_load(endpoints.read_text())
        data["endpoints"]["profile"] = {"estado": "pendiente"}
        endpoints.write_text(yaml.safe_dump(data), encoding="utf-8")
        from app.guests.garena import GarenaClient

        reader = counter.IndependentCounter(
            client=GarenaClient(endpoints_path=endpoints),
            endpoints_path=endpoints,
        )
        with pytest.raises(counter.CounterUnavailable):
            reader.read("123", "BR", now=NOW)

    def test_rechaza_valor_no_entero(self, tmp_path):
        reader = _counter(
            tmp_path, lambda request: httpx.Response(200, json={"likes": "100"})
        )
        with pytest.raises(counter.CounterUnavailable):
            reader.read("123", "BR", now=NOW)

    def test_rechaza_campo_no_declarado(self, tmp_path):
        reader = _counter(
            tmp_path,
            lambda request: httpx.Response(200, json={"likes": 100}),
            fields=("ok",),
        )
        with pytest.raises(counter.CounterUnavailable):
            reader.read("123", "BR", now=NOW)


class _SeqCounter:
    def __init__(self, values):
        self.values = list(values)
        self.calls = 0

    def read(self, uid, region, *, now=None):
        value = self.values[min(self.calls, len(self.values) - 1)]
        self.calls += 1
        return CounterReading(uid=str(uid), region=str(region), likes=value, at="")


class _FakeWorker:
    def __init__(self, status="enviado"):
        self.status = status

    def dispatch(self, **kwargs):
        return DispatchOutcome(self.status)


def _registration():
    from app.supply.store import get_supply_store

    for row in get_supply_store().list_registrations():
        if row["id"] == canary.CANARY_PROVIDER_ID:
            return row
    return None


class TestCanary:
    def test_canario_verde_registra_tolerado_sin_encender_cobro(self, state_home, set_setting):
        set_setting("payments_enabled", True)
        set_setting("payments_paypal_base_url", "https://paypal.me/griid")
        result = canary.run_canary(
            counter=_SeqCounter([100, 101]),
            uid="555000111",
            region="BR",
            worker=_FakeWorker("enviado"),
            now=NOW,
            wait=lambda seconds: None,
        )
        assert result.green is True
        assert result.delta == 1
        row = _registration()
        assert row["authorization"] == "tolerated"
        assert row["contract_ref"] == ""
        assert row["canary_green_at"]
        assert row["evidence_ref"].startswith("canary:green:")
        assert canary.canary_green(now=NOW) is True
        # tolerated no enciende el cobro
        assert plans.checkout_enabled() is False

    def test_canario_rojo_apaga_el_cobro_aunque_haya_contrato(self, state_home, set_setting):
        provider_authorization.register(
            "proveedor-contratado",
            kind="provider",
            authorization="contracted",
            contract_ref="C-2026-1",
            evidence_ref="doc://contrato",
            canary_green_at=NOW,
        )
        set_setting("payments_enabled", True)
        set_setting("payments_paypal_base_url", "https://paypal.me/griid")
        # Contrato + canario verde: el cobro se enciende.
        canary.run_canary(
            counter=_SeqCounter([100, 101]),
            uid="555000111",
            region="BR",
            worker=_FakeWorker("enviado"),
            now=NOW,
            wait=lambda seconds: None,
        )
        assert plans.checkout_enabled() is True

        # El siguiente canario no ve delta: el cobro se apaga aunque el
        # contrato siga vigente.
        result = canary.run_canary(
            counter=_SeqCounter([100, 100]),
            uid="555000111",
            region="BR",
            worker=_FakeWorker("enviado"),
            now=NOW,
            wait=lambda seconds: None,
        )
        assert result.green is False
        assert result.detail == "sin_delta"
        assert canary.canary_green(now=NOW) is False
        assert plans.checkout_enabled() is False

    def test_canario_sin_uid_no_inventa(self, state_home):
        result = canary.run_canary(
            counter=_SeqCounter([1]), uid="", region="BR", worker=_FakeWorker(), now=NOW
        )
        assert result.green is False
        assert result.detail == "sin_uid_canario"
        assert canary.canary_green(now=NOW) is False

    def test_dispatch_fallido_es_canario_rojo(self, state_home):
        result = canary.run_canary(
            counter=_SeqCounter([100, 101]),
            uid="555000111",
            region="BR",
            worker=_FakeWorker("sin_guests"),
            now=NOW,
            wait=lambda seconds: None,
        )
        assert result.green is False
        assert result.detail == "dispatch:sin_guests"

    def test_un_canario_viejo_deja_de_valer(self, state_home):
        canary.run_canary(
            counter=_SeqCounter([100, 101]),
            uid="555000111",
            region="BR",
            worker=_FakeWorker("enviado"),
            now=NOW,
            wait=lambda seconds: None,
        )
        assert canary.canary_green(now=NOW + dt.timedelta(hours=25)) is False


class TestDeliveryCounterContract:
    def test_delivered_likes_es_none_sin_confirmacion(self, session):
        from app.delivery_counter import delivered_likes
        from app.db import LikeRequest

        request = LikeRequest(
            uid="123456789",
            region="BR",
            status="no_confirmado",
            provider="guest_pool",
            source="public_portal",
        )
        session.add(request)
        session.commit()
        assert delivered_likes(session, request_id=request.id) is None


class TestAdapterGate:
    def test_sin_canario_verde_no_despacha(self, state_home, tmp_path, monkeypatch):
        import base64

        from app.guests import adapter, crypto, store
        from app.guests.garena import GarenaClient

        monkeypatch.setenv("GUEST_TOKEN_KEY", base64.b64encode(b"k" * 32).decode())
        endpoints = _endpoints(tmp_path)
        db = tmp_path / "guests.db"
        conn = store.connect(db, create=True)
        store.ensure_schema(conn)
        access, version = crypto.encrypt("A")
        refresh, _ = crypto.encrypt("R", version=version)
        store.insert_guest(
            conn,
            store.GuestRow(
                uid="100000001",
                region="BR",
                access_token_cifrado=access,
                refresh_token_cifrado=refresh,
                key_version=version,
                creado_en="2026-04-01T00:00:00+00:00",
                state="libre",
                last_used_at="2026-04-30T00:00:00+00:00",
            ),
        )
        conn.close()
        guard = adapter.GuestPoolAdapter(
            client=GarenaClient(endpoints_path=endpoints),
            db_path=db,
            endpoints_path=endpoints,
        )
        allowed, reason = guard.dispatch_allowed()
        assert allowed is False
        assert reason == "canario_rojo"
