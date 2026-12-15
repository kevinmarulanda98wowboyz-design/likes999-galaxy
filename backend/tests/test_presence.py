"""Presencia y enlaces de notificacion.

La presencia se deriva de ``users.last_seen_at``; estas pruebas usan la API
real y la base SQLite aislada, sin mocks.
"""

from __future__ import annotations

import datetime as dt

from fastapi.testclient import TestClient
import pytest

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


def _login(client: TestClient, email: str) -> dict:
    client.cookies.clear()
    response = client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "clave-segura-123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_register_marks_the_account_online_and_heartbeat_confirms(client):
    data = _register(client, "presencia@example.com", "Presencia")

    assert data["user"]["is_online"] is True
    assert client.get("/api/v2/session").json()["user"]["is_online"] is True

    beat = client.get("/api/v2/presence")
    assert beat.status_code == 200, beat.text
    assert beat.json() == {"ok": True, "online": True, "window_seconds": 300}


def test_stale_presence_is_not_reported_for_another_account(client, session):
    _register(client, "observador@example.com", "Observador")
    target = _register(client, "inactivo@example.com", "Inactivo")
    target_id = target["user"]["id"]

    row = session.get(User, target_id)
    row.last_seen_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10)
    session.commit()

    _login(client, "observador@example.com")
    profile = client.get(f"/api/v2/profiles/{target_id}").json()["profile"]

    assert profile["is_online"] is False


def test_notifications_open_the_actor_and_the_exact_comment(client):
    author = _register(client, "autor@example.com", "Autor")
    author_id = author["user"]["id"]
    post = client.post(
        "/api/v2/posts",
        json={"body": "Publicacion para notificar", "allow_feed_publish": True},
        headers=_headers(author["csrf"]),
    ).json()["post"]

    commenter = _register(client, "comentarista@example.com", "Comentarista")
    commenter_id = commenter["user"]["id"]
    followed = client.post(
        f"/api/v2/profiles/{author_id}/follow",
        headers=_headers(commenter["csrf"]),
    )
    assert followed.status_code == 200, followed.text
    comment = client.post(
        f"/api/v2/posts/{post['id']}/comments",
        json={"body": "Comentario que debe abrirse"},
        headers=_headers(commenter["csrf"]),
    )
    assert comment.status_code == 201, comment.text
    comment_id = comment.json()["comment"]

    _login(client, "autor@example.com")
    items = client.get("/api/v2/notifications").json()["items"]

    follow = next(item for item in items if item["kind"] == "seguidor")
    assert follow["link"] == f"/v2/u/{commenter_id}"

    comments = [item for item in items if item["kind"] == "comentario"]
    assert any(item["link"] == f"/v2/posts/{post['id']}?comment={comment_id}" for item in comments)
    assert any(item["link"] == f"/p/{post['id']}?comment={comment_id}" for item in comments)
