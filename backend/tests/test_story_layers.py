"""Historias con capas normalizadas, audio de catalogo y reacciones."""

from __future__ import annotations

import base64
import datetime as dt
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app import uploads
from app.db import Story, StoryHighlight, StoryHighlightItem, StoryReaction, StoryView
from app.main import app
from app.story_lifecycle import purge_expired_stories, purge_orphan_story_media

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
AUDIO = {
    "provider": "itunes",
    "trackId": "12345",
    "previewUrl": "https://audio-ssl.itunes.apple.com/apple-assets/song.m4a",
    "startMs": 5000,
    "title": "Tema real",
    "artist": "Artista real",
    "artwork": "https://is1-ssl.mzstatic.com/image/thumb/abc/300x300bb.jpg",
    "store": "https://music.apple.com/es/song/12345",
}


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str, name: str) -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _login(client: TestClient, email: str) -> dict:
    client.cookies.clear()
    response = client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "clave-segura-123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def _upload(client: TestClient, csrf: str, name: str = "story.png") -> str:
    response = client.post(
        "/api/v2/uploads/story-media",
        files={"file": (name, PNG, "image/png")},
        headers=_headers(csrf),
    )
    assert response.status_code == 200, response.text
    return response.json()["media_key"]


def _create_story(client: TestClient, csrf: str, **overrides) -> dict:
    media = _upload(client, csrf)
    poster = _upload(client, csrf, "poster.png")
    payload = {
        "body": "",
        "media_url": media,
        "poster_url": poster,
        "media_kind": "image",
        "visibility": "public",
        "layers": [
            {
                "id": "text-1",
                "kind": "text",
                "x": 2,
                "y": -1,
                "scale": 9,
                "rotate": 0.2,
                "text": "  Booyah   real  ",
                "style": 9,
                "highlight": 9,
                "align": "right",
            },
            {"id": "sticker-1", "kind": "sticker", "sticker": "🔥", "x": 0.5, "y": 0.6},
            {"id": "time-1", "kind": "time", "x": 0.5, "y": 0.1},
            {"id": "loc-1", "kind": "location", "label": "  Bermuda  ", "x": 0.5, "y": 0.8},
        ],
        "audio": AUDIO,
        **overrides,
    }
    response = client.post("/api/v2/stories", json=payload, headers=_headers(csrf))
    assert response.status_code == 201, response.text
    return response.json()["story"]


def test_story_layers_audio_poster_and_reactions(client):
    auth = _register(client, "layers@example.com", "Capas")
    story = _create_story(client, auth["csrf"])

    assert story["layers"][0]["text"] == "Booyah real"
    assert story["layers"][0]["x"] == 1.2
    assert story["layers"][0]["y"] == -0.2
    assert story["layers"][0]["scale"] == 4
    assert story["layers"][0]["style"] == 2
    assert story["layers"][0]["highlight"] == 6
    assert story["audio"]["trackId"] == "12345"
    assert story["audio"]["startMs"] == 5000
    assert story["poster_url"].endswith("/poster")

    poster = client.get(story["poster_url"])
    assert poster.status_code == 200
    assert poster.headers["content-type"].startswith("image/")
    assert poster.content == PNG

    listed = client.get("/api/v2/stories").json()["items"]
    found = next(item for item in listed if item["id"] == story["id"])
    assert len(found["layers"]) == 4
    assert found["reactions"] == {"heart": 0, "fire": 0, "clap": 0, "wow": 0}

    reacted = client.post(
        f"/api/v2/stories/{story['id']}/reaction",
        json={"kind": "fire"},
        headers=_headers(auth["csrf"]),
    )
    assert reacted.status_code == 200, reacted.text
    assert reacted.json()["reactions"]["fire"] == 1
    assert reacted.json()["my_reaction"] == "fire"

    listed = client.get("/api/v2/stories").json()["items"]
    found = next(item for item in listed if item["id"] == story["id"])
    assert found["reactions"]["fire"] == 1
    assert found["my_reaction"] == "fire"

    removed = client.delete(
        f"/api/v2/stories/{story['id']}/reaction", headers=_headers(auth["csrf"])
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["my_reaction"] is None


def test_audio_outside_provider_is_rejected(client):
    auth = _register(client, "bad-audio@example.com", "Audio")
    media = _upload(client, auth["csrf"])
    response = client.post(
        "/api/v2/stories",
        json={
            "body": "",
            "media_url": media,
            "layers": [],
            "audio": {**AUDIO, "previewUrl": "https://evil.example/song.mp3"},
        },
        headers=_headers(auth["csrf"]),
    )
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == "audio_invalido"


def test_private_story_is_hidden_from_other_accounts(client):
    author = _register(client, "private-story@example.com", "Privada")
    story = _create_story(client, author["csrf"], visibility="private")
    _register(client, "outsider-story@example.com", "Fuera")

    listed = client.get("/api/v2/stories").json()["items"]
    assert all(item["id"] != story["id"] for item in listed)
    assert client.get(f"/api/v2/stories/{story['id']}/media").status_code == 404
    assert client.get(f"/api/v2/stories/{story['id']}/poster").status_code == 404

    _login(client, "private-story@example.com")
    own = client.get("/api/v2/stories").json()["items"]
    assert any(item["id"] == story["id"] for item in own)


def test_purge_expired_story_removes_rows_and_media(client, session):
    auth = _register(client, "purge-story@example.com", "Purga")
    story = _create_story(client, auth["csrf"])
    row = session.get(Story, story["id"])
    assert row is not None
    media_path = uploads.story_media_path(row.media_url, owner_id=row.user_id)
    poster_path = uploads.story_media_path(row.poster_url, owner_id=row.user_id)
    assert media_path and media_path.is_file()
    assert poster_path and poster_path.is_file()
    session.add(StoryView(story_id=row.id, user_id=row.user_id))
    session.add(StoryReaction(story_id=row.id, user_id=row.user_id, kind="heart"))
    row.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)
    session.commit()

    report = purge_expired_stories(session)
    assert report.expired == 1
    assert report.deleted_views == 1
    assert report.deleted_reactions == 1
    assert session.get(Story, story["id"]) is None
    assert not media_path.exists()
    assert not poster_path.exists()


def test_orphan_story_media_is_removed_only_when_unreferenced(session):
    root = uploads.STORY_UPLOADS_DIR
    root.mkdir(parents=True, exist_ok=True)
    orphan = root / "orphan-story-file.jpg"
    orphan.write_bytes(PNG)
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=4)).timestamp()
    os.utime(orphan, (old, old))

    report = purge_orphan_story_media(session, min_age_seconds=3600)
    assert report.orphan_files == 1
    assert not orphan.exists()


def test_purge_preserves_expired_story_while_it_is_highlighted(client, session):
    author = _register(client, "purge-highlight@example.com", "Archivo")
    story = _create_story(client, author["csrf"], body="Historia guardada")
    story_id = story["id"]
    row = session.get(Story, story_id)
    row.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)
    session.commit()

    highlight = StoryHighlight(user_id=author["user"]["id"], title="Recuerdos")
    session.add(highlight)
    session.flush()
    session.add(StoryHighlightItem(highlight_id=highlight.id, story_id=story_id, position=0))
    session.commit()

    report = purge_expired_stories(session, retention_days=0)
    assert report.preserved_highlights == 1
    assert session.get(Story, story_id) is not None

    session.query(StoryHighlightItem).filter(StoryHighlightItem.highlight_id == highlight.id).delete()
    session.delete(session.get(StoryHighlight, highlight.id))
    session.commit()
    purge_expired_stories(session, retention_days=0)
    assert session.get(Story, story_id) is None
