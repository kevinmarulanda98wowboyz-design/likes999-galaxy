"""M94 — Clips de Free Fire y concurso semanal.

Dos piezas:

* **La semana del clip.** Cada clip se etiqueta con su semana ISO
  (``YYYY-Www``). Los contadores de la semana no se "resetean" borrando nada:
  el ranking de una semana mira solo los clips de esa semana. Borrar likes
  seria destruir historia para simular un reinicio; filtrar por semana da el
  mismo resultado y ademas conserva el registro.
* **El cierre.** Cuando una semana termina (domingo 23:59:59 UTC), el clip con
  mas likes de esa semana gana un pase que quita el tope diario de envios. El
  cierre es idempotente: :class:`ClipWeekWinner` tiene la semana como clave
  primaria, asi que dos ejecuciones (un reinicio, dos workers) no conceden el
  premio dos veces.
"""

from __future__ import annotations

import datetime as dt
import logging
import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import ClipWeekWinner, PostLike, SocialPost, User

logger = logging.getLogger(__name__)

#: Duracion maxima de un clip propio, en segundos (M123: 60 s, ya editado y con
#: su audio original). El limite se declara en el cliente y se guarda; el
#: servidor no recodifica ni reemplaza la pista de audio.
def _env_int(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, ""))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


CLIP_MAX_SECONDS = _env_int("LIKES999_MAX_CLIP_SECONDS", 60)
#: Cuanto dura el pase del ganador. Una semana: hasta que se cierre la siguiente.
CLIP_PASS_DAYS = 7


def current_week(moment: dt.datetime | None = None) -> str:
    """Semana ISO actual como ``YYYY-Www``.

    Se calcula en UTC siempre: si dependiera de la zona local, dos servidores en
    husos distintos cerrarian semanas distintas para el mismo instante.
    """
    now = moment or dt.datetime.now(dt.timezone.utc)
    iso = now.isocalendar()
    return f"{iso[0]:04d}-W{iso[1]:02d}"


def week_bounds(week: str) -> tuple[dt.datetime, dt.datetime]:
    """Primer y ultimo instante de ``week`` (lunes 00:00 a domingo 23:59:59 UTC).

    El cierre es el domingo a medianoche, que es el lunes siguiente a las
    00:00: el limite superior se devuelve exclusivo.
    """
    year, num = week.split("-W")
    start = dt.datetime.fromisocalendar(int(year), int(num), 1).replace(
        tzinfo=dt.timezone.utc
    )
    return start, start + dt.timedelta(days=7)


def clip_stats_for(session: Session, user: User, *, week: str | None = None) -> dict:
    """Likes que acumulan los clips de ``user`` en ``week`` (por defecto, la actual)."""
    target = week or current_week()
    posts = session.scalars(
        select(SocialPost).where(
            SocialPost.user_id == user.id,
            SocialPost.clip_week == target,
            SocialPost.deleted_at.is_(None),
        )
    ).all()
    total = 0
    for post in posts:
        total += int(
            session.scalar(
                select(func.count())
                .select_from(PostLike)
                .where(PostLike.post_id == post.id)
            )
            or 0
        )
    return {"week": target, "clips": len(posts), "likes": total}


def has_pass(user: User, *, now: dt.datetime | None = None) -> bool:
    """``True`` si el usuario tiene el pase de clips vigente.

    El pase quita el tope diario de envios; no da creditos gratis. Se comprueba
    contra el instante real, asi que caduca solo.
    """
    until = user.clip_pass_until
    if until is None:
        return False
    moment = now or dt.datetime.now(dt.timezone.utc)
    if until.tzinfo is None:
        until = until.replace(tzinfo=dt.timezone.utc)
    return until > moment


