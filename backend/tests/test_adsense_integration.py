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
