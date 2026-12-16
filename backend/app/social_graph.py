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

from . import accounts, moderation, presence
from .db import (
    CommentLike,
    Follow,
    PostComment,
    PostLike,
    PostSave,
    PostShare,
    SocialPost,
    User,
    begin_immediate,
)

#: Longitud maxima de un comentario. Mas corto que una publicacion: un comentario
#: es una respuesta, no un articulo.
MAX_COMMENT_LENGTH = 300

#: Tope de likes que una publicacion puede acumular. Coincide con el limite de un
#: envio (``domain.MAX_LIKES_PER_REQUEST``): una publicacion no puede certificar
#: mas likes de los que un pedido puede entregar.
MAX_LIKES_PER_POST = 6000

#: Catalogo de reacciones, en el orden en que se muestran en el selector. Es la
#: unica fuente de verdad: la interfaz no declara emojis ni colores por su
#: cuenta, los pide de aqui. ``like`` es la reaccion por defecto (el pulgar), de
#: modo que la fila sin ``kind`` de una base anterior a M100 se lee como pulgar.
#:
#: ``tone`` es el color de marca de cada reaccion; la hoja de estilos lo recibe
#: como variable, asi que anadir una reaccion aqui la pinta sin tocar el CSS.
REACTIONS: tuple[dict[str, str], ...] = (
    {"key": "like", "label": "Me gusta", "emoji": "\U0001f44d", "tone": "#e6c169"},
    {"key": "love", "label": "Me encanta", "emoji": "\u2764\ufe0f", "tone": "#ff6b8b"},
    {"key": "fire", "label": "Increible", "emoji": "\U0001f525", "tone": "#ff9a3d"},
    {"key": "wow", "label": "Asombroso", "emoji": "\U0001f62e", "tone": "#ffd166"},
    {"key": "haha", "label": "Me divierte", "emoji": "\U0001f602", "tone": "#7ee0ac"},
    {"key": "clap", "label": "Bravo", "emoji": "\U0001f44f", "tone": "#8fd0ff"},
    # Reacciones nuevas del catalogo visual GRIID. Se agregan al final para no
    # alterar el orden historico que ya consumen el feed y los clientes.
    {"key": "care", "label": "Me importa", "emoji": "", "tone": "#f7b267"},
    {"key": "sad", "label": "Me entristece", "emoji": "", "tone": "#5b9bd5"},
    {"key": "angry", "label": "Me enoja", "emoji": "", "tone": "#e4572e"},
)

#: Reaccion que se aplica cuando no se elige ninguna.
DEFAULT_REACTION = "like"

_REACTION_BY_KEY = {item["key"]: item for item in REACTIONS}


def normalise_reaction(kind: object) -> str:
    """Devuelve una clave de reaccion valida. Lo que no se reconoce es el pulgar.

    Se normaliza en el borde (endpoint y servicio) para que una base editada a
    mano o un formulario manipulado no puedan meter texto libre en ``kind``: la
    columna solo admite claves del catalogo.
    """
    key = str(kind or "").strip().lower()
    return key if key in _REACTION_BY_KEY else DEFAULT_REACTION


def reaction_meta(kind: object) -> dict[str, str]:
    """Metadatos de una reaccion (etiqueta, emoji, color), ya normalizada."""
    return _REACTION_BY_KEY[normalise_reaction(kind)]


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
        "handle": accounts.public_handle_for(user),
        "avatar": user.avatar or "",
        "frame": accounts.visible_frame(user.frame or "", bool(user.is_verified)),
        "is_verified": bool(user.is_verified),
        "is_online": presence.is_online(user),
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