def week_summary(session: Session, *, week: str | None = None) -> dict:
    """Resumen publico de la semana en curso, para el widget del inicio.

    Solo cifras reales: cuantos clips compiten, cuantos likes legitimos suman y
    quien va primero. ``leader`` es ``None`` mientras nadie haya votado, y el
    widget debe decirlo asi en vez de inventar un ganador. No revela correos ni
    nada privado: solo el nombre publico del autor en cabeza.
    """
    target = week or current_week()
    rows = session.execute(
        select(
            SocialPost.id,
            SocialPost.user_id,
            func.count(PostLike.id).label("likes"),
        )
        .join(PostLike, PostLike.post_id == SocialPost.id, isouter=True)
        .where(SocialPost.clip_week == target, SocialPost.deleted_at.is_(None))
        .group_by(SocialPost.id, SocialPost.user_id)
        .order_by(func.count(PostLike.id).desc(), SocialPost.id.asc())
    ).all()

    clips = len(rows)
    total_likes = sum(int(r[2]) for r in rows)
    leader: dict | None = None
    if rows and int(rows[0][2]) > 0:
        winner = session.get(User, int(rows[0][1]))
        if winner is not None:
            # El avatar viaja con el lider para que la tarjeta de Inicio pueda
            # destacarlo sin una consulta extra. Es una clave del tema, no una
            # imagen subida: no se publica ningun dato privado.
            leader = {
                "name": winner.display_name,
                "likes": int(rows[0][2]),
                "avatar": str(winner.avatar or ""),
            }

    _, ends = week_bounds(target)
    return {
        "week": target,
        "clips": clips,
        "likes": total_likes,
        "leader": leader,
        "ends_at": ends,
    }


def close_week(session: Session, *, week: str | None = None) -> ClipWeekWinner | None:
    """Cierra ``week`` y concede el pase al clip mas votado.

    Devuelve la fila del ganador, o ``None`` si la semana ya estaba cerrada o no
    tuvo clips. **Idempotente por construccion**: si la semana ya tiene fila, no
    se vuelve a conceder nada.
    """
    target = week or current_week()

    if session.get(ClipWeekWinner, target) is not None:
        return None  # ya cerrada; no se repite el premio

    # El ranking se calcula con los likes reales de los clips de esa semana.
    rows = session.execute(
        select(
            SocialPost.id,
            SocialPost.user_id,
            func.count(PostLike.id).label("likes"),
        )
        .join(PostLike, PostLike.post_id == SocialPost.id, isouter=True)
        .where(
            SocialPost.clip_week == target,
            SocialPost.deleted_at.is_(None),
        )
        .group_by(SocialPost.id, SocialPost.user_id)
        .order_by(func.count(PostLike.id).desc(), SocialPost.id.asc())
    ).all()

    if not rows:
        # Semana sin clips: se sella igual para no reevaluarla en cada arranque.
        session.add(ClipWeekWinner(week=target, likes=0))
        session.flush()
        return None

    best = rows[0]
    post_id, winner_id, likes = int(best[0]), int(best[1]), int(best[2])
    if likes <= 0:
        # Nadie voto: no hay ganador. Se sella para no repetir la busqueda.
        session.add(ClipWeekWinner(week=target, post_id=post_id, winner_user_id=winner_id, likes=0))
        session.flush()
        return None

    now = dt.datetime.now(dt.timezone.utc)
    pass_until = now + dt.timedelta(days=CLIP_PASS_DAYS)

    winner = session.get(User, winner_id)
    if winner is not None:
        winner.clip_pass_until = pass_until

    post = session.get(SocialPost, post_id)
    if post is not None:
        post.clip_winner = True

    row = ClipWeekWinner(
        week=target,
        post_id=post_id,
        winner_user_id=winner_id,
        likes=likes,
        pass_until=pass_until,
    )
    session.add(row)
    session.flush()
    logger.info("Semana %s cerrada: clip %s con %s likes.", target, post_id, likes)
    return row


def close_due_weeks(session: Session, *, now: dt.datetime | None = None) -> list[str]:
    """Cierra toda semana ya terminada que siga abierta.

    Se llama en el arranque (ver ``main._startup``). Solo mira hacia atras lo
    justo: la semana anterior y la actual, porque cerrar meses de historico no
    aporta nada y alargaria el arranque.
    """
    moment = now or dt.datetime.now(dt.timezone.utc)
    this_week = current_week(moment)
    start, _ = week_bounds(this_week)
    prev_week = current_week(start - dt.timedelta(days=1))

    closed: list[str] = []
    for week in (prev_week, this_week):
        # ``this_week`` solo se cierra si ya termino; si no, ``close_week``
        # sellaria una semana en curso y no habria ganador despues.
        if week == this_week and moment < week_bounds(week)[1]:
            continue
        if close_week(session, week=week) is not None:
            closed.append(week)
    session.commit()
    return closed
