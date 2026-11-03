"""Rangos por actividad real, notificaciones e historial (M93-M95).

Que fija esta suite
-------------------
Tres capas que comparten una misma regla: **nada se inventa**.

* ``app.ranks``      — el rango sale del movimiento real, no de un campo.
* ``app.notifications`` — la alerta se deriva de una fila; sin fila no hay alerta.
* ``app.history``    — el historial lista las solicitudes de *esa* cuenta.

Los casos que importan son los bordes: una cuenta sin actividad, una accion
sobre uno mismo (que no debe notificar), un estado incierto (que no puede
pintarse como exito) y el aislamiento entre cuentas.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import history, notifications, ranks
from app.db import (
    CreditLedger,
    Follow,
    LikeRequest,
    PostComment,
    PostLike,
    SocialPost,
    User,
    init_db,
)
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _user(session, email: str, name: str = "") -> User:
    user = User(email=email, display_name=name or email.split("@")[0])
    session.add(user)
    session.commit()
    return user


def _post(session, user: User, body: str = "hola") -> SocialPost:
    post = SocialPost(user_id=user.id, body=body, allow_feed_publish=True)
    session.add(post)
    session.commit()
    return post


# =========================================================================== #
# 1. Rangos: el escalon sale de la actividad, no de un campo editable
# =========================================================================== #
class TestRanks:
    def test_a_new_account_starts_at_the_bottom(self, session):
        user = _user(session, "nuevo@example.com")
        rank, _score = ranks.rank_for_user(session, user.id)
        assert rank.label == "Bronce"
        assert rank.key == ranks.RANKS[0].key

    def test_score_is_zero_with_no_activity(self, session):
        user = _user(session, "cero@example.com")
        _rank, score = ranks.rank_for_user(session, user.id)
        assert score == 0

    def test_activity_raises_the_rank(self, session):
        """Publicar mueve el escalon: la actividad es lo que se mide."""
        user = _user(session, "activo@example.com")
        before, _ = ranks.rank_for_user(session, user.id)
        for i in range(6):
            _post(session, user, f"post {i}")
        after, score = ranks.rank_for_user(session, user.id)
        assert after.key != before.key
        assert score > 0

    def test_the_score_never_comes_from_a_declared_field(self, session):
        """Escribir un campo a mano no cambia el rango: no hay tal campo.

        Se comprueba el contrato inverso: dos cuentas con la misma actividad
        tienen la misma puntuacion, aunque una se llame distinto.
        """
        a = _user(session, "a@example.com", "Leyenda")
        b = _user(session, "b@example.com", "Recluta")
        _post(session, a)
        _post(session, b)
        assert ranks.rank_for_user(session, a.id)[1] == ranks.rank_for_user(
            session, b.id
        )[1]

    def test_rank_is_monotonic_in_score(self):
        """A mas puntuacion, nunca un rango menor."""
        order = [r.key for r in ranks.RANKS]
        assert len(order) == len(set(order))
        thresholds = [r.threshold for r in ranks.RANKS]
        assert thresholds == sorted(thresholds)

    def test_batch_resolution_matches_individual(self, session):
        a = _user(session, "x@example.com")
        b = _user(session, "y@example.com")
        _post(session, b)
        batch = ranks.ranks_for_users(session, [a.id, b.id])
        assert batch[a.id].key == ranks.rank_for_user(session, a.id)[0].key
        assert batch[b.id].key == ranks.rank_for_user(session, b.id)[0].key

    def test_batch_of_nobody_is_empty(self, session):
        assert ranks.ranks_for_users(session, []) == {}


# =========================================================================== #
# 1b. El rango vive en el perfil, no en el feed
# =========================================================================== #
class TestRankBelongsToTheProfile:
    """El feed se lee limpio; el rango se consulta entrando al perfil.

    Repetir la medalla bajo cada publicacion ensuciaba la lista sin aportar nada
    al leer: el rango es un dato de contexto de la cuenta, y su sitio es la
    cabecera del perfil.
    """

    def test_the_feed_card_does_not_paint_a_rank(self, client, session):
        user = _user(session, "feedrank@example.com", "Con Rango")
        _post(session, user, "publicacion de prueba")
        body = client.get("/comunidad").text
        assert "publicacion de prueba" in body
        # La regla CSS viaja en la hoja compartida; lo que no debe existir es el
        # elemento: ni la medalla en el marcado ni su etiqueta accesible.
        assert 'class="gx-rankbadge' not in body
        assert 'aria-label="Rango ' not in body

    def test_the_feed_payload_carries_no_rank_field(self, session):
        from app import social_feed

        user = _user(session, "norank@example.com")
        _post(session, user)
        rows = social_feed.feed(session)
        assert rows and all("rank" not in row for row in rows)

    def test_the_comment_payload_carries_no_rank_field(self, session):
        from app import social_graph

        user = _user(session, "crank@example.com")
        post = _post(session, user)
        session.add(
            PostComment(post_id=post.id, user_id=user.id, body="un comentario")
        )
        session.commit()
        rows = social_graph.comments_for(session, post.id)
        assert rows and all("rank" not in row for row in rows)

    def test_the_profile_header_paints_the_rank(self, client, session):
        user = _user(session, "perfilrank@example.com", "Con Medalla")
        _post(session, user)
        body = client.get(f"/u/{user.id}").text
        assert "gx-rankbadge" in body
        assert "Bronce" in body


# =========================================================================== #
# 2. Notificaciones: derivadas de hechos, nunca fabricadas
# =========================================================================== #
class TestNotifications:
    def test_no_events_means_no_notifications(self, session):
        user = _user(session, "sola@example.com")
        assert notifications.collect(session, user.id) == []
        assert notifications.unread_count(session, user.id) == 0

    def test_a_follow_notifies_the_followee(self, session):
        target = _user(session, "destino@example.com", "Kevin")
        fan = _user(session, "fan@example.com", "Ana")
        session.add(Follow(follower_id=fan.id, followee_id=target.id))
        session.commit()
        items = notifications.collect(session, target.id)
        assert len(items) == 1
        assert items[0]["kind"] == "seguidor"
        assert "Kevin" not in items[0]["actor"]["display_name"]

    def test_my_own_action_does_not_notify_me(self, session):
        """Comentarse a uno mismo no es una novedad."""
        user = _user(session, "yo@example.com")
        post = _post(session, user)
        session.add(PostComment(post_id=post.id, user_id=user.id, body="mi nota"))
        session.commit()
        assert notifications.collect(session, user.id) == []

    def test_a_comment_on_my_post_notifies_me(self, session):
        owner = _user(session, "dueno@example.com")
        other = _user(session, "otro@example.com", "Rival")
        post = _post(session, owner)
        session.add(PostComment(post_id=post.id, user_id=other.id, body="buena"))
        session.commit()
        items = notifications.collect(session, owner.id)
        assert [i["kind"] for i in items] == ["comentario"]

    def test_a_reaction_on_my_post_notifies_me(self, session):
        owner = _user(session, "dueno2@example.com")
        other = _user(session, "otro2@example.com")
        post = _post(session, owner)
        session.add(PostLike(post_id=post.id, user_id=other.id))
        session.commit()
        assert [i["kind"] for i in notifications.collect(session, owner.id)] == [
            "reaccion"
        ]

    def test_a_retracted_reaction_takes_the_alert_with_it(self, session):
        """Sin fila no hay alerta: la notificacion no sobrevive al hecho."""
        owner = _user(session, "dueno3@example.com")
        other = _user(session, "otro3@example.com")
        post = _post(session, owner)
        like = PostLike(post_id=post.id, user_id=other.id)
        session.add(like)
        session.commit()
        assert notifications.unread_count(session, owner.id) == 1
        session.delete(like)
        session.commit()
        assert notifications.collect(session, owner.id) == []

    def test_everything_is_unread_before_the_first_visit(self, session):
        target = _user(session, "nuevo2@example.com")
        fan = _user(session, "fan2@example.com")
        session.add(Follow(follower_id=fan.id, followee_id=target.id))
        session.commit()
        assert notifications.unread_count(session, target.id) == 1

    def test_marking_seen_clears_the_counter(self, session):
        target = _user(session, "visto@example.com")
        fan = _user(session, "fan3@example.com")
        session.add(Follow(follower_id=fan.id, followee_id=target.id))
        session.commit()
        notifications.mark_seen(session, target.id)
        assert notifications.unread_count(session, target.id) == 0

    def test_a_later_event_is_unread_again(self, session):
        """La marca es temporal: lo posterior a ella vuelve a contar."""
        target = _user(session, "visto2@example.com")
        fan = _user(session, "fan4@example.com")
        session.add(Follow(follower_id=fan.id, followee_id=target.id))
        session.commit()
        notifications.mark_seen(session, target.id)
        # Se fuerza un instante posterior al de la marca.
        row = session.query(Follow).first()
        row.created_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=1)
        session.commit()
        assert notifications.unread_count(session, target.id) == 1

    def test_marking_a_missing_account_is_a_no_op(self, session):
        notifications.mark_seen(session, 999999)

    def test_the_cap_is_respected(self, session):
        target = _user(session, "popular@example.com")
        for i in range(5):
            fan = _user(session, f"f{i}@example.com")
            session.add(Follow(follower_id=fan.id, followee_id=target.id))
        session.commit()
        assert len(notifications.collect(session, target.id, limit=2)) == 2


# =========================================================================== #
# 3. Historial: cada cuenta ve lo suyo, con el estado traducido
# =========================================================================== #
class TestHistory:
    def _request(self, session, user, uid: str, status: str = "solicitado") -> LikeRequest:
        req = LikeRequest(
            uid=uid,
            region="CO",
            status=status,
            provider="simulated",
            actor=f"user:{user.id}",
            requested_amount=80,
        )
        session.add(req)
        session.commit()
        return req

    def test_a_new_account_has_no_history(self, session):
        user = _user(session, "limpia@example.com")
        assert history.for_user(session, user) == []

    def test_my_own_request_appears(self, session):
        user = _user(session, "con@example.com")
        self._request(session, user, "123456789")
        rows = history.for_user(session, user)
        assert len(rows) == 1
        assert rows[0]["uid"] == "123456789"

    def test_another_accounts_request_does_not_appear(self, session):
        """El vinculo es el actor: no se puede leer el historial ajeno."""
        mine = _user(session, "mio@example.com")
        other = _user(session, "ajeno@example.com")
        self._request(session, other, "987654321")
        assert history.for_user(session, mine) == []

    def test_the_internal_status_is_never_shown_raw(self, session):
        user = _user(session, "estado@example.com")
        self._request(session, user, "111222333", status="solicitado")
        row = history.for_user(session, user)[0]
        assert row["status"] == "en_cola"
        assert row["status"] == row["status"].lower()
        assert row["status_text"] == "En cola"

    def test_an_uncertain_status_is_not_painted_as_success(self, session):
        user = _user(session, "incierta@example.com")
        self._request(session, user, "444555666", status="incierto")
        row = history.for_user(session, user)[0]
        assert row["tone"] == "warn"
        assert row["tone"] != "ok"

    def test_a_confirmed_status_is_green(self, session):
        user = _user(session, "ok@example.com")
        self._request(session, user, "777888999", status="confirmado")
        assert history.for_user(session, user)[0]["tone"] == "ok"

    def test_the_cost_comes_from_the_ledger(self, session):
        """El gasto se lee del libro mayor, no de un numero decorativo."""
        user = _user(session, "coste@example.com")
        self._request(session, user, "555444333")
        assert history.for_user(session, user)[0]["cost"] is None
        session.add(
            CreditLedger(
                user_id=user.id,
                reason="free_send",
                amount=-50,
                balance_after=100,
                reference="555444333",
            )
        )
        session.commit()
        assert history.for_user(session, user)[0]["cost"] == 50

    def test_an_unknown_status_maps_to_an_error_tone(self, session):
        """Un estado que no reconocemos es un error, nunca un exito ni un gris
        que invite a pensar que sigue en curso."""
        user = _user(session, "raro@example.com")
        self._request(session, user, "101010101", status="estado_que_no_existe")
        row = history.for_user(session, user)[0]
        assert row["status"] == "error"
        assert row["tone"] == "bad"

    def test_the_newest_request_comes_first(self, session):
        user = _user(session, "orden@example.com")
        self._request(session, user, "222333444")
        self._request(session, user, "555666777")
        rows = history.for_user(session, user)
        assert rows[0]["uid"] == "555666777"


# =========================================================================== #
# 4. La superficie: el panel sirve el historial y el centro de avisos
# =========================================================================== #
class TestSurfaces:
    def test_the_account_panel_renders_the_history_section(self, client):
        client.post(
            "/cuenta/registro",
            data={
                "email": "panel@example.com",
                "password": "x12345678",
                "password2": "x12345678",
                "terms": "si",
            },
        )
        body = client.get("/cuenta").text
        assert "Historial de solicitudes" in body
        assert "Historial de creditos" in body

    def test_the_galaxy_console_offers_the_notification_bell(self, client):
        """La campana es para quien tiene cuenta: sin sesion no hay avisos."""
        client.post(
            "/cuenta/registro",
            data={
                "email": "campana@example.com",
                "password": "x12345678",
                "password2": "x12345678",
                "terms": "si",
            },
            follow_redirects=False,
        )
        body = client.get("/galaxy").text
        assert 'id="btn-notif"' in body
        assert 'id="ov-notif"' in body

    def test_an_anonymous_visitor_gets_no_bell(self, client):
        assert 'id="btn-notif"' not in client.get("/galaxy").text

    def test_marking_seen_without_a_session_is_quiet(self, client):
        """Sin sesion no hay nada que marcar, y no es un error del visitante."""
        resp = client.post("/cuenta/notificaciones/visto", data={})
        assert resp.status_code == 204

    def test_marking_seen_without_csrf_is_refused(self, client):
        """Es una escritura: sin token no se ejecuta."""
        client.post(
            "/cuenta/registro",
            data={
                "email": "csrf@example.com",
                "password": "x12345678",
                "password2": "x12345678",
                "terms": "si",
            },
        )
        resp = client.post("/cuenta/notificaciones/visto", data={})
        assert resp.status_code == 403


# =========================================================================== #
# 4. Campanita de la cabecera (M97): pinta el hecho, no un texto de relleno
# =========================================================================== #
class TestHeaderBell:
    """El panel se alimenta de ``notifications.collect`` tal cual.

    El campo de fecha que trae ``collect`` es un ``datetime`` en ``at``; el
    panel lo traduce a "hace X". Antes leia una clave ``when`` que nadie
    escribia, asi que la hora nunca salia.
    """

    def test_no_session_means_no_bell(self):
        from app import chrome

        assert chrome.notification_bell(notifications=None) == ""

    def test_a_session_without_alerts_gets_an_empty_panel(self):
        from app import chrome

        html = chrome.notification_bell(notifications=[], unread=0)
        assert 'class="bellwrap"' in html
        assert 'class="bempty"' in html
        assert "bell-dot" not in html

    def test_each_alert_shows_its_relative_time(self):
        from app import chrome

        now = dt.datetime.now(dt.timezone.utc)
        html = chrome.notification_bell(
            notifications=[
                {
                    "kind": "seguidor",
                    "actor": {"display_name": "Ana"},
                    "text": "empezo a seguirte.",
                    "href": "/cuenta",
                    "at": now - dt.timedelta(minutes=5),
                }
            ],
            unread=1,
        )
        assert "hace 5 min" in html
        assert "Ana" in html
        assert '<span class="bell-dot">1</span>' in html

    def test_an_old_alert_is_measured_in_days(self):
        from app import chrome

        assert chrome._ago(
            dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3)
        ) == "hace 3 d"

    def test_a_missing_date_paints_no_label(self):
        """Sin fecha no se inventa un "hace un momento"."""
        from app import chrome

        assert chrome._ago(None) == ""
        assert chrome._ago("2026-01-01") == ""

    def test_a_naive_date_is_read_as_utc(self):
        from app import chrome

        naive = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        assert chrome._ago(naive) in ("hace un momento", "hace 1 min")

    def test_the_bell_counts_up_to_99_plus(self):
        from app import chrome

        assert '<span class="bell-dot">99+</span>' in chrome.notification_bell(
            notifications=[], unread=150
        )

    def test_a_real_follow_reaches_the_header(self, client, session):
        """El camino completo: fila -> collect -> cabecera con la hora."""
        target = _user(session, "cabecera@example.com", "Kevin")
        fan = _user(session, "fan9@example.com", "Ana")
        session.add(Follow(follower_id=fan.id, followee_id=target.id))
        session.commit()

        items = notifications.collect(session, target.id)
        assert [i["kind"] for i in items] == ["seguidor"]
        assert isinstance(items[0]["at"], dt.datetime)

        from app import chrome

        html = chrome.notification_bell(
            notifications=items, unread=notifications.unread_count(session, target.id)
        )
        assert "empezo a seguirte." in html
        assert "hace un momento" in html
        assert "Ana" in html
