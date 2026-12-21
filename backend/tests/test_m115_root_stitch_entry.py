"""M115: la raiz del dominio entrega la app Stitch de ``/v2``.

La app React esta montada en ``/v2`` (``basename="/v2"``, assets en
``/v2/assets``). Servir el shell tambien en ``/`` dejaria la URL fuera del
*basename* y romperia la navegacion; por eso la raiz redirige (307, temporal)
y ``/v2`` sigue siendo el unico montaje. La consola HTML historica se conserva
accesible en ``/galaxy``.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.v2_surface import DIST

SHELL_AVAILABLE = (DIST / "index.html").exists()
needs_build = pytest.mark.skipif(
    not SHELL_AVAILABLE, reason="frontend/dist no compilado en este entorno"
)


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


class TestRootHandsOverToTheV2App:
    def test_root_redirects_to_v2(self, client):
        r = client.get("/", follow_redirects=False)
        assert r.status_code == 307
        assert r.headers["location"] == "/v2"

    def test_index_redirects_to_v2(self, client):
        r = client.get("/index", follow_redirects=False)
        assert r.status_code == 307
        assert r.headers["location"] == "/v2"

    def test_the_query_string_survives(self, client):
        r = client.get("/?utm=ff&ref=discord", follow_redirects=False)
        assert r.headers["location"] == "/v2?utm=ff&ref=discord"

    def test_the_redirect_is_temporary_not_cached_forever(self, client):
        r = client.get("/", follow_redirects=False)
        assert r.status_code == 307
        assert "max-age" not in r.headers.get("cache-control", "")

    def test_following_the_chain_terminates_without_a_loop(self, client):
        seen = []
        path = "/"
        for _ in range(5):
            r = client.get(path, follow_redirects=False)
            if r.status_code not in (301, 302, 303, 307, 308):
                assert r.status_code in (200, 503)
                return
            path = r.headers["location"]
            assert path not in seen, f"bucle de redireccion en {path}"
            seen.append(path)
        raise AssertionError(f"demasiadas redirecciones: {seen}")

    def test_galaxy_still_serves_the_legacy_console(self, client):
        r = client.get("/galaxy", follow_redirects=False)
        assert r.status_code == 200
        assert 'id="scr-inicio"' in r.text

    def test_legacy_public_pages_keep_working(self, client):
        for path in ("/portal", "/planes", "/comunidad", "/privacidad"):
            assert client.get(path).status_code == 200, path


@needs_build
class TestV2StaysTheOnlyMount:
    def test_v2_serves_the_spa_shell(self, client):
        r = client.get("/v2")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert 'id="root"' in r.text

    def test_head_returns_the_shell_headers_without_a_body(self, client):
        r = client.head("/v2/perfil/potenciador")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert r.content == b""

    def test_client_routes_serve_the_same_shell(self, client):
        for path in ("/v2/explorar", "/v2/historias", "/v2/u/1", "/v2/comunidad"):
            r = client.get(path)
            assert r.status_code == 200, path
            assert 'id="root"' in r.text, path

    def test_the_shell_loads_its_assets_from_the_v2_mount(self, client):
        body = client.get("/v2").text
        assert "/v2/assets/" in body
        assert 'src="/assets/' not in body

    def test_the_shell_keeps_the_restrictive_csp(self, client):
        r = client.get("/v2")
        csp = r.headers["content-security-policy"]
        assert "script-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert r.headers["cache-control"] == "no-store"

    def test_the_shell_is_not_gzip_for_the_capacitor_proxy(self, client):
        r = client.get(
            "/v2",
            headers={
                "Accept-Encoding": "gzip, deflate",
                "User-Agent": (
                    "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Version/4.0 Chrome/120.0.0.0 Mobile Safari/537.36"
                ),
            },
        )
        assert r.status_code == 200
        assert "content-encoding" not in r.headers

    def test_the_service_worker_is_served_as_javascript(self, client):
        r = client.get("/v2/sw.js")
        assert r.status_code == 200
        assert "javascript" in r.headers["content-type"]
        assert 'addEventListener("push"' in r.text
        assert r.headers["cache-control"] == "no-cache"
        assert r.headers["service-worker-allowed"] == "/v2/"

    def test_the_manifest_is_served_as_a_manifest(self, client):
        r = client.get("/v2/manifest.webmanifest")
        assert r.status_code == 200
        assert "application/manifest+json" in r.headers["content-type"]
        assert '"start_url"' in r.text

    def test_the_legacy_console_is_not_the_document_served_at_v2(self, client):
        shell = client.get("/v2").text
        assert 'id="scr-inicio"' not in shell
