"""M92: pulido visual del feed claro, contadores honestos y aislamiento intacto.

Fija lo que un cambio de diseno puede romper en silencio:

* **El feed claro no arrastra la barra oscura.** La portada reutiliza el armazon
  comun, asi que la barra nace oscura; el override ``body.gx-feed .appbar`` es
  lo unico que impide la franja negra sobre fondo blanco. Si alguien lo borra,
  el choque vuelve y ninguna otra prueba lo notaria.
* **La portada declara esquema claro.** ``color-scheme`` y ``theme-color``
  mandan al navegador pintar scrollbars y barras de sistema: en la portada clara
  deben ser claros, y en la consola oscura deben seguir oscuros.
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
        data={"email": email, "password": password, "csrf_token": ""},
        follow_redirects=False,
    )


# =========================================================================== #
# 1. La barra del armazon se repinta sobre el feed claro
# =========================================================================== #
class TestFeedRepaintsTheSharedHeader:
    def test_the_feed_override_exists_in_the_stylesheet(self, client):
        """Sin esta regla, la barra oscura vuelve sobre el fondo blanco."""
        body = client.get("/").text
        assert "body.gx-feed .appbar" in body

    def test_the_override_is_scoped_to_the_feed(self, client):
        """Las demas superficies conservan su consola oscura: el override no
        puede ser una regla global que aclare toda la web."""
        for path in ("/galaxy", "/planes", "/privacidad", "/portal"):
            assert "body.gx-feed .appbar" in client.get(path).text, (
                f"{path} no carga la hoja del armazon"
            )
        # El marcador del override viaja en la hoja compartida, pero el cuerpo
        # que lo activa (``class="gx-feed"``) solo lo lleva la portada.
        for path in ("/galaxy", "/planes", "/privacidad", "/portal"):
            assert 'class="gx-feed"' not in client.get(path).text, path

    def test_the_light_theme_declares_a_light_color_scheme(self, client):
        body = client.get("/").text
        assert '<meta name="color-scheme" content="light">' in body
        assert '<meta name="theme-color" content="#F8F9FA">' in body

    def test_the_dark_surfaces_keep_the_dark_color_scheme(self, client):
        for path in ("/galaxy", "/planes", "/privacidad", "/portal"):
            body = client.get(path).text
            assert '<meta name="color-scheme" content="dark">' in body, path


# =========================================================================== #
# 2. Coherencia del tema claro: degradado y radio unico
# =========================================================================== #
class TestLightThemeTokens:
    def test_the_feed_uses_the_requested_gradient(self, client):
        body = client.get("/").text
        assert "linear-gradient(180deg,#F8F9FA 0%,#E9ECEF 100%)" in body

    def test_the_feed_family_shares_one_radius_token(self, client):
        """Las tarjetas del feed comparten ``--gx-r``: antes cada bloque eligio
        el suyo (14/18/20 px) y el conjunto se leia desigual."""
        body = client.get("/").text
        assert "--gx-r:16px" in body
        assert body.count("var(--gx-r)") >= 3


# =========================================================================== #
# 3. Contadores del perfil: reales o no se pintan
# =========================================================================== #
class TestHonestProfileCounters:
    def test_counts_come_from_the_database(self, session):
        user, _ = accounts.register(session, email="a@example.com", password="x12345678")
        session.commit()
        counts = social_feed.counts_for_user(session, user.id)
        assert counts == {"posts": 0, "in_feed": 0, "likes": 0}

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

    def test_the_profile_does_not_invent_followers(self, client, session):
        """No hay grafo de seguir: el perfil no puede mostrar "Seguidores"."""
        _register(client)
        body = client.get("/cuenta/perfil").text
        assert "Seguidores" not in body
        assert "Siguiendo" not in body

    def test_the_profile_shows_the_real_counters(self, client, session):
        _register(client)
        body = client.get("/cuenta/perfil").text
        assert "Publicaciones" in body
        assert "En el feed" in body
        assert "Likes entregados" in body


# =========================================================================== #
# 4. El aislamiento sigue intacto: es un cambio de piel, no de motor
# =========================================================================== #
class TestIsolationIsUntouched:
    def test_dry_run_stays_on(self):
        assert settings.dry_run is True

    def test_the_provider_is_still_the_simulated_one(self):
        assert settings.active_provider == "simulated"

    def test_the_feed_still_promises_nothing_without_a_provider(self, client):
        body = client.get("/").text
        assert "Servicio no disponible" in body
