"""Grafo social de GRIID.online: seguir, comentar y reaccionar (M92).

Que hace este modulo
--------------------
Mantiene el grafo usuario-a-usuario que el resto del sitio daba por supuesto sin
tenerlo: ``users.followers_count`` y ``users.following_count`` existian desde
M90, pero **nadie los movia**. Aqui viven las unicas funciones que los mueven,
y lo hacen solo cuando una accion real ocurre (seguir, dejar de seguir).

Reglas que no se negocian
-------------------------
* **Nadie se sigue a si mismo.** Lo rechaza el servicio y tambien el ``CHECK``
  de la tabla: una regla que solo vive en Python se pierde en el primer script.
* **Seguir dos veces no cuenta dos veces.** El indice unico de ``follows`` es la
  autoridad; el servicio comprueba antes para devolver un resultado util en vez
  de un error de integridad.
* **Los contadores se recalculan, no se incrementan a ciegas.** Tras cada
  cambio se cuentan las aristas reales y se escribe ese numero. Un incremento
  suelto se desincroniza en cuanto una operacion falla a medias.
* **Un like es una fila.** El total es ``COUNT(*)``, nunca un numero que el
  autor declare. La reaccion propia se retira volviendo a pulsar.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import moderation
from .db import Follow, PostComment, PostLike, SocialPost, User, begin_immediate

#: Longitud maxima de un comentario. Mas corto que una publicacion: un comentario
#: es una respuesta, no un articulo.
MAX_COMMENT_LENGTH = 300

#: Tope de likes que una publicacion puede acumular. Coincide con el limite de un
#: envio (``domain.MAX_LIKES_PER_REQUEST``): una publicacion no puede certificar
#: mas likes de los que un pedido puede entregar.
MAX_LIKES_PER_POST = 6000


class SocialGraphError(Exception):
    """Una operacion del grafo social no se puede completar."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# --------------------------------------------------------------------------- #
# Seguir / dejar de seguir
# --------------------------------------------------------------------------- #
def is_following(session: Session, *, follower_id: int, followee_id: int) -> bool:
    """``True`` si ``follower_id`` ya sigue a ``followee_id``."""
    return (
        session.execute(
            select(Follow.id).where(
                Follow.follower_id == follower_id,
                Follow.followee_id == followee_id,
            )
        ).scalar_one_or_none()
        is not None
    )


def following_map(
    session: Session, *, viewer_id: int, ids: set[int]
) -> dict[int, bool]:
    """De ``ids``, cuales sigue ``viewer_id``. Una sola consulta.

    El feed pinta un boton de seguir por tarjeta; preguntar uno a uno seria una
    consulta por publicacion. Se traen todas las aristas del visitante hacia ese
    conjunto y se responde con un diccionario.
    """
    if not ids:
        return {}
    rows = session.execute(
        select(Follow.followee_id).where(
            Follow.follower_id == viewer_id,
            Follow.followee_id.in_(list(ids)),
        )
    ).scalars().all()
    followed = {int(r) for r in rows}
    return {int(i): (int(i) in followed) for i in ids}


def _refresh_follow_counts(session: Session, *user_ids: int) -> None:
    """Reescribe los contadores de ``users`` a partir de las aristas reales.

    Se recalculan en vez de incrementarse: un ``+1`` optimista queda desfasado en
    cuanto una peticion se cae despues de escribir la arista, y entonces la
    cabecera del perfil miente. Contar es barato con los indices de ``follows``.
    """
    for user_id in {int(uid) for uid in user_ids if uid}:
        user = session.get(User, user_id)
        if user is None:
            continue
        user.followers_count = int(
            session.execute(
                select(func.count())
                .select_from(Follow)
                .where(Follow.followee_id == user_id)
            ).scalar_one()
        )
        user.following_count = int(
            session.execute(
                select(func.count())
                .select_from(Follow)
                .where(Follow.follower_id == user_id)
            ).scalar_one()
        )


