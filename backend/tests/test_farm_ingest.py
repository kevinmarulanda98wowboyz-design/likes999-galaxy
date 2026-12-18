"""Ingesta de JWT de la granja: auth, validación, device y pending."""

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


def _jwt(uid: str = "123456789", exp: int | None = None) -> str:
    def enc(value: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

    claims = {
        "exp": exp or int(time.time()) + 3600,
        "external_uid": uid,
        "region": "US",
        "lock_region": "US",
    }
    return f"{enc({'alg': 'none'})}.{enc(claims)}.sig"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LIKES999_USER_CREDS_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("LIKES999_USER_CREDS_DB", str(tmp_path / "creds.db"))
    monkeypatch.setenv("LIKES999_FARM_TOKEN", "farm-test-token")
    monkeypatch.setattr(garena_link, "verify_session", lambda session: (10, "US"))
    app = FastAPI()
    app.include_router(api_farm.router)
    return TestClient(app)


def test_ingest_guarda_y_lista_pendiente(client):
    body = {
        "uid": "123456789",
        "jwt": _jwt(),
        "device_id": "Google|abc",
        "server_url": "https://loginbp.ppmainecoonghj.com",
        "region": "US",
    }
    response = client.post(
        "/internal/auth/ingest",
        headers={"X-Farm-Token": "farm-test-token"},
        json=body,
    )
    assert response.status_code == 200
    assert response.json()["uid"] == "123456789"
    assert response.json()["nivel"] == 10

    pending = client.get(
        "/internal/auth/farm/pending",
        headers={"Authorization": "Bearer farm-test-token"},
    )
    assert pending.status_code == 200
    assert pending.json()["accounts"][0]["uid"] == "123456789"
    assert pending.json()["accounts"][0]["device_id"] == "Google|abc"


def test_device_no_cambia(client):
    body = {
        "uid": "123456789",
        "jwt": _jwt(),
        "device_id": "Google|abc",
        "server_url": "https://loginbp.ppmainecoonghj.com",
        "region": "US",
    }
    assert client.post(
        "/internal/auth/ingest",
        headers={"X-Farm-Token": "farm-test-token"},
        json=body,
    ).status_code == 200
    body["device_id"] = "Google|otro"
    response = client.post(
        "/internal/auth/ingest",
        headers={"X-Farm-Token": "farm-test-token"},
        json=body,
    )
    assert response.status_code == 409
    assert response.json()["detail"]["error"] == "device_mismatch"


def test_token_obligatorio(client):
    response = client.get("/internal/auth/farm/pending")
    assert response.status_code == 401
    assert response.json()["detail"]["error"] == "farm_no_autorizado"


def test_server_url_no_es_ssrf(client):
    response = client.post(
        "/internal/auth/ingest",
        headers={"X-Farm-Token": "farm-test-token"},
        json={
            "uid": "123456789",
            "jwt": _jwt(),
            "device_id": "Google|abc",
            "server_url": "http://127.0.0.1:8000",
            "region": "US",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error"] == "server_url_invalida"


def test_uid_del_claim_no_se_puede_falsificar(client):
    response = client.post(
        "/internal/auth/ingest",
        headers={"X-Farm-Token": "farm-test-token"},
        json={
            "uid": "987654321",
            "jwt": _jwt(uid="123456789"),
            "device_id": "Google|abc",
            "region": "US",
        },
    )
    assert response.status_code == 409
    assert response.json()["detail"]["error"] == "uid_mismatch"
