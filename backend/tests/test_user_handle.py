"""M131: el ``@`` es una identidad editable, no el prefijo del correo.

Las pruebas usan la app real, SQLite real y las rutas reales de sesion/CSRF.
No hay mocks: se comprueba lo que persiste la base y lo que devuelve el contrato.
"""

from __future__ import annotations

import datetime as dt

from fastapi.testclient import TestClient
import pytest

from app import db as db_module
from app.db import User
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str, name: str = "Jugador") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": email,
            "password": "clave-segura-123",
            "display_name": name,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def _patch_handle(client: TestClient, csrf: str, handle: str):
    return client.patch(
        "/api/v2/account",
        json={"handle": handle},
        headers=_headers(csrf),
    )


def test_register_assigns_a_handle_from_the_email_prefix_not_the_email(client):
    data = _register(client, "kevin.marulanda@example.com", "Kevin")

    assert data["user"]["handle"] == "kevin_marulanda"
    assert "@" not in data["user"]["handle"]
    assert data["user"]["handle_next_change_at"] is None

    profile = client.get(f"/api/v2/profiles/{data['user']['id']}").json()
    assert profile["profile"]["handle"] == "kevin_marulanda"


def test_saving_the_same_handle_does_not_start_the_cooldown(client):
    data = _register(client, "mismo@example.com", "Mismo")

    response = _patch_handle(client, data["csrf"], "mismo")
    assert response.status_code == 200, response.text
    assert response.json()["user"]["handle"] == "mismo"
    assert response.json()["user"]["handle_updated_at"] is None
    assert response.json()["user"]["handle_next_change_at"] is None


def test_tiktok_style_dotted_handle_is_accepted_and_preserved(client, session):
    data = _register(client, "dotted@example.com", "Dotted")

    response = _patch_handle(client, data["csrf"], "@KevinFF.98_")
    assert response.status_code == 200, response.text
    assert response.json()["user"]["handle"] == "kevinff.98_"

    profile = client.get(f"/api/v2/profiles/{data['user']['id']}").json()
    assert profile["profile"]["handle"] == "kevinff.98_"

    search = client.get("/api/v2/users/search", params={"q": "kevinff.98_"}).json()
    assert any(item["handle"] == "kevinff.98_" for item in search["items"])

    row = session.get(User, data["user"]["id"])
    assert row is not None
    assert row.handle == "kevinff.98_"


def test_handle_change_is_unique_and_limited_to_once_every_30_days(client, session):
    first = _register(client, "primero@example.com", "Primero")
    assert first["user"]["handle"] == "primero"

    client.cookies.clear()
    second = _register(client, "segundo@example.com", "Segundo")
    assert second["user"]["handle"] == "segundo"

    duplicate = _patch_handle(client, second["csrf"], first["user"]["handle"])
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["detail"]["code"] == "handle_ocupado"

    changed = _patch_handle(client, second["csrf"], "segundo_nuevo")
    assert changed.status_code == 200, changed.text
    assert changed.json()["user"]["handle"] == "segundo_nuevo"
    assert changed.json()["user"]["handle_updated_at"]
    assert changed.json()["user"]["handle_next_change_at"]

    blocked = _patch_handle(client, second["csrf"], "segundo_otro")
    assert blocked.status_code == 429, blocked.text
    assert blocked.json()["detail"]["code"] == "handle_cooldown"

    row = session.get(User, second["user"]["id"])
    assert row is not None
    row.handle_updated_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=31)
    session.commit()

    allowed = _patch_handle(client, second["csrf"], "segundo_otro")
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["user"]["handle"] == "segundo_otro"


def test_invalid_and_reserved_handles_are_rejected(client):
    data = _register(client, "validacion@example.com", "Validacion")

    for value, code in (
        ("ab", "handle_invalido"),
        ("con espacio", "handle_invalido"),
        ("con-guion", "handle_invalido"),
        (".kevin", "handle_invalido"),
        ("kevin.", "handle_invalido"),
        ("kevin..ff", "handle_invalido"),
        ("admin", "handle_reservado"),
    ):
        response = _patch_handle(client, data["csrf"], value)
        assert response.status_code == 422, (value, response.text)
        assert response.json()["detail"]["code"] == code

    session = client.get("/api/v2/session").json()
    assert session["user"]["handle"] == "validacion"


def test_backfill_gives_legacy_accounts_a_unique_handle(session):
    legacy = User(email="legacy.person@example.com", display_name="Legacy Person")
    session.add(legacy)
    session.commit()
    assert legacy.handle == ""

    db_module._migrate_users_handle_columns()

    session.expire_all()
    refreshed = session.get(User, legacy.id)
    assert refreshed is not None
    assert refreshed.handle == "legacy_person"
    assert refreshed.handle_updated_at is None
