"""Marca GRIID.online: la capa visible no puede volver a decir LIKES999.

El rebautizo mantiene a proposito el prefijo ``LIKES999_*`` de las variables de
entorno (estan configuradas en el Blueprint de Render y renombrarlas exigiria
reconfigurar el servicio a mano). Estas pruebas fijan la frontera: la marca que
ve el usuario es GRIID, y las claves de entorno siguen siendo LIKES999_*.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import chrome
from app import main
from app.brand import BRAND


@pytest.fixture()
def client(temp_db, set_setting):
    set_setting("dry_run", True)
    with TestClient(main.app) as c:
        yield c


class TestBrandConstants:
    def test_brand_identity(self):
        assert BRAND.name == "GRIID"
        assert BRAND.full_name == "GRIID.online"
        assert BRAND.domain == "griid.online"

    def test_settings_app_name_uses_brand(self):
        from app.config import settings

        assert settings.app_name == BRAND.name


class TestRenderedPagesCarryNewBrand:
    def test_header_shows_griid(self):
        page = chrome.header(active="inicio")
        assert "GRIID" in page
        assert "LIKES999" not in page
        assert "LIKES 999" not in page

    def test_footer_shows_griid_and_new_copyright(self):
        page = chrome.footer()
        assert "GRIID" in page
        assert "LIKES999" not in page
        assert "2026 GRIID.online" in page


class TestEnvironmentKeysUntouched:
    """Las claves de entorno conservan el prefijo historico."""

    def test_env_prefix_is_still_likes999(self):
        import pathlib
        import re

        app = pathlib.Path(__file__).resolve().parent.parent / "app"
        keys = set()
        for path in app.glob("*.py"):
            keys.update(re.findall(r"LIKES999_[A-Z_]+", path.read_text()))
        assert keys, "no se encontro ninguna clave LIKES999_*"
        assert all(k.startswith("LIKES999_") for k in keys)


class TestKeepAliveProbe:
    """``/healthz`` es la sonda que mantiene despierta la instancia de Render."""

    def test_healthz_is_cheap_and_stable(self, client):
        r = client.get("/healthz")
        assert r.status_code == 200
        assert r.json() == {"status": "ok", "service": "griid.online"}

    def test_healthz_does_not_touch_the_database(self, client, monkeypatch):
        import app.main as main

        def _boom(*a, **k):
            raise AssertionError("/healthz no debe abrir la base de datos")

        monkeypatch.setattr(main.db_module, "get_session", _boom)
        assert client.get("/healthz").status_code == 200
