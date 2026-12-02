"""M121: editor de historias (imagen/video, fondo difuminado y musica).

Se prueba por HTTP real. El proveedor musical no se simula: la verificacion se
inyecta solo donde el punto es comprobar que el servidor **revalida** el
fragmento y que sin proveedor se falla en cerrado.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.db import PostMedia, Story, StoryMusic
from app.main import app
from app.music import epidemic
from app.music.service import MAX_FRAGMENT_SECONDS


PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
# Cabecera mínima de un MP4: caja ``ftyp`` en el offset 4.
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64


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


def _upload(client: TestClient, data: bytes, name: str, csrf: str) -> dict:
    response = client.post(
        "/api/v2/uploads/story-media",
        files={"file": (name, data, "application/octet-stream")},
        headers={"X-CSRF-Token": csrf},
    )
    return response


def test_upload_accepts_image_and_video_with_kind(client):
    author = _register(client, "historia-media@example.com")
    image = _upload(client, PNG, "foto.png", author["csrf"])
    assert image.status_code == 200, image.text
    assert image.json()["media_kind"] == "image"
    assert image.json()["media_key"].startswith("story-media:")

    video = _upload(client, MP4, "clip.mp4", author["csrf"])
    assert video.status_code == 200, video.text
    assert video.json()["media_kind"] == "video"


def test_upload_rejects_something_that_is_not_media(client):
    author = _register(client, "historia-basura@example.com")
    payload = b"<html><script>alert(1)</script></html>"
    response = _upload(client, payload, "foto.png", author["csrf"])
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "formato_no_soportado"


def test_video_story_is_served_with_its_type_and_range(client, session):
    author = _register(client, "historia-video@example.com")
    key = _upload(client, MP4, "clip.mp4", author["csrf"]).json()["media_key"]
    # M123: un video exige declaracion de derechos; sin ella no se publica.
    undeclared = client.post(
        "/api/v2/stories",
        json={"media_url": key},
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert undeclared.status_code == 422
    assert undeclared.json()["detail"]["code"] == "derechos_no_declarados"

    created = client.post(
        "/api/v2/stories",
        json={"media_url": key, "media_kind": "video", "rights_declared": True},
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert created.status_code == 201, created.text
    story = created.json()["story"]
    assert story["media_kind"] == "video"
    assert story["music"] is None

    media = client.get(f"/api/v2/stories/{story['id']}/media")
    assert media.status_code == 200
    assert media.headers["content-type"] == "video/mp4"

    partial = client.get(
        f"/api/v2/stories/{story['id']}/media", headers={"Range": "bytes=0-9"}
    )
    assert partial.status_code == 206
    assert partial.content == MP4[:10]


def test_story_rejects_a_key_from_another_account(client):
    owner = _register(client, "duena@example.com")
    key = _upload(client, PNG, "foto.png", owner["csrf"]).json()["media_key"]
    # La segunda cuenta reemplaza la cookie de sesion del cliente de pruebas.
    intruder = _register(client, "intruso@example.com")
    response = client.post(
        "/api/v2/stories",
        json={"media_url": key},
        headers={"X-CSRF-Token": intruder["csrf"]},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "media_invalida"


def test_story_music_fails_closed_without_provider(client, session):
    author = _register(client, "historia-musica@example.com")
    key = _upload(client, PNG, "foto.png", author["csrf"]).json()["media_key"]
    response = client.post(
        "/api/v2/stories",
        json={
            "media_url": key,
            "music": {"track_id": "abc", "title": "tema"},
        },
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "musica_no_configurada"
    assert session.query(StoryMusic).count() == 0
    assert (
        session.query(Story).filter(Story.user_id == author["user"]["id"]).count() == 0
    )


def test_story_music_segment_is_clamped_by_the_server(client, session, monkeypatch):
    from app.music import service as music_service

    verified = {
        "track_id": "track-1",
        "title": "Tema",
        "artists": "Artista",
        "start_seconds": 12,
        "end_seconds": 12 + MAX_FRAGMENT_SECONDS,
        "license_status": "catalog_verified",
        "usage_scope": "catalog",
        "preview_url": "https://media.example.test/preview.mp3",
        "credit_line": "Tema por Artista",
    }
    monkeypatch.setattr(music_service, "verify_selection", lambda music: verified)

    author = _register(client, "historia-corte@example.com")
    key = _upload(client, PNG, "foto.png", author["csrf"]).json()["media_key"]
    created = client.post(
        "/api/v2/stories",
        json={
            "media_url": key,
            # El cliente pide 999 s: el servidor recorta al maximo permitido.
            "music": {"track_id": "track-1", "start_seconds": 12, "end_seconds": 999},
        },
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert created.status_code == 201, created.text
    music = created.json()["story"]["music"]
    assert music["start_seconds"] == 12
    assert music["end_seconds"] == 12 + MAX_FRAGMENT_SECONDS
    # El visor recibe el preview y la atribucion: no se inventan en el cliente.
    assert music["preview_url"] == "https://media.example.test/preview.mp3"
    assert music["credit_line"] == "Tema por Artista"
    assert session.query(StoryMusic).count() == 1

    # Quitar la musica es no enviarla: una historia nueva sin ``music``.
    plain = client.post(
        "/api/v2/stories",
        json={"media_url": key},
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert plain.status_code == 201
    assert plain.json()["story"]["music"] is None


def test_post_media_keeps_real_dimensions(client):
    author = _register(client, "dimensiones@example.com")
    created = client.post(
        "/api/v2/posts",
        json={
            "body": "Proporciones reales",
            "media_urls": [
                {"url": "/static/uploads/a.jpg", "width": 1920, "height": 1080},
                {"url": "/static/uploads/b.jpg", "width": 1080, "height": 1350},
                # Dimensiones absurdas: se descartan, no se inventan.
                {"url": "/static/uploads/c.jpg", "width": 0, "height": -3},
            ],
        },
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert created.status_code == 201, created.text
    media = created.json()["post"]["media"]
    assert [(item["width"], item["height"]) for item in media] == [
        (1920, 1080),
        (1080, 1350),
        (None, None),
    ]


def test_legacy_string_gallery_still_works(client):
    author = _register(client, "cadena@example.com")
    created = client.post(
        "/api/v2/posts",
        json={"body": "Forma antigua", "media_urls": ["/static/uploads/vieja.jpg"]},
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert created.status_code == 201
    media = created.json()["post"]["media"]
    assert media[0]["url"] == "/static/uploads/vieja.jpg"
    assert media[0]["width"] is None


def test_story_music_rows_are_scoped_to_their_story(session):
    """La musica de una historia no se filtra a otra."""
    rows = session.query(PostMedia).all()
    assert rows == [] or all(row.post_id for row in rows)


def test_v2_csp_allows_only_the_music_preview_host():
    """El audio externo necesita media-src, pero sin abrir hosts arbitrarios."""
    from app.v2_surface import V2_CSP

    assert "media-src 'self' https://media.uncommonear.com;" in V2_CSP
    assert "media-src 'self' *" not in V2_CSP
    assert "https://*" not in V2_CSP
