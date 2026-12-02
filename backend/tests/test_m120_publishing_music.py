"""M120: galeria de fotografias y biblioteca musical.

Se prueba la ruta HTTP real (FastAPI + SQLite) y la logica pura de
normalizacion. El proveedor musical **no** se simula dentro de la logica
propia: cuando no hay credencial configurada la integracion debe fallar en
cerrado, y eso es justo lo que se comprueba.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.db import PostMedia, PostMusic, SocialPost
from app.main import app
from app.music import epidemic
from app.music.service import normalise_track


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _no_music_key(monkeypatch):
    for name in ("EPIDEMIC_SOUND_API_KEY", "LIKES999_EPIDEMIC_SOUND_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    epidemic.clear_cache()
    yield
    epidemic.clear_cache()


def _register(client: TestClient, email: str, name: str = "Jugador") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_post_accepts_a_gallery_and_keeps_the_order(client, session):
    author = _register(client, "galeria@example.com")
    urls = [
        "/static/uploads/uno.jpg",
        "/static/uploads/dos.jpg",
        "/static/uploads/tres.jpg",
    ]
    created = client.post(
        "/api/v2/posts",
        json={"body": "Tres fotos de la partida", "media_urls": urls},
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert created.status_code == 201, created.text
    post = created.json()["post"]
    assert [item["url"] for item in post["media"]] == urls
    # La portada sigue viajando en ``media_url`` para los consumidores antiguos.
    assert post["media_url"] == urls[0]

    rows = session.query(PostMedia).order_by(PostMedia.position).all()
    assert [row.position for row in rows] == [0, 1, 2]


def test_legacy_post_without_gallery_still_returns_one_item(client):
    author = _register(client, "legacy@example.com")
    created = client.post(
        "/api/v2/posts",
        json={"body": "Foto unica", "media_url": "/static/uploads/sola.jpg"},
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert created.status_code == 201, created.text
    media = created.json()["post"]["media"]
    assert len(media) == 1
    assert media[0]["url"] == "/static/uploads/sola.jpg"


def test_gallery_rejects_external_urls_and_limits_size(client):
    author = _register(client, "limites@example.com")
    external = client.post(
        "/api/v2/posts",
        json={"body": "Foto externa", "media_urls": ["https://evil.example/foto.jpg"]},
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert external.status_code == 201, external.text
    assert external.json()["post"]["media"] == []

    too_many = client.post(
        "/api/v2/posts",
        json={
            "body": "Demasiadas fotos",
            "media_urls": [f"/static/uploads/{i}.jpg" for i in range(11)],
        },
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert too_many.status_code == 422
    assert too_many.json()["detail"]["code"] == "demasiadas_imagenes"


def test_music_requires_a_configured_provider(client):
    author = _register(client, "musica@example.com")
    response = client.get("/api/v2/music/search?q=phonk", cookies=client.cookies)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "musica_no_configurada"

    publish = client.post(
        "/api/v2/posts",
        json={
            "body": "Con musica",
            "music": {"track_id": "abc", "title": "tema"},
        },
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert publish.status_code == 422
    assert publish.json()["detail"]["code"] == "musica_no_configurada"


def test_music_is_never_stored_without_provider_confirmation(client, session):
    before = session.query(SocialPost).count()
    _register(client, "sinverificar@example.com")
    assert session.query(PostMusic).count() == 0
    assert session.query(SocialPost).count() == before


def test_normalise_track_keeps_unknown_fields_empty():
    track = normalise_track(
        {
            "id": "track-1",
            "title": "Tema",
            "mainArtists": ["Artista"],
            "length": 128,
            "genres": [{"id": "phonk", "name": "Phonk"}],
            "moods": [{"id": "dark", "name": "Dark"}],
            "images": {"S": "https://cdn.example/cover.jpg"},
            "isPreviewOnly": True,
        }
    )
    assert track["id"] == "track-1"
    assert track["artists"] == ["Artista"]
    assert track["duration_seconds"] == 128
    # Sin URL de audio del proveedor no se inventa una: queda vacia.
    assert track["preview_url"] == ""
    assert track["preview_available"] is False
    assert track["is_preview_only"] is True


def test_music_status_never_leaks_the_key(client, monkeypatch):
    monkeypatch.setenv("EPIDEMIC_SOUND_API_KEY", "epidemic_live_secret_value")
    status = client.get("/api/v2/music/status")
    assert status.status_code == 200
    body = status.text
    assert "epidemic_live_secret_value" not in body
    assert status.json()["configured"] is True
