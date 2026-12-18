"""Ingesta interna de JWT: contrato, auth, replay, device y health."""

from __future__ import annotations

import base64
import json
import time

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import api_farm
from app.wire import garena_link
from app.wire.user_vault import UserCreds

ALIAS = "Likesff01"
UID = "8587184740"
KEY = "ingest-test-key"


def _b64(value: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


def _jwt(uid: str = UID, *, exp: int | None = None, iat: int | None = None) -> str:
    now = int(time.time())
    claims = {
        "alg": "HS256",
        "account_id": uid,
        "external_uid": uid,
        "region": "US",
        "lock_region": "US",
        "iat": iat if iat is not None else now,
        "exp": exp if exp is not None else now + 3600,
    }
    return f"{_b64({'alg': 'HS256'})}.{_b64(claims)}.sig"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LIKES999_USER_CREDS_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("LIKES999_USER_CREDS_DB", str(tmp_path / "creds.db"))
    monkeypatch.setenv("LIKES999_INGEST_KEY", KEY)
    monkeypatch.setenv("LIKES999_AUTH_SOURCES", "limitelike")
    monkeypatch.setenv("LIKES999_LIKE_POOL_DB", str(tmp_path / "pool.db"))
    monkeypatch.setattr(garena_link, "verify_session", lambda session: (10, "US"))
    monkeypatch.setattr(api_farm, "_client_allowed", lambda request: True)
    creds = UserCreds.from_env()
    creds.put("13", "garena", '{"jwt":""}', alias=ALIAS, uid=UID, region="US")
    app = FastAPI()
    app.include_router(api_farm.router)
    return TestClient(app)


def _body(**overrides):
    now = int(time.time())
    body = {
        "alias": ALIAS,
        "uid": UID,
        "jwt": _jwt(),
        "server_url": "https://client.us.freefiremobile.com",
        "lock_region": "US",
        "device_id": "Google|abc",
        "source": "limitelike",
        "issued_at": now,
        "exp": now + 3600,
    }
    body.update(overrides)
    return body


def _post(client, body, key=KEY):
    headers = {"X-Ingest-Key": key} if key else {}
    return client.post("/internal/auth/ingest", headers=headers, json=body)


def test_ingest_guarda_y_lista_pendiente(client):
    response = _post(client, _body())
    assert response.status_code == 200, response.text
    assert response.json()["alias"] == ALIAS
    assert response.json()["state"] == "active"
    assert response.json()["source"] == "limitelike"

    pending = client.get(
        "/internal/auth/farm/pending",
        headers={"X-Ingest-Key": KEY},
    )
    assert pending.status_code == 200
    assert pending.json()["accounts"][0]["uid"] == UID
    assert pending.json()["accounts"][0]["device_id"] == "Google|abc"

    health = client.get("/internal/auth/health", headers={"X-Ingest-Key": KEY})
    assert health.status_code == 200
    assert health.json()["sources"]["limitelike"]["cuentas"] == 1


def test_device_no_cambia(client, monkeypatch):
    assert _post(client, _body()).status_code == 200
    monkeypatch.setattr(api_farm.UserCreds, "ingest_rate_limited", lambda *a, **k: (True, 0))
    now = int(time.time())
    response = _post(
        client,
        _body(
            jwt=_jwt(iat=now + 1),
            issued_at=now + 1,
            exp=now + 3600,
            device_id="Google|otro",
        ),
    )
    assert response.status_code == 409
    assert response.json()["detail"]["error"] == "device_mismatch"


def test_token_obligatorio(client):
    response = _post(client, _body(), key=None)
    assert response.status_code == 401
    assert response.json()["detail"]["error"] == "ingest_no_autorizado"


def test_server_url_no_es_ssrf(client):
    response = _post(client, _body(server_url="http://127.0.0.1:8000"))
    assert response.status_code == 422
    assert response.json()["detail"]["error"] == "server_url_invalida"


def test_uid_del_claim_no_se_puede_falsificar(client):
    response = _post(client, _body(uid="987654321"))
    assert response.status_code == 409
    assert response.json()["detail"]["error"] == "uid_mismatch"


def test_replay_rechazado(client):
    body = _body()
    assert _post(client, body).status_code == 200
    replay = _post(client, body)
    assert replay.status_code == 409
    assert replay.json()["detail"]["error"] == "jwt_replay"


def test_alias_no_registrado(client):
    response = _post(client, _body(alias="NoExiste"))
    assert response.status_code == 409
    assert response.json()["detail"]["error"] == "alias_no_registrado"


def test_alg_distinto_rechazado(client):
    body = _body()
    header, payload, sig = body["jwt"].split(".")
    body["jwt"] = f"{_b64({'alg': 'none'})}.{payload}.{sig}"
    response = _post(client, body)
    assert response.status_code == 422
    assert response.json()["detail"]["error"] == "jwt_alg_invalido"