def follow(session: Session, *, follower: User, followee_id: int) -> bool:
    """Hace que ``follower`` siga a ``followee_id``. Idempotente.

    Devuelve ``True`` si la relacion es nueva y ``False`` si ya existia. Seguir
    a quien ya se sigue no es un error: el boton ya estaba pulsado.

    Bajo ``BEGIN IMMEDIATE`` por la misma razon que la reaccion: el "ya le
    sigo?" y el insert que decide son dos pasos, y un doble toque del boton los
    solapa.
    """
    begin_immediate(session)
    target = session.get(User, int(followee_id))
    if target is None:
        session.rollback()
        raise SocialGraphError("no_existe", "Esa cuenta no existe.")
    if target.id == follower.id:
        session.rollback()
        raise SocialGraphError("a_ti_mismo", "No puedes seguirte a ti mismo.")

    if is_following(session, follower_id=follower.id, followee_id=target.id):
        # La seccion ya tomo el lock de escritura: hay que soltarlo aunque no
        # haya nada que escribir, o la conexion se queda con el.
        session.rollback()
        return False

    session.add(Follow(follower_id=follower.id, followee_id=target.id))
    try:
        session.flush()
    except IntegrityError:
        # Otra peticion gano la carrera por la misma arista. No es un fallo: la
        # relacion ya existe, que es justo lo que se pedia.
        session.rollback()
        return False

    _refresh_follow_counts(session, follower.id, target.id)
    session.commit()
    return True


def unfollow(session: Session, *, follower: User, followee_id: int) -> bool:
    """Rompe la relacion. Devuelve ``True`` si habia algo que romper."""
    target_id = int(followee_id)
    result = session.execute(
        delete(Follow).where(
            Follow.follower_id == follower.id, Follow.followee_id == target_id
        )
    )
    if not result.rowcount:
        session.commit()
        return False
    _refresh_follow_counts(session, follower.id, target_id)
    session.commit()
    return True


def followers_of(session: Session, user_id: int, *, limit: int = 100) -> list[dict]:
    """Cuentas que siguen a ``user_id``, mas recientes primero."""
    rows = session.execute(
        select(User)
        .join(Follow, Follow.follower_id == User.id)
        .where(Follow.followee_id == int(user_id))
        .order_by(Follow.created_at.desc(), Follow.id.desc())
        .limit(max(1, min(int(limit), 200)))
    ).scalars()
    return [_public_card(u) for u in rows]


def following_of(session: Session, user_id: int, *, limit: int = 100) -> list[dict]:
    """Cuentas a las que ``user_id`` sigue, mas recientes primero."""
    rows = session.execute(
        select(User)
        .join(Follow, Follow.followee_id == User.id)
        .where(Follow.follower_id == int(user_id))
        .order_by(Follow.created_at.desc(), Follow.id.desc())
        .limit(max(1, min(int(limit), 200)))
    ).scalars()
    return [_public_card(u) for u in rows]


def _public_card(user: User) -> dict:
    """Datos publicos de una cuenta, para listarla sin exponer su correo."""
    return {
        "id": user.id,
        "display_name": (user.display_name or user.first_name or "").strip() or "Jugador",
        "avatar": user.avatar or "",
        "frame": user.frame or "",
        "is_verified": bool(user.is_verified),
    }


# --------------------------------------------------------------------------- #
# Comentarios
# --------------------------------------------------------------------------- #
def add_comment(
    session: Session, *, user: User, post_id: int, body: object
) -> PostComment:
    """Comenta una publicacion. Pasa por el mismo filtro que publicar."""
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        raise SocialGraphError("no_encontrada", "Esa publicacion no existe.")

    text = " ".join(str(body or "").split()).strip()
    if not text:
        raise SocialGraphError("vacio", "Escribe algo antes de comentar.")
    if len(text) > MAX_COMMENT_LENGTH:
        raise SocialGraphError(
            "largo", f"El comentario no puede pasar de {MAX_COMMENT_LENGTH} caracteres."
        )

    blocked = moderation.enforce(text)
    if blocked is not None:
        raise SocialGraphError(blocked, moderation.BLOCK_MESSAGES[blocked])

    comment = PostComment(
        post_id=post.id, user_id=user.id, body=text, created_at=_utcnow()
    )
    session.add(comment)
    session.commit()
    return comment


def delete_comment(session: Session, *, user: User, comment_id: int) -> bool:
    """Retira un comentario. Puede el autor o el dueno de la publicacion."""
    comment = session.get(PostComment, int(comment_id))
    if comment is None or comment.deleted_at is not None:
        return False
    post = session.get(SocialPost, comment.post_id)
    if comment.user_id != user.id and (post is None or post.user_id != user.id):
        return False
    comment.deleted_at = _utcnow()
    session.commit()
    return True


def comments_for(session: Session, post_id: int, *, limit: int = 50) -> list[dict]:
    """Comentarios visibles de una publicacion, mas antiguos primero."""
    rows = list(
        session.execute(
            select(PostComment)
            .where(PostComment.post_id == int(post_id), PostComment.deleted_at.is_(None))
            .order_by(PostComment.created_at.asc(), PostComment.id.asc())
            .limit(max(1, min(int(limit), 200)))
        ).scalars()
    )
    out: list[dict] = []
    for comment in rows:
        author = session.get(User, comment.user_id)
        out.append(
            {
                "id": comment.id,
                "post_id": comment.post_id,
                "body": comment.body or "",
                "created_at": (
                    comment.created_at.isoformat() if comment.created_at else None
                ),
                "author": (
                    _public_card(author)
                    if author is not None
                    else {
                        "id": 0,
                        "display_name": "Cuenta retirada",
                        "avatar": "",
                        "frame": "",
                        "is_verified": False,
                    }
                ),
            }
        )
    return out


