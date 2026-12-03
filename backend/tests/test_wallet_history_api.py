"""FASE 14: detalle de movimientos y paginación del historial."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": "Wallet"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_wallet_history_is_paginated_and_ledger_detail_is_owned(client):
    registered = _register(client, "wallet-history@example.com")
    wallet = client.get("/api/v2/wallet").json()
    assert wallet["ledger"]
    entry_id = int(wallet["ledger"][0]["id"])

    detail = client.get(f"/api/v2/wallet/ledger/{entry_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == entry_id
    assert "reference" in detail.json()

    page = client.get("/api/v2/history?limit=1&offset=0")
    assert page.status_code == 200
    assert page.json()["page"] == {"limit": 1, "offset": 0, "has_more": True}
    assert len(page.json()["ledger"]) == 1

    with TestClient(app) as other:
        _register(other, "wallet-history-other@example.com")
        forbidden = other.get(f"/api/v2/wallet/ledger/{entry_id}")
        assert forbidden.status_code == 404
        assert forbidden.json()["detail"]["code"] == "no_encontrada"