def comment_likes_for(
    session: Session, comment_ids: list[int], *, viewer_id: int | None = None
) -> dict[int, dict]:
    """Likes de varios comentarios, en lote y con el estado del visitante."""
    ids = [int(i) for i in comment_ids]
    if not ids:
        return {}
    rows = session.execute(
        select(CommentLike.comment_id, func.count())
        .where(CommentLike.comment_id.in_(ids))
        .group_by(CommentLike.comment_id)
    ).all()
    counts = {int(cid): int(n) for cid, n in rows}
    liked: set[int] = set()
    if viewer_id:
        liked = {
            int(cid)
            for (cid,) in session.execute(
                select(CommentLike.comment_id).where(
                    CommentLike.comment_id.in_(ids),
                    CommentLike.user_id == int(viewer_id),
                )
            ).all()
        }
    return {
        cid: {"likes": counts.get(cid, 0), "liked": cid in liked}
        for cid in ids
    }


def comments_for(
    session: Session,
    post_id: int,
    *,
    limit: int = 50,
    viewer_id: int | None = None,
) -> list[dict]:
    """Comentarios visibles de una publicacion, mas antiguos primero."""
    rows = list(
        session.execute(
            select(PostComment)
            .where(PostComment.post_id == int(post_id), PostComment.deleted_at.is_(None))
            .order_by(PostComment.created_at.asc(), PostComment.id.asc())
            .limit(max(1, min(int(limit), 200)))
        ).scalars()
    )
    likes = comment_likes_for(
        session, [int(comment.id) for comment in rows], viewer_id=viewer_id
    )
    out: list[dict] = []
    for comment in rows:
        author = session.get(User, comment.user_id)
        state = likes.get(int(comment.id), {"likes": 0, "liked": False})
        out.append(
            {
                "id": comment.id,
                "post_id": comment.post_id,
                "body": comment.body or "",
                "created_at": (
                    comment.created_at.isoformat() if comment.created_at else None
                ),
                "likes": state["likes"],
                "liked": state["liked"],
                "author": (
                    _public_card(author)
                    if author is not None
                    else {
                        "id": 0,
                        "display_name": "Cuenta retirada",
                        "avatar": "",
                        "frame": "",
                        "is_verified": False,
                        "is_online": False,
                    }
                ),
            }
        )
    return out


