"""T-44 — API externa como primera capa: gate cerrado por defecto, nunca confirma."""

from __future__ import annotations

import datetime as dt

import httpx
import pytest

from app.providers.external_likes import ExternalLikesProvider

NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)


def _quota(allow: bool):
    calls = []

    def check(bucket, limit, *, now=None):
        calls.append((bucket, limit))
        return (allow, 0 if allow else 3600)

    check.calls = calls
    return check


def _quota_seq(answers):
    pending = list(answers)

    def check(bucket, limit, *, now=None):
        return (pending.pop(0) if pending else False, 0)

    return check


def _provider(handler=None, **kwargs):
    transport = httpx.MockTransport(handler) if handler else None
    return ExternalLikesProvider(
        base_url=kwargs.pop("base_url", "https://api.externa.test"),
        api_key=kwargs.pop("api_key", "clave"),
        daily_quota=kwargs.pop("daily_quota", 10),
        transport=transport,
        quota=kwargs.pop("quota", _quota(True)),
        **kwargs,
    )


def _dispatch(provider):
    return provider.dispatch(
        order_id="o1", uid="7340922937", region="BR", amount=1, now=NOW
    )


def test_without_a_key_the_gate_is_closed():
    provider = _provider(api_key="")
    assert provider.configured() is False
    assert provider.closed_reason() == "sin_clave"
    assert _dispatch(provider).status == "cerrado"


def test_a_non_https_url_keeps_the_gate_closed():
    provider = _provider(base_url="http://api.externa.test")
    assert provider.closed_reason() == "url_no_https"


def test_an_exhausted_daily_quota_closes_the_gate():
    provider = _provider(quota=_quota(False))
    result = _dispatch(provider)
    assert result.status == "cerrado"
    assert result.motivo == "cuota_dia"


def test_an_exhausted_per_uid_quota_closes_the_gate():
    provider = _provider(uid_quota=1, quota=_quota_seq([True, False]))
    result = _dispatch(provider)
    assert result.motivo == "cuota_uid"


def test_a_2xx_is_accepted_but_never_confirmed():
    def handler(request):
        return httpx.Response(200, json={"transaction_id": "ext-123"})

    result = _dispatch(_provider(handler))
    assert result.status == "aceptado"
    assert result.provider_id == "ext-123"
    assert result.confirmed is False
    assert result.to_dict()["confirmed"] is False
    assert result.status != "confirmado"


def test_a_2xx_without_an_id_has_no_evidence():
    result = _dispatch(_provider(lambda request: httpx.Response(200, json={"ok": True})))
    assert result.status == "aceptado"
    assert result.provider_id == ""
    assert result.has_evidence is False


def test_a_401_from_the_external_api_does_not_touch_the_pool(tmp_path, monkeypatch):
    monkeypatch.setenv("LIKES999_GUESTS_DB", str(tmp_path / "guests.db"))
    result = _dispatch(_provider(lambda request: httpx.Response(401, json={})))
    assert result.status == "rechazado"
    assert result.motivo == "credenciales_api"
    assert not (tmp_path / "guests.db").exists()


def test_a_5xx_is_unknown_and_a_429_is_a_provider_limit():
    server = _dispatch(_provider(lambda request: httpx.Response(503)))
    assert server.status == "incierto"
    limit = _dispatch(_provider(lambda request: httpx.Response(429)))
    assert limit.motivo == "limite_proveedor"


def test_the_request_carries_the_bearer_key_and_the_order():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = request.content
        return httpx.Response(200, json={"id": "x"})

    _dispatch(_provider(handler))
    assert seen["auth"] == "Bearer clave"
    assert b"7340922937" in seen["body"]
