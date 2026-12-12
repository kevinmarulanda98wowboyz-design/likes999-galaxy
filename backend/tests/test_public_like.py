"""Contrato del envío público: Turnstile del visitante y sesión del servidor."""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import api_public_like
from app.db import init_db
from app.main import app
from app.wire.adapters.likesffx import SITEKEY

TOKEN = "turnstile-token-de-prueba-123456"


class FakeEntry:
    def __init__(self, *, adapter: object | None = object(), missing: tuple[str, ...] = ()):
        self.adapter = adapter
        self.missing = missing


class FakeRegistry:
    def __init__(self, *, result: dict | None = None, entry: FakeEntry | None = None):
        self.result = result or {
            "status": "ok",
            "measured": 3,
            "reported": 3,
            "operation_id": "op-public-1",
        }
        self.entry = entry or FakeEntry()
        self.calls: list[dict] = []

    def get(self, name: str):
        return self.entry

    def route(self, uid: str, region: str, **kwargs):
        self.calls.append({"uid": uid, "region": region, **kwargs})
        return self.result


@pytest.fixture()
def client(temp_db):
    init_db()
    with TestClient(app) as c:
        yield c


def _install(monkeypatch, registry: FakeRegistry) -> None:
    monkeypatch.setattr(
        api_public_like.TierRegistry,
        "from_env",
        classmethod(lambda cls, **kwargs: registry),
    )


def test_page_embeds_turnstile_and_opens_only_that_host(client):
    response = client.get("/recibir-like")
    assert response.status_code == 200
    assert SITEKEY in response.text
    assert "challenges.cloudflare.com/turnstile/v0/api.js" in response.text
    assert "Envio simulado" not in response.text
    assert "solo se confirma si el medidor observa" in response.text
    assert "13:00 de America/Sao_Paulo" in response.text
    assert "cuenta operadora" in response.text
    assert "día UTC" not in response.text
    csp = response.headers["Content-Security-Policy"]
    assert "https://challenges.cloudflare.com" in csp
    assert "default-src 'none'" in csp

    other = client.get("/consulta")
    assert other.status_code == 200
    assert "https://challenges.cloudflare.com" not in other.headers[
        "Content-Security-Policy"
    ]


def test_send_uses_client_token_and_marks_uid_for_the_day(client, monkeypatch):
    registry = FakeRegistry()
    _install(monkeypatch, registry)

    first = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert first.status_code == 200, first.text
    assert first.json()["ok"] is True
    assert first.json()["measured"] == 3
    assert TOKEN not in first.text
    assert registry.calls[0]["turnstile"] == TOKEN
    assert registry.calls[0]["mode"] == "probing"
    assert registry.calls[0]["surface"] == "likesffx"
    assert registry.calls[0]["quota_today"] == api_public_like._cycle_day()
    assert registry.calls[0]["dedup_day_fn"] is api_public_like._cycle_day

    second = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert second.status_code == 409
    assert second.json()["detail"]["error"] == "duplicado_hoy"
    assert len(registry.calls) == 1


def test_missing_operator_credentials_is_a_closed_door(client, monkeypatch):
    registry = FakeRegistry(
        entry=FakeEntry(adapter=None, missing=("LIKESFFX_REFRESH_TOKEN",))
    )
    _install(monkeypatch, registry)

    response = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["error"] == "sin_adaptador"
    assert detail["missing"] == ["LIKESFFX_REFRESH_TOKEN"]
    assert registry.calls == []


def test_gate_refusal_is_reported_not_faked(client, monkeypatch):
    registry = FakeRegistry(
        result={
            "status": "bloqueado_por_puerta",
            "error_code": "sin_auth",
            "attempts": [],
        }
    )
    _install(monkeypatch, registry)

    response = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert response.status_code == 503
    assert response.json()["detail"]["error"] == "sin_auth"


@pytest.mark.parametrize(
    "payload",
    [
        {"uid": "abc", "region": "US", "turnstile_token": TOKEN},
        {"uid": "123456789", "region": "ZZ", "turnstile_token": TOKEN},
        {"uid": "123456789", "region": "US", "turnstile_token": "corto"},
    ],
)
def test_invalid_input_is_rejected_before_any_send(client, monkeypatch, payload):
    registry = FakeRegistry()
    _install(monkeypatch, registry)

    response = client.post("/api/v1/public/like", json=payload)
    assert response.status_code in (400, 422)
    assert registry.calls == []


def test_cycle_resets_at_13_brt_not_utc_midnight():
    before = dt.datetime(2026, 12, 13, 12, 59, tzinfo=api_public_like.BRT)
    after = dt.datetime(2026, 12, 13, 13, 0, tzinfo=api_public_like.BRT)

    assert api_public_like._cycle_day(before) == "2026-12-12"
    assert api_public_like._cycle_day(after) == "2026-12-13"
    assert api_public_like._cycle_start_epoch(before) == int(
        dt.datetime(2026, 12, 12, 13, 0, tzinfo=api_public_like.BRT).timestamp()
    )
    assert api_public_like._seconds_to_cycle_reset(before) == 60
    assert api_public_like._seconds_to_cycle_reset(after) == 86_400
