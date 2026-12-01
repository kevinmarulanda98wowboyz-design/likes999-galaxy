"""El feed de videos no debe perder clips antiguos por el límite del feed."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app import social_feed
from app.db import User
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": email,
            "password": "clave-segura-123",
            "display_name": "Clip",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_videos_scope_keeps_clips_older_than_the_feed_limit(client, session):
    account = _register(client, "video-feed@example.com")
    headers = {"X-CSRF-Token": account["csrf"]}

    clip = client.post(
        "/api/v2/posts",
        json={
            "body": "Clip anterior al resto del feed",
            "clip_url": "/static/uploads/clip-viejo.mp4",
            "clip_poster_url": "/static/uploads/clip-viejo.jpg",
            "allow_feed_publish": True,
            "rights_declared": True,
        },
        headers=headers,
    )
    assert clip.status_code == 201, clip.text
    clip_id = clip.json()["post"]["id"]

    author = session.execute(
        select(User).where(User.email == "video-feed@example.com")
    ).scalar_one()
    for index in range(35):
        social_feed.publish(
            session,
            user=author,
            body=f"Publicación de relleno {index}",
            allow_feed_publish=True,
        )
    session.commit()

    response = client.get("/api/v2/feed", params={"scope": "videos", "limit": 30})
    assert response.status_code == 200, response.text
    items = response.json()["items"]

    assert [item["id"] for item in items] == [clip_id]
    assert items[0]["clip_url"] == "/static/uploads/clip-viejo.mp4"
