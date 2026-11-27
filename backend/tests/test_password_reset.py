"""Pruebas reales del flujo de recuperación por correo.

No hay SMTP externo: la suite inyecta una función de entrega que captura el
código. El resto del camino es real: SQLite, HMAC, intentos, expiración, token,
hash PBKDF2 y endpoints FastAPI. Esto no sustituye una prueba de entrega real,
que exige credenciales del proveedor y queda bloqueada sin ellas.
"""

from __future__ import annotations

import datetime as dt

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app import mailer, password_reset
from app.config import settings
from app.db import PasswordResetChallenge
from app.main import app


@pytest.fixture()
def client(temp_db):
    object.__setattr__(settings, "email_provider", "smtp")
    object.__setattr__(settings, "email_from", "GRIID <no-reply@example.com>")
    object.__setattr__(settings, "smtp_host", "127.0.0.1")
    object.__setattr__(settings, "smtp_port", 2525)
    object.__setattr__(settings, "smtp_security", "starttls")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def outbox(monkeypatch):
    sent: list[dict] = []

    def deliver(*, to: str, code: str, ttl_minutes: int) -> None:
        sent.append({"to": to, "code": code, "ttl_minutes": ttl_minutes})

    monkeypatch.setattr(password_reset, "_send_code", deliver)
    return sent


def _register(client: TestClient, email: str = "reset@example.com") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-vieja-123", "display_name": "Reset"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _request(client: TestClient, email: str = "reset@example.com"):
    return client.post("/api/v2/auth/password-reset/request", json={"email": email})


def _verify(client: TestClient, code: str, email: str = "reset@example.com"):
    return client.post(
        "/api/v2/auth/password-reset/verify", json={"email": email, "code": code}
    )


def _challenge(session) -> PasswordResetChallenge:
    session.expire_all()
    return session.scalar(
        select(PasswordResetChallenge).order_by(PasswordResetChallenge.id.desc())
    )


def test_request_existing_and_unknown_are_indistinguishable(client, outbox, session):
    _register(client)
    existing = _request(client)
    unknown = _request(client, "nadie@example.com")

    assert existing.status_code == 202, existing.text
    assert unknown.status_code == 202, unknown.text
    assert existing.json() == unknown.json()
    assert len(outbox) == 1
    assert outbox[0]["to"] == "reset@example.com"
    assert len(outbox[0]["code"]) == 6
    challenge = _challenge(session)
    assert challenge is not None
    assert challenge.code_hash != outbox[0]["code"]
    assert outbox[0]["code"] not in challenge.code_hash


def test_request_fails_closed_without_email_provider(client, outbox):
    object.__setattr__(settings, "email_provider", "")
    response = _request(client)
    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "recuperacion_no_disponible"
    assert outbox == []


def test_email_delivery_failure_does_not_leak_or_500(client, monkeypatch):
    _register(client)

    def fail(**kwargs):
        raise RuntimeError("SMTP caído")

    monkeypatch.setattr(password_reset, "_send_code", fail)
    response = _request(client)
    assert response.status_code == 202, response.text
    assert response.json()["ok"] is True


