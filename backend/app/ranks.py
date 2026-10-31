"""Rangos y medallas por actividad real (M93).

Que es un rango aqui
--------------------
Un rango **no** es una compra ni una etiqueta que el usuario se pone. Es la
consecuencia de lo que la cuenta ha hecho de verdad en la plataforma: lo que ha
publicado, la gente que le sigue, los comentarios que ha dejado y los likes que
ha repartido. Se calcula en cada lectura a partir de esas cuatro cuentas, asi que
no puede desincronizarse ni inflarse desde el cliente.

Los nombres siguen la escala de Free Fire (Bronce -> Gran Maestro) porque es el
lenguaje de la comunidad, pero la subida la mueven los hechos, no el pago. Un
VIP que no participa no sube; una cuenta gratuita que participa si.

La actividad se pondera a proposito: publicar vale mas que un like, porque
publicar aporta contenido y un like es un gesto de un segundo. Sin esa
ponderacion, dar cien likes vacios equivaldria a escribir cien publicaciones.
"""

from __future__ import annotations

from typing import NamedTuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import Follow, PostComment, PostLike, SocialPost

#: Pesos de cada accion sobre el total de actividad. Publicar es el acto que
#: sostiene el feed y por eso pesa mas; un like es el mas barato.
W_POST = 10
W_FOLLOWER = 6
W_COMMENT = 4
W_LIKE_GIVEN = 1


class Rank(NamedTuple):
    """Un escalon de la tabla de rangos."""

    key: str
    label: str
    #: Actividad minima para entrar en el escalon.
    threshold: int
    #: Color de la medalla, en hexadecimal.
    color: str


#: Escala de rangos, de menor a mayor. El primer escalon arranca en cero: una
#: cuenta nueva siempre tiene un rango, no un hueco.
RANKS: tuple[Rank, ...] = (
    Rank("bronce", "Bronce", 0, "#b98a5e"),
    Rank("plata", "Plata", 20, "#c7d2dd"),
    Rank("oro", "Oro", 60, "#e6c169"),
    Rank("platino", "Platino", 140, "#8fd6d0"),
    Rank("diamante", "Diamante", 280, "#8bb6ff"),
    Rank("heroico", "Heroico", 500, "#c79bff"),
    Rank("gran_maestro", "Gran Maestro", 850, "#ff9d6b"),
)

#: Escalon de mayor rango, para acotar indices.
TOP_RANK = RANKS[-1]


def activity_score(
    *,
    posts: int = 0,
    followers: int = 0,
    comments: int = 0,
    likes_given: int = 0,
) -> int:
    """Puntuacion de actividad ponderada, a partir de cuentas reales."""
    return (
        max(0, int(posts)) * W_POST
        + max(0, int(followers)) * W_FOLLOWER
        + max(0, int(comments)) * W_COMMENT
        + max(0, int(likes_given)) * W_LIKE_GIVEN
    )


def rank_for_score(score: int) -> Rank:
    """Escalon alcanzado por una puntuacion. Nunca falla: el minimo es Bronce."""
    current = RANKS[0]
    for rank in RANKS:
        if int(score) >= rank.threshold:
            current = rank
        else:
            break
    return current


def next_rank(rank: Rank) -> Rank | None:
    """Siguiente escalon, o ``None`` si ya esta en la cima."""
    idx = RANKS.index(rank)
    return RANKS[idx + 1] if idx + 1 < len(RANKS) else None


def progress_to_next(score: int) -> tuple[int, int]:
    """``(faltan, total_del_tramo)`` para el escalon en curso.

    En la cima devuelve ``(0, 0)``: no hay nada mas que subir, y un porcentaje
    inventado ahi seria decoracion.
    """
    rank = rank_for_score(score)
    nxt = next_rank(rank)
    if nxt is None:
        return 0, 0
    span = max(1, nxt.threshold - rank.threshold)
    return max(0, nxt.threshold - int(score)), span


def activity_for_user(session: Session, user_id: int) -> dict[str, int]:
    """Cuentas reales de la cuenta, en cuatro consultas agregadas.

    Se agrega en SQL y no en Python para que el coste no crezca con el historial
    de la cuenta: contar mil publicaciones no puede costar mil filas leidas.
    """
    uid = int(user_id)
    posts = int(
        session.execute(
            select(func.count())
            .select_from(SocialPost)
            .where(SocialPost.user_id == uid, SocialPost.deleted_at.is_(None))
        ).scalar_one()
    )
    followers = int(
        session.execute(
            select(func.count())
            .select_from(Follow)
            .where(Follow.followee_id == uid)
        ).scalar_one()
    )
    comments = int(
        session.execute(
            select(func.count())
            .select_from(PostComment)
            .where(PostComment.user_id == uid, PostComment.deleted_at.is_(None))
        ).scalar_one()
    )
    likes_given = int(
        session.execute(
            select(func.count()).select_from(PostLike).where(PostLike.user_id == uid)
        ).scalar_one()
    )
    return {
        "posts": posts,
        "followers": followers,
        "comments": comments,
        "likes_given": likes_given,
    }


def rank_for_user(session: Session, user_id: int) -> tuple[Rank, int]:
    """``(rango, puntuacion)`` de una cuenta, medidos de su actividad real."""
    score = activity_score(**activity_for_user(session, user_id))
    return rank_for_score(score), score


def ranks_for_users(session: Session, user_ids: list[int]) -> dict[int, Rank]:
    """Rango de varias cuentas, agregando por lote.

    El feed pinta hasta 30 tarjetas; resolver el rango una a una serian 120
    consultas por carga. Aqui se agregan las cuatro metricas de todos los autores
    en cuatro consultas en total.
    """
    ids = sorted({int(i) for i in user_ids if i})
    if not ids:
        return {}

    posts = dict(
        session.execute(
            select(SocialPost.user_id, func.count())
            .where(SocialPost.user_id.in_(ids), SocialPost.deleted_at.is_(None))
            .group_by(SocialPost.user_id)
        ).all()
    )
    followers = dict(
        session.execute(
            select(Follow.followee_id, func.count())
            .where(Follow.followee_id.in_(ids))
            .group_by(Follow.followee_id)
        ).all()
    )
    comments = dict(
        session.execute(
            select(PostComment.user_id, func.count())
            .where(PostComment.user_id.in_(ids), PostComment.deleted_at.is_(None))
            .group_by(PostComment.user_id)
        ).all()
    )
    likes_given = dict(
        session.execute(
            select(PostLike.user_id, func.count())
            .where(PostLike.user_id.in_(ids))
            .group_by(PostLike.user_id)
        ).all()
    )

    out: dict[int, Rank] = {}
    for uid in ids:
        score = activity_score(
            posts=int(posts.get(uid, 0)),
            followers=int(followers.get(uid, 0)),
            comments=int(comments.get(uid, 0)),
            likes_given=int(likes_given.get(uid, 0)),
        )
        out[uid] = rank_for_score(score)
    return out


__all__ = [
    "RANKS",
    "TOP_RANK",
    "Rank",
    "W_COMMENT",
    "W_FOLLOWER",
    "W_LIKE_GIVEN",
    "W_POST",
    "activity_for_user",
    "activity_score",
    "next_rank",
    "progress_to_next",
    "rank_for_score",
    "rank_for_user",
    "ranks_for_users",
]