def count_comments(session: Session, post_id: int) -> int:
    """Comentarios visibles de una publicacion."""
    return int(
        session.execute(
            select(func.count())
            .select_from(PostComment)
            .where(
                PostComment.post_id == int(post_id), PostComment.deleted_at.is_(None)
            )
        ).scalar_one()
    )


# --------------------------------------------------------------------------- #
# Reacciones "me gusta"
# --------------------------------------------------------------------------- #
def like_count(session: Session, post_id: int) -> int:
    """Reacciones reales de una publicacion."""
    return int(
        session.execute(
            select(func.count())
            .select_from(PostLike)
            .where(PostLike.post_id == int(post_id))
        ).scalar_one()
    )


def has_liked(session: Session, *, post_id: int, user_id: int) -> bool:
    """``True`` si esa cuenta ya reacciono a esa publicacion."""
    return (
        session.execute(
            select(PostLike.id).where(
                PostLike.post_id == int(post_id), PostLike.user_id == int(user_id)
            )
        ).scalar_one_or_none()
        is not None
    )


def toggle_like(session: Session, *, user: User, post_id: int) -> dict:
    """Alterna la reaccion de ``user`` sobre ``post_id``.

    Devuelve el estado resultante. Un like se apaga volviendo a pulsar, que es
    lo que espera cualquiera que haya usado una red social.

    La seccion entera va bajo ``BEGIN IMMEDIATE``: leer "existe ya el like" y
    luego insertarlo o borrarlo es una carrera si dos peticiones del mismo
    usuario llegan a la vez, y con el like activado desde la interfaz optimista
    un doble toque es lo normal, no la excepcion.
    """
    begin_immediate(session)
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        session.rollback()
        raise SocialGraphError("no_encontrada", "Esa publicacion no existe.")

    existing = session.execute(
        select(PostLike).where(
            PostLike.post_id == post.id, PostLike.user_id == user.id
        )
    ).scalar_one_or_none()

    if existing is not None:
        session.delete(existing)
        liked = False
    else:
        session.add(PostLike(post_id=post.id, user_id=user.id, created_at=_utcnow()))
        liked = True

    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return {
            "post_id": post.id,
            "liked": has_liked(session, post_id=post.id, user_id=user.id),
            "likes": like_count(session, post.id),
        }

    session.commit()
    return {"post_id": post.id, "liked": liked, "likes": like_count(session, post.id)}


def social_counts_for(
    session: Session, post_ids: list[int], *, viewer_id: int | None = None
) -> dict[int, dict]:
    """Comentarios y reacciones de varias publicaciones, en dos consultas.

    Se resuelve en lote y no una consulta por publicacion: el feed pinta hasta 30
    tarjetas y un bucle dejaria 60 consultas por carga.
    """
    ids = [int(i) for i in post_ids]
    if not ids:
        return {}

    comment_rows = session.execute(
        select(PostComment.post_id, func.count())
        .where(PostComment.post_id.in_(ids), PostComment.deleted_at.is_(None))
        .group_by(PostComment.post_id)
    ).all()
    like_rows = session.execute(
        select(PostLike.post_id, func.count())
        .where(PostLike.post_id.in_(ids))
        .group_by(PostLike.post_id)
    ).all()
    comments = {int(pid): int(n) for pid, n in comment_rows}
    likes = {int(pid): int(n) for pid, n in like_rows}

    mine: set[int] = set()
    if viewer_id:
        mine = {
            int(pid)
            for (pid,) in session.execute(
                select(PostLike.post_id).where(
                    PostLike.post_id.in_(ids), PostLike.user_id == int(viewer_id)
                )
            ).all()
        }

    return {
        pid: {
            "comments": comments.get(pid, 0),
            "likes": likes.get(pid, 0),
            "liked": pid in mine,
        }
        for pid in ids
    }


__all__ = [
    "MAX_COMMENT_LENGTH",
    "MAX_LIKES_PER_POST",
    "SocialGraphError",
    "add_comment",
    "comments_for",
    "count_comments",
    "delete_comment",
    "follow",
    "followers_of",
    "following_of",
    "has_liked",
    "is_following",
    "like_count",
    "social_counts_for",
    "toggle_like",
    "unfollow",
]
