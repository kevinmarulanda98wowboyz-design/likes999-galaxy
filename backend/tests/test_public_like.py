"""Contrato del envío público: Turnstile del visitante y sesión del servidor."""

from __future__ import annotations

import base64
import datetime as dt
import json
import time

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import api_public_like
from app.db import init_db
from app.main import app
from app.wire import garena_link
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


@pytest.fixture()
def operator_fallback(monkeypatch):
    """Opt-in legacy path for tests that exercise the operator credential."""
    monkeypatch.setenv("LIKES999_PUBLIC_LIKE_FALLBACK", "operador")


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


def test_error_response_carries_a_human_message():
    exc = api_public_like._error(409, "cuenta_ya_vinculada", alias="kevin-ff")
    assert exc.status_code == 409
    assert exc.detail["error"] == "cuenta_ya_vinculada"
    assert exc.detail["message"] == "Esa cuenta ya está vinculada a tu perfil."
    assert exc.detail["alias"] == "kevin-ff"


def test_legacy_public_page_redirects_to_boost(client):
    response = client.get("/recibir-like", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "/v2/perfil/potenciador"

    other = client.get("/consulta")
    assert other.status_code == 200
    assert "https://challenges.cloudflare.com" not in other.headers[
        "Content-Security-Policy"
    ]


def test_send_uses_client_token_and_marks_uid_for_the_day(
    client, monkeypatch, operator_fallback
):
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


def test_missing_operator_credentials_is_a_closed_door(
    client, monkeypatch, operator_fallback
):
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


def test_gate_refusal_is_reported_not_faked(client, monkeypatch, operator_fallback):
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


def test_link_dump_returns_the_built_request(client, user_creds, monkeypatch):
    account = _register(client)
    seen: dict = {}

    def dump_from_callback(raw: str, redirect_override: str = "") -> dict:
        seen.update(raw=raw, redirect=redirect_override)
        return {"url": "https://loginbp.ggblueshark.com/MajorLogin"}

    monkeypatch.setattr(garena_link, "dump_from_callback", dump_from_callback)
    response = client.post(
        "/api/v1/public/like/link/dump",
        json={"url": "gop100067://auth/?code=abc"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["url"].endswith("/MajorLogin")
    assert seen == {"raw": "gop100067://auth/?code=abc", "redirect": ""}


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


def test_unlinked_user_is_blocked_by_default(client, user_creds, monkeypatch):
    monkeypatch.delenv("LIKES999_PUBLIC_LIKE_FALLBACK", raising=False)
    _register(client)
    registry = FakeRegistry()
    _install(monkeypatch, registry)

    response = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert response.status_code == 503
    assert response.json()["detail"]["error"] == "sin_cuenta_vinculada"
    assert registry.calls == []

    client.cookies.clear()
    anonymous = client.post(
        "/api/v1/public/like",
        json={"uid": "123456789", "region": "US", "turnstile_token": TOKEN},
    )
    assert anonymous.status_code == 401
    assert anonymous.json()["detail"]["error"] == "sin_sesion"
    assert registry.calls == []


def test_unlinked_user_falls_back_to_operator_when_enabled(
    client, user_creds, monkeypatch, operator_fallback
):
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


def _unsigned_jwt(**claims) -> str:
    def part(value: dict) -> str:
        raw = json.dumps(value, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    return f"{part({'alg': 'none'})}.{part(claims)}.firma"


def test_link_jwt_imports_a_valid_token(client, user_creds, monkeypatch):
    from app.wire import garena_link

    account = _register(client, email="jwt-import@example.com")
    monkeypatch.setattr(
        garena_link, "verify_session", lambda session: (57, "US")
    )
    token = _unsigned_jwt(
        external_uid="449151906",
        lock_region="US",
        platform="3",
        exp=int(time.time()) + 3600,
    )
    response = client.post(
        "/api/v1/public/like/link/jwt",
        json={"jwt": token, "alias": "principal"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["vinculado"] is True
    assert body["uid"] == "449151906"
    assert body["nivel"] == 57

    creds = UserCreds()
    assert creds.status(account["user"]["id"], "garena", "principal") == "activo"
    stored = garena_link.GarenaSession.from_store(
        creds.get(account["user"]["id"], "garena", "principal") or ""
    )
    assert stored.jwt == token
    assert stored.uid == "449151906"


def test_link_jwt_rejects_expired_token(client, user_creds):
    account = _register(client, email="jwt-expired@example.com")
    token = _unsigned_jwt(
        external_uid="449151906",
        lock_region="US",
        exp=int(time.time()) - 1,
    )
    response = client.post(
        "/api/v1/public/like/link/jwt",
        json={"jwt": token},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error"] == "jwt_expired"


def test_pool_order_uses_provider_when_no_sessions(client, monkeypatch):
    from app.db import SessionLocal, User
    from app.wire import like_pool

    account = _register(client, email="pool-provider@example.com")
    db = SessionLocal()
    try:
        user = db.get(User, account["user"]["id"])
        user.credits_balance = 100
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(api_public_like, "_user_creds", lambda: object())
    monkeypatch.setattr(like_pool, "user_sessions", lambda *args: [])
    monkeypatch.setattr(like_pool, "provider_ready", lambda: True)
    monkeypatch.setattr(
        like_pool,
        "available_for_target",
        lambda *args, **kwargs: {
            "disponibles": 0,
            "auto_like": 0,
            "par_usado": 0,
            "sospechosas": 0,
            "cap": 0,
            "cuentas": 0,
        },
    )
    monkeypatch.setattr(
        like_pool,
        "capacity",
        lambda *args, **kwargs: {
            "cuentas": 0,
            "cuentas_activas": 0,
            "limite_diario": 20,
            "capacidad": 0,
            "capacidad_hoy": 0,
            "capacidad_objetivo": 0,
            "sospechosas": 0,
        },
    )
    monkeypatch.setattr(like_pool, "enqueue_order", lambda *args, **kwargs: 11)
    monkeypatch.setattr(like_pool, "run_pool", lambda **kwargs: None)

    response = client.post(
        "/api/v1/public/like/pool/order",
        json={"uid": "123456789"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["objetivo"] == 1


def test_pool_order_requires_a_linked_account(client, monkeypatch):
    from app.db import SessionLocal, User
    from app.wire import like_pool

    account = _register(client, email="pool-unlinked@example.com")
    db = SessionLocal()
    try:
        user = db.get(User, account["user"]["id"])
        user.credits_balance = 100
        db.commit()
    finally:
        db.close()

    monkeypatch.setenv("LIKES999_AUTH_SOURCES", "")
    monkeypatch.setattr(api_public_like, "_user_creds", lambda: object())
    monkeypatch.setattr(like_pool, "user_sessions", lambda *args: [])

    response = client.post(
        "/api/v1/public/like/pool/order",
        json={"uid": "123456789"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["error"] == "vincula_tu_cuenta"

    db = SessionLocal()
    try:
        assert db.get(User, account["user"]["id"]).credits_balance == 100
    finally:
        db.close()


def test_pool_order_charges_and_uses_all_available_accounts(client, monkeypatch):
    from app.db import SessionLocal, User
    from app.wire import like_pool

    account = _register(client, email="pool-order@example.com")
    db = SessionLocal()
    try:
        user = db.get(User, account["user"]["id"])
        user.credits_balance = 100
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(api_public_like, "_user_creds", lambda: object())
    monkeypatch.setattr(like_pool, "user_sessions", lambda *args: [object()])
    monkeypatch.setattr(
        like_pool,
        "available_for_target",
        lambda *args, **kwargs: {
            "disponibles": 3,
            "auto_like": 0,
            "par_usado": 0,
            "sospechosas": 0,
            "cap": 0,
            "cuentas": 3,
        },
    )
    monkeypatch.setattr(
        like_pool,
        "capacity",
        lambda *args, **kwargs: {
            "cuentas": 3,
            "cuentas_activas": 3,
            "limite_diario": 20,
            "capacidad": 60,
            "capacidad_hoy": 60,
            "capacidad_objetivo": 3,
            "sospechosas": 0,
        },
    )
    captured: dict = {}

    def fake_enqueue(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return 7

    monkeypatch.setattr(like_pool, "enqueue_order", fake_enqueue)
    monkeypatch.setattr(like_pool, "run_pool", lambda **kwargs: None)

    response = client.post(
        "/api/v1/public/like/pool/order",
        json={"uid": "123456789"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["order_id"] == 7
    assert body["objetivo"] == 3
    assert body["cost"] == 50
    assert body["balance"] == 50
    assert captured["args"][2] == 3
    assert captured["kwargs"]["cost_credits"] == 50

    db = SessionLocal()
    try:
        assert db.get(User, account["user"]["id"]).credits_balance == 50
    finally:
        db.close()


def test_pool_order_rejects_when_like_route_is_blocked(client, monkeypatch):
    from app.db import SessionLocal, User
    from app.wire import like_pool

    account = _register(client, email="pool-blocked@example.com")
    db = SessionLocal()
    try:
        user = db.get(User, account["user"]["id"])
        user.credits_balance = 100
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(api_public_like, "_user_creds", lambda: object())
    monkeypatch.setattr(like_pool, "user_sessions", lambda *args: [object()])
    monkeypatch.setattr(
        like_pool,
        "available_for_target",
        lambda *args, **kwargs: {
            "disponibles": 3,
            "auto_like": 0,
            "par_usado": 0,
            "sospechosas": 0,
            "cap": 0,
            "cuentas": 3,
        },
    )
    monkeypatch.setattr(like_pool.provider_code, "get_code", lambda: "")
    monkeypatch.setattr(
        like_pool, "probe_like_route", lambda *args, **kwargs: (False, "http_5xx")
    )
    monkeypatch.setattr(
        like_pool,
        "enqueue_order",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no cobrar")),
    )

    response = client.post(
        "/api/v1/public/like/pool/order",
        json={"uid": "123456789"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["error"] == "garena_like_no_disponible"
    assert detail["reason"] == "http_5xx"

    db = SessionLocal()
    try:
        assert db.get(User, account["user"]["id"]).credits_balance == 100
    finally:
        db.close()


def test_pool_order_uses_other_accounts_when_target_is_also_linked(client, monkeypatch):
    from app.db import SessionLocal, User
    from app.wire import like_pool

    account = _register(client, email="pool-self@example.com")
    db = SessionLocal()
    try:
        user = db.get(User, account["user"]["id"])
        user.credits_balance = 100
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(api_public_like, "_user_creds", lambda: object())
    monkeypatch.setattr(like_pool, "user_sessions", lambda *args: [object()])
    monkeypatch.setattr(
        like_pool,
        "available_for_target",
        lambda *args, **kwargs: {
            "disponibles": 3,
            "auto_like": 1,
            "par_usado": 0,
            "sospechosas": 0,
            "cap": 0,
            "cuentas": 4,
        },
    )
    monkeypatch.setattr(
        like_pool,
        "capacity",
        lambda *args, **kwargs: {
            "cuentas": 4,
            "cuentas_activas": 4,
            "limite_diario": 20,
            "capacidad": 60,
            "capacidad_hoy": 60,
            "capacidad_objetivo": 3,
            "sospechosas": 0,
        },
    )
    monkeypatch.setattr(like_pool.provider_code, "get_code", lambda: "")
    monkeypatch.setattr(like_pool, "probe_like_route", lambda *args, **kwargs: (True, "ok"))
    monkeypatch.setattr(like_pool, "enqueue_order", lambda *args, **kwargs: 8)
    monkeypatch.setattr(like_pool, "run_pool", lambda **kwargs: None)

    response = client.post(
        "/api/v1/public/like/pool/order",
        json={"uid": "449151906"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["objetivo"] == 3


def test_pool_order_rejects_when_only_the_target_account_is_linked(client, monkeypatch):
    from app.db import SessionLocal, User
    from app.wire import like_pool

    account = _register(client, email="pool-only-self@example.com")
    db = SessionLocal()
    try:
        user = db.get(User, account["user"]["id"])
        user.credits_balance = 100
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(api_public_like, "_user_creds", lambda: object())
    monkeypatch.setattr(like_pool, "user_sessions", lambda *args: [object()])
    monkeypatch.setattr(
        like_pool,
        "available_for_target",
        lambda *args, **kwargs: {
            "disponibles": 0,
            "auto_like": 1,
            "par_usado": 0,
            "sospechosas": 0,
            "cap": 0,
            "cuentas": 1,
        },
    )

    response = client.post(
        "/api/v1/public/like/pool/order",
        json={"uid": "449151906"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error"] == "tu_cuenta_no_puede_likearse"

    db = SessionLocal()
    try:
        assert db.get(User, account["user"]["id"]).credits_balance == 100
    finally:
        db.close()


def test_pool_order_reports_insufficient_balance_with_a_message(client, monkeypatch):
    from app.db import SessionLocal, User
    from app.wire import like_pool

    account = _register(client, email="pool-broke@example.com")
    db = SessionLocal()
    try:
        user = db.get(User, account["user"]["id"])
        user.credits_balance = 10
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(api_public_like, "_user_creds", lambda: object())
    monkeypatch.setattr(like_pool, "user_sessions", lambda *args: [object()])
    monkeypatch.setattr(
        like_pool,
        "available_for_target",
        lambda *args, **kwargs: {
            "disponibles": 1,
            "auto_like": 0,
            "par_usado": 0,
            "sospechosas": 0,
            "cap": 0,
            "cuentas": 1,
        },
    )

    response = client.post(
        "/api/v1/public/like/pool/order",
        json={"uid": "123456789"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 402
    detail = response.json()["detail"]
    assert detail["error"] == "creditos_insuficientes"
    assert "creditos" in detail["message"].lower()


def test_sso_alias_se_limpia_y_url_corta_es_422():
    body = api_public_like.SsoIn(url="https://x/eat=1", alias="mi cuenta!")
    assert api_public_like._clean_alias(body.alias) == "micuenta"
    exc = api_public_like._error(422, "url_invalida")
    assert exc.status_code == 422
    assert exc.detail["error"] == "url_invalida"
    assert exc.detail["message"].startswith("Pega la URL final")


def test_sso_link_replays_the_first_result_without_second_garena_call(
    client, user_creds, monkeypatch
):
    account = _register(client)
    session = api_public_like.garena_link.GarenaSession(
        access_token="access",
        refresh_token="",
        open_id="oid-1",
        uid="123456",
        platform="3",
        jwt="jwt",
        server_url="",
        region="SAC",
        platform_type="3",
    )
    calls: list[str] = []

    def _link_once(*args, **kwargs):
        calls.append("call")
        return session

    monkeypatch.setattr(api_public_like.garena_link, "link_from_callback", _link_once)
    monkeypatch.setattr(
        api_public_like.garena_link, "verify_session", lambda value: (10, "SAC")
    )
    callback = "https://x/?eat=" + "a" * 64
    headers = {"X-CSRF-Token": account["csrf"]}

    first = client.post(
        "/api/v1/public/like/link/sso", json={"url": callback}, headers=headers
    )
    assert first.status_code == 200, first.text
    assert first.json()["vinculado"] is True

    second = client.post(
        "/api/v1/public/like/link/sso", json={"url": callback}, headers=headers
    )
    assert second.status_code == 200, second.text
    assert second.json()["replay"] is True
    assert calls == ["call"]


def test_sso_relink_replaces_an_existing_alias(client, user_creds, monkeypatch):
    account = _register(client, email="sso-relink@example.com")
    first_callback = "https://x/?eat=" + "a" * 64
    second_callback = "https://x/?eat=" + "b" * 64

    def _session(uid: str) -> api_public_like.garena_link.GarenaSession:
        return api_public_like.garena_link.GarenaSession(
            access_token="access",
            refresh_token="",
            open_id=f"oid-{uid}",
            uid=uid,
            platform="3",
            jwt=_unsigned_jwt(
                external_uid=uid,
                lock_region="SAC",
                exp=int(time.time()) + 3600,
            ),
            server_url="",
            region="SAC",
            platform_type="3",
        )

    sessions = {
        first_callback: _session("111111"),
        second_callback: _session("222222"),
    }
    monkeypatch.setattr(
        api_public_like.garena_link,
        "link_from_callback",
        lambda callback, **kwargs: sessions[callback],
    )
    monkeypatch.setattr(
        api_public_like.garena_link, "verify_session", lambda value: (10, "SAC")
    )
    headers = {"X-CSRF-Token": account["csrf"]}

    first = client.post(
        "/api/v1/public/like/link/sso",
        json={"url": first_callback, "alias": "cuenta"},
        headers=headers,
    )
    assert first.status_code == 200, first.text
    second = client.post(
        "/api/v1/public/like/link/sso",
        json={"url": second_callback, "alias": "cuenta"},
        headers=headers,
    )
    assert second.status_code == 200, second.text
    assert second.json()["uid"] == "222222"
    stored = UserCreds().list_user_accounts(account["user"]["id"], "garena")
    assert [item["uid"] for item in stored] == ["222222"]


def test_sso_link_allows_social_external_uid_distinct_from_game_uid(
    client, user_creds, monkeypatch
):
    account = _register(client, email="sso-social@example.com")
    callback = "https://x/?eat=" + "c" * 64
    session = api_public_like.garena_link.GarenaSession(
        access_token="access",
        refresh_token="",
        open_id="oid-social",
        uid="game-111",
        platform="3",
        jwt=_unsigned_jwt(
            external_uid="social-999",
            lock_region="SAC",
            exp=int(time.time()) + 3600,
        ),
        server_url="",
        region="SAC",
        platform_type="3",
    )
    monkeypatch.setattr(
        api_public_like.garena_link,
        "link_from_callback",
        lambda callback, **kwargs: session,
    )
    monkeypatch.setattr(
        api_public_like.garena_link, "verify_session", lambda value: (10, "SAC")
    )
    response = client.post(
        "/api/v1/public/like/link/sso",
        json={"url": callback, "alias": "social"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["uid"] == "game-111"
    stored = UserCreds().list_user_accounts(account["user"]["id"], "garena")
    assert stored[0]["uid"] == "game-111"


def test_sso_done_page_hands_the_code_to_local_storage(client):
    response = client.get("/sso/done?code=abc123")
    assert response.status_code == 200
    assert 'localStorage.setItem("sso:pending"' in response.text
    assert "sso:pending" in response.text
    assert "nonce-" in response.headers["content-security-policy"]


def test_sso_start_defaults_to_the_web_callback(client):
    response = client.get("/sso/start", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert "redirect_uri=https%3A%2F%2Fapi.ff.garena.co.id" in location
    assert "gop100067" not in location


def test_sso_start_can_still_use_the_app_scheme(client):
    response = client.get("/sso/start?flow=app", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert "redirect_uri=gop100067%3A%2F%2Fauth%2F" in location
    assert "format=json" in location


def test_sso_start_android_flow_redirects_to_the_app_scheme(client):
    response = client.get("/sso/start?flow=android", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert "redirect_uri=gop100067%3A%2F%2Fauth%2F" in location
    assert "format=json" not in location
