"""Contrato del envío público: Turnstile del visitante y sesión del servidor."""

from __future__ import annotations

import datetime as dt
import json

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import api_public_like
from app.db import init_db
from app.main import app
from app.wire.adapters.likesffx import SITEKEY
from app.wire.user_vault import STATUS_RELINK, UserCreds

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
        self.init_kwargs: dict = {}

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
    def from_env(cls, **kwargs):
        registry.init_kwargs = kwargs
        return registry

    monkeypatch.setattr(
        api_public_like.TierRegistry, "from_env", classmethod(from_env)
    )


@pytest.fixture()
def user_creds(tmp_path, monkeypatch):
    path = tmp_path / "user_creds.db"
    monkeypatch.setenv("LIKES999_USER_CREDS_DB", str(path))
    monkeypatch.setenv("LIKES999_USER_CREDS_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("LIKESFFX_SUPABASE_ANON_KEY", "anon-de-prueba")
    monkeypatch.setattr(
        api_public_like,
        "_google_redirect_state",
        lambda public: {"redirigible": True, "motivo": ""},
    )
    monkeypatch.setattr(
        api_public_like,
        "_mailer_state",
        lambda public: {
            "email_habilitado": True,
            "autoconfirm": False,
            "estado": "configurado_sin_verificar",
        },
    )
    yield path


def _register(client: TestClient, email: str = "likes@example.com") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": email,
            "password": "clave-segura-123",
            "display_name": "Likes",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _link(client: TestClient, account: dict, monkeypatch, refresh: str = "refresh-1") -> None:
    monkeypatch.setattr(
        api_public_like,
        "_password_grant",
        lambda *args, **kwargs: (200, {"refresh_token": refresh}),
    )
    response = client.post(
        "/api/v1/public/like/link",
        json={"email": "operador@example.com", "password": "secreto"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text


def test_page_embeds_turnstile_and_opens_only_that_host(client):
    response = client.get("/recibir-like")
    assert response.status_code == 200
    assert SITEKEY in response.text
    assert "challenges.cloudflare.com/turnstile/v0/api.js" in response.text
    assert "render=explicit" in response.text
    assert "onTurnstileLoad" in response.text
    assert '"error-callback": window.onTTError' in response.text
    assert "110200" in response.text
    assert "400020" in response.text
    assert 'id="captcha"' in response.text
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


def test_link_requires_session_and_csrf(client, user_creds):
    anonymous = client.post(
        "/api/v1/public/like/link",
        json={"email": "a@b.co", "password": "x"},
    )
    assert anonymous.status_code == 401

    account = _register(client)
    no_csrf = client.post(
        "/api/v1/public/like/link",
        json={"email": "a@b.co", "password": "x"},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["detail"]["code"] == "csrf"


def test_link_stores_only_the_encrypted_refresh(client, user_creds, monkeypatch):
    account = _register(client)
    _link(client, account, monkeypatch, refresh="refresh-secreto-123")

    creds = UserCreds()
    assert creds.get(account["user"]["id"], "likesffx") == "refresh-secreto-123"
    raw = user_creds.read_bytes()
    assert b"refresh-secreto-123" not in raw
    assert b"secreto" not in raw

    status = client.get("/api/v1/public/like/status")
    assert status.status_code == 200
    assert status.json()["vinculado"] is True
    assert status.json()["estado"] == "activo"


def test_link_rejects_invalid_credentials_without_storing(client, user_creds, monkeypatch):
    account = _register(client)
    monkeypatch.setattr(
        api_public_like,
        "_password_grant",
        lambda *args, **kwargs: (400, {"msg": "invalid"}),
    )
    response = client.post(
        "/api/v1/public/like/link",
        json={"email": "operador@example.com", "password": "mala"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error"] == "credencial_invalida"
    assert UserCreds().get(account["user"]["id"], "likesffx") is None


def test_status_requires_session(client, user_creds):
    assert client.get("/api/v1/public/like/status").status_code == 401


def test_linked_user_uses_own_refresh_and_quota(client, user_creds, monkeypatch):
    account = _register(client)
    _link(client, account, monkeypatch, refresh="refresh-usuario")
    registry = FakeRegistry()
    _install(monkeypatch, registry)

    response = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert response.status_code == 200, response.text
    assert response.json()["cuenta"] == "usuario"
    assert registry.init_kwargs["likesffx_refresh"] == "refresh-usuario"
    assert registry.init_kwargs["likesffx_account"] == f"user:{account['user']['id']}"
    assert callable(registry.init_kwargs["likesffx_refresh_sink"])

    sink = registry.init_kwargs["likesffx_refresh_sink"]
    sink("refresh-rotado")
    assert UserCreds().get(account["user"]["id"], "likesffx") == "refresh-rotado"


def test_unlinked_user_falls_back_to_operator(client, user_creds, monkeypatch):
    _register(client)
    registry = FakeRegistry()
    _install(monkeypatch, registry)

    response = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert response.status_code == 200, response.text
    assert response.json()["cuenta"] == "operador"
    assert "likesffx_refresh" not in registry.init_kwargs


def test_fallback_denegar_blocks_unlinked_and_anonymous(client, user_creds, monkeypatch):
    monkeypatch.setenv("LIKES999_PUBLIC_LIKE_FALLBACK", "denegar")
    _register(client)
    registry = FakeRegistry()
    _install(monkeypatch, registry)

    unlinked = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert unlinked.status_code == 503
    assert unlinked.json()["detail"]["error"] == "sin_cuenta_vinculada"

    client.cookies.clear()
    anonymous = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert anonymous.status_code == 401
    assert anonymous.json()["detail"]["error"] == "sin_sesion"
    assert registry.calls == []


def test_relink_required_blocks_the_send(client, user_creds, monkeypatch):
    account = _register(client)
    _link(client, account, monkeypatch)
    UserCreds().mark(account["user"]["id"], "likesffx", STATUS_RELINK)
    registry = FakeRegistry()
    _install(monkeypatch, registry)

    response = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["error"] == "relink_requerido"
    assert registry.calls == []


def test_link_refresh_stores_the_rotated_token(client, user_creds, monkeypatch):
    account = _register(client)
    calls: list[tuple[str, dict]] = []

    def grant(grant_type, body, anon, supabase_url):
        calls.append((grant_type, body))
        return 200, {"refresh_token": "refresh-rotado-123"}

    monkeypatch.setattr(api_public_like, "_auth_grant", grant)
    response = client.post(
        "/api/v1/public/like/link/refresh",
        json={"refresh_token": "refresh-entrante-123"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["rotado"] is True
    assert calls == [("refresh_token", {"refresh_token": "refresh-entrante-123"})]
    assert (
        UserCreds().get(account["user"]["id"], "likesffx") == "refresh-rotado-123"
    )


def test_link_refresh_accepts_short_opaque_token(client, user_creds, monkeypatch):
    account = _register(client)
    calls: list[tuple[str, dict]] = []

    def grant(grant_type, body, anon, supabase_url):
        calls.append((grant_type, body))
        return 200, {"refresh_token": "rotado123456"}

    monkeypatch.setattr(api_public_like, "_auth_grant", grant)
    response = client.post(
        "/api/v1/public/like/link/refresh",
        json={"refresh_token": "abc123def456"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert calls == [("refresh_token", {"refresh_token": "abc123def456"})]
    assert UserCreds().get(account["user"]["id"], "likesffx") == "rotado123456"


def test_link_refresh_extracts_token_from_local_storage_json(
    client, user_creds, monkeypatch
):
    account = _register(client)
    calls: list[tuple[str, dict]] = []

    def grant(grant_type, body, anon, supabase_url):
        calls.append((grant_type, body))
        return 200, {"refresh_token": "rotado123456"}

    monkeypatch.setattr(api_public_like, "_auth_grant", grant)
    stored = json.dumps(
        {
            "likesff_lang": "es",
            "sb-proyecto-auth-token": json.dumps(
                {"access_token": "no-se-usa", "refresh_token": "abc123def456"}
            ),
        }
    )
    response = client.post(
        "/api/v1/public/like/link/refresh",
        json={"refresh_token": stored},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert calls == [("refresh_token", {"refresh_token": "abc123def456"})]
    assert UserCreds().get(account["user"]["id"], "likesffx") == "rotado123456"


def test_link_refresh_rejects_invalid_token_without_storing(client, user_creds, monkeypatch):
    account = _register(client)
    monkeypatch.setattr(
        api_public_like, "_auth_grant", lambda *args, **kwargs: (400, {"error": "bad"})
    )
    response = client.post(
        "/api/v1/public/like/link/refresh",
        json={"refresh_token": "refresh-invalido-123"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error"] == "refresh_invalido"
    assert UserCreds().get(account["user"]["id"], "likesffx") is None


def test_link_google_uses_id_token_grant(client, user_creds, monkeypatch):
    account = _register(client)
    calls: list[tuple[str, dict]] = []

    def grant(grant_type, body, anon, supabase_url):
        calls.append((grant_type, body))
        return 200, {"refresh_token": "refresh-google-123"}

    monkeypatch.setattr(api_public_like, "_auth_grant", grant)
    response = client.post(
        "/api/v1/public/like/link/google",
        json={"id_token": "google-id-token-de-prueba-123"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert calls == [
        ("id_token", {"provider": "google", "id_token": "google-id-token-de-prueba-123"})
    ]
    assert (
        UserCreds().get(account["user"]["id"], "likesffx") == "refresh-google-123"
    )


def test_link_google_falls_back_to_access_token(client, user_creds, monkeypatch):
    account = _register(client)
    calls: list[dict] = []

    def grant(grant_type, body, anon, supabase_url):
        calls.append(body)
        if "access_token" in body and "id_token" not in body:
            return 200, {"refresh_token": "refresh-google-access-123"}
        return 400, {"error": "audiencia"}

    monkeypatch.setattr(api_public_like, "_auth_grant", grant)
    response = client.post(
        "/api/v1/public/like/link/google",
        json={
            "id_token": "google-id-token-de-prueba-123",
            "access_token": "google-access-token-de-prueba-123",
        },
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert calls == [
        {
            "provider": "google",
            "id_token": "google-id-token-de-prueba-123",
            "access_token": "google-access-token-de-prueba-123",
        },
        {"provider": "google", "id_token": "google-id-token-de-prueba-123"},
        {"provider": "google", "access_token": "google-access-token-de-prueba-123"},
    ]
    assert (
        UserCreds().get(account["user"]["id"], "likesffx")
        == "refresh-google-access-123"
    )


def test_link_google_requires_some_token(client, user_creds):
    account = _register(client)
    response = client.post(
        "/api/v1/public/like/link/google",
        json={},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error"] == "google_token_ausente"


def test_status_reports_google_redirect_capability(client, user_creds, monkeypatch):
    account = _register(client)
    monkeypatch.setattr(
        api_public_like,
        "_google_redirect_state",
        lambda public: {"redirigible": False, "motivo": "missing_oauth_secret"},
    )
    response = client.get("/api/v1/public/like/status")
    assert response.status_code == 200
    google = response.json()["google"]
    assert google["redirigible"] is False
    assert google["motivo"] == "missing_oauth_secret"
    assert "/auth/v1/authorize" in google["authorize_url"]
    assert response.json()["mailer"] == {
        "email_habilitado": True,
        "autoconfirm": False,
        "estado": "configurado_sin_verificar",
    }
