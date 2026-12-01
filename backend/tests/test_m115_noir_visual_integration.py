"""M115 — integracion visual del kit GRIID Noir en las superficies reales."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import chrome
from app.griid_assets import noir_url
from app.main import app
from app.profile_page import _noir_collection, avatar_svg


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def _register(client: TestClient, email: str = "noir-ui@test.com") -> None:
    client.post(
        "/cuenta/registro",
        data={"email": email, "password": "secreto-1234", "csrf_token": "", "terms": "si"},
        follow_redirects=False,
    )


def test_noir_library_is_reachable_with_the_revision():
    url = noir_url("banners/misiones.svg")
    assert url.startswith("/static/design/noir/banners/misiones.svg?v=")


def test_noir_avatar_is_an_image_from_the_library():
    html = avatar_svg("noir-nova", size=44)
    assert "<img" in html
    assert "avatars/nova.svg" in html
    assert 'width="44"' in html


def test_section_accent_and_banner_tokens_are_in_the_shared_sheet():
    css = chrome.PREMIUM_STYLE
    for marker in (
        "--noir-accent",
        'body[data-noir="misiones"]',
        "banners/misiones.svg",
        "empty/rewards.svg",
        ".noir-shelf-grid{",
        ".pfw .pcard{display:block}",
        ".avcell .avsvg{width:44px",
    ):
        assert marker in css, marker


def test_every_shelf_asset_exists_on_disk():
    base = Path(chrome.__file__).parent / "static" / "design" / "noir"
    for rel in (
        "badges/founder.svg",
        "badges/verified.svg",
        "badges/vip.svg",
        "badges/creator.svg",
        "medals/energy.svg",
        "medals/silver.svg",
        "medals/gold.svg",
        "medals/crystal.svg",
    ):
        assert (base / rel).is_file(), rel
    assert "medals/energy.svg" in _noir_collection()


def test_primary_surfaces_declare_their_noir_section(client):
    cases = {
        "/galaxy": 'data-noir="home"',
        "/comunidad": 'data-noir="comunidad"',
        "/misiones": 'data-noir="misiones"',
        "/recompensas": 'data-noir="recompensas"',
        "/planes": 'data-noir="planes"',
        "/buscar": 'data-noir="buscar"',
    }
    for path, marker in cases.items():
        response = client.get(path)
        assert response.status_code == 200, path
        assert marker in response.text, path


def test_profile_shows_the_new_avatar_and_the_noir_shelf(client):
    _register(client)
    html = client.get("/cuenta/perfil").text
    assert 'data-noir="perfiles"' in html
    assert "avatars/nova.svg" in html
    assert "badges/founder.svg" in html
    assert "noir-shelf" in html
    assert "noir-oro" in html
