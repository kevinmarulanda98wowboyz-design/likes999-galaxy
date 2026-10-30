"""M81 — consolidacion: una sola paleta, ninguna referencia a versiones viejas.

La limpieza de esta mision borra residuo, no comportamiento. Lo que puede volver
sin que nadie lo note es justo lo que aqui se fija:

1. **Una paleta unica.** ``/``, ``/portal`` y ``/privacidad`` venian de una etapa
   anterior (ambar ``#f5a623`` sobre ``#0d1017``) mientras ``/galaxy`` y
   ``/consulta`` ya usaban el dorado cyberpunk (``#d9b45b``). Dos paletas
   conviviendo es exactamente el "diseno viejo" que se reporta como incidencia.
   El acento viejo no debe reaparecer en ninguna superficie HTML.
2. **Ningun tag de imagen obsoleto.** ``docker-compose.yml`` servia
   ``likes999-backend:0.4.0`` cuando la aplicacion ya es ``0.5.0``. Un tag
   desalineado confunde "que version corre" a quien mira el compose en vez del
   ``/health``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[2]

#: Paleta anterior a la unificacion. El *acento* es el diferenciador real: el
#: dorado canonico (#e6c169) sustituye al ambar (#f5a623). El fondo viejo se
#: comprueba como token (--bg), no como valor suelto: #0d1017 sigue siendo un
#: sombreado oscuro valido dentro de un degradado.
_LEGACY_ACCENT = "#f5a623"
_LEGACY_BG_TOKEN = "--bg:#0d1017"
#: Dorado canonico y marca de build: la identidad unica que debe llevar *toda*
#: superficie HTML, sin importar la ruta.
_CANONICAL_GOLD = "#e6c169"
_BUILD_MARKER = 'name="likes999-build"'


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


# --------------------------------------------------------------------------- #
# 1. Una sola paleta en todas las superficies HTML
# --------------------------------------------------------------------------- #
class TestSinglePalette:
    HTML_ROUTES = ["/", "/galaxy", "/consulta", "/planes", "/privacidad", "/portal"]

    @pytest.mark.parametrize("path", HTML_ROUTES)
    def test_no_html_surface_keeps_the_old_amber_accent(self, client, path):
        body = client.get(path).text
        assert _LEGACY_ACCENT not in body, f"{path} todavia usa el ambar viejo"
        assert _LEGACY_BG_TOKEN not in body, f"{path} todavia declara el fondo viejo"

    def test_views_module_has_no_legacy_tokens(self):
        """La fuente tambien debe quedar limpia, no solo la salida renderizada."""
        source = (ROOT / "backend" / "app" / "views.py").read_text(encoding="utf-8")
        assert _LEGACY_ACCENT not in source
        assert _LEGACY_BG_TOKEN not in source

    @pytest.mark.parametrize("path", HTML_ROUTES)
    def test_every_surface_carries_the_canonical_identity(self, client, path):
        """Una sola identidad: el dorado canonico, en todas las rutas.

        Antes de esta mision cada modulo traia su propia paleta. Esa duplicidad
        es la que producia el sintoma "a veces se ve un diseno viejo". Ahora la
        hoja de estilo viene de un unico modulo y toda ruta la lleva.
        """
        body = client.get(path).text
        assert _CANONICAL_GOLD in body, f"{path} no usa el dorado canonico"

    def test_only_one_module_declares_the_palette(self):
        """La paleta vive en un solo sitio; los demas modulos la importan."""
        app_dir = ROOT / "backend" / "app"
        declarers = [
            p.name
            for p in app_dir.glob("*.py")
            if re.search(r'^_?STYLE\s*=\s*r?"""', p.read_text(encoding="utf-8"), re.M)
            and p.name != "chrome.py"
        ]
        # Solo plans_page conserva su propia hoja porque su maquetacion es
        # distinta; galaxy_page se retiro en M83 al unificar las dos consolas
        # en una sola SPA. Lo que no puede haber es otra copia del *chrome*.
        assert set(declarers) <= {"plans_page.py"}, declarers

    def test_no_module_keeps_a_private_copy_of_the_shell(self):
        """La cabecera y el pie se *delegan*, no se reimplementan.

        Un adaptador delgado que anade un subtitulo es correcto; lo que no puede
        volver es el marcado propio (``<header class="top">`` o el pie) copiado
        en cada modulo, que es de donde salieron los dos disenos.
        """
        app_dir = ROOT / "backend" / "app"
        # Ambos modulos pintan cabecera, asi que ambos deben delegarla.
        for name in ("galaxy_web.py", "views.py"):
            src = (app_dir / name).read_text(encoding="utf-8")
            assert '<header class="top">' not in src, f"{name} copia el marcado"
            delegates_header = "chrome.header(" in src or "_header = chrome.header" in src
            assert delegates_header, f"{name} no delega la cabecera"
        # Solo galaxy_web pinta pie (las paginas de views nunca lo tuvieron).
        gw = (app_dir / "galaxy_web.py").read_text(encoding="utf-8")
        assert "chrome.footer(" in gw or "_footer = chrome.footer" in gw, (
            "galaxy_web.py no delega el pie"
        )


# --------------------------------------------------------------------------- #
# 2. Ninguna version obsoleta en la configuracion de despliegue
# --------------------------------------------------------------------------- #
class TestNoStaleVersion:
    def test_compose_image_tag_matches_the_app_version(self):
        from app.config import settings

        compose = yaml.safe_load(
            (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        )
        image = compose["services"]["likes999-backend"]["image"]
        tag = image.rsplit(":", 1)[1]
        assert tag == settings.version, (
            f"docker-compose fija {image}, pero la app es {settings.version}"
        )

    def test_no_document_declares_a_stale_current_branch(self):
        """Ningun doc puede decir que la rama de trabajo sigue viva."""
        stale = re.compile(r"rama de trabajo es\s*`m\d", re.IGNORECASE)
        for doc in (ROOT / "docs").glob("*.md"):
            text = doc.read_text(encoding="utf-8")
            assert not stale.search(text), f"{doc.name} describe una rama ya mergeada"
