"""M90: capa social (perfil, feed enriquecido, moderacion y avisos).

Fija lo que no puede quedar solo en la vista:

* **El seeding es honesto.** La cuenta oficial y su bienvenida existen, pero no
  se siembra ninguna metrica de entrega: con ``dry_run`` no se ha enviado nada,
  asi que un "boost certificado de N" seria un dato fabricado.
* **El seeding es idempotente.** Reiniciar no duplica la cuenta ni el post.
* **El filtro de moderacion decide en el servidor.** Un texto ofensivo o de spam
  no se guarda, aunque el cliente no colabore.
* **Los avisos anonimizan.** El ticker no publica el UID completo ni el autor.
* **El desglose ``+N`` solo se pinta con un numero real**, nunca por defecto.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import accounts, moderation, seed, social_feed, ticker
from app.config import settings
from app.db import LikeRequest, SocialPost, User
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _user(session, email="jugador@example.com"):
    user, _ = accounts.register(session, email=email, password="contrasena123")
    session.commit()
    return user


# =========================================================================== #
# 1. Seeding oficial: existe, es honesto y es idempotente
# =========================================================================== #
class TestOfficialSeeding:
    def test_the_official_account_exists_and_is_verified(self, session):
        user = session.query(User).filter_by(email=seed.OFFICIAL_EMAIL).one()
        assert user.is_verified is True

    def test_the_official_account_cannot_log_in(self, session):
        """Sin hash de contrasena, la cuenta de la casa no es una puerta trasera."""
        user = session.query(User).filter_by(email=seed.OFFICIAL_EMAIL).one()
        assert not (user.password_hash or "")

    def test_seeding_twice_does_not_duplicate(self, temp_db):
        from app import db as db_module

        db_module.init_db()
        db_module.init_db()
        session = db_module.SessionLocal()
        try:
            accounts_rows = (
                session.query(User).filter_by(email=seed.OFFICIAL_EMAIL).count()
            )
            posts = (
                session.query(SocialPost)
                .filter(SocialPost.is_official.is_(True))
                .count()
            )
        finally:
            session.close()
        assert accounts_rows == 1
        assert posts == 1 + len(seed.OFFICIAL_POSTS)

    def test_the_welcome_post_carries_no_fabricated_metrics(self, session):
        """Ninguna publicacion sembrada declara likes: no se ha entregado nada."""
        for post in session.query(SocialPost).all():
            assert post.likes_added is None, post.body

    def test_the_homepage_shows_the_official_welcome(self, client):
        body = client.get("/galaxy").text
        assert "Cuenta oficial verificada" in body
        assert "gx-official" in body


# =========================================================================== #
# 2. Moderacion: decide el servidor
# =========================================================================== #
class TestModeration:
    @pytest.mark.parametrize(
        "text",
        ["eres un puto idiota", "p.u.t.a", "vete a la mierda", "eres un IMBECIL"],
    )
    def test_offensive_text_is_blocked(self, text):
        assert moderation.screen(text) == "contenido_ofensivo"

    @pytest.mark.parametrize(
        "text",
        ["likes gratis para todos", "gana dinero facil", "mira bit.ly/xyz"],
    )
    def test_spam_is_blocked(self, text):
        assert moderation.screen(text) == "spam"

    @pytest.mark.parametrize(
        "text",
        [
            "Busco escuadra para ranked",
            "Subi a heroico con mi equipo",
            "Los likes de la comunidad son reales",
        ],
    )
    def test_normal_text_passes(self, text):
        assert moderation.screen(text) is None

    def test_publishing_offensive_text_is_refused(self, session):
        user = _user(session)
        with pytest.raises(social_feed.SocialError) as exc:
            social_feed.publish(session, user=user, body="eres un pendejo")
        assert exc.value.code == "contenido_ofensivo"

    def test_a_blocked_post_is_not_stored(self, session):
        user = _user(session)
        before = session.query(SocialPost).count()
        with pytest.raises(social_feed.SocialError):
            social_feed.publish(session, user=user, body="likes gratis aqui")
        assert session.query(SocialPost).count() == before

    def test_the_client_patterns_mirror_the_server_list(self):
        pattern = moderation.client_patterns()
        assert "puta" in pattern
        assert "likes" in pattern


# =========================================================================== #
# 3. Feed: el desglose solo con datos reales, y la casilla manda
# =========================================================================== #
class TestFeedBreakdown:
    def test_a_plain_post_shows_no_likes_breakdown(self, session):
        user = _user(session)
        post = social_feed.publish(session, user=user, body="hola comunidad")
        assert post.likes_added is None
        row = next(p for p in social_feed.feed(session) if p["id"] == post.id)
        assert row["likes_added"] is None

    def test_a_send_post_carries_the_real_number(self, session):
        user = _user(session)
        post = social_feed.publish(
            session, user=user, body="envio hecho", likes_added=80, game_uid="123456"
        )
        assert post.likes_added == 80
        assert post.current_likes == 80

    def test_a_post_not_marked_for_the_feed_stays_out(self, session):
        user = _user(session)
        post = social_feed.publish(
            session,
            user=user,
            body="solo para mi panel",
            allow_feed_publish=False,
        )
        assert all(p["id"] != post.id for p in social_feed.feed(session))

    def test_the_breakdown_is_rendered_only_when_present(self, client, session):
        user = _user(session)
        social_feed.publish(session, user=user, body="texto normal sin likes")
        body = client.get("/comunidad").text
        assert '<span class="gx-likes">' not in body

        social_feed.publish(
            session, user=user, body="con likes", likes_added=80, game_uid="999"
        )
        body = client.get("/comunidad").text
        assert '<span class="gx-likes">' in body
        assert "+80" in body


# =========================================================================== #
# 4. Avisos: anonimizados
# =========================================================================== #
class TestTickerAnonymity:
    def test_the_uid_is_masked(self):
        assert ticker._mask_uid("123456789") == "*******89"
        assert ticker._mask_uid("12") == "***"

    def test_toasts_never_include_the_full_uid_or_author(self, session):
        session.add(
            LikeRequest(
                uid="123456789",
                region="CO",
                status="accepted",
                provider="simulated",
                requested_amount=6000,
            )
        )
        session.commit()
        html = ticker.toasts_html(ticker.recent_toasts(session))
        assert "123456789" not in html
        assert "*******89" in html

    def test_no_toasts_render_as_nothing(self):
        assert ticker.toasts_html([]) == ""


# =========================================================================== #
# 5. Invariantes de aislamiento (como el resto de misiones)
# =========================================================================== #
class TestIsolationInvariants:
    def test_dry_run_stays_on(self):
        assert settings.dry_run is True

    def test_no_demo_data_leaks_into_the_feed(self, client):
        body = client.get("/galaxy").text
        # El nombre fabricado de la fuente de demostracion es el dato que no
        # puede filtrarse. ``data-source="sample"`` no es una fuga: es la
        # etiqueta honesta de que la fuente activa no es real, y el perfil
        # publico la exige (ver ``test_public_profile``).
        assert "Muestra-1906" not in body
        assert "Muestra-" not in body
