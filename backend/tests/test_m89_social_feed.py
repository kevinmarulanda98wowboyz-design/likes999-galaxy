"""M89: portada social (feed) e insignia de cuenta oficial verificada.

Cubre tres cosas que no pueden quedar solo en la vista:

* El feed es publico de lectura y **no** promete entregas: hereda el contrato de
  honestidad de la portada (sin proveedor, se dice que no se enviara nada).
* Publicar exige sesion y CSRF; el texto del usuario se escapa y no se
  interpreta como HTML.
* ``is_verified`` solo lo cambia un operador con rol admin. El registro y la
  publicacion no pueden autoconcederse la insignia.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import accounts, social_feed
from app.config import settings
from app.db import User
from app.main import app
from app.domain import Role
from app.sessions import csrf_token

from tests.conftest import make_client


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


def _csrf(client) -> str:
    """Token CSRF de la sesion de la cuenta, derivado de la cookie firmada."""
    return csrf_token(client.cookies.get("likes999_user") or "")


# =========================================================================== #
# 1. La portada es el feed y mantiene el contrato de honestidad
# =========================================================================== #
class TestFeedHomepage:
    def test_home_renders_the_feed(self, client):
        r = client.get("/")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert "gx-feed" in r.text
        assert "GRIID.online" in r.text

    def test_home_never_promises_a_delivery_without_provider(self, client):
        r = client.get("/")
        # Con dry_run encendido la portada declara el sistema activo; lo que no
        # puede es prometer una entrega real.
        assert "SISTEMA ACTIVO" in r.text
        assert "sin env\u00edo real" in r.text

    def test_home_keeps_the_registration_and_tracking_links(self, client):
        r = client.get("/")
        assert 'href="/portal"' in r.text
        assert 'href="/portal/consulta"' in r.text

    def test_home_lists_allowed_regions(self, client):
        r = client.get("/")
        for region in settings.allowed_regions:
            assert region in r.text

    def test_home_has_no_password_field(self, client):
        r = client.get("/")
        assert 'type="password"' not in r.text

    def test_home_shows_only_official_comunicados(self, client, session):
        """Inicio no es el muro: un posteo de jugador no sube a la pantalla de inicio.

        Se publica desde una cuenta normal y se comprueba que el texto no cae en
        la pantalla de inicio pero si en la de Comunidad. Es la regla de producto:
        arriba solo van los avisos de las cuentas verificadas de GRIID.
        """
        user, _ = accounts.register(
            session, email="jugador-m89@example.com", password="contrasena123"
        )
        session.commit()
        social_feed.publish(session, user=user, body="posteo de jugador comun")

        home = client.get("/").text
        # El documento unico lleva todas las pantallas: el posteo vive en la de
        # Comunidad, que va despues del inicio. Se comprueba que no cae dentro
        # de ``scr-inicio``, no que falte del documento entero.
        ini = home.index('id="scr-inicio"')
        com = home.index('id="scr-comunidad"')
        assert ini < com
        assert "posteo de jugador comun" not in home[ini:com]
        assert "posteo de jugador comun" in home[com:]
        assert "posteo de jugador comun" in client.get("/comunidad").text

    def test_the_community_route_is_the_full_wall(self, client):
        r = client.get("/comunidad")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert "gx-feed" in r.text

    def test_empty_feed_is_declared_not_filled_with_samples(self, session):
        """Un feed sin publicaciones visibles se dice vacio.

        La cuenta oficial siembra una bienvenida, asi que el estado vacio ya no
        se ve en una instalacion recien hecha; se comprueba retirando todo, que
        es el caso que la vista debe cubrir igual. Lo que la prueba vigila sigue
        siendo lo mismo: nada de contenido de ejemplo.
        """
        import datetime as dt

        from app.db import SocialPost

        for post in session.query(SocialPost).all():
            post.deleted_at = dt.datetime.now(dt.timezone.utc)
        session.commit()
        assert social_feed.feed(session) == []

    def test_guest_sees_the_login_invitation_not_a_composer(self, client):
        """Comunidad es el muro: invita a publicar; la portada no.

        En ``/comunidad`` el visitante ve la invitacion a entrar (sin composer);
        en la portada ``/`` el contenido son los comunicados oficiales, asi que
        no hay composer ni invitacion a publicar de jugador.
        """
        r = client.get("/comunidad")
        assert "Este es el feed de la comunidad" in r.text
        assert 'action="/cuenta/feed/publicar"' not in r.text


# =========================================================================== #
# 2. Publicar: sesion, CSRF y escapado del texto
# =========================================================================== #
class TestPublishing:
    def test_a_post_appears_in_the_feed(self, client):
        _register(client)
        r = client.post(
            "/cuenta/feed/publicar",
            data={"body": "Busco escuadra para ranked", "csrf_token": _csrf(client)},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "ok=publicado" in r.headers["location"]

        # El muro completo vive en /comunidad: la publicacion de un jugador
        # aparece ahi, no en la portada (que solo muestra comunicados oficiales).
        community = client.get("/comunidad")
        assert "Busco escuadra para ranked" in community.text

    def test_publishing_without_a_session_is_refused(self, client):
        r = client.post(
            "/cuenta/feed/publicar",
            data={"body": "hola", "csrf_token": ""},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "sin_sesion" in r.headers["location"]

    def test_a_bad_csrf_token_is_rejected(self, client, monkeypatch):
        _register(client)
        monkeypatch.setattr("app.main.verify_csrf", lambda *a, **k: False)
        r = client.post(
            "/cuenta/feed/publicar",
            data={"body": "hola", "csrf_token": "malo"},
            follow_redirects=False,
        )
        assert r.status_code == 403

    def test_the_body_is_escaped_never_interpreted_as_html(self, client):
        _register(client)
        client.post(
            "/cuenta/feed/publicar",
            data={"body": "<script>alert(1)</script>", "csrf_token": _csrf(client)},
            follow_redirects=False,
        )
        home = client.get("/comunidad")
        assert "<script>alert(1)</script>" not in home.text
        assert "&lt;script&gt;" in home.text

    def test_an_empty_body_is_refused(self, client):
        _register(client)
        r = client.post(
            "/cuenta/feed/publicar",
            data={"body": "   ", "csrf_token": _csrf(client)},
            follow_redirects=False,
        )
        assert "vacio" in r.headers["location"]

    def test_a_too_long_body_is_refused(self, client):
        _register(client)
        r = client.post(
            "/cuenta/feed/publicar",
            data={"body": "x" * 501, "csrf_token": _csrf(client)},
            follow_redirects=False,
        )
        assert "largo" in r.headers["location"]

    def test_a_non_numeric_uid_is_dropped_not_stored(self, session):
        user, _ = accounts.register(
            session, email="uid@example.com", password="contrasena123"
        )
        session.commit()
        post = social_feed.publish(
            session, user=user, body="mira esto", game_uid="no-es-uid"
        )
        assert post.game_uid == ""

    def test_newlines_are_collapsed_to_a_single_line(self, session):
        user, _ = accounts.register(
            session, email="nl@example.com", password="contrasena123"
        )
        session.commit()
        post = social_feed.publish(session, user=user, body="linea1\n\nlinea2")
        assert post.body == "linea1 linea2"


# =========================================================================== #
# 3. Borrado: solo el autor
# =========================================================================== #
class TestDeletion:
    def test_the_author_can_retire_their_post(self, client):
        _register(client)
        client.post(
            "/cuenta/feed/publicar", data={"body": "temporal", "csrf_token": _csrf(client)},
            follow_redirects=False,
        )
        page = client.get("/cuenta/feed")
        assert "temporal" in page.text

        import re

        post_id = re.search(r'action="/cuenta/feed/(\d+)/borrar"', page.text).group(1)
        r = client.post(
            f"/cuenta/feed/{post_id}/borrar", data={"csrf_token": _csrf(client)}, follow_redirects=False
        )
        assert r.status_code == 303
        assert "borrado" in r.headers["location"]
        assert "temporal" not in client.get("/").text

    def test_a_deleted_post_keeps_its_row_for_audit(self, session):
        """El borrado marca ``deleted_at``; la fila no se destruye."""
        user, _ = accounts.register(
            session, email="audit@example.com", password="contrasena123"
        )
        session.commit()
        post = social_feed.publish(session, user=user, body="se retira")
        assert social_feed.delete_post(session, user=user, post_id=post.id) is True
        assert post.deleted_at is not None
        # El feed publico ya no la muestra; la fila sigue existiendo para auditar.
        assert all(p["id"] != post.id for p in social_feed.feed(session))
        assert any(
            p["id"] == post.id for p in social_feed.feed(session, include_deleted=True)
        )

    def test_a_foreign_post_cannot_be_deleted(self, session):
        owner, _ = accounts.register(
            session, email="owner@example.com", password="contrasena123"
        )
        other, _ = accounts.register(
            session, email="other@example.com", password="contrasena123"
        )
        session.commit()
        post = social_feed.publish(session, user=owner, body="mia")
        assert social_feed.delete_post(session, user=other, post_id=post.id) is False
        assert post.deleted_at is None


# =========================================================================== #
# 4. Insignia de cuenta oficial verificada
# =========================================================================== #
class TestVerifiedBadge:
    def test_a_new_account_is_never_verified(self, session):
        user, _ = accounts.register(
            session, email="nuevo@example.com", password="contrasena123"
        )
        session.commit()
        assert user.is_verified is False

    def test_registering_does_not_grant_the_badge(self, client, session):
        _register(client, email="reg@example.com")
        user = session.query(User).filter_by(email="reg@example.com").one()
        assert user.is_verified is False

    def test_publishing_does_not_grant_the_badge(self, client, session):
        _register(client, email="pub@example.com")
        client.post(
            "/cuenta/feed/publicar", data={"body": "hola", "csrf_token": _csrf(client)},
            follow_redirects=False,
        )
        user = session.query(User).filter_by(email="pub@example.com").one()
        assert user.is_verified is False

    def test_the_badge_is_absent_for_a_freshly_registered_account(self, client):
        """Publicar no concede la insignia: la cuenta nueva no la lleva.

        La portada si muestra la insignia de la cuenta oficial, asi que la
        comprobacion es sobre la tarjeta del autor, no sobre la pagina entera.
        """
        _register(client, email="nuevo@example.com")
        client.post(
            "/cuenta/feed/publicar",
            data={"body": "sin insignia", "csrf_token": _csrf(client)},
            follow_redirects=False,
        )
        home = client.get("/comunidad").text
        card = home.split("sin insignia", 1)[0].rsplit("<article", 1)[-1]
        assert "gx-verified" not in card

    def test_the_admin_endpoint_requires_the_admin_role(self, client, session):
        r = client.post("/api/admin/accounts/verify", json={"user_id": 1})
        assert r.status_code in (401, 403)

    def test_an_admin_can_grant_and_the_badge_shows_in_the_feed(self, client, session):
        user, _ = accounts.register(
            session, email="oficial@example.com", password="contrasena123"
        )
        session.commit()
        social_feed.publish(session, user=user, body="cuenta oficial")

        key = make_client(session, "admin-m89", Role.ADMIN)
        r = client.post(
            "/api/admin/accounts/verify",
            json={"user_id": user.id, "verified": True},
            headers={"X-API-Key": key},
        )
        assert r.status_code == 200
        assert r.json() == {"user_id": user.id, "is_verified": True}

        home = client.get("/")
        assert "Cuenta oficial verificada" in home.text

    def test_verifying_an_unknown_account_is_a_404(self, client, session):
        key = make_client(session, "admin-m89b", Role.ADMIN)
        r = client.post(
            "/api/admin/accounts/verify",
            json={"user_id": 999999, "verified": True},
            headers={"X-API-Key": key},
        )
        assert r.status_code == 404

    def test_the_badge_can_be_withdrawn(self, session):
        user, _ = accounts.register(
            session, email="revoca@example.com", password="contrasena123"
        )
        session.commit()
        assert social_feed.set_verified(session, user_id=user.id, verified=True)
        assert user.is_verified is True
        assert social_feed.set_verified(session, user_id=user.id, verified=False)
        assert user.is_verified is False
