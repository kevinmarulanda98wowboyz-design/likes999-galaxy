"""Private story media: authorization, isolation and compatibility."""

from __future__ import annotations

import base64
import datetime as dt
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import story_media_migration, uploads
from app.db import Story, User
from app.main import app


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 40


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str, name: str = "Media") -> dict:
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


def _login(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "clave-segura-123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def _upload_story(client: TestClient, csrf: str, name: str = "story.png") -> str:
    response = client.post(
        "/api/v2/uploads/story-image",
        files={"file": (name, PNG, "image/png")},
        headers=_headers(csrf),
    )
    assert response.status_code == 200, response.text
    key = response.json()["media_key"]
    assert key.startswith(uploads.STORY_MEDIA_PREFIX)
    return key


def _create_story(client: TestClient, csrf: str, media_key: str) -> dict:
    response = client.post(
        "/api/v2/stories",
        json={"body": "Historia con imagen", "media_url": media_key},
        headers=_headers(csrf),
    )
    assert response.status_code == 201, response.text
    return response.json()["story"]


def _assert_private_404(response) -> None:
    assert response.status_code == 404, response.text
    assert "no esta disponible" in response.text


def test_private_namespace_cannot_be_nested_inside_public(tmp_path):
    public = tmp_path / "uploads"
    public.mkdir()
    with pytest.raises(uploads.UploadConfigError):
        uploads._story_uploads_path(str(public / "stories"), public)


def test_seed_story_assets_keep_their_public_url(client, session):
    author = _register(client, "media-seed@example.com", "Semilla")
    now = dt.datetime.now(dt.timezone.utc)
    story = Story(
        user_id=author["user"]["id"],
        body="Historia semilla",
        media_url="/v2/assets/stitch/avatar-3.png",
        created_at=now,
        expires_at=now + dt.timedelta(hours=1),
    )
    session.add(story)
    session.commit()

    response = client.get("/api/v2/stories")
    assert response.status_code == 200, response.text
    row = next(item for item in response.json()["items"] if item["id"] == story.id)
    assert row["media_url"] == "/v2/assets/stitch/avatar-3.png"


def test_private_story_media_authorization_matrix(client, session):
    author = _register(client, "media-author@example.com", "Autora")
    author_id = author["user"]["id"]
    _register(client, "media-follower@example.com", "Seguidora")
    _register(client, "media-outsider@example.com", "Externo")
    _register(client, "media-mod@example.com", "Moderador")

    client.cookies.clear()
    author = _login(client, "media-author@example.com")
    assert client.patch(
        "/api/v2/account",
        json={"is_private": True},
        headers=_headers(author["csrf"]),
    ).status_code == 200

    key = _upload_story(client, author["csrf"])
    story = _create_story(client, author["csrf"], key)
    story_id = story["id"]
    media_url = story["media_url"]
    assert media_url == f"/api/v2/stories/{story_id}/media"

    owner = client.get(media_url)
    assert owner.status_code == 200
    assert owner.headers["content-type"].startswith("image/png")
    assert owner.headers["cache-control"] == "private, no-store"
    assert owner.content == PNG

    client.cookies.clear()
    follower = _login(client, "media-follower@example.com")
    followed = client.post(
        f"/api/v2/profiles/{author_id}/follow",
        headers=_headers(follower["csrf"]),
    )
    assert followed.status_code == 200, followed.text
    allowed = client.get(media_url)
    assert allowed.status_code == 200
    assert allowed.content == PNG

    client.cookies.clear()
    outsider = _login(client, "media-outsider@example.com")
    assert outsider["csrf"]
    _assert_private_404(client.get(media_url))

    client.cookies.clear()
    _assert_private_404(client.get(media_url))

    client.cookies.clear()
    moderator = _login(client, "media-mod@example.com")
    row = session.get(User, moderator["user"]["id"])
    assert row is not None
    row.is_moderator = True
    session.commit()
    _assert_private_404(client.get(media_url))
    deleted = client.delete(f"/api/v2/stories/{story_id}", headers=_headers(moderator["csrf"]))
    assert deleted.status_code == 200, deleted.text

    client.cookies.clear()
    author = _login(client, "media-author@example.com")
    assert author["csrf"]
    _assert_private_404(client.get(media_url))


def test_public_story_media_and_private_file_isolation(client, session):
    author = _register(client, "public-media@example.com", "Publica")
    author_id = author["user"]["id"]
    key = _upload_story(client, author["csrf"])
    story = _create_story(client, author["csrf"], key)
    story_id = story["id"]
    media_url = story["media_url"]
    filename = uploads.parse_story_media_key(key, owner_id=author_id)
    assert filename is not None
    private_path = uploads.STORY_UPLOADS_DIR / filename
    assert private_path.is_file()
    assert uploads.STORY_UPLOADS_DIR != uploads.UPLOADS_DIR
    assert not private_path.is_relative_to(uploads.UPLOADS_DIR)

    client.cookies.clear()
    guest = client.get(media_url)
    assert guest.status_code == 200
    assert guest.headers["cache-control"] == "private, no-store"
    assert guest.content == PNG

    assert client.get(f"/static/uploads/{filename}").status_code == 404
    assert client.get(f"/static/story-uploads/{filename}").status_code == 404

    row = session.get(Story, story_id)
    assert row is not None
    row.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
    session.commit()
    _assert_private_404(client.get(media_url))

    client.cookies.clear()
    author = _login(client, "public-media@example.com")
    key2 = _upload_story(client, author["csrf"], "missing.png")
    story2 = _create_story(client, author["csrf"], key2)
    filename2 = uploads.parse_story_media_key(key2, owner_id=author_id)
    assert filename2 is not None
    (uploads.STORY_UPLOADS_DIR / filename2).unlink()
    _assert_private_404(client.get(story2["media_url"]))

    # A caller cannot swap the story id to obtain another user's private file.
    other = _register(client, "public-media-other@example.com", "Otra")
    assert client.patch(
        "/api/v2/account",
        json={"is_private": True},
        headers=_headers(other["csrf"]),
    ).status_code == 200
    other_key = _upload_story(client, other["csrf"], "other.png")
    other_story = _create_story(client, other["csrf"], other_key)
    other_id = other_story["id"]
    client.cookies.clear()
    _assert_private_404(client.get(f"/api/v2/stories/{other_id}/media"))
    assert story_id != other_id


def test_public_media_and_other_uploads_keep_working(client):
    author = _register(client, "compat-media@example.com", "Compat")
    public_image = client.post(
        "/api/v2/uploads/image",
        files={"file": ("public.png", PNG, "image/png")},
        headers=_headers(author["csrf"]),
    )
    assert public_image.status_code == 200, public_image.text
    public_url = public_image.json()["url"]
    assert public_url.startswith("/static/uploads/")
    assert client.get(public_url).status_code == 200

    avatar = client.patch(
        "/api/v2/account",
        json={"avatar_url": public_url},
        headers=_headers(author["csrf"]),
    )
    assert avatar.status_code == 200, avatar.text
    assert client.get("/api/v2/session").json()["user"]["avatar"] == public_url
    assert client.get(public_url).status_code == 200

    post = client.post(
        "/api/v2/posts",
        json={"body": "Post con imagen", "media_url": public_url, "allow_feed_publish": True},
        headers=_headers(author["csrf"]),
    )
    assert post.status_code == 201, post.text
    post_data = post.json()["post"]
    assert post_data["media_url"] == public_url
    assert client.get(post_data["media_url"]).status_code == 200

    clip = client.post(
        "/api/v2/uploads/video",
        files={"file": ("clip.mp4", MP4, "video/mp4")},
        headers=_headers(author["csrf"]),
    )
    assert clip.status_code == 200, clip.text
    assert client.get(clip.json()["url"]).status_code == 200

    # New stories cannot point at the public namespace.
    rejected = client.post(
        "/api/v2/stories",
        json={"body": "No debe usar media publica", "media_url": public_url},
        headers=_headers(author["csrf"]),
    )
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["detail"]["code"] == "media_invalida"


def test_story_media_key_is_bound_to_owner(client):
    author = _register(client, "key-author@example.com", "Autor")
    key = _upload_story(client, author["csrf"], "bound.png")
    other = _register(client, "key-other@example.com", "Otro")
    rejected = client.post(
        "/api/v2/stories",
        json={"body": "Intento ajeno", "media_url": key},
        headers=_headers(other["csrf"]),
    )
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["detail"]["code"] == "media_invalida"


def test_story_media_migration_copy_purge_and_idempotence(client, session, tmp_path):
    author = _register(client, "migration-media@example.com", "Migracion")
    story = client.post(
        "/api/v2/stories",
        json={"body": "Legacy"},
        headers=_headers(author["csrf"]),
    ).json()["story"]
    story_id = story["id"]
    filename = f"legacy-{uuid.uuid4().hex}.png"
    public_file = uploads.UPLOADS_DIR / filename
    public_file.write_bytes(PNG)
    row = session.get(Story, story_id)
    assert row is not None
    row.media_url = f"/static/uploads/{filename}"
    session.commit()
    assert client.get(f"/api/v2/stories/{story_id}/media").status_code == 200
    assert client.get(f"/static/uploads/{filename}").status_code == 200

    backup_dir = tmp_path / "backup"
    report = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup_dir,
        apply=True,
        include_public=True,
    )
    assert report.errors == []
    assert report.copied == 1
    assert report.updated == 1
    assert row.media_url.startswith(uploads.STORY_MEDIA_PREFIX)
    assert (uploads.STORY_UPLOADS_DIR / filename).is_file()
    assert public_file.is_file()
    assert (backup_dir / filename).is_file()

    # The protected endpoint works, while the old public URL still exists in
    # phase one by design (non-destructive migration).
    assert client.get(f"/api/v2/stories/{story_id}/media").status_code == 200
    assert client.get(f"/static/uploads/{filename}").status_code == 200

    second = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup_dir,
        apply=True,
        include_public=True,
    )
    assert second.copied == 0
    assert second.updated == 0
    assert second.errors == []

    purged = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup_dir,
        apply=True,
        include_public=True,
        purge_public=True,
    )
    assert purged.errors == []
    assert purged.purged == 1
    assert not public_file.exists()
    assert (backup_dir / filename).is_file()
    assert client.get(f"/static/uploads/{filename}").status_code == 404
    assert client.get(f"/api/v2/stories/{story_id}/media").status_code == 200

    again = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup_dir,
        apply=True,
        include_public=True,
        purge_public=True,
    )
    assert again.purged == 0
    assert again.errors == []


def test_migration_keeps_original_when_file_is_missing(client, session, tmp_path):
    author = _register(client, "migration-missing@example.com", "SinArchivo")
    story = client.post(
        "/api/v2/stories",
        json={"body": "Sin archivo"},
        headers=_headers(author["csrf"]),
    ).json()["story"]
    row = session.get(Story, story["id"])
    assert row is not None
    row.media_url = "/static/uploads/no-existe.png"
    session.commit()

    report = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=tmp_path / "backup",
        apply=True,
        include_public=True,
        purge_public=True,
    )
    assert report.errors
    assert row.media_url == "/static/uploads/no-existe.png"
    assert not (uploads.STORY_UPLOADS_DIR / "no-existe.png").exists()
