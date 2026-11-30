"""Safety regressions for legacy private story media migration."""

from __future__ import annotations

import base64
import hashlib
import uuid

import pytest
from fastapi.testclient import TestClient

from app import story_media_migration, uploads
from app.db import Story, StoryView
from app.main import app


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": "Safety"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    data["email"] = email
    return data


def _login(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "clave-segura-123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _private(client: TestClient, email: str) -> dict:
    data = _register(client, email)
    response = client.patch(
        "/api/v2/account",
        json={"is_private": True},
        headers={"X-CSRF-Token": data["csrf"]},
    )
    assert response.status_code == 200, response.text
    return data


def _legacy_story(client: TestClient, session, author: dict, filename: str) -> Story:
    author = _login(client, author["email"])
    response = client.post(
        "/api/v2/stories",
        json={"body": "Legacy media"},
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert response.status_code == 201, response.text
    row = session.get(Story, response.json()["story"]["id"])
    assert row is not None
    row.media_url = f"{uploads.PUBLIC_UPLOADS_URL}/{filename}"
    session.commit()
    return row


def _write_public(filename: str) -> None:
    (uploads.UPLOADS_DIR / filename).write_bytes(PNG)


def _digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_private_only_migration_leaves_public_story_and_file_untouched(client, session):
    public_author = _register(client, "safety-public@example.com")
    private_author = _private(client, "safety-private@example.com")
    public_file = f"safety-public-{uuid.uuid4().hex}.png"
    private_file = f"safety-private-{uuid.uuid4().hex}.png"
    _write_public(public_file)
    _write_public(private_file)
    public_story = _legacy_story(client, session, public_author, public_file)
    private_story = _legacy_story(client, session, private_author, private_file)

    report = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=session.info.setdefault("backup", uploads.STORY_UPLOADS_DIR.parent / "backup"),
        apply=True,
        private_only=True,
    )

    assert report.errors == []
    assert report.updated == 1
    assert public_story.media_url == f"{uploads.PUBLIC_UPLOADS_URL}/{public_file}"
    assert private_story.media_url.startswith(uploads.STORY_MEDIA_PREFIX)
    assert (uploads.UPLOADS_DIR / public_file).is_file()
    assert (uploads.STORY_UPLOADS_DIR / private_file).is_file()


def test_default_is_private_only_and_public_requires_explicit_flag(client, session, tmp_path):
    public_author = _register(client, "safety-default-public@example.com")
    private_author = _private(client, "safety-default-private@example.com")
    public_file = f"safety-default-public-{uuid.uuid4().hex}.png"
    private_file = f"safety-default-private-{uuid.uuid4().hex}.png"
    _write_public(public_file)
    _write_public(private_file)
    public_story = _legacy_story(client, session, public_author, public_file)
    private_story = _legacy_story(client, session, private_author, private_file)
    backup = tmp_path / "backup"

    default = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup,
        apply=True,
    )
    assert default.errors == []
    assert default.updated == 1
    assert public_story.media_url == f"{uploads.PUBLIC_UPLOADS_URL}/{public_file}"
    assert private_story.media_url.startswith(uploads.STORY_MEDIA_PREFIX)

    with pytest.raises(ValueError, match="include_public=True"):
        story_media_migration.migrate_story_media(
            session,
            public_dir=uploads.UPLOADS_DIR,
            private_dir=uploads.STORY_UPLOADS_DIR,
            backup_dir=backup,
            private_only=False,
        )

    public_file_2 = f"safety-default-public-2-{uuid.uuid4().hex}.png"
    _write_public(public_file_2)
    public_story_2 = _legacy_story(client, session, public_author, public_file_2)
    explicit = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup,
        apply=True,
        include_public=True,
    )
    assert explicit.errors == []
    assert explicit.updated == 2
    assert public_story.media_url.startswith(uploads.STORY_MEDIA_PREFIX)
    assert public_story_2.media_url.startswith(uploads.STORY_MEDIA_PREFIX)


def test_shared_public_post_blocks_purge(client, session):
    private_author = _private(client, "safety-shared-private@example.com")
    public_author = _register(client, "safety-shared-public@example.com")
    filename = f"safety-shared-{uuid.uuid4().hex}.png"
    _write_public(filename)
    story = _legacy_story(client, session, private_author, filename)
    public_url = f"{uploads.PUBLIC_UPLOADS_URL}/{filename}"
    public_author = _login(client, public_author["email"])
    post = client.post(
        "/api/v2/posts",
        json={"body": "Public post", "media_url": public_url, "allow_feed_publish": True},
        headers={"X-CSRF-Token": public_author["csrf"]},
    )
    assert post.status_code == 201, post.text

    backup = uploads.STORY_UPLOADS_DIR.parent / f"backup-{uuid.uuid4().hex}"
    first = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup,
        apply=True,
        private_only=True,
    )
    assert first.errors == []
    assert story.media_url.startswith(uploads.STORY_MEDIA_PREFIX)

    second = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup,
        apply=True,
        purge_public=True,
        private_only=True,
    )
    assert second.purged == 0
    assert second.shared == 1
    assert second.errors
    assert (uploads.UPLOADS_DIR / filename).is_file()
    assert client.get(public_url).status_code == 200
    private_author = _login(client, private_author["email"])
    assert private_author["csrf"]
    assert client.get(f"/api/v2/stories/{story.id}/media").status_code == 200


def test_hash_mismatch_blocks_purge(client, session):
    author = _private(client, "safety-hash@example.com")
    filename = f"safety-hash-{uuid.uuid4().hex}.png"
    _write_public(filename)
    story = _legacy_story(client, session, author, filename)
    backup = uploads.STORY_UPLOADS_DIR.parent / f"backup-{uuid.uuid4().hex}"

    first = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup,
        apply=True,
        private_only=True,
    )
    assert first.hash_verified == 1
    private_path = uploads.STORY_UPLOADS_DIR / filename
    assert _digest(uploads.UPLOADS_DIR / filename) == _digest(private_path)
    private_path.write_bytes(b"tampered")

    second = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=backup,
        apply=True,
        purge_public=True,
        private_only=True,
    )
    assert second.purged == 0
    assert second.errors
    assert (uploads.UPLOADS_DIR / filename).is_file()
    assert story.media_url.startswith(uploads.STORY_MEDIA_PREFIX)


def test_migration_keeps_story_views_and_private_authorization(client, session):
    author = _private(client, "safety-relations@example.com")
    viewer = _register(client, "safety-viewer@example.com")
    filename = f"safety-relations-{uuid.uuid4().hex}.png"
    _write_public(filename)
    story = _legacy_story(client, session, author, filename)
    session.add(StoryView(story_id=story.id, user_id=viewer["user"]["id"]))
    session.commit()

    report = story_media_migration.migrate_story_media(
        session,
        public_dir=uploads.UPLOADS_DIR,
        private_dir=uploads.STORY_UPLOADS_DIR,
        backup_dir=uploads.STORY_UPLOADS_DIR.parent / f"backup-{uuid.uuid4().hex}",
        apply=True,
        private_only=True,
    )
    assert report.errors == []
    assert session.query(StoryView).filter_by(story_id=story.id).count() == 1
    assert session.get(Story, story.id) is not None

    owner = client.get(f"/api/v2/stories/{story.id}/media")
    assert owner.status_code == 200
    assert owner.content == PNG

    client.cookies.clear()
    guest = client.get(f"/api/v2/stories/{story.id}/media")
    assert guest.status_code == 404