def test_correct_code_resets_password_and_invalidates_old(client, outbox, session):
    _register(client)
    assert _request(client).status_code == 202
    code = outbox[-1]["code"]

    verified = _verify(client, code)
    assert verified.status_code == 200, verified.text
    token = verified.json()["token"]
    challenge = _challenge(session)
    assert challenge.token_hash
    assert challenge.token_hash != token
    assert token not in challenge.token_hash

    changed = client.post(
        "/api/v2/auth/password-reset/confirm",
        json={"token": token, "new_password": "clave-nueva-456"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["ok"] is True
    assert _challenge(session).consumed_at is not None

    client.cookies.clear()
    old = client.post(
        "/api/v2/auth/login",
        json={"email": "reset@example.com", "password": "clave-vieja-123"},
    )
    assert old.status_code == 401
    new = client.post(
        "/api/v2/auth/login",
        json={"email": "reset@example.com", "password": "clave-nueva-456"},
    )
    assert new.status_code == 200, new.text


def test_wrong_code_counts_attempts_and_locks(client, outbox, session):
    _register(client)
    assert _request(client).status_code == 202
    code = outbox[-1]["code"]
    wrong = "000000" if code != "000000" else "111111"

    for _ in range(5):
        assert _verify(client, wrong).status_code == 400
    assert _challenge(session).attempts == 5
    assert _challenge(session).consumed_at is not None
    assert _verify(client, code).status_code == 400


def test_expired_code_is_rejected_and_consumed(client, outbox, session):
    _register(client)
    assert _request(client).status_code == 202
    challenge = _challenge(session)
    challenge.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
    session.commit()
    response = _verify(client, outbox[-1]["code"])
    assert response.status_code == 400
    assert _challenge(session).consumed_at is not None


def test_code_cannot_be_reused_after_verification(client, outbox):
    _register(client)
    assert _request(client).status_code == 202
    code = outbox[-1]["code"]
    assert _verify(client, code).status_code == 200
    assert _verify(client, code).status_code == 400


def test_token_invalid_expired_and_consumed(client, outbox, session):
    _register(client)
    assert _request(client).status_code == 202
    token = _verify(client, outbox[-1]["code"]).json()["token"]

    invalid = client.post(
        "/api/v2/auth/password-reset/confirm",
        json={"token": "token-inventado", "new_password": "clave-nueva-456"},
    )
    assert invalid.status_code == 400

    challenge = _challenge(session)
    challenge.token_expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
    session.commit()
    expired = client.post(
        "/api/v2/auth/password-reset/confirm",
        json={"token": token, "new_password": "clave-nueva-456"},
    )
    assert expired.status_code == 400

    # Un token nuevo y consumido tampoco se puede repetir.
    assert _request(client).status_code == 202
    fresh = _verify(client, outbox[-1]["code"]).json()["token"]
    first = client.post(
        "/api/v2/auth/password-reset/confirm",
        json={"token": fresh, "new_password": "clave-nueva-789"},
    )
    assert first.status_code == 200
    second = client.post(
        "/api/v2/auth/password-reset/confirm",
        json={"token": fresh, "new_password": "clave-nueva-000"},
    )
    assert second.status_code == 400


def test_password_policy_is_enforced_without_consuming_token(client, outbox):
    _register(client)
    assert _request(client).status_code == 202
    token = _verify(client, outbox[-1]["code"]).json()["token"]
    short = client.post(
        "/api/v2/auth/password-reset/confirm",
        json={"token": token, "new_password": "corta"},
    )
    assert short.status_code == 400
    ok = client.post(
        "/api/v2/auth/password-reset/confirm",
        json={"token": token, "new_password": "clave-nueva-456"},
    )
    assert ok.status_code == 200


def test_request_cooldown_and_hourly_cap(client, outbox, session):
    _register(client)
    object.__setattr__(settings, "password_reset_request_cooldown_seconds", 60)
    assert _request(client).status_code == 202
    assert _request(client).status_code == 202
    assert len(outbox) == 1

    object.__setattr__(settings, "password_reset_request_cooldown_seconds", 0)
    object.__setattr__(settings, "password_reset_requests_per_hour", 1)
    assert _request(client).status_code == 202
    assert len(outbox) == 1
    assert session.scalar(select(PasswordResetChallenge)) is not None


def test_mailer_fails_closed_without_provider():
    object.__setattr__(settings, "email_provider", "")
    with pytest.raises(mailer.EmailNotConfigured):
        mailer.send_email(to="persona@example.com", subject="Prueba", text="No debe salir")


def test_canonical_v1_alias_reaches_recovery(client):
    response = client.post(
        "/api/v1/v2/auth/password-reset/request",
        json={"email": "persona@example.com"},
    )
    assert response.status_code == 202


def test_invalid_email_and_unknown_never_reveal_account(client, outbox):
    response = _request(client, "no-es-un-correo")
    assert response.status_code == 202
    assert response.json()["message"].startswith("Si el correo")
    assert outbox == []


def test_reset_does_not_reveal_user_in_response(client, outbox):
    _register(client)
    assert _request(client).status_code == 202
    verified = _verify(client, outbox[-1]["code"])
    assert "user_id" not in verified.json()
    assert "email" not in verified.json()
