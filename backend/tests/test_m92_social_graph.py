"""Motor social de GRIID.online (M92): seguir, comentar y reaccionar.

Que fija esta suite
-------------------
El grafo social es la pieza que el resto del sitio daba por supuesta: desde M90
existian ``users.followers_count`` y ``users.following_count``, pero **nadie los
movia**. Aqui se comprueba que las unicas funciones que los mueven lo hacen bien
y que no se puede fabricar un contador sin una accion real detras.

Los casos que importan:

* Seguir dos veces no cuenta dos veces (idempotencia por indice unico).
* Nadie se sigue a si mismo: lo rechaza el servicio y el ``CHECK`` de la tabla.
* Dejar de seguir baja el contador, y hacerlo sobre una relacion inexistente no
  es un error.
* Un like es una fila y se apaga volviendo a pulsar; el total es ``COUNT(*)``.
* El texto del comentario pasa por moderacion y nunca se interpreta como HTML.
* Los contadores del perfil salen del grafo, no de un numero declarado.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import social_graph as sg
from app.db import Follow, PostComment, PostLike, SocialPost, User
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _user(session, email: str, name: str) -> User:
    user = User(email=email, display_name=name, first_name=name)
    session.add(user)
    session.commit()
    return user


# --------------------------------------------------------------------------- #
# Seguir / dejar de seguir
# --------------------------------------------------------------------------- #
class TestFollow:
    def test_follow_creates_edge_and_moves_counts(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")

        assert sg.follow(session, follower=ana, followee_id=beto.id) is True

        session.refresh(ana)
        session.refresh(beto)
        assert beto.followers_count == 1
        assert ana.following_count == 1
        assert session.query(Follow).count() == 1

    def test_following_twice_is_not_counted_twice(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")

        assert sg.follow(session, follower=ana, followee_id=beto.id) is True
        assert sg.follow(session, follower=ana, followee_id=beto.id) is False

        session.refresh(beto)
        assert beto.followers_count == 1
        assert session.query(Follow).count() == 1

    def test_cannot_follow_yourself(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        with pytest.raises(sg.SocialGraphError) as exc:
            sg.follow(session, follower=ana, followee_id=ana.id)
        assert exc.value.code == "a_ti_mismo"
        assert session.query(Follow).count() == 0

    def test_following_a_missing_account_is_refused(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        with pytest.raises(sg.SocialGraphError) as exc:
            sg.follow(session, follower=ana, followee_id=999999)
        assert exc.value.code == "no_existe"

    def test_unfollow_lowers_the_count(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        sg.follow(session, follower=ana, followee_id=beto.id)

        assert sg.unfollow(session, follower=ana, followee_id=beto.id) is True
        session.refresh(beto)
        session.refresh(ana)
        assert beto.followers_count == 0
        assert ana.following_count == 0

    def test_unfollowing_what_was_never_followed_is_a_noop(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        assert sg.unfollow(session, follower=ana, followee_id=beto.id) is False

    def test_self_follow_is_blocked_at_the_database_level(self, session):
        """El ``CHECK`` protege aunque alguien inserte saltandose el servicio."""
        ana = _user(session, "ana@x.com", "Ana")
        session.add(Follow(follower_id=ana.id, followee_id=ana.id))
        with pytest.raises(Exception):
            session.commit()
        session.rollback()

    def test_followers_and_following_lists(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        carla = _user(session, "carla@x.com", "Carla")
        sg.follow(session, follower=ana, followee_id=beto.id)
        sg.follow(session, follower=carla, followee_id=beto.id)

        followers = sg.followers_of(session, beto.id)
        assert {f["display_name"] for f in followers} == {"Ana", "Carla"}
        assert {f["display_name"] for f in sg.following_of(session, ana.id)} == {"Beto"}

    def test_public_card_never_exposes_the_email(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        card = sg._public_card(ana)
        assert "email" not in card
        assert "ana@x.com" not in str(card)


# --------------------------------------------------------------------------- #
# Comentarios
# --------------------------------------------------------------------------- #
class TestComments:
    def _post(self, session, user) -> SocialPost:
        post = SocialPost(user_id=user.id, body="hola", allow_feed_publish=True)
        session.add(post)
        session.commit()
        return post

    def test_comment_is_stored_and_counted(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)

        sg.add_comment(session, user=ana, post_id=post.id, body="buena jugada")
        assert sg.count_comments(session, post.id) == 1
        listed = sg.comments_for(session, post.id)
        assert listed[0]["body"] == "buena jugada"
        assert listed[0]["author"]["display_name"] == "Ana"

    def test_empty_comment_is_refused(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        with pytest.raises(sg.SocialGraphError) as exc:
            sg.add_comment(session, user=ana, post_id=post.id, body="   ")
        assert exc.value.code == "vacio"

    def test_overlong_comment_is_refused(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        with pytest.raises(sg.SocialGraphError) as exc:
            sg.add_comment(
                session, user=ana, post_id=post.id, body="x" * (sg.MAX_COMMENT_LENGTH + 1)
            )
        assert exc.value.code == "largo"

    def test_comment_on_missing_post_is_refused(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        with pytest.raises(sg.SocialGraphError) as exc:
            sg.add_comment(session, user=ana, post_id=999999, body="hola")
        assert exc.value.code == "no_encontrada"

    def test_author_can_delete_own_comment(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        comment = sg.add_comment(session, user=ana, post_id=post.id, body="hola")

        assert sg.delete_comment(session, user=ana, comment_id=comment.id) is True
        assert sg.count_comments(session, post.id) == 0

    def test_post_owner_can_delete_a_foreign_comment(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        comment = sg.add_comment(session, user=ana, post_id=post.id, body="hola")

        assert sg.delete_comment(session, user=beto, comment_id=comment.id) is True

    def test_stranger_cannot_delete_a_comment(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        carla = _user(session, "carla@x.com", "Carla")
        post = self._post(session, beto)
        comment = sg.add_comment(session, user=ana, post_id=post.id, body="hola")

        assert sg.delete_comment(session, user=carla, comment_id=comment.id) is False
        assert sg.count_comments(session, post.id) == 1


# --------------------------------------------------------------------------- #
# Reacciones
# --------------------------------------------------------------------------- #
class TestLikes:
    def _post(self, session, user) -> SocialPost:
        post = SocialPost(user_id=user.id, body="hola", allow_feed_publish=True)
        session.add(post)
        session.commit()
        return post

    def test_like_toggles_on_and_off(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)

        first = sg.toggle_like(session, user=ana, post_id=post.id)
        assert first["liked"] is True
        assert first["likes"] == 1
        assert first["reaction"] == "like"
        assert first["breakdown"] == [
            {"key": "like", "label": "Me gusta", "emoji": "\U0001f44d",
             "tone": "#e6c169", "count": 1}
        ]

        second = sg.toggle_like(session, user=ana, post_id=post.id)
        assert second["liked"] is False
        assert second["likes"] == 0
        assert second["reaction"] == ""
        assert second["breakdown"] == []
        assert session.query(PostLike).count() == 0

    def test_toggle_without_kind_clears_any_reaction(self, session):
        """El formulario sin JavaScript no manda tipo: sigue quitando lo que haya."""
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        sg.toggle_like(session, user=ana, post_id=post.id, kind="fire")

        cleared = sg.toggle_like(session, user=ana, post_id=post.id)
        assert cleared["liked"] is False
        assert cleared["likes"] == 0

    def test_reaction_can_be_changed_without_adding_a_row(self, session):
        """Cambiar de reaccion reescribe la fila: el total es de personas, no de toques."""
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        sg.toggle_like(session, user=ana, post_id=post.id, kind="like")

        changed = sg.toggle_like(session, user=ana, post_id=post.id, kind="fire")
        assert changed["likes"] == 1
        assert changed["reaction"] == "fire"
        assert changed["breakdown"] == [
            {"key": "fire", "label": "Increible", "emoji": "\U0001f525",
             "tone": "#ff9a3d", "count": 1}
        ]
        assert session.query(PostLike).count() == 1

    def test_same_reaction_twice_removes_it(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        sg.toggle_like(session, user=ana, post_id=post.id, kind="love")

        off = sg.toggle_like(session, user=ana, post_id=post.id, kind="love")
        assert off["liked"] is False
        assert off["likes"] == 0

    def test_unknown_reaction_falls_back_to_like(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)

        state = sg.toggle_like(session, user=ana, post_id=post.id, kind="<script>")
        assert state["reaction"] == "like"
        assert state["likes"] == 1

    def test_like_count_is_the_row_count(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        carla = _user(session, "carla@x.com", "Carla")
        post = self._post(session, beto)
        sg.toggle_like(session, user=ana, post_id=post.id)
        sg.toggle_like(session, user=carla, post_id=post.id)

        assert sg.like_count(session, post.id) == 2
        assert session.query(PostLike).count() == 2

    def test_has_liked_reflects_the_viewer(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        sg.toggle_like(session, user=ana, post_id=post.id)

        assert sg.has_liked(session, post_id=post.id, user_id=ana.id) is True
        assert sg.has_liked(session, post_id=post.id, user_id=beto.id) is False

    def test_like_on_missing_post_is_refused(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        with pytest.raises(sg.SocialGraphError) as exc:
            sg.toggle_like(session, user=ana, post_id=999999)
        assert exc.value.code == "no_encontrada"

    @pytest.mark.parametrize(
        ("kind", "label", "tone"),
        [
            ("care", "Me importa", "#f7b267"),
            ("sad", "Me entristece", "#5b9bd5"),
            ("angry", "Me enoja", "#e4572e"),
        ],
    )
    def test_new_visual_reactions_are_persisted_once(self, session, kind, label, tone):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)

        state = sg.toggle_like(session, user=ana, post_id=post.id, kind=kind)

        assert state["liked"] is True
        assert state["likes"] == 1
        assert state["reaction"] == kind
        assert state["breakdown"] == [
            {"key": kind, "label": label, "emoji": "", "tone": tone, "count": 1}
        ]
        assert session.query(PostLike).count() == 1

    def test_post_card_exposes_the_real_reaction_breakdown(self, session):
        """El cliente puede pintar el resumen sin inventar contadores."""
        from app.api_v2 import _post_card

        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        sg.toggle_like(session, user=ana, post_id=post.id, kind="love")

        card = _post_card(session, post, ana)
        assert card["my_reaction"] == "love"
        assert card["reactions"] == [
            {
                "key": "love",
                "label": "Me encanta",
                "emoji": "\u2764\ufe0f",
                "tone": "#ff6b8b",
                "count": 1,
            }
        ]

    def test_social_counts_batches_many_posts(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        first = self._post(session, beto)
        second = self._post(session, beto)
        sg.toggle_like(session, user=ana, post_id=first.id)
        sg.add_comment(session, user=ana, post_id=first.id, body="hola")

        counts = sg.social_counts_for(session, [first.id, second.id], viewer_id=ana.id)
        assert counts[first.id]["comments"] == 1
        assert counts[first.id]["likes"] == 1
        assert counts[first.id]["liked"] is True
        assert counts[first.id]["reaction"] == "like"
        assert counts[first.id]["breakdown"][0]["key"] == "like"
        assert counts[first.id]["saves"] == 0
        assert counts[first.id]["saved"] is False
        assert counts[first.id]["shares"] == 0
        assert counts[second.id] == {
            "comments": 0,
            "likes": 0,
            "liked": False,
            "reaction": "",
            "saves": 0,
            "saved": False,
            "shares": 0,
            "breakdown": [],
        }

    def test_breakdown_groups_by_kind(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        carla = _user(session, "carla@x.com", "Carla")
        post = self._post(session, beto)
        sg.toggle_like(session, user=ana, post_id=post.id, kind="fire")
        sg.toggle_like(session, user=carla, post_id=post.id, kind="fire")

        counts = sg.social_counts_for(session, [post.id], viewer_id=ana.id)
        assert counts[post.id]["likes"] == 2
        assert counts[post.id]["breakdown"] == [
            {"key": "fire", "label": "Increible", "emoji": "\U0001f525",
             "tone": "#ff9a3d", "count": 2}
        ]

    def test_social_counts_without_posts_is_empty(self, session):
        assert sg.social_counts_for(session, [], viewer_id=1) == {}


# --------------------------------------------------------------------------- #
# Guardados y compartidos
# --------------------------------------------------------------------------- #
class TestSavesAndShares:
    """Guardados y compartidos (M101): contadores respaldados por filas reales.

    La invariante es la misma que la de los likes: el numero que se pinta es un
    ``COUNT(*)`` de filas escritas, no un valor declarado. Guardar alterna; un
    compartido es un hecho que se acumula y que cuenta incluso sin sesion.
    """

    def _post(self, session, user) -> SocialPost:
        post = SocialPost(user_id=user.id, body="hola", allow_feed_publish=True)
        session.add(post)
        session.commit()
        return post

    def test_save_toggles_on_and_off(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)

        first = sg.toggle_save(session, user=ana, post_id=post.id)
        assert first["saved"] is True
        assert first["saves"] == 1

        second = sg.toggle_save(session, user=ana, post_id=post.id)
        assert second["saved"] is False
        assert second["saves"] == 0

    def test_two_saves_are_two_people(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)

        sg.toggle_save(session, user=ana, post_id=post.id)
        state = sg.toggle_save(session, user=beto, post_id=post.id)
        assert state["saves"] == 2
        assert state["saved"] is True

    def test_save_on_missing_post_raises(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        with pytest.raises(sg.SocialGraphError) as exc:
            sg.toggle_save(session, user=ana, post_id=9999)
        assert exc.value.code == "no_encontrada"

    def test_share_accumulates_and_counts_without_session(self, session):
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)

        first = sg.record_share(session, post_id=post.id, user=beto)
        assert first["shares"] == 1
        # Un visitante sin cuenta tambien cuenta: el gesto ocurrio de verdad.
        second = sg.record_share(session, post_id=post.id, user=None)
        assert second["shares"] == 2

    def test_share_on_missing_post_raises(self, session):
        with pytest.raises(sg.SocialGraphError) as exc:
            sg.record_share(session, post_id=9999, user=None)
        assert exc.value.code == "no_encontrada"

    def test_counts_batch_includes_saves_and_shares(self, session):
        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        post = self._post(session, beto)
        sg.toggle_save(session, user=ana, post_id=post.id)
        sg.record_share(session, post_id=post.id, user=ana)

        counts = sg.social_counts_for(session, [post.id], viewer_id=ana.id)
        assert counts[post.id]["saves"] == 1
        assert counts[post.id]["saved"] is True
        assert counts[post.id]["shares"] == 1


# --------------------------------------------------------------------------- #
# Contadores del perfil
# --------------------------------------------------------------------------- #
class TestProfileCounts:
    def test_counts_come_from_the_graph_not_a_declared_number(self, session):
        from app import social_feed as sf

        ana = _user(session, "ana@x.com", "Ana")
        beto = _user(session, "beto@x.com", "Beto")
        # Un contador declarado a mano no debe sobrevivir a la lectura real.
        beto.followers_count = 999
        session.commit()

        sg.follow(session, follower=ana, followee_id=beto.id)
        counts = sf.counts_for_user(session, beto.id)
        assert counts["followers"] == 1
        assert counts["following"] == 0


# --------------------------------------------------------------------------- #
# Rutas HTTP
# --------------------------------------------------------------------------- #
class TestRoutes:
    def test_like_without_session_redirects_to_login(self, client):
        r = client.post(
            "/cuenta/feed/1/me-gusta",
            data={"csrf_token": "x"},
            follow_redirects=False,
        )
        assert r.status_code in (303, 307)
        assert "sin_sesion" in r.headers.get("location", "")

    def test_comment_without_session_redirects_to_login(self, client):
        r = client.post(
            "/cuenta/feed/1/comentar",
            data={"csrf_token": "x", "body": "hola"},
            follow_redirects=False,
        )
        assert r.status_code in (303, 307)
        assert "sin_sesion" in r.headers.get("location", "")

    def test_follow_without_session_redirects_to_login(self, client):
        r = client.post(
            "/cuenta/perfil/1/seguir",
            data={"csrf_token": "x"},
            follow_redirects=False,
        )
        assert r.status_code in (303, 307)
        assert "sin_sesion" in r.headers.get("location", "")

    def test_console_has_a_feed_tab(self, client):
        r = client.get("/galaxy")
        assert r.status_code == 200
        body = r.text
        # El feed ya no se duplica dentro de la consola: la pestana Comunidad
        # navega a la unica pagina canonica, /comunidad.
        assert 'href="/comunidad"' in body
        assert 'id="scr-comunidad"' not in body
        assert 'href="/perfiles"' in body
        assert 'id="scr-inicio"' in body
