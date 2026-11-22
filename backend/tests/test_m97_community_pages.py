"""Superficies de comunidad: /directorio, /historial y /soporte (M97).

Que fija esta suite
-------------------
Las tres paginas nuevas comparten la misma regla que el resto de la plataforma:
**nada se inventa**. Un directorio sin insignias concedidas sale vacio y lo
explica; un historial sin sesion no finge filas; el estado del proveedor en
soporte es el real, no un "todo correcto" decorativo.

Tambien se fija el armazon: cada pagina lleva una sola cabecera y la barra
inferior, y el visitante anonimo no recibe la campanita (no tiene avisos).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import community_pages
from app.db import User, init_db
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _user(session, email: str, name: str = "", *, verified: bool = False) -> User:
    user = User(
        email=email,
        display_name=name or email.split("@")[0],
        is_verified=verified,
    )
    session.add(user)
    session.commit()
    return user


# =========================================================================== #
# 1. Rutas publicas: existen, son HTML y no piden nada para mirarlas
# =========================================================================== #
class TestRoutes:
    @pytest.mark.parametrize("path", ["/directorio", "/historial", "/soporte"])
    def test_the_page_answers_without_a_session(self, client, path):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]

    @pytest.mark.parametrize("path", ["/directorio", "/historial", "/soporte"])
    def test_each_page_carries_one_header_and_the_footer(self, client, path):
        body = client.get(path).text
        assert body.count('<header class="appbar">') == 1
        assert "</body></html>" in body

    @pytest.mark.parametrize("path", ["/directorio", "/historial", "/soporte"])
    def test_an_anonymous_visitor_gets_no_bell(self, client, path):
        """Sin cuenta no hay avisos que mostrar, ni un panel vacio."""
        assert 'class="bellwrap"' not in client.get(path).text


# =========================================================================== #
# 2. Directorio: solo cuentas con insignia, y sin relleno si no hay ninguna
# =========================================================================== #
class TestDirectory:
    def test_only_verified_accounts_are_listed(self, client, session):
        """La insignia es la puerta: sin ella no se aparece en el directorio."""
        _user(session, "normal2@example.com", "Anonima")
        _user(session, "oficial@example.com", "Oficial", verified=True)
        body = client.get("/directorio").text
        assert "OFICIAL" in body
        assert "ANONIMA" not in body

    def test_the_house_accounts_are_the_seed_ones(self, client):
        """Las cuentas de la casa salen de la semilla, no de una lista paralela."""
        from app import seed

        body = client.get("/directorio").text
        for spec in seed.SEED_ACCOUNTS:
            assert spec["display_name"].upper() in body

    def test_an_email_is_never_the_public_name(self, client, session):
        """El directorio publica el apodo, nunca el correo completo."""
        _user(session, "privado@example.com", "Apodo", verified=True)
        body = client.get("/directorio").text
        assert "APODO" in body
        assert "privado@example.com" not in body

    def test_a_visitor_sees_no_follow_button(self, client, session):
        """Seguir es una escritura: sin sesion no se ofrece el boton."""
        assert "/seguir" not in client.get("/directorio").text

    def test_a_session_gets_a_csrf_protected_follow_button(self, client):
        client.post(
            "/cuenta/registro",
            data={
                "email": "seguidor@example.com",
                "password": "x12345678",
                "password2": "x12345678",
                "terms": "si",
            },
            follow_redirects=False,
        )
        body = client.get("/directorio").text
        assert "/seguir" in body
        assert 'name="csrf_token"' in body

    def test_the_directory_is_capped(self, session):
        for i in range(community_pages.MAX_DIRECTORY + 5):
            _user(session, f"cap{i}@example.com", f"C{i}", verified=True)
        assert len(community_pages.verified_accounts(session)) == (
            community_pages.MAX_DIRECTORY
        )


# =========================================================================== #
# 3. Historial: privado, y sin sesion lo dice en vez de fingir filas
# =========================================================================== #
class TestHistory:
    def test_without_a_session_it_explains_instead_of_listing(self, client):
        body = client.get("/historial").text
        assert "Tu historial vive en tu cuenta" in body
        assert "Solicitudes registradas" not in body

    def test_with_a_session_it_shows_the_two_sections(self, client):
        client.post(
            "/cuenta/registro",
            data={
                "email": "historial@example.com",
                "password": "x12345678",
                "password2": "x12345678",
                "terms": "si",
            },
            follow_redirects=False,
        )
        body = client.get("/historial").text
        assert "Solicitudes registradas" in body
        assert "Movimientos de creditos" in body


# =========================================================================== #
# 4. Soporte: el estado del proveedor es el real, no un "todo correcto"
# =========================================================================== #
class TestSupport:
    def test_it_states_the_dispatch_is_disabled_when_it_is(self, client):
        """Sin proveedor autorizado y con dry_run, se declara el sistema activo."""
        body = client.get("/soporte").text
        assert "SISTEMA ACTIVO" in body
        assert "sin env\u00edo real" in body

    def test_the_faq_never_promises_a_real_send(self, client):
        body = client.get("/soporte").text
        assert "Se envian likes reales?" in body
        assert "el envio real esta apagado y no se envia ningun like" in body

    def test_it_names_only_the_official_channels(self, client):
        body = client.get("/soporte").text
        assert "@kevinff.98" in body
        assert "WhatsApp" in body

    def test_the_page_reflects_a_available_provider(self):
        """El texto sigue al dato que se le pasa, no a una constante."""
        body = community_pages.support_page(provider_available=True)
        assert "CONECTADO" in body
        assert "SISTEMA ACTIVO" not in body
