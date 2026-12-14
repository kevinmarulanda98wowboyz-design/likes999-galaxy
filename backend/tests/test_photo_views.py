"""ADR-0011: aperturas del visor contadas una vez por foto, visitante y dia."""

from __future__ import annotations

import datetime as dt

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
        json={"email": email, "password": "clave-segura-123", "display_name": "Visor"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _publish(
    client: TestClient, csrf: str, media_urls: list[object] | None = None
) -> dict:
    response = client.post(
        "/api/v2/posts",
        json={
            "body": "Fotos con visor",
            "media_urls": media_urls
            or [
                {
                    "url": "/static/uploads/photo-a.png",
                    "blurhash": "LEHV6nWB2yk8pyo0adR*.7kCMdnj",
                },
                {"url": "/static/uploads/photo-b.png"},
            ],
            "allow_feed_publish": True,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 201, response.text
    return response.json()["post"]


def test_photo_view_is_counted_once_per_photo_account_and_day(client):
    account = _register(client, "photo-view@example.com")
    post = _publish(client, account["csrf"])

    first = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=0")
    assert first.status_code == 200, first.text
    assert first.json() == {"views": 1, "counted": True, "post_views": 1}

    again = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=0")
    assert again.json() == {"views": 1, "counted": False, "post_views": 1}

    second_photo = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=1")
    assert second_photo.json() == {"views": 1, "counted": True, "post_views": 2}

    detail = client.get(f"/api/v2/posts/{post['id']}").json()["post"]
    assert detail["views"] == 2
    assert detail["media"][0]["blurhash"] == "LEHV6nWB2yk8pyo0adR*.7kCMdnj"

    from app.db import PhotoView, SessionLocal

    session = SessionLocal()
    try:
        rows = session.query(PhotoView).order_by(PhotoView.photo_index).all()
        assert len(rows) == 2
        assert [row.photo_index for row in rows] == [0, 1]
        assert rows[0].post_id == post["id"]
        assert rows[0].viewer_key == f"u:{account['user']['id']}"
        assert rows[0].day == dt.datetime.now(dt.timezone.utc).date()
    finally:
        session.close()


def test_anonymous_photo_view_is_counted_once_per_photo_and_day(client):
    account = _register(client, "photo-anon@example.com")
    post = _publish(client, account["csrf"])
    client.cookies.clear()

    first = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=1")
    assert first.status_code == 200, first.text
    assert first.json() == {"views": 1, "counted": True, "post_views": 1}

    again = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=1")
    assert again.json() == {"views": 1, "counted": False, "post_views": 1}


def test_private_photo_view_is_hidden_from_other_visitors(client):
    account = _register(client, "photo-private@example.com")
    post = _publish(client, account["csrf"])

    from app.db import SessionLocal, SocialPost

    session = SessionLocal()
    try:
        row = session.get(SocialPost, post["id"])
        row.visibility = "private"
        session.commit()
    finally:
        session.close()

    owner = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=0")
    assert owner.status_code == 200, owner.text
    assert owner.json() == {"views": 1, "counted": True, "post_views": 1}

    client.cookies.clear()
    hidden = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=0")
    assert hidden.status_code == 404
    assert hidden.json()["detail"]["code"] == "no_encontrada"


def test_photo_view_for_missing_post_or_photo_is_404(client):
    account = _register(client, "photo-missing@example.com")
    post = _publish(client, account["csrf"])

    missing_post = client.post("/api/v2/posts/999999/photo-view")
    assert missing_post.status_code == 404
    assert missing_post.json()["detail"]["code"] == "no_encontrada"

    missing_photo = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=8")
    assert missing_photo.status_code == 404
    assert missing_photo.json()["detail"]["code"] == "no_encontrada"


def test_tenth_gallery_photo_is_reachable(client):
    account = _register(client, "photo-ten@example.com")
    post = _publish(
        client,
        account["csrf"],
        [{"url": f"/static/uploads/photo-{index}.png"} for index in range(10)],
    )

    last = client.post(f"/api/v2/posts/{post['id']}/photo-view?index=9")
    assert last.status_code == 200, last.text
    assert last.json()["counted"] is True


def test_post_detail_exposes_comment_and_share_counts(client):
    account = _register(client, "photo-social@example.com")
    post = _publish(client, account["csrf"])

    detail = client.get(f"/api/v2/posts/{post['id']}").json()["post"]
    assert detail["comments_count"] == 0
    assert detail["shares"] == 0

    comment = client.post(
        f"/api/v2/posts/{post['id']}/comments",
        json={"body": "Se ve en el visor"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert comment.status_code == 201, comment.text

    shared = client.post(
        f"/api/v2/posts/{post['id']}/share",
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert shared.status_code == 200, shared.text

    detail = client.get(f"/api/v2/posts/{post['id']}").json()["post"]
    assert detail["comments_count"] == 1
    assert detail["shares"] == 1


def test_comment_likes_toggle_and_are_listed_for_the_viewer(client):
    account = _register(client, "comment-like@example.com")
    post = _publish(client, account["csrf"])
    created = client.post(
        f"/api/v2/posts/{post['id']}/comments",
        json={"body": "Me gusta este comentario"},
        headers={"X-CSRF-Token": account["csrf"]},
    )
    comment_id = created.json()["comment"]

    listed = client.get(f"/api/v2/posts/{post['id']}/comments").json()["items"]
    assert listed[0]["likes"] == 0
    assert listed[0]["liked"] is False

    liked = client.post(
        f"/api/v2/comments/{comment_id}/like",
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert liked.status_code == 200, liked.text
    assert liked.json()["state"] == {
        "comment_id": comment_id,
        "liked": True,
        "likes": 1,
    }

    listed = client.get(f"/api/v2/posts/{post['id']}/comments").json()["items"]
    assert listed[0]["likes"] == 1
    assert listed[0]["liked"] is True

    unliked = client.post(
        f"/api/v2/comments/{comment_id}/like",
        headers={"X-CSRF-Token": account["csrf"]},
    )
    assert unliked.json()["state"] == {
        "comment_id": comment_id,
        "liked": False,
        "likes": 0,
    }
