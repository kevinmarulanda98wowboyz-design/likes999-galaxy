"""T-49 — cadena de despacho por capas (external, pool) y su estado en la UI."""

from __future__ import annotations

import datetime as dt

import pytest

from app.guests import chain
from app.providers.external_likes import ExternalLikesProvider, ExternalResult

NOW = dt.datetime(2026, 5, 1, 12, 0, tzinfo=dt.timezone.utc)


class _FakeExternal:
    def __init__(self, status="aceptado", motivo="", provider_id="ext-1"):
        self.status = status
        self.motivo = motivo
        self.provider_id = provider_id
        self.calls = 0
        self._configured = status != "cerrado" or motivo != "sin_clave"

    def configured(self):
        return self._configured

    def closed_reason(self):
        return "" if self._configured else "sin_clave"

    def dispatch(self, *, order_id, uid, region, amount, now=None):
        self.calls += 1
        return ExternalResult(self.status, motivo=self.motivo, provider_id=self.provider_id)

    def quota_status(self, now=None):
        return {"limite": 10, "usado": 0, "restante": 10}


class _PoolResult:
    def __init__(self, status="aceptado", entregados=30, detail=""):
        self.status = status
        self.entregados = entregados
        self.detail = detail
        self.transaction_id = "pool-tx"


def _pool(result=None, calls=None):
    def call(*, amount):
        if calls is not None:
            calls.append(amount)
        return result or _PoolResult(entregados=amount)

    return call


@pytest.fixture(autouse=True)
def _default_chain(monkeypatch):
    monkeypatch.setenv(chain.CHAIN_ENV, "pool")


class TestParse:
    def test_the_default_is_pool(self):
        assert chain.parse_chain("") == ("pool",)
        assert chain.parse_chain(None) == ("pool",)

    def test_unknown_layers_are_dropped_and_pool_is_always_present(self):
        assert chain.parse_chain("basura") == ("pool",)
        assert chain.parse_chain("external") == ("external", "pool")
        assert chain.parse_chain("pool,external") == ("pool", "external")


class TestDeliver:
    def test_without_a_key_the_chain_reduces_to_pool(self, monkeypatch):
        monkeypatch.setenv(chain.CHAIN_ENV, "external,pool")
        external = _FakeExternal(status="cerrado", motivo="sin_clave")
        calls = []
        result = chain.deliver(
            order_id="o1", uid="123456789", region="BR", amount=30,
            external=external, pool=_pool(calls=calls),
        )
        assert external.calls == 0
        assert calls == [30]
        assert result.status == "aceptado"
        assert result.confirmed is False

    def test_a_closed_quota_falls_through_to_the_pool(self, monkeypatch):
        monkeypatch.setenv(chain.CHAIN_ENV, "external,pool")
        external = _FakeExternal(status="cerrado", motivo="cuota_dia")
        result = chain.deliver(
            order_id="o1", uid="123456789", region="BR", amount=30,
            external=external, pool=_pool(),
        )
        assert external.calls == 1
        assert result.status == "aceptado"
        assert result.por_capa["external"]["motivo"] == "cuota_dia"
        assert result.confirmed is False

    def test_an_accepted_external_request_is_not_a_confirmation(self, monkeypatch):
        monkeypatch.setenv(chain.CHAIN_ENV, "external,pool")
        external = _FakeExternal(status="aceptado", provider_id="ext-42")
        calls = []
        result = chain.deliver(
            order_id="o1", uid="123456789", region="BR", amount=30,
            external=external, pool=_pool(calls=calls),
        )
        assert calls == []
        assert result.status == "aceptado"
        assert result.transaction_id == "ext-42"
        assert result.confirmed is False
        assert result.to_dict()["confirmed"] is False

    def test_an_uncertain_external_result_is_not_retried_in_the_pool(
        self, monkeypatch
    ):
        monkeypatch.setenv(chain.CHAIN_ENV, "external,pool")
        external = _FakeExternal(status="incierto", motivo="transporte")
        calls = []
        result = chain.deliver(
            order_id="o1", uid="123456789", region="BR", amount=30,
            external=external, pool=_pool(calls=calls),
        )
        assert calls == []
        assert result.status == "incierto"
        assert result.confirmed is False


class TestUi:
    def test_the_layers_paint_the_external_api_with_its_quota(self, monkeypatch):
        monkeypatch.setenv(chain.CHAIN_ENV, "external,pool")
        monkeypatch.setenv("GRIID_EXTERNAL_LIKES_URL", "https://api.test")
        monkeypatch.setenv("GRIID_EXTERNAL_LIKES_KEY", "k")
        monkeypatch.setenv("GRIID_EXTERNAL_LIKES_DAILY_QUOTA", "10")
        from app import shared_state

        monkeypatch.setattr(shared_state, "peek", lambda *args, **kwargs: 0)
        layers = chain.layers(now=NOW)
        assert layers[0]["capa"] == 1
        assert layers[0]["nombre"] == "API externa"
        assert layers[0]["estado"] == "activa"
        assert layers[0]["cuota"]["restante"] == 10
        assert layers[1]["nombre"] == "Pool de invitados"

    def test_boost_publishes_the_chain_in_its_state(self, monkeypatch):
        from app import boost

        monkeypatch.setenv(chain.CHAIN_ENV, "pool")
        monkeypatch.delenv("GRIID_EXTERNAL_LIKES_KEY", raising=False)
        state = boost._delivery_chain()
        assert [layer["capa"] for layer in state] == [1, 2]
        # Con la cadena por defecto la capa externa ni se declara: "inactiva".
        assert state[0]["estado"] == "inactiva"
        assert state[0]["motivo"] == "no_en_cadena"

    def test_a_declared_external_layer_without_a_key_is_cerrada(self, monkeypatch):
        monkeypatch.setenv(chain.CHAIN_ENV, "external,pool")
        monkeypatch.delenv("GRIID_EXTERNAL_LIKES_KEY", raising=False)
        layers = chain.layers(now=NOW)
        assert layers[0]["estado"] == "cerrada"
        assert layers[0]["motivo"] == "sin_clave"
