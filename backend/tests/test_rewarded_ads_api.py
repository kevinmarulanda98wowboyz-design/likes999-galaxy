"""FASE 14: callbacks de video recompensado y sus garantías de dinero.

La regla que fijan estas pruebas es simple: el navegador no puede acreditar
monedas. Solo un callback firmado por el proveedor, fresco y de un solo uso,
puede tocar el ledger existente.
"""

from __future__ import annotations

import base64
import dataclasses
import datetime as dt
from urllib.parse import quote

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import ad_rewards
from app.config import settings
from app.db import AdClaim, User
from app.main import app

SECRET = "fase14-adsterra-secret-not-real"
TX = "0123456789abcdef0123456789abcdef"


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _restore_ad_settings():
    keys = (
        "rewarded_ads_enabled",
        "rewarded_ads_provider",
        "gam_ssv_public_key_pem",
        "gam_ssv_key_id",
        "gam_ssv_max_age_seconds",
        "adsterra_reward_secret",
        "adsterra_reward_max_age_seconds",
        "ad_min_watch_seconds",
        "ad_reward_credits",
        "ad_max_per_day",
    )
    saved = {key: getattr(settings, key) for key in keys}
    yield
    for key, value in saved.items():
        object.__setattr__(settings, key, value)


@pytest.fixture()
def keypair():
    private = ec.generate_private_key(ec.SECP256R1())
    public = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private, public.decode("utf-8")


def _register(client: TestClient, email: str = "rewarded-api@example.com") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": "Anuncio"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _configure_gam(keypair, *, provider: str = "gam") -> None:
    _, public = keypair
    object.__setattr__(settings, "rewarded_ads_enabled", True)
    object.__setattr__(settings, "rewarded_ads_provider", provider)
    object.__setattr__(settings, "gam_ssv_public_key_pem", public)
    object.__setattr__(settings, "gam_ssv_key_id", "test-key-1")
    object.__setattr__(settings, "gam_ssv_max_age_seconds", 300)
    object.__setattr__(settings, "ad_min_watch_seconds", 0)


def _gam_query(user_id: int, token: str, *, now_ms: int | None = None) -> str:
    moment = now_ms or int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    return (
        "ad_network=5450213213286189855"
        "&ad_unit=/1234567/rewarded"
        f"&custom_data={quote(token, safe='')}"
        "&reward_amount=1"
        "&reward_item=reward"
        f"&timestamp={moment}"
        f"&transaction_id={TX}"
        f"&user_id={int(user_id)}"
    )