def toggle_comment_like(session: Session, *, user: User, comment_id: int) -> dict:
    """Da o retira el me gusta de una cuenta sobre un comentario."""
    begin_immediate(session)
    comment = session.get(PostComment, int(comment_id))
    if comment is None or comment.deleted_at is not None:
        session.rollback()
        raise SocialGraphError("no_encontrada", "Ese comentario no existe.")
    existing = session.execute(
        select(CommentLike).where(
            CommentLike.comment_id == comment.id,
            CommentLike.user_id == user.id,
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(
            CommentLike(
                comment_id=comment.id, user_id=user.id, created_at=_utcnow()
            )
        )
    else:
        session.delete(existing)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return {
            "comment_id": int(comment.id),
            "liked": True,
            "likes": comment_like_count(session, comment.id),
        }
    session.commit()
    return {
        "comment_id": int(comment.id),
        "liked": existing is None,
        "likes": comment_like_count(session, comment.id),
    }


def comment_like_count(session: Session, comment_id: int) -> int:
    return int(
        session.execute(
            select(func.count())
            .select_from(CommentLike)
            .where(CommentLike.comment_id == int(comment_id))
        ).scalar_one()
    )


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


def my_reaction(session: Session, *, post_id: int, user_id: int) -> str:
    """Reaccion que esa cuenta tiene puesta, o "" si no ha reaccionado."""
    row = session.execute(
        select(PostLike.kind).where(
            PostLike.post_id == int(post_id), PostLike.user_id == int(user_id)
        )
    ).scalar_one_or_none()
    return normalise_reaction(row) if row is not None else ""


def reaction_breakdown(session: Session, post_id: int) -> list[dict]:
    """Cuenta de reacciones por tipo, en el orden del catalogo.

    Solo se devuelven las reacciones con al menos una fila: un desglose lleno de
    ceros no es informacion. El total (la suma) es lo que se muestra en grande.
    """
    rows = session.execute(
        select(PostLike.kind, func.count())
        .where(PostLike.post_id == int(post_id))
        .group_by(PostLike.kind)
    ).all()
    counts = {normalise_reaction(kind): int(n) for kind, n in rows}
    return [
        {**item, "count": counts[item["key"]]}
        for item in REACTIONS
        if counts.get(item["key"])
    ]


def toggle_like(
    session: Session, *, user: User, post_id: int, kind: object = None
) -> dict:
    """Aplica o alterna la reaccion de ``user`` sobre ``post_id``.

    Dos modos, y el modo lo elige quien llama:

    * **Sin ``kind``** (vacio o ``None``): alterna. Si ya habia cualquier
      reaccion, la retira; si no habia, pone el pulgar. Es el comportamiento
      historico y el del formulario sin JavaScript, que no manda el tipo.
    * **Con ``kind``**: fija esa reaccion. Si no habia ninguna, la crea; si era
      otra, la cambia; si era la misma, la retira (segundo toque = quitar).

    Todo va bajo ``BEGIN IMMEDIATE`` porque leer "que reaccion tengo" y luego
    escribirla es una carrera si el usuario toca dos veces, y con la interfaz
    optimista el doble toque es lo normal, no la excepcion.

    Devuelve el estado resultante con el desglose completo, para que el cliente
    pinte el resumen sin volver a preguntar.
    """
    raw = str(kind or "").strip().lower()
    toggle_mode = raw == ""
    want = normalise_reaction(raw)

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

    if existing is None:
        # Sin reaccion previa se crea con la elegida (o el pulgar en modo
        # alternar). Los dos modos coinciden en este caso.
        session.add(
            PostLike(
                post_id=post.id,
                user_id=user.id,
                kind=want,
                created_at=_utcnow(),
            )
        )
    elif toggle_mode or normalise_reaction(existing.kind) == want:
        session.delete(existing)
    else:
        existing.kind = want

    try:
        session.flush()
    except IntegrityError:
        # Dos peticiones a la vez: la segunda choca con el indice unico. No se
        # inventa un estado: se lee el que quedo y se devuelve ese.
        session.rollback()
        return _reaction_state(session, post.id, user.id)

    session.commit()
    return _reaction_state(session, post.id, user.id)


def like_post(
    session: Session, *, user: User, post_id: int, kind: object = DEFAULT_REACTION
) -> dict:
    """Crea o fija una reaccion sin alternarla.

    Es el equivalente explícito de ``POST /likes``: dos peticiones seguidas
    dejan **una** fila y el contador no se infla. ``toggle_like`` conserva el
    comportamiento histórico para el botón que alterna.
    """
    want = normalise_reaction(kind or DEFAULT_REACTION)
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
    if existing is None:
        session.add(
            PostLike(
                post_id=post.id,
                user_id=user.id,
                kind=want,
                created_at=_utcnow(),
            )
        )
    elif normalise_reaction(existing.kind) != want:
        existing.kind = want

    try:
        session.flush()
    except IntegrityError:
        # Otra peticion gano la carrera. La fila existente es la respuesta.
        session.rollback()
        return _reaction_state(session, post.id, user.id)

    session.commit()
    return _reaction_state(session, post.id, user.id)


def unlike_post(session: Session, *, user: User, post_id: int) -> dict:
    """Retira la reaccion de ``user`` sobre ``post_id``. Idempotente."""
    begin_immediate(session)
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        session.rollback()
        raise SocialGraphError("no_encontrada", "Esa publicacion no existe.")
    session.execute(
        delete(PostLike).where(
            PostLike.post_id == post.id, PostLike.user_id == user.id
        )
    )
    session.commit()
    return _reaction_state(session, post.id, user.id)


def liked_posts(session: Session, user_id: int, *, limit: int = 50) -> list[SocialPost]:
    """Publicaciones que la cuenta reaccionó, más recientes primero."""
    return list(
        session.execute(
            select(SocialPost)
            .join(PostLike, PostLike.post_id == SocialPost.id)
            .where(
                PostLike.user_id == int(user_id),
                SocialPost.deleted_at.is_(None),
            )
            .order_by(PostLike.created_at.desc(), PostLike.id.desc())
            .limit(max(1, min(int(limit), 100)))
        ).scalars()
    )


def _reaction_state(session: Session, post_id: int, user_id: int) -> dict:
    """Estado de reacciones de una publicacion para una cuenta concreta."""
    return {
        "post_id": int(post_id),
        "liked": has_liked(session, post_id=post_id, user_id=user_id),
        "likes": like_count(session, post_id),
        "reaction": my_reaction(session, post_id=post_id, user_id=user_id),
        "breakdown": reaction_breakdown(session, post_id),
    }


def save_count(session: Session, post_id: int) -> int:
    """Guardados reales de una publicacion."""
    return int(
        session.execute(
            select(func.count())
            .select_from(PostSave)
            .where(PostSave.post_id == int(post_id))
        ).scalar_one()
    )


def has_saved(session: Session, *, post_id: int, user_id: int) -> bool:
    """``True`` si esa cuenta ya guardo esa publicacion."""
    return (
        session.execute(
            select(PostSave.id).where(
                PostSave.post_id == int(post_id), PostSave.user_id == int(user_id)
            )
        ).scalar_one_or_none()
        is not None
    )


def share_count(session: Session, post_id: int) -> int:
    """Compartidos reales de una publicacion.

    Cuenta gestos, no personas: compartir dos veces es compartir dos veces. La
    interfaz lo rotula como "compartidos", que es lo que la fila mide.
    """
    return int(
        session.execute(
            select(func.count())
            .select_from(PostShare)
            .where(PostShare.post_id == int(post_id))
        ).scalar_one()
    )


def toggle_save(session: Session, *, user: User, post_id: int) -> dict:
    """Guarda o deja de guardar ``post_id`` para ``user``.

    Alterna, como la reaccion: un segundo toque retira el guardado. Va bajo
    ``BEGIN IMMEDIATE`` porque leer el estado y escribirlo es una carrera si el
    usuario toca dos veces. El indice unico es la red de seguridad: si dos
    peticiones coinciden, la segunda choca y se lee el estado que quedo en vez
    de inventar uno.
    """
    begin_immediate(session)
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        session.rollback()
        raise SocialGraphError("no_encontrada", "Esa publicacion no existe.")

    existing = session.execute(
        select(PostSave).where(
            PostSave.post_id == post.id, PostSave.user_id == user.id
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(PostSave(post_id=post.id, user_id=user.id, created_at=_utcnow()))
    else:
        session.delete(existing)

    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return _save_state(session, post.id, user.id)

    session.commit()
    return _save_state(session, post.id, user.id)


def record_share(
    session: Session, *, post_id: int, user: User | None = None
) -> dict:
    """Registra un compartido real de ``post_id`` y devuelve el total.

    Sin sesion tambien cuenta: el gesto ocurrio de verdad y el visitante lo
    puede ver en su propia pantalla, asi que el total que se le devuelve es el
    real, no el suyo. Lo que no se hace es atribuir ese compartido a una cuenta
    que no se tiene.
    """
    begin_immediate(session)
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        session.rollback()
        raise SocialGraphError("no_encontrada", "Esa publicacion no existe.")
    session.add(
        PostShare(
            post_id=post.id,
            user_id=(user.id if user is not None else None),
            created_at=_utcnow(),
        )
    )
    session.flush()
    total = share_count(session, post.id)
    session.commit()
    return {"post_id": int(post.id), "shares": total}


def _save_state(session: Session, post_id: int, user_id: int) -> dict:
    """Estado de guardados de una publicacion para una cuenta concreta."""
    return {
        "post_id": int(post_id),
        "saved": has_saved(session, post_id=post_id, user_id=user_id),
        "saves": save_count(session, post_id),
    }


def social_counts_for(
    session: Session, post_ids: list[int], *, viewer_id: int | None = None
) -> dict[int, dict]:
    """Comentarios y reacciones de varias publicaciones, en pocas consultas.

    Se resuelve en lote y no una consulta por publicacion: el feed pinta hasta 30
    tarjetas y un bucle dejaria 60 consultas por carga. Ademas del total, cada
    entrada trae el **desglose** por tipo de reaccion y **cual** puso el
    visitante, para que el resumen estilo Facebook (los emotes apilados con el
    numero) se pinte sin una peticion extra.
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
        select(PostLike.post_id, PostLike.kind, func.count())
        .where(PostLike.post_id.in_(ids))
        .group_by(PostLike.post_id, PostLike.kind)
    ).all()
    save_rows = session.execute(
        select(PostSave.post_id, func.count())
        .where(PostSave.post_id.in_(ids))
        .group_by(PostSave.post_id)
    ).all()
    share_rows = session.execute(
        select(PostShare.post_id, func.count())
        .where(PostShare.post_id.in_(ids))
        .group_by(PostShare.post_id)
    ).all()

    comments = {int(pid): int(n) for pid, n in comment_rows}
    saves = {int(pid): int(n) for pid, n in save_rows}
    shares = {int(pid): int(n) for pid, n in share_rows}
    # Un diccionario por publicacion con la cuenta de cada tipo de reaccion. El
    # desglose se arma luego en el orden del catalogo, no en el que devuelva la
    # base, para que los emotes salgan siempre igual.
    by_kind: dict[int, dict[str, int]] = {}
    for pid, kind, n in like_rows:
        bucket = by_kind.setdefault(int(pid), {})
        key = normalise_reaction(kind)
        bucket[key] = bucket.get(key, 0) + int(n)

    mine: dict[int, str] = {}
    saved: set[int] = set()
    if viewer_id:
        for pid, kind in session.execute(
            select(PostLike.post_id, PostLike.kind).where(
                PostLike.post_id.in_(ids), PostLike.user_id == int(viewer_id)
            )
        ).all():
            mine[int(pid)] = normalise_reaction(kind)
        saved = {
            int(pid)
            for (pid,) in session.execute(
                select(PostSave.post_id).where(
                    PostSave.post_id.in_(ids), PostSave.user_id == int(viewer_id)
                )
            ).all()
        }

    result: dict[int, dict] = {}
    for pid in ids:
        counts = by_kind.get(pid, {})
        result[pid] = {
            "comments": comments.get(pid, 0),
            "likes": sum(counts.values()),
            "liked": pid in mine,
            "reaction": mine.get(pid, ""),
            "saves": saves.get(pid, 0),
            "saved": pid in saved,
            "shares": shares.get(pid, 0),
            "breakdown": [
                {**item, "count": counts[item["key"]]}
                for item in REACTIONS
                if counts.get(item["key"])
            ],
        }
    return result


__all__ = [
    "DEFAULT_REACTION",
    "MAX_COMMENT_LENGTH",
    "MAX_LIKES_PER_POST",
    "REACTIONS",
    "SocialGraphError",
    "add_comment",
    "comments_for",
    "count_comments",
    "delete_comment",
    "follow",
    "followers_of",
    "following_of",
    "has_liked",
    "has_saved",
    "is_following",
    "like_count",
    "like_post",
    "liked_posts",
    "my_reaction",
    "normalise_reaction",
    "reaction_breakdown",
    "reaction_meta",
    "record_share",
    "save_count",
    "share_count",
    "social_counts_for",
    "toggle_like",
    "toggle_save",
    "unfollow",
    "unlike_post",
]
