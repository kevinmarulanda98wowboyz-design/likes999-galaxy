"""AdSense loader placement, CSP and the disabled manual-unit helper."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import adsense
from app.main import app
from app.v2_surface import _v2_csp


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


PUBLIC_PAGES = (
    "/galaxy",
    "/consulta",
    "/comunidad",
    "/explorar",
    "/soporte",
    "/directorio",
    "/perfiles",
    "/buscar",
    "/herramientas",
)


def test_every_public_page_has_the_exact_loader_once(client):
    for path in PUBLIC_PAGES:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)
        head = response.text.split("</head>", 1)[0]
        assert head.count(adsense.ADSENSE_SCRIPT_URL) == 1, path
        assert f'client={adsense.ADSENSE_CLIENT}' in head, path


def test_sensitive_pages_do_not_load_adsense(client):
    for path in ("/admin/login", "/cuenta", "/cuenta/entrar", "/planes", "/portal"):
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)
        assert adsense.ADSENSE_SCRIPT_URL not in response.text, path


def test_csp_only_widens_for_public_content_paths(client):
    public = client.get("/galaxy").headers["Content-Security-Policy"]
    assert "default-src 'none'" in public
    assert "script-src 'nonce-" in public
    assert "https://pagead2.googlesyndication.com" in public
    assert "https://googleads.g.doubleclick.net" in public
    assert "https://ep1.adtrafficquality.google" in public
    assert "https://ep2.adtrafficquality.google" in public
    script_src = public.split("script-src", 1)[1].split(";", 1)[0].split()
    assert "unsafe-inline" not in script_src
    assert "https:" not in script_src
    assert "http:" not in script_src

    private = client.get("/admin/login").headers["Content-Security-Policy"]
    assert "pagead2.googlesyndication.com" not in private


def test_react_shell_csp_and_source_carry_the_loader():
    csp = _v2_csp("test-nonce")
    assert "default-src 'self'" in csp
    assert "script-src 'self' 'nonce-test-nonce'" in csp
    assert "https://ep1.adtrafficquality.google" in csp
    source = (
        Path(__file__).resolve().parents[2] / "frontend" / "index.html"
    ).read_text(encoding="utf-8")
    assert adsense.ADSENSE_SCRIPT_URL in source
    assert "__CSP_NONCE__" in source
    assert "nonce-test-nonce" in csp


def test_built_react_shell_serves_one_loader_and_a_matching_nonce(client):
    response = client.get("/v2")
    assert response.status_code == 200
    head = response.text.split("</head>", 1)[0]
    assert head.count(adsense.ADSENSE_SCRIPT_URL) == 1
    assert "__CSP_NONCE__" not in response.text
    csp = response.headers["Content-Security-Policy"]
    assert "https://pagead2.googlesyndication.com" in csp
    marker = response.text.split('nonce="', 1)[1].split('"', 1)[0]
    assert f"nonce-{marker}" in csp


def test_ads_txt_names_the_publisher(client):
    response = client.get("/ads.txt")
    assert response.status_code == 200
    assert response.text == "google.com, pub-4628365603985976, DIRECT, f08c47fec0942fa0\n"


def test_manual_unit_is_absent_without_a_slot_and_in_flow_with_one():
    assert adsense.manual_unit_html("") == ""
    unit = adsense.manual_unit_html("1234567890", nonce="n1")
    assert 'data-ad-client="ca-pub-4628365603985976"' in unit
    assert 'data-ad-slot="1234567890"' in unit
    assert 'nonce="n1"' in unit
    assert "position:fixed" not in unit
    assert "z-index" not in unit
    assert "Publicidad" in unit


# --------------------------------------------------------------------------- #
# Named manual placements (independent, disabled by default)
# --------------------------------------------------------------------------- #
def _clear_slots(monkeypatch):
    for env_name in adsense.NAMED_SLOTS.values():
        monkeypatch.delenv(env_name, raising=False)


def test_named_slots_are_disabled_without_ids(monkeypatch):
    _clear_slots(monkeypatch)
    for name in adsense.NAMED_SLOTS:
        assert adsense.slot_id(name) == ""
        assert adsense.slot_html(name, nonce="n1") == ""


def test_named_slots_are_independent(monkeypatch):
    _clear_slots(monkeypatch)
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_GALAXY_TOP", "1234567890")

    assert 'data-ad-slot="1234567890"' in adsense.slot_html(
        "griid_galaxy_top", nonce="n1"
    )
    for other in adsense.NAMED_SLOTS:
        if other != "griid_galaxy_top":
            assert adsense.slot_html(other, nonce="n1") == ""


def test_a_malformed_slot_id_renders_nothing(monkeypatch):
    _clear_slots(monkeypatch)
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_GALAXY_TOP", "not-a-slot")
    assert adsense.slot_id("griid_galaxy_top") == ""
    assert adsense.slot_html("griid_galaxy_top", nonce="n1") == ""


def test_galaxy_top_slot_is_only_on_galaxy(monkeypatch, client):
    _clear_slots(monkeypatch)
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_GALAXY_TOP", "1234567890")

    galaxy = client.get("/galaxy").text
    consulta = client.get("/consulta").text
    assert 'data-ad-slot="1234567890"' in galaxy
    assert 'data-ad-slot="1234567890"' not in consulta
    assert "Publicidad" in galaxy


def test_consulta_footer_slot_is_only_on_consulta(monkeypatch, client):
    _clear_slots(monkeypatch)
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_CONSULTA_FOOTER", "2234567890")

    galaxy = client.get("/galaxy").text
    consulta = client.get("/consulta").text
    assert 'data-ad-slot="2234567890"' in consulta
    assert 'data-ad-slot="2234567890"' not in galaxy


def test_comunidad_footer_slot_is_only_on_comunidad(monkeypatch, client):
    _clear_slots(monkeypatch)
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_COMUNIDAD_FOOTER", "3234567890")

    comunidad = client.get("/comunidad").text
    galaxy = client.get("/galaxy").text
    assert 'data-ad-slot="3234567890"' in comunidad
    assert 'data-ad-slot="3234567890"' not in galaxy


def test_directorio_footer_slot_renders_on_directorio(monkeypatch, client):
    _clear_slots(monkeypatch)
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_DIRECTORIO_FOOTER", "4234567890")

    response = client.get("/directorio")
    assert response.status_code == 200
    assert 'data-ad-slot="4234567890"' in response.text
    assert "Publicidad" in response.text


def test_galaxy_result_slot_renders_on_submission_page(monkeypatch):
    _clear_slots(monkeypatch)
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_GALAXY_RESULT", "5234567890")

    from app import galaxy_web

    html = galaxy_web.submission_page(
        uid="123456789",
        region="BR",
        status="solicitado",
        likes_before=None,
        likes_after=None,
        likes_added=None,
        created_at="2026-01-01T00:00:00",
        confirmed=False,
        nonce="n1",
    )
    assert 'data-ad-slot="5234567890"' in html
    assert 'nonce="n1"' in html
    assert "Publicidad" in html
    unit = adsense.slot_html("griid_galaxy_result", nonce="n1")
    assert "position:fixed" not in unit
    assert "z-index" not in unit
    assert adsense.ADSENSE_SCRIPT_URL in html


def test_galaxy_submission_is_an_adsense_path():
    assert adsense.allowed_path("/galaxy/solicitud") is True
