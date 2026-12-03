"""FASE 14: API propia de likes sobre el grafo social existente.

El like es una fila en ``post_likes`` y el contador es ``COUNT(*)``. Estas
pruebas fijan que dos POST no inflan el contador, que el DELETE es idempotente,
que la identidad sale de la sesión y que un visitante anónimo no puede escribir.
"""

from __future__ import annotations

import concurrent.futures as cf

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import accounts, db as db_module, social_feed, social_graph
from app.db import PostLike, User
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


def _create_post(client: TestClient, csrf: str) -> int:
    response = client.post(
        "/api/v2/posts",
        headers=_headers(csrf),
        json={"body": "Publicación de prueba de likes", "allow_feed_publish": True},
    )
    assert response.status_code == 201, response.text
    return int(response.json()["post"]["id"])


def test_like_create_status_count_unlike_and_my_likes(client):
    first = _register(client, "likes-one@example.com", "Uno")
    post_id = _create_post(client, first["csrf"])

    created = client.post(
        f"/api/v2/posts/{post_id}/likes",
        headers=_headers(first["csrf"]),
        json={"kind": "like"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["state"]["liked"] is True
    assert created.json()["state"]["likes"] == 1

    duplicate = client.post(
        f"/api/v2/posts/{post_id}/likes",
        headers=_headers(first["csrf"]),
        json={"kind": "like"},
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["state"]["likes"] == 1

    with TestClient(app) as anonymous:
        public_status = anonymous.get(f"/api/v2/posts/{post_id}/likes")
    assert public_status.status_code == 200
    assert public_status.json()["likes"] == 1
    assert public_status.json()["liked"] is False

    mine = client.get("/api/v2/me/likes")
    assert mine.status_code == 200
    assert [item["id"] for item in mine.json()["items"]] == [post_id]

    removed = client.delete(
        f"/api/v2/posts/{post_id}/likes", headers=_headers(first["csrf"])
    )
    assert removed.status_code == 200
    assert removed.json()["state"]["likes"] == 0
    assert removed.json()["state"]["liked"] is False

    again = client.delete(
        f"/api/v2/posts/{post_id}/likes", headers=_headers(first["csrf"])
    )
    assert again.status_code == 200
    assert again.json()["state"]["likes"] == 0


def test_a_second_account_adds_one_and_identity_is_not_in_the_body(client):
    first = _register(client, "likes-a@example.com", "A")
    post_id = _create_post(client, first["csrf"])

    with TestClient(app) as second:
        other = _register(second, "likes-b@example.com", "B")
        liked = second.post(
            f"/api/v2/posts/{post_id}/likes",
            headers=_headers(other["csrf"]),
            json={"kind": "like", "user_id": 999999},
        )
        assert liked.status_code == 200
        assert liked.json()["state"]["likes"] == 1

    # El cuerpo no puede cambiar el dueño del like: sigue siendo la sesión A.
    assert client.get(f"/api/v2/posts/{post_id}/likes").json()["likes"] == 1
    assert client.post(
        f"/api/v2/posts/{post_id}/likes",
        headers=_headers(first["csrf"]),
        json={"kind": "like"},
    ).json()["state"]["likes"] == 2


def test_anonymous_and_csrf_less_writes_are_rejected(client):
    first = _register(client, "likes-anon@example.com", "Anon")
    post_id = _create_post(client, first["csrf"])

    with TestClient(app) as anonymous:
        assert anonymous.post(f"/api/v2/posts/{post_id}/likes").status_code in {401, 403}

    assert client.post(f"/api/v2/posts/{post_id}/likes").status_code == 403
    assert client.delete(f"/api/v2/posts/{post_id}/likes").status_code == 403


def test_like_on_a_missing_post_is_a_controlled_error(client):
    first = _register(client, "likes-missing@example.com", "Missing")
    response = client.post(
        "/api/v2/posts/999999/likes",
        headers=_headers(first["csrf"]),
        json={"kind": "like"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "no_encontrada"


def test_concurrent_likes_from_one_account_create_one_row(temp_db):
    setup = db_module.SessionLocal()
    try:
        user, _ = accounts.register(
            setup,
            email="likes-concurrent@example.com",
            password="contrasena123",
        )
        setup.commit()
        post = social_feed.publish(setup, user=user, body="Like concurrente")
        setup.commit()
        user_id, post_id = int(user.id), int(post.id)
    finally:
        setup.close()

    def attempt(_):
        session = db_module.SessionLocal()
        try:
            account = session.get(User, user_id)
            social_graph.like_post(session, user=account, post_id=post_id)
            return True
        finally:
            session.close()

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(attempt, range(8)))

    check = db_module.SessionLocal()
    try:
        count = int(
            check.execute(
                select(func.count()).select_from(PostLike).where(
                    PostLike.post_id == post_id, PostLike.user_id == user_id
                )
            ).scalar_one()
        )
    finally:
        check.close()
    assert count == 1
