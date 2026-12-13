"""M130: reproducciones del feed contadas sin inflarse con recargas."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str, name: str = "Jugador") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def _publish(client: TestClient, csrf: str) -> dict:
    response = client.post(
        "/api/v2/posts",
        json={"body": "Clip con reproducciones", "allow_feed_publish": True},
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return response.json()["post"]


def test_a_view_is_counted_once_per_account(client):
    account = _register(client, "views@example.com", "Views")
    post = _publish(client, account["csrf"])

    first = client.post(f"/api/v2/posts/{post['id']}/view")
    assert first.status_code == 200, first.text
    assert first.json() == {"views": 1, "counted": True}

    again = client.post(f"/api/v2/posts/{post['id']}/view")
    assert again.json() == {"views": 1, "counted": False}

    detail = client.get(f"/api/v2/posts/{post['id']}").json()["post"]
    assert detail["views"] == 1


def test_anonymous_view_does_not_store_the_ip(client):
    account = _register(client, "anon-views@example.com", "Anon")
    post = _publish(client, account["csrf"])
    client.cookies.clear()

    first = client.post(
        f"/api/v2/posts/{post['id']}/view",
        headers={"User-Agent": "Mozilla/5.0 Test"},
    )
    second = client.post(
        f"/api/v2/posts/{post['id']}/view",
        headers={"User-Agent": "Mozilla/5.0 Test"},
    )
    assert first.json()["counted"] is True
    assert second.json() == {"views": 1, "counted": False}

    from app.db import PostView, SessionLocal

    session = SessionLocal()
    try:
        rows = session.query(PostView).all()
        assert len(rows) == 1
        assert rows[0].user_id is None
        assert rows[0].viewer_key.startswith("a:")
        assert "127.0.0.1" not in rows[0].viewer_key
    finally:
        session.close()


def test_viewing_a_missing_post_is_404(client):
    response = client.post("/api/v2/posts/999999/view")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "no_encontrada"
