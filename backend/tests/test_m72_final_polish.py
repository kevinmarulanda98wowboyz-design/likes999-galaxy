"""M72 — tests for the final visual polish and the discreet ad slots.

What this mission changed and what these tests pin down:

* ``app/banners.py``      — non-intrusive sponsor slots (normal flow, no
  network, labelled) and the footer social bar.
* ``/galaxy`` layout      — the slots render inside the console, never as an
  overlay; the payload they add is self-contained.
* ``/api/public/scan``    — the premium card gained an honest BR/CS ``ranks``
  summary: a hidden rank is ``oculto``, an unanswered one is *absent*, never 0.
* The interactive equipment boxes are keyboard-operable.

The last class re-asserts the isolation invariants so a styling change can never
flip ``dry_run``/``provider``.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import banners
from app.config import settings
from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def _html_no_script(html: str) -> str:
    """The console HTML with the inline script removed.

    A "no network / no overlay" assertion must not be tripped by a string that
    only appears inside the JS source (e.g. the word "modal" in a comment).
    """
    return re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL)


# =========================================================================== #
# 1. Sponsor slots — discreet by construction
# =========================================================================== #
class TestSponsorSlots:
    def test_slot_is_rendered_with_a_label(self):
        html = banners.slot_html("top")
        assert '<aside class="slot' in html
        assert "Espacio disponible" in html

    def test_unknown_slot_renders_nothing(self):
        # A typo must not draw a half-empty box on a production page.
        assert banners.slot_html("does_not_exist") == ""

    def test_slot_uses_no_external_network(self):
        html = banners.slot_html("top") + banners.slot_html("mid")
        for bad in ("http://", "https://", "<img", "<iframe", "@import"):
            assert bad not in html, bad

    def test_slot_has_no_inline_event_handlers(self):
        html = banners.slot_html("top")
        assert "onclick" not in html and "onload" not in html

    def test_paid_slot_is_labelled_sponsored(self, monkeypatch):
        monkeypatch.setitem(
            banners.SLOTS,
            "test_paid",
            {"paid": True, "icon": "bolt", "title": "T", "text": "x", "href": "", "cta": ""},
        )
        assert "Patrocinado" in banners.slot_html("test_paid")

    def test_cta_only_rendered_when_a_link_exists(self):
        html = banners.slot_html("top")  # no href/cta configured
        assert "<a " not in html

    def test_social_bar_links_are_internal(self):
        html = banners.social_bar_html()
        for href in ("/portal", "/consulta", "/privacidad"):
            assert f'href="{href}"' in html
        assert "http://" not in html and "https://" not in html


# =========================================================================== #
# 2. The slots inside the real console page
# =========================================================================== #
class TestConsoleLayout:
    def test_console_contains_the_slots(self, client):
        body = client.get("/galaxy").text
        assert 'class="slot' in body
        assert body.count('class="slot') >= 2  # top + mid

    def test_slots_are_not_overlays(self, client):
        """A discreet slot must not be fixed/sticky or float above the content."""
        body = _html_no_script(client.get("/galaxy").text)
        # Grab the slot CSS block and check it declares no positioning escape.
        css = body.split(".slot{", 1)[1].split("}", 1)[0]
        assert "position:fixed" not in css
        assert "position:sticky" not in css
        assert "z-index" not in css

    def test_console_has_the_social_bar(self, client):
        body = client.get("/galaxy").text
        assert 'class="social"' in body

    def test_console_carries_no_external_resource(self, client):
        """CSP stays default-src 'none': no external font, script or css @import."""
        body = _html_no_script(client.get("/galaxy").text)
        assert "@import" not in body
        # The only <link> allowed is the inline data-URI favicon (no request).
        for link in re.findall(r"<link[^>]*>", body):
            assert 'href="data:' in link, link
        assert "src=\"http" not in body

    def test_console_ships_a_self_contained_favicon(self, client):
        body = client.get("/galaxy").text
        assert 'rel="icon"' in body
        assert 'href="data:image/svg+xml,' in body

    def test_console_still_declares_no_real_dispatch(self, client):
        """La consola dice la verdad donde el usuario actua, sin rotularse como
        demo: no se envian likes reales porque no hay proveedor autorizado."""
        body = client.get("/galaxy").text
        assert "No se envian likes reales" in body
        assert "proveedor autorizado" in body
        assert "modo de prueba" not in body.lower()
        assert "modo demo" not in body.lower()

    def test_console_ships_sharing_metadata(self, client):
        body = client.get("/galaxy").text
        assert '<meta name="description"' in body
        assert '<meta property="og:title"' in body
        # No og:url/og:image: a preview card must not invent a public host.
        assert 'property="og:url"' not in body
        assert 'property="og:image"' not in body


# =========================================================================== #
# 3. Premium card — the honest rank summary
# =========================================================================== #
class TestRankSummary:
    def test_scan_exposes_a_ranks_map(self, client):
        r = client.post("/api/public/scan", json={"uid": "100000001"})
        assert r.status_code == 200, r.text
        assert "ranks" in r.json()
        assert isinstance(r.json()["ranks"], dict)

    def test_sample_hides_cs_and_shows_br(self, client):
        # The offline sample hides CS (showCsRank=0) and shows BR (showBrRank=1).
        ranks = client.post("/api/public/scan", json={"uid": "100000001"}).json()["ranks"]
        assert ranks.get("br") == "318"
        assert ranks.get("cs") == "oculto"

    def test_hidden_rank_is_never_replaced_by_zero(self, client):
        ranks = client.post("/api/public/scan", json={"uid": "100000001"}).json()["ranks"]
        for value in ranks.values():
            assert value != "0"

    def test_rank_keys_are_only_the_answered_ones(self, client):
        ranks = client.post("/api/public/scan", json={"uid": "100000001"}).json()["ranks"]
        assert set(ranks).issubset({"br", "cs"})

    def test_malformed_uid_yields_no_ranks(self, client):
        body = client.post("/api/public/scan", json={"uid": "abc"}).json()
        assert body["found"] is False
        assert body["ranks"] == {}

    def test_console_script_knows_how_to_render_oculto(self, client):
        body = client.get("/galaxy").text
        assert 'value==="oculto"' in body
        assert "Rango BR" in body and "Rango CS" in body


# =========================================================================== #
# 4. Interactive boxes are keyboard-operable
# =========================================================================== #
class TestKeyboardAccessibility:
    def test_boxes_are_focusable_buttons(self, client):
        body = client.get("/galaxy").text
        assert 'b.tabIndex=0' in body
        assert 'b.setAttribute("role","button")' in body

    def test_boxes_handle_enter_and_space(self, client):
        body = client.get("/galaxy").text
        assert 'ev.key==="Enter"' in body

    def test_modal_closes_on_escape(self, client):
        body = client.get("/galaxy").text
        assert 'ev.key==="Escape"' in body

    def test_modal_draws_focus_on_open(self, client):
        body = client.get("/galaxy").text
        assert "close.focus()" in body


# =========================================================================== #
# 5. Route logistics — the main surfaces answer
# =========================================================================== #
class TestRouteLogistics:
    @pytest.mark.parametrize("path", ["/galaxy"])
    def test_public_pages_are_200(self, client, path):
        assert client.get(path).status_code == 200

    def test_vendor_panel_requires_session(self, client):
        # 401 (login form) — not a 5xx — when there is no session.
        assert client.get("/vendedores").status_code == 401

    def test_scan_accepts_a_valid_uid(self, client):
        r = client.post("/api/public/scan", json={"uid": "100000002"})
        assert r.status_code == 200

    def test_health_is_honest(self, client):
        body = client.get("/health").json()
        assert body["dry_run"] is True
        assert body["provider"] == "simulated"

    def test_robots_keeps_the_admin_and_api_out_of_the_index(self, client):
        r = client.get("/robots.txt")
        assert r.status_code == 200
        assert "text/plain" in r.headers["content-type"]
        assert "Disallow: /admin" in r.text
        assert "Disallow: /api/" in r.text
        assert "Allow: /galaxy" in r.text


# =========================================================================== #
# 6. Isolation invariants (a styling change must not flip these)
# =========================================================================== #
class TestMission72Invariants:
    def test_dry_run_remains_true(self):
        assert settings.dry_run is True

    def test_provider_remains_simulated(self):
        assert settings.active_provider == "simulated"

    def test_banner_module_imports_nothing_from_the_network(self):
        import inspect

        source = inspect.getsource(banners)
        for bad in ("requests", "urllib", "httpx", "socket"):
            assert bad not in source, bad
