"""M93 — marcos de avatar (Obsidiana, Brasa, Neon).

Cubre la funcion de punta a punta con cuentas reales, sin mocks: el catalogo,
el guardia de escritura, la ruta POST con CSRF y, sobre todo, que el marco
elegido se pinte de verdad en el perfil y en el feed.

El invariante que fijan estas pruebas: una clave fuera de la coleccion nunca
llega a ``users.frame``, y el estado guardado es la unica fuente del marco.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import accounts, db as db_module
from app.main import app
from app.profile_page import FRAMES, frame_style, is_valid_frame, resolve_frame


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def session(temp_db):
    s = db_module.SessionLocal()
    try:
        yield s
    finally:
        s.close()


def _register(client: TestClient, email: str = "frame@test.com") -> None:
    client.post(
        "/cuenta/registro",
        data={"email": email, "password": "secreto-1234", "csrf_token": "", "terms": "si"},
        follow_redirects=False,
    )


def _login(client: TestClient, email: str = "frame@test.com") -> None:
    client.post(
        "/cuenta/entrar",
        data={"email": email, "password": "secreto-1234", "csrf_token": "", "terms": "si"},
        follow_redirects=False,
    )


def _csrf_from(client: TestClient, path: str = "/cuenta/perfil") -> str:
    html = client.get(path).text
    marker = 'name="csrf_token" value="'
    start = html.index(marker) + len(marker)
    return html[start : html.index('"', start)]


def test_catalog_has_the_three_frames():
    keys = {f.key for f in FRAMES}
    assert {"obsidiana", "brasa", "neon"} <= keys


def test_is_valid_frame_accepts_empty_and_known_keys():
    assert is_valid_frame("")
    assert all(is_valid_frame(f.key) for f in FRAMES)
    assert not is_valid_frame("oro")
    assert not is_valid_frame("<script>")


def test_frame_style_empty_for_unknown_and_present_for_known():
    assert frame_style("") == ""
    assert frame_style("inexistente") == ""
    style = frame_style("brasa")
    assert "box-shadow" in style
    assert resolve_frame("brasa").ring in style


def test_set_frame_rejects_unknown_key(session):
    user, _ = accounts.register(session, email="guard@test.com", password="secreto-1234")
    assert accounts.set_frame(session, user, "inventado") is False
    assert (user.frame or "") == ""
    assert accounts.set_frame(session, user, "neon") is True
    assert user.frame == "neon"
    # Vacio es legitimo: es la forma de quitarse el marco.
    assert accounts.set_frame(session, user, "") is True
    assert user.frame == ""


def test_post_frame_persists_and_renders(client):
    _register(client)
    _login(client)
    csrf = _csrf_from(client)

    r = client.post(
        "/cuenta/perfil/marco",
        data={"csrf_token": csrf, "frame": "brasa"},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    html = client.get("/cuenta/perfil").text
    # El aro del marco elegido acompana al avatar grande del perfil.
    assert frame_style("brasa") in html
    # Y el selector muestra la coleccion entera.
    for f in FRAMES:
        assert f.label in html
    assert "Sin marco" in html


def test_post_frame_requires_csrf(client):
    _register(client)
    _login(client)
    r = client.post(
        "/cuenta/perfil/marco",
        data={"csrf_token": "falso", "frame": "neon"},
        follow_redirects=False,
    )
    assert r.status_code == 403


def test_post_frame_rejects_unknown_key_without_persisting(client, session):
    _register(client)
    _login(client)
    csrf = _csrf_from(client)
    client.post(
        "/cuenta/perfil/marco",
        data={"csrf_token": csrf, "frame": "diamante"},
        follow_redirects=False,
    )
    from sqlalchemy import select

    from app.db import User

    session.expire_all()
    user = session.scalar(select(User).where(User.email == "frame@test.com"))
    assert (user.frame or "") == ""


def test_author_chip_carries_frame_into_the_feed(session):
    """El marco viaja con el autor hasta el feed, sin una consulta extra."""
    from app import social_feed

    user, _ = accounts.register(session, email="feedframe@test.com", password="secreto-1234")
    accounts.set_frame(session, user, "neon")
    chip = social_feed._author_chip(session, user.id)
    assert chip["frame"] == "neon"
