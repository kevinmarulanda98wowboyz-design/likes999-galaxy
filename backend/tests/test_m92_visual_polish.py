"""M92: tema Galaxy de la portada, contadores honestos y aislamiento intacto.

Fija lo que un cambio de diseno puede romper en silencio:

* **Una sola paleta en toda la web.** La portada comparte el tema oscuro de la
  consola (Dark & Gold), asi que la cabecera del armazon encaja sin repintarse.
  Si alguien reintrodujera una segunda paleta, estas pruebas lo detectan.
* **Nada de claros sueltos.** El fondo claro retirado no puede reaparecer en
  ninguna ruta publica.
* **Los contadores del perfil salen de la base.** Un contador nuevo solo se
  pinta si tiene una fuente medida; jamas se inventa un "Seguidores" que nadie
  ha ganado.
* **El aislamiento no se toca.** ``dry_run`` sigue activo y el proveedor sigue
  siendo el simulado: es un cambio de piel, no de motor.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import accounts, social_feed
from app.config import settings
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _register(client, email="jugador@example.com", password="contrasena123"):
    return client.post(
        "/cuenta/registro",
        data={"email": email, "password": password, "csrf_token": "", "terms": "si"},
        follow_redirects=False,
    )


# =========================================================================== #
# 1. La portada comparte el tema de la consola (Dark & Gold)
# =========================================================================== #
class TestFeedSharesTheConsoleTheme:
    def test_the_feed_does_not_repaint_the_shared_header(self, client):
        """La portada ya es oscura, asi que la cabecera del armazon encaja sola.

        Antes la portada era clara y llevaba un override de ``.appbar``; al
        volver al tema Galaxy ese override sobra y su vuelta seria la senal de
        que alguien reintrodujo una segunda paleta.
        """
        body = client.get("/galaxy").text
        assert "body.gx-feed .appbar" not in body

    def test_the_feed_declares_the_dark_color_scheme(self, client):
        body = client.get("/galaxy").text
        assert '<meta name="color-scheme" content="dark">' in body
        assert '<meta name="theme-color" content="#0a0b0e">' in body

    def test_every_surface_declares_the_dark_color_scheme(self, client):
        # ``/`` ya no es una superficie HTML del backend: entrega la app de
        # ``/v2``, que declara ``color-scheme: dark`` en su hoja de estilos.
        for path in ("/galaxy", "/planes", "/privacidad", "/portal"):
            body = client.get(path).text
            assert '<meta name="color-scheme" content="dark">' in body, path


# =========================================================================== #
# 2. Coherencia del tema Galaxy: fondo oscuro, dorado y radio unico
# =========================================================================== #
class TestGalaxyThemeTokens:
    def test_the_feed_uses_a_dark_background(self, client):
        body = client.get("/galaxy").text
        # El degradado de la portada es calido (Dark & Gold). El tono frio
        # (#0d1017) que llevaba antes se sustituyo por #100c07: un halo azul y
        # una cola de degradado gris-azulada eran la unica superficie de la
        # portada que no seguia la paleta de marca.
        assert "linear-gradient(180deg,#0a0b0e 0%,#100c07 100%)" in body

    def test_no_cool_blue_tones_leak_into_the_home(self, client):
        """La portada no vuelve a declarar tonos azules ni grises frios.

        La insignia de cuenta verificada es la unica excepcion: su disco azul es
        la marca de red social que el visitante ya reconoce, y el azul vive
        dentro de su propio degradado, no en el fondo ni en el texto. Todo lo
        demas sigue vetado.
        """
        body = client.get("/galaxy").text
        for cool in ("#7aa9e8", "#4fd6ff", "#1f9fd0", "#1c2331", "#0d1017"):
            assert cool not in body, f"la portada todavia usa {cool}"
        assert "90,116,234" not in body  # el halo azul del fondo
        # El azul solo puede venir de la insignia verificada.
        assert body.count("#1877F2") <= body.count("gx-verified")

    def test_no_light_palette_leaks_into_any_surface(self, client):
        """Ninguna ruta puede volver a servir el fondo claro retirado."""
        # ``/`` ya no es una superficie HTML del backend: entrega la app de
        # ``/v2``, que declara ``color-scheme: dark`` en su hoja de estilos.
        for path in ("/galaxy", "/planes", "/privacidad", "/portal"):
            body = client.get(path).text
            assert "#F8F9FA" not in body, path
            assert "#E9ECEF" not in body, path

    def test_the_feed_family_shares_one_radius_token(self, client):
        """Las tarjetas del feed comparten ``--gx-r``: antes cada bloque eligio
        el suyo (14/18/20 px) y el conjunto se leia desigual."""
        body = client.get("/galaxy").text
        assert "--gx-r:16px" in body
        assert body.count("var(--gx-r)") >= 3

    def test_the_feed_keeps_the_gold_accent(self, client):
        body = client.get("/galaxy").text
        assert "#e6c169" in body


# =========================================================================== #
# 3. Contadores del perfil: reales o no se pintan
# =========================================================================== #
class TestHonestProfileCounters:
    def test_counts_come_from_the_database(self, session):
        user, _ = accounts.register(session, email="a@example.com", password="x12345678")
        session.commit()
        counts = social_feed.counts_for_user(session, user.id)
        # M92 anadio el grafo social: los seguidores son una cuenta real (0 en
        # una cuenta recien creada), no un hueco ni un numero inventado.
        assert counts == {
            "posts": 0,
            "in_feed": 0,
            "likes": 0,
            "followers": 0,
            "following": 0,
        }

    def test_only_measured_likes_are_summed(self, session):
        """Una publicacion sin ``likes_added`` no aporta 0: no aporta nada.

        La diferencia importa: sumar ``None`` como cero permitiria que un dia
        "likes entregados" bajase solo porque se retiro una publicacion sin
        medicion, y el numero dejaria de ser un total real.
        """
        from app.db import SocialPost

        user, _ = accounts.register(session, email="b@example.com", password="x12345678")
        session.add(
            SocialPost(user_id=user.id, body="sin medicion", allow_feed_publish=True)
        )
        session.add(
            SocialPost(
                user_id=user.id,
                body="con medicion",
                allow_feed_publish=False,
                likes_added=80,
                current_likes=100,
            )
        )
        session.commit()
        counts = social_feed.counts_for_user(session, user.id)
        assert counts["posts"] == 2
        assert counts["in_feed"] == 1
        assert counts["likes"] == 80

    def test_deleted_posts_do_not_count(self, session):
        import datetime as dt

        from app.db import SocialPost

        user, _ = accounts.register(session, email="c@example.com", password="x12345678")
        session.add(
            SocialPost(
                user_id=user.id,
                body="retirada",
                allow_feed_publish=True,
                likes_added=50,
                deleted_at=dt.datetime.now(dt.timezone.utc),
            )
        )
        session.commit()
        assert social_feed.counts_for_user(session, user.id)["posts"] == 0

    def test_the_profile_shows_the_real_counters(self, client, session):
        """Desde M92 hay grafo social: los contadores se pintan y son reales.

        La cuenta recien creada no tiene seguidores ni sigue a nadie, asi que el
        perfil debe mostrar ceros, no cifras de adorno.
        """
        _register(client)
        body = client.get("/cuenta/perfil").text
        assert "Publicaciones" in body
        assert "En el feed" in body
        assert "Likes entregados" in body
        assert "Seguidores" in body
        assert "Siguiendo" in body
        # Los cinco contadores de una cuenta nueva son cero: ninguno inventado.
        assert body.count(">0<") >= 5 or 'class="scount">0' in body


# =========================================================================== #
# 4. El aislamiento sigue intacto: es un cambio de piel, no de motor
# =========================================================================== #
class TestIsolationIsUntouched:
    def test_dry_run_stays_on(self):
        assert settings.dry_run is True

    def test_the_provider_is_still_the_simulated_one(self):
        assert settings.active_provider == "simulated"

    def test_the_feed_still_promises_nothing_without_a_provider(self, client):
        body = client.get("/galaxy").text
        # Sin proveedor autorizado y con dry_run encendido el feed declara el
        # sistema activo; lo que no puede es prometer una entrega real.
        assert "SISTEMA ACTIVO" in body
        assert "sin env\u00edo real" in body
