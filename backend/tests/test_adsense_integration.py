"""AdSense loader placement, CSP and the disabled manual-unit helper."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import adsense
from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


ADSENSE_PAGES = ("/galaxy", "/consulta", "/comunidad", "/directorio")
EXCLUDED_PAGES = (
    "/explorar",
    "/perfiles",
    "/soporte",
    "/buscar",
    "/herramientas",
)
V2_BUILT = (
    Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html"
).exists()


def test_every_adsense_page_has_the_exact_loader_once(client):
    for path in ADSENSE_PAGES:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)
        head = response.text.split("</head>", 1)[0]
        assert head.count(adsense.ADSENSE_SCRIPT_URL) == 1, path
        assert f'client={adsense.ADSENSE_CLIENT}' in head, path


def test_excluded_and_sensitive_pages_do_not_load_adsense(client):
    paths = EXCLUDED_PAGES + (
        "/admin/login",
        "/cuenta",
        "/cuenta/entrar",
        "/planes",
        "/portal",
    )
    for path in paths:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)
        assert adsense.ADSENSE_SCRIPT_URL not in response.text, path


def test_csp_only_widens_for_the_five_adsense_pages(client):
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

    for path in EXCLUDED_PAGES + ("/admin/login", "/cuenta", "/planes"):
        csp = client.get(path).headers["Content-Security-Policy"]
        assert "pagead2.googlesyndication.com" not in csp, path


@pytest.mark.skipif(
    not V2_BUILT,
    reason="frontend/dist no compilado; /v2 responde 503 sin upstream local",
)
def test_v2_shell_allows_adsense_for_the_video_feed(client):
    response = client.get("/v2")
    assert response.status_code == 200
    assert adsense.ADSENSE_SCRIPT_URL not in response.text
    csp = response.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "pagead2.googlesyndication.com" in csp
    source = (
        Path(__file__).resolve().parents[2] / "frontend" / "index.html"
    ).read_text(encoding="utf-8")
    assert adsense.ADSENSE_SCRIPT_URL not in source


def test_video_feed_has_the_publishers_manual_unit():
    source = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "src"
        / "features"
        / "explore"
        / "VideoExplorePage.tsx"
    ).read_text(encoding="utf-8")
    assert "7647337834" in source
    assert "adsbygoogle" in source
    assert "AD_AFTER" in source


def test_footer_unit_uses_the_publishers_120x50_slot(monkeypatch):
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_FOOTER", "8028637904")
    unit = adsense.footer_unit_html(nonce="n1")
    assert 'style="display:inline-block;width:120px;height:50px"' in unit
    assert 'data-ad-client="ca-pub-4628365603985976"' in unit
    assert 'data-ad-slot="8028637904"' in unit
    assert 'nonce="n1"' in unit


def test_footer_ad_is_only_emitted_on_allowed_pages(client, monkeypatch):
    monkeypatch.setenv("LIKES999_ADSENSE_SLOT_FOOTER", "8028637904")
    allowed = client.get("/consulta")
    assert allowed.status_code == 200
    assert 'class="footad"' in allowed.text
    assert 'data-ad-slot="8028637904"' in allowed.text
    excluded = client.get("/soporte")
    assert excluded.status_code == 200
    assert 'class="footad"' not in excluded.text
    assert 'data-ad-slot="8028637904"' not in excluded.text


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


def test_adsense_paths_are_exactly_the_five_placements():
    assert {path for path in adsense._ADSENSE_PATHS} == {
        "/galaxy",
        "/galaxy/solicitud",
        "/consulta",
        "/comunidad",
        "/directorio",
    }
    for path in (
        "/explorar",
        "/perfiles",
        "/soporte",
        "/buscar",
        "/herramientas",
        "/v2",
        "/v2/explorar",
        "/u/123",
    ):
        assert adsense.allowed_path(path) is False, path
