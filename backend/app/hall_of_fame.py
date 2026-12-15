"""Salon de la Fama: el podio del TOP 3 en tres categorias (M75).

Que mide cada categoria
-----------------------
Cada podio sale de hechos que ya estan en la base, nunca de un contador que
alguien pueda inflar desde el cliente:

* **Rey del Muro** — likes **recibidos** de verdad. Se cuenta la reaccion real
  sobre publicaciones propias, asi que un like de mas no se puede fabricar sin
  que exista la fila.
* **Leyenda de Actividad** — la puntuacion ponderada de :mod:`app.ranks`
  (publicar, seguidores, comentarios, likes repartidos). Es la misma medida que
  muestra el perfil, para que el podio y el perfil no puedan contradecirse.
* **Embajador Principal** — referidos **activos**: cuentas invitadas con
  antiguedad y actividad real. Es la regla antifraude de :mod:`app.missions`
  aplicada al podio, de modo que una granja de cuentas vacias no compra un
  puesto.

El marco Gran Maestro
---------------------
El TOP 3 lleva el marco exclusivo. Se otorga con :func:`sync_grand_master_frame`,
que es idempotente: recalcula los tres podios, se lo pone a quien esta y se lo
quita a quien dejo de estar. Solo retira el marco si el que hay puesto es
justamente el Gran Maestro: un marco de mision no se toca.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import accounts, ranks
from .config import settings
from .db import PostComment, PostLike, ReferralEvent, SocialPost, User
from .profile_page import GRAND_MASTER_FRAME

#: Tamano del podio. El marco exclusivo es para tres: cambiarlo aqui cambia el
#: numero de premiados, no solo el dibujo.
PODIUM_SIZE = 3

#: Categorias del podio, en el orden en que se muestran.
CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("rey", "Rey del Muro", "Likes recibidos"),
    ("actividad", "Leyenda de Actividad", "Puntuacion de actividad"),
    ("embajador", "Embajador Principal", "Referidos activos"),
)


def _active_referrals(session: Session, user_id: int) -> int:
    """Referidos activos de la cuenta, con el mismo criterio que las misiones.

    Se importa dentro de la funcion para no crear un ciclo de importacion:
    :mod:`app.missions` ya importa de aqui arriba y comparte la definicion de
    "cuenta activa", que es la unica fuente de verdad de esa regla.
    """
    from .missions import _is_active_account  # noqa: PLC0415 - evita ciclo

    rows = session.execute(
        select(ReferralEvent.referred_id).where(
            ReferralEvent.referrer_id == int(user_id),
            ReferralEvent.kind == "signup",
        )
    ).scalars().all()
    return sum(1 for rid in rows if _is_active_account(session, int(rid)))


def _likes_received(session: Session) -> list[tuple[int, int]]:
    """``(user_id, likes)`` de las cuentas con likes recibidos, de mas a menos."""
    rows = session.execute(
        select(SocialPost.user_id, func.count())
        .select_from(PostLike)
        .join(SocialPost, SocialPost.id == PostLike.post_id)
        .group_by(SocialPost.user_id)
        .order_by(func.count().desc())
    ).all()
    return [(int(uid), int(n)) for uid, n in rows]


def _activity_scores(session: Session) -> list[tuple[int, int]]:
    """``(user_id, puntuacion)`` de las cuentas con actividad, de mas a menos.

    Solo se puntuan las cuentas que aparecen en alguna tabla de actividad: no
    se recorre la lista entera de registros vacios, que en una base con muchos
    registros seria un barrido inutil en cada carga de la portada.
    """
    rows = session.execute(
        select(SocialPost.user_id).union(
            select(PostComment.user_id), select(PostLike.user_id)
        )
    ).scalars().all()
    scored: list[tuple[int, int]] = []
    for uid in {int(r) for r in rows}:
        score = ranks.activity_score(**ranks.activity_for_user(session, uid))
        scored.append((uid, score))
    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    return scored


def _referral_counts(session: Session) -> list[tuple[int, int]]:
    """``(user_id, referidos activos)``, de mas a menos."""
    rows = session.execute(
        select(ReferralEvent.referrer_id)
        .where(ReferralEvent.kind == "signup")
        .distinct()
    ).scalars().all()
    scored = [(int(uid), _active_referrals(session, int(uid))) for uid in rows]
    scored = [pair for pair in scored if pair[1] > 0]
    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    return scored


def _chip(session: Session, user_id: int, score: int, metric: str) -> dict:
    """Ficha publica de un puesto del podio.

    Se resuelve el usuario de nuevo (y no se guarda una copia) porque el nombre
    y el avatar pueden cambiar entre dos cargas: el podio debe leer siempre el
    dato vivo.
    """
    user = session.get(User, int(user_id))
    name = ""
    avatar = ""
    frame = ""
    handle = ""
    if user is not None:
        name = (user.display_name or user.first_name or "").strip() or "Jugador"
        avatar = user.avatar or ""
        frame = user.frame or ""
        handle = accounts.public_handle_for(user)
    return {
        "id": int(user_id),
        "name": name,
        "avatar": avatar,
        "frame": frame,
        "handle": handle,
        "score": int(score),
        "metric": metric,
        "rank": ranks.rank_for_score(
            ranks.activity_score(**ranks.activity_for_user(session, int(user_id)))
        ).label,
    }


def _podio(session: Session, category: str, pairs: list[tuple[int, int]]) -> list[dict]:
    """Los tres primeros de una categoria, ya resueltos a fichas."""
    metric = {
        "rey": "likes",
        "actividad": "puntos",
        "embajador": "referidos",
    }[category]
    out: list[dict] = []
    for position, (uid, score) in enumerate(pairs[:PODIUM_SIZE], start=1):
        chip = _chip(session, uid, score, metric)
        chip["position"] = position
        out.append(chip)
    return out


def podium(session: Session) -> dict[str, list[dict]]:
    """Los tres podios del Salon de la Fama.

    Devuelve un diccionario por clave de categoria. Un podio vacio es una lista
    vacia: la portada lo pinta como "aun sin datos", sin inventar nombres.
    """
    return {
        "rey": _podio(session, "rey", _likes_received(session)),
        "actividad": _podio(session, "actividad", _activity_scores(session)),
        "embajador": _podio(session, "embajador", _referral_counts(session)),
    }


def top_three_ids(session: Session) -> set[int]:
    """Ids de las cuentas que hoy ocupan algun TOP 3."""
    data = podium(session)
    ids: set[int] = set()
    for entries in data.values():
        for entry in entries:
            ids.add(int(entry["id"]))
    return ids


def sync_grand_master_frame(session: Session) -> set[int]:
    """Alinea el marco Gran Maestro con el TOP 3 actual. Devuelve los premiados.

    Es idempotente y barato: solo escribe si el marco cambia de dueno. Nunca
    toca un marco que no sea el Gran Maestro, para no pisar el marco de una
    mision que la persona se haya ganado por su cuenta.
    """
    winners = top_three_ids(session)
    changed = False

    holders = session.execute(
        select(User).where(User.frame == GRAND_MASTER_FRAME)
    ).scalars().all()
    for holder in holders:
        if int(holder.id) not in winners:
            holder.frame = ""
            session.add(holder)
            changed = True

    for uid in winners:
        user = session.get(User, int(uid))
        if user is not None and (user.frame or "") != GRAND_MASTER_FRAME:
            user.frame = GRAND_MASTER_FRAME
            session.add(user)
            changed = True

    if changed:
        session.commit()
    return winners


def seconds_to_next_week(*, now: dt.datetime | None = None) -> int:
    """Segundos hasta el lunes a las 00:00 UTC, cuando el podio se refresca."""
    moment = now or dt.datetime.now(dt.timezone.utc)
    nxt = (moment + dt.timedelta(days=7 - moment.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(0, int((nxt - moment).total_seconds()))


def mission_min_age_hours() -> int:
    """Antiguedad minima configurada para contar como cuenta activa."""
    return max(0, int(settings.mission_min_account_age_hours))


__all__ = [
    "CATEGORIES",
    "GRAND_MASTER_FRAME",
    "PODIUM_SIZE",
    "mission_min_age_hours",
    "podium",
    "seconds_to_next_week",
    "sync_grand_master_frame",
    "top_three_ids",
]