def _signed(content: str, private, *, key_id: str = "test-key-1") -> str:
    signature = private.sign(content.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    encoded = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    return f"{content}&signature={encoded}&key_id={key_id}"


def test_the_provider_is_off_and_issues_no_session_by_default(client):
    registered = _register(client)
    availability = client.get("/api/v2/ads/rewarded/availability")
    assert availability.status_code == 200
    assert availability.json()["configured"] is False
    assert availability.json()["provider"] == "none"

    session_response = client.post(
        "/api/v2/ads/rewarded/session",
        headers={"X-CSRF-Token": registered["csrf"]},
    )
    assert session_response.status_code == 503
    assert session_response.json()["detail"]["code"] == "proveedor_no_configurado"


def test_wallet_reports_the_native_flow_ready_only_when_gam_is_configured(
    client, keypair
):
    _register(client)
    assert client.get("/api/v2/wallet").json()["ads"]["provider_flow_ready"] is False
    _configure_gam(keypair)
    wallet = client.get("/api/v2/wallet").json()
    assert wallet["ads"]["provider_configured"] is True
    assert wallet["ads"]["provider_flow_ready"] is True


def test_an_event_signed_with_another_key_id_is_rejected(client, keypair):
    _configure_gam(keypair)
    registered = _register(client)
    issued = client.post(
        "/api/v2/ads/rewarded/session",
        headers={"X-CSRF-Token": registered["csrf"]},
    )
    assert issued.status_code == 200, issued.text
    signed = _signed(
        _gam_query(int(registered["user"]["id"]), issued.json()["token"]),
        keypair[0],
        key_id="otra-clave",
    )
    response = client.get(f"/api/v2/ads/rewarded/ssv?{signed}")
    assert response.status_code == 401


def test_a_valid_gam_callback_credits_once_and_is_visible_in_history(
    client, keypair, session
):
    _configure_gam(keypair)
    registered = _register(client)
    issued = client.post(
        "/api/v2/ads/rewarded/session",
        headers={"X-CSRF-Token": registered["csrf"]},
    )
    assert issued.status_code == 200, issued.text
    token = issued.json()["token"]
    assert issued.json()["provider"] == "gam"

    user_id = int(registered["user"]["id"])
    signed = _signed(_gam_query(user_id, token), keypair[0])
    callback = client.get(f"/api/v2/ads/rewarded/ssv?{signed}")
    assert callback.status_code == 200, callback.text
    assert callback.json()["status"] == "confirmed"
    assert callback.json()["credits"] == 15
    assert callback.json()["balance"] == 35
    assert session.scalar(select(func.count()).select_from(AdClaim)) == 1

    status_response = client.get(
        "/api/v2/ads/rewarded/status",
        params={"transaction_id": TX, "provider": "gam"},
    )
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "confirmed"

    history = client.get("/api/v2/ads/rewarded/history")
    assert history.status_code == 200
    assert history.json()["items"][0]["credits"] == 15
    assert history.json()["items"][0]["provider"] == "gam"


def test_a_replayed_gam_callback_returns_duplicate_and_never_pays_twice(
    client, keypair, session
):
    _configure_gam(keypair)
    registered = _register(client)
    token = client.post(
        "/api/v2/ads/rewarded/session",
        headers={"X-CSRF-Token": registered["csrf"]},
    ).json()["token"]
    user_id = int(registered["user"]["id"])
    signed = _signed(_gam_query(user_id, token), keypair[0])
    assert client.get(f"/api/v2/ads/rewarded/ssv?{signed}").status_code == 200
    replay = client.get(f"/api/v2/ads/rewarded/ssv?{signed}")
    assert replay.status_code == 409
    assert replay.json()["detail"]["code"] == "ssv_duplicado"
    assert session.scalar(select(func.count()).select_from(AdClaim)) == 1
    credited_user = session.get(User, user_id)
    assert credited_user.credits_balance == 35


def test_a_tampered_gam_callback_is_rejected(client, keypair):
    _configure_gam(keypair)
    registered = _register(client)
    token = client.post(
        "/api/v2/ads/rewarded/session",
        headers={"X-CSRF-Token": registered["csrf"]},
    ).json()["token"]
    user_id = int(registered["user"]["id"])
    signed = _signed(_gam_query(user_id, token), keypair[0]).replace(
        "reward_amount=1", "reward_amount=999"
    )
    response = client.get(f"/api/v2/ads/rewarded/ssv?{signed}")
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "ssv_firma_invalida"


def test_a_signed_hmac_event_credits_once_and_replay_is_rejected(client, session):
    object.__setattr__(settings, "rewarded_ads_enabled", True)
    object.__setattr__(settings, "rewarded_ads_provider", "adsterra")
    object.__setattr__(settings, "adsterra_reward_secret", SECRET)
    object.__setattr__(settings, "adsterra_reward_max_age_seconds", 300)
    object.__setattr__(settings, "ad_min_watch_seconds", 0)
    registered = _register(client)
    user_id = int(registered["user"]["id"])
    event = ad_rewards.AdCompletionEvent(
        provider="adsterra",
        event_id="evt_fase14_0123456789",
        user_id=user_id,
        unit_id="unit-1",
        completed_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=2),
        signature="",
    )
    event = dataclasses.replace(
        event, signature=ad_rewards.expected_signature(event, SECRET)
    )
    payload = {
        "provider": event.provider,
        "event_id": event.event_id,
        "user_id": event.user_id,
        "unit_id": event.unit_id,
        "completed_at": event.completed_at.isoformat(),
        "signature": event.signature,
    }
    first = client.post("/api/v2/ads/rewarded/callback", json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "confirmed"
    replay = client.post("/api/v2/ads/rewarded/callback", json=payload)
    assert replay.status_code == 409
    assert replay.json()["detail"]["code"] == "evento_ya_usado"
    assert session.scalar(select(func.count()).select_from(AdClaim)) == 1


def test_a_browser_without_a_provider_cannot_claim_an_ad(client):
    _register(client)
    response = client.post("/api/v2/ads/rewarded/callback", json={
        "provider": "adsterra",
        "event_id": "evt_forged_00000000",
        "user_id": 1,
        "unit_id": "unit",
        "completed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "signature": "0" * 64,
    })
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "proveedor_no_configurado"
