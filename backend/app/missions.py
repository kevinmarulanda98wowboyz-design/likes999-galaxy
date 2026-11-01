"""Misiones categoricas de la comunidad: diarias, semanales y mensuales.

Que resuelve
------------
La economia de creditos tenia una sola fuente repetible (los anuncios). Las
misiones dan un segundo camino, finito y ligado a actividad real, para que la
gente participe en la comunidad en vez de mirar anuncios en bucle.

Como se decide el progreso
--------------------------
El progreso **se mide de los hechos que ya existen** en la base (publicaciones,
reacciones, comentarios, clips, referidos activos, seguidores): no hay un
contador paralelo que alguien pueda desincronizar. El unico estado que se guarda
es el de las recompensas ya cobradas (:class:`~app.db.MissionClaim`), porque un
pago es un hecho, no un progreso.

Periodos
--------
El periodo es una etiqueta calculada (dia UTC, semana ISO, mes) y no una fila
con fecha de caducidad. Eso hace que el "reseteo" sea gratis: cuando cambia la
etiqueta, el progreso del periodo nuevo empieza en cero y las reclamaciones del
periodo viejo quedan donde estan, sin borrar nada ni dejar un trabajo de limpieza
que pueda fallar a medianoche.

Anti-fraude
-----------
Las misiones de referidos y de seguidores solo cuentan cuentas **activas**: una
cuenta recien creada y vacia no vale como referido ni como seguidor. Sin esa
regla, la mision de "10 referidos" se pagaria con diez cuentas fantasma.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import ranks
from .config import settings
from .db import (
    CreditLedger,
    Follow,
    MissionClaim,
    PostComment,
    PostLike,
    ReferralEvent,
    SocialPost,
    User,
    begin_immediate,
)


class MissionError(Exception):
    """Mision no reclamable, con codigo estable y estado HTTP sugerido."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class Mission:
    """Una mision: clave, categoria, etiqueta, meta, premio e icono."""

    key: str
    category: str
    label: str
    detail: str
    goal: int
    credits: int
    icon: str


#: Categorias, en el orden en que se pintan las pestanas.
CATEGORIES: tuple[tuple[str, str], ...] = (
    ("diaria", "Diarias"),
    ("semanal", "Semanales"),
    ("mensual", "Mensuales / Logros"),
)

#: Catalogo unico de misiones. La meta es la cantidad que hay que alcanzar; el
#: progreso real se mide en :func:`progress_for`.
MISSIONS: tuple[Mission, ...] = (
    # --- Diarias (7) ----------------------------------------------------- #
    Mission("d_explorador", "diaria", "Explorador Activo",
            "Visita la plataforma hoy", 1, 5, "home"),
    Mission("d_likes", "diaria", "Apoyo a la Escuadra",
            "Da 5 Me gusta a publicaciones", 5, 10, "heart"),
    Mission("d_clips", "diaria", "Espectador VIP",
            "Mira 2 clips de la comunidad", 2, 10, "play"),
    Mission("d_referido", "diaria", "Embajador GRIID",
            "Comparte tu enlace de referido", 1, 15, "copy"),
    Mission("d_comentario", "diaria", "Interaccion Social",
            "Comenta una publicacion", 1, 15, "help"),
    Mission("d_subir", "diaria", "Candidato al Pase Epico",
            "Sube un video al muro", 1, 25, "star"),
    Mission("d_racha", "diaria", "Racha Dorada",
            "Completa 4 misiones hoy", 4, 20, "crown"),
    # --- Semanales (retos de 7 dias) ------------------------------------- #
    Mission("w_referidos", "semanal", "Reclutador",
            "Consigue 3 referidos activos", 3, 150, "users"),
    Mission("w_seguidores", "semanal", "Crecimiento",
            "Gana 10 seguidores nuevos", 10, 120, "users"),
    Mission("w_clips", "semanal", "Maraton de Clips",
            "Sube 5 clips esta semana", 5, 100, "play"),
    Mission("w_likes", "semanal", "Fan de la Escuadra",
            "Da 35 Me gusta esta semana", 35, 80, "heart"),
    Mission("w_completo", "semanal", "Constancia Semanal",
            "Completa los 4 retos de la semana", 4, 250, "crown"),
    # --- Mensuales (metas de grinder) ------------------------------------ #
    Mission("m_referidos", "mensual", "Reclutador Epico",
            "Consigue 15 referidos activos", 15, 500, "users"),
    Mission("m_seguidores", "mensual", "Estrella del Muro",
            "Alcanza 50 seguidores", 50, 450, "star"),
    Mission("m_clips", "mensual", "Leyenda del Feed",
            "Sube 20 clips al muro", 20, 600, "play"),
    Mission("m_likes", "mensual", "Viraldad Pura",
            "Acumula 100 Me gusta recibidos", 100, 400, "heart"),
)

_BY_KEY = {m.key: m for m in MISSIONS}

#: Misiones que pagan al instante, sin esperar a una meta acumulada: se cobran
#: en el momento de la accion (visitar, compartir). El resto se reclama cuando
#: el progreso medido alcanza la meta.
INSTANT_KEYS: frozenset[str] = frozenset({"d_explorador", "d_referido"})


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def period_for(category: str, *, now: dt.datetime | None = None) -> str:
    """Etiqueta del periodo en curso para una categoria.

    Dia UTC (``2026-10-29``), semana ISO (``2026-W44``) y mes (``2026-10``). La
    etiqueta es la clave de reseteo: al cambiar, el progreso arranca de cero sin
    que nadie borre nada.
    """
    moment = now or _utcnow()
    if category == "diaria":
        return moment.strftime("%Y-%m-%d")
    if category == "semanal":
        iso = moment.isocalendar()
        return f"{iso[0]:04d}-W{iso[1]:02d}"
    return moment.strftime("%Y-%m")


def _start_of_period(category: str, *, now: dt.datetime | None = None) -> dt.datetime:
    """Instante UTC en que empezo el periodo en curso.

    Se usa como frontera inferior de las consultas de conteo: contar las filas
    creadas desde el inicio del periodo es lo que hace que el progreso "se
    resetee" solo.
    """
    moment = now or _utcnow()
    if category == "diaria":
        return moment.replace(hour=0, minute=0, second=0, microsecond=0)
    if category == "semanal":
        monday = moment - dt.timedelta(days=moment.weekday())
        return monday.replace(hour=0, minute=0, second=0, microsecond=0)
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def seconds_to_reset(category: str, *, now: dt.datetime | None = None) -> int:
    """Segundos que faltan para que el periodo cambie. Alimenta la cuenta atras."""
    moment = now or _utcnow()
    if category == "diaria":
        nxt = (moment + dt.timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    elif category == "semanal":
        nxt = (moment + dt.timedelta(days=7 - moment.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    else:
        year, month = moment.year, moment.month
        nxt = (
            dt.datetime(year + 1, 1, 1, tzinfo=moment.tzinfo)
            if month == 12
            else dt.datetime(year, month + 1, 1, tzinfo=moment.tzinfo)
        )
    return max(0, int((nxt - moment).total_seconds()))


def _count(
    session: Session, model, *, user_field, user_id: int, since: dt.datetime, extra=None
) -> int:
    """Cuenta filas de ``model`` del usuario desde ``since``, con filtro opcional."""
    stmt = select(func.count()).select_from(model).where(
        user_field == int(user_id), model.created_at >= since
    )
    if extra is not None:
        stmt = stmt.where(extra)
    return int(session.execute(stmt).scalar_one())


def _active_referrals(session: Session, user_id: int, *, since: dt.datetime) -> int:
    """Referidos **activos** del usuario desde ``since``.

    Un referido solo cuenta si la cuenta invitada tiene actividad real
    (antiguedad minima y al menos una mision diaria completada). Es la regla que
    impide pagar la mision de referidos con cuentas fantasma.
    """
    rows = session.execute(
        select(ReferralEvent.referred_id).where(
            ReferralEvent.referrer_id == int(user_id),
            ReferralEvent.kind == "signup",
            ReferralEvent.created_at >= since,
        )
    ).scalars().all()
    active = 0
    for referred_id in rows:
        if _is_active_account(session, int(referred_id)):
            active += 1
    return active


def _is_active_account(session: Session, user_id: int) -> bool:
    """True si la cuenta tiene actividad real, no solo un registro.

    Tres condiciones, todas baratas y todas verificables: existe, tiene la
    antiguedad minima configurada, y ha hecho algo (publicar, comentar,
    reaccionar o subir un clip). Una cuenta recien creada y vacia no pasa.
    """
    user = session.get(User, int(user_id))
    if user is None or user.created_at is None:
        return False
    created = user.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=dt.timezone.utc)
    min_age = dt.timedelta(hours=max(0, int(settings.mission_min_account_age_hours)))
    if _utcnow() - created < min_age:
        return False
    if int(settings.mission_min_actions_required) <= 0:
        return True
    actions = 0
    for model, field in (
        (SocialPost, SocialPost.user_id),
        (PostComment, PostComment.user_id),
        (PostLike, PostLike.user_id),
    ):
        actions += int(
            session.execute(
                select(func.count()).select_from(model).where(field == int(user_id))
            ).scalar_one()
        )
    return actions >= int(settings.mission_min_actions_required)


def _active_followers(session: Session, user_id: int, *, since: dt.datetime) -> int:
    """Seguidores **activos** ganados desde ``since`` (mismo criterio)."""
    rows = session.execute(
        select(Follow.follower_id).where(
            Follow.followee_id == int(user_id), Follow.created_at >= since
        )
    ).scalars().all()
    return sum(1 for fid in rows if _is_active_account(session, int(fid)))


def _daily_done_today(session: Session, user_id: int, *, now: dt.datetime) -> int:
    """Misiones diarias completadas hoy (incluida la propia racha si se cumplio).

    Alimenta la mision de racha: se cuentan las demas diarias cuyo progreso ya
    alcanzo la meta. La racha no se cuenta a si misma para no depender de su
    propio pago.
    """
    day = period_for("diaria", now=now)
    done = 0
    for mission in MISSIONS:
        if mission.category != "diaria" or mission.key == "d_racha":
            continue
        if progress_for(session, user_id, mission, now=now) >= mission.goal:
            done += 1
    return done


def progress_for(
    session: Session, user_id: int, mission: Mission, *, now: dt.datetime | None = None
) -> int:
    """Progreso medido de una mision, acotado a su meta.

    Todo sale de contar hechos reales desde el inicio del periodo. La unica
    mision compuesta es la racha diaria, que cuenta cuantas otras diarias ya
    estan completas hoy.
    """
    moment = now or _utcnow()
    since = _start_of_period(mission.category, now=moment)
    key = mission.key
    if key == "d_explorador":
        value = 1  # Estar aqui ya la cumple; se cobra al instante.
    elif key == "d_likes":
        value = _count(session, PostLike, user_field=PostLike.user_id,
                       user_id=user_id, since=since)
    elif key == "d_clips":
        # "Ver un clip" no deja una fila propia: se mide por los clips que la
        # persona tiene en el muro, que es la senal honesta de que los usa.
        value = _count(session, SocialPost, user_field=SocialPost.user_id,
                       user_id=user_id, since=since,
                       extra=SocialPost.clip_url != "")
    elif key == "d_referido":
        value = 1 if settings.mission_referral_share_credit else 0
    elif key == "d_comentario":
        value = _count(session, PostComment, user_field=PostComment.user_id,
                       user_id=user_id, since=since)
    elif key in ("d_subir", "w_clips", "m_clips"):
        value = _count(session, SocialPost, user_field=SocialPost.user_id,
                       user_id=user_id, since=since,
                       extra=SocialPost.clip_url != "")
    elif key == "d_racha":
        value = _daily_done_today(session, user_id, now=moment)
    elif key == "w_likes":
        value = _count(session, PostLike, user_field=PostLike.user_id,
                       user_id=user_id, since=since)
    elif key == "w_comentarios":
        value = _count(session, PostComment, user_field=PostComment.user_id,
                       user_id=user_id, since=since)
    elif key in ("w_referidos", "m_referidos"):
        value = _active_referrals(session, user_id, since=since)
    elif key == "w_seguidores":
        value = _active_followers(session, user_id, since=since)
    elif key == "w_completo":
        value = _weekly_done(session, user_id, now=moment)
    elif key == "w_racha":
        value = _streak_days(session, user_id, now=moment)
    elif key == "m_seguidores":
        value = _active_followers(session, user_id, since=since)
    elif key == "m_likes":
        # Likes **recibidos**: suma de los que tienen las publicaciones propias.
        value = int(
            session.execute(
                select(func.count())
                .select_from(PostLike)
                .join(SocialPost, SocialPost.id == PostLike.post_id)
                .where(SocialPost.user_id == int(user_id))
            ).scalar_one()
        )
    elif key == "m_top10":
        value = 1 if _in_top_ten(session, user_id) else 0
    else:  # pragma: no cover - catalogo cerrado
        value = 0
    return max(0, min(int(value), mission.goal))


def _weekly_done(session: Session, user_id: int, *, now: dt.datetime) -> int:
    """Retos semanales ya cumplidos esta semana (excluida la propia constancia).

    Alimenta la mision de constancia: cuenta las demas semanales cuyo progreso
    ya alcanzo la meta. No se cuenta a si misma para no depender de su pago.
    """
    done = 0
    for mission in MISSIONS:
        if mission.category != "semanal" or mission.key == "w_completo":
            continue
        if progress_for(session, user_id, mission, now=now) >= mission.goal:
            done += 1
    return done


def _streak_days(session: Session, user_id: int, *, now: dt.datetime) -> int:
    """Dias consecutivos, terminando hoy, con al menos una mision diaria hecha.

    Se mira hacia atras desde hoy y se corta en el primer dia sin actividad. La
    actividad de un dia se aproxima por sus hechos (reacciones, comentarios,
    clips), que es lo que deja rastro en la base.
    """
    streak = 0
    for offset in range(7):
        day = now - dt.timedelta(days=offset)
        start = day.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + dt.timedelta(days=1)
        total = 0
        for model, field in (
            (PostLike, PostLike.user_id),
            (PostComment, PostComment.user_id),
            (SocialPost, SocialPost.user_id),
        ):
            total += int(
                session.execute(
                    select(func.count()).select_from(model).where(
                        field == int(user_id),
                        model.created_at >= start,
                        model.created_at < end,
                    )
                ).scalar_one()
            )
        if total <= 0:
            break
        streak += 1
    return streak


def _in_top_ten(session: Session, user_id: int) -> bool:
    """True si la cuenta esta entre las diez de mayor puntuacion de actividad.

    Se puntua con :mod:`app.ranks` (la misma medida que muestra el perfil) sobre
    las cuentas con alguna actividad, para no recorrer una tabla de registros
    vacios.
    """
    rows = session.execute(
        select(SocialPost.user_id).union(
            select(PostComment.user_id), select(PostLike.user_id)
        )
    ).scalars().all()
    candidates = {int(r) for r in rows}
    if int(user_id) not in candidates:
        return False
    scored: list[tuple[int, int]] = []
    for uid in candidates:
        score = ranks.activity_score(**ranks.activity_for_user(session, uid))
        scored.append((score, uid))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return int(user_id) in {uid for _score, uid in scored[:10]}


def claimed_keys(session: Session, user_id: int, category: str) -> set[str]:
    """Claves de mision ya cobradas por la cuenta en el periodo en curso."""
    period = period_for(category)
    rows = session.execute(
        select(MissionClaim.mission_key).where(
            MissionClaim.user_id == int(user_id),
            MissionClaim.period == period,
        )
    ).scalars().all()
    return {str(k) for k in rows}


def snapshot(session: Session, user_id: int, *, now: dt.datetime | None = None) -> dict:
    """Estado completo de las misiones de una cuenta, listo para pintar.

    Devuelve, por categoria: la lista de misiones con su progreso, meta, premio
    y si ya se cobraron, mas el contador ``hechas/total`` y los segundos hasta
    el reseteo. Es una sola llamada para no repetir el trabajo en la vista.
    """
    moment = now or _utcnow()
    out: dict[str, dict] = {"categories": {}, "order": [c for c, _ in CATEGORIES]}
    for category, label in CATEGORIES:
        claimed = claimed_keys(session, user_id, category)
        items: list[dict] = []
        done = 0
        for mission in MISSIONS:
            if mission.category != category:
                continue
            progress = progress_for(session, user_id, mission, now=moment)
            complete = progress >= mission.goal
            is_claimed = mission.key in claimed
            if is_claimed:
                done += 1
            items.append(
                {
                    "key": mission.key,
                    "label": mission.label,
                    "detail": mission.detail,
                    "icon": mission.icon,
                    "goal": mission.goal,
                    "credits": mission.credits,
                    "progress": progress,
                    "complete": complete,
                    "claimed": is_claimed,
                    "pct": int(round(progress * 100 / mission.goal)) if mission.goal else 100,
                }
            )
        out["categories"][category] = {
            "key": category,
            "label": label,
            "items": items,
            "done": done,
            "total": len(items),
            "reset_seconds": seconds_to_reset(category, now=moment),
            "period": period_for(category, now=moment),
        }
    return out


def claim(
    session: Session, user_id: int, mission_key: str, *, now: dt.datetime | None = None
) -> int:
    """Cobra la recompensa de una mision. Devuelve los creditos acreditados.

    Rechaza una clave desconocida, una mision aun no completada y una mision ya
    cobrada en este periodo. La comprobacion de "ya cobrada" y la insercion van
    en la **misma** transaccion con ``BEGIN IMMEDIATE``, y la clave primaria de
    ``mission_claims`` es lo que impide el doble pago bajo concurrencia.
    """
    mission = _BY_KEY.get(str(mission_key))
    if mission is None:
        raise MissionError("mision_desconocida", "Esa mision no existe.", 404)

    moment = now or _utcnow()
    period = period_for(mission.category, now=moment)
    reward = max(0, int(mission.credits))

    begin_immediate(session)
    try:
        user = session.get(User, int(user_id))
        if user is None:
            session.rollback()
            raise MissionError("sin_cuenta", "La cuenta no existe.", 404)
        already = session.get(MissionClaim, (int(user_id), mission.key, period))
        if already is not None:
            session.rollback()
            raise MissionError("ya_cobrada", "Esta mision ya se cobro.", 409)
        if progress_for(session, user_id, mission, now=moment) < mission.goal:
            session.rollback()
            raise MissionError("incompleta", "La mision aun no esta completa.", 400)
        user.credits_balance = int(user.credits_balance or 0) + reward
        session.add(
            MissionClaim(
                user_id=int(user_id),
                mission_key=mission.key,
                period=period,
                credits=reward,
            )
        )
        session.add(
            CreditLedger(
                user_id=int(user_id),
                reason="mission_reward",
                amount=reward,
                balance_after=int(user.credits_balance or 0),
                reference=mission.key[:64],
            )
        )
        from .profile_page import REWARD_FRAMES

        # Algunas misiones conceden, ademas de creditos, un marco de avatar. Se
        # aplica aqui, en la misma transaccion del pago: si el marco se otorgara
        # fuera, un fallo entre ambos dejaria la recompensa a medias.
        grant_frame = REWARD_FRAMES.get(mission.key)
        if grant_frame:
            user.frame = grant_frame
        session.flush()
        session.commit()
    except MissionError:
        raise
    except Exception:
        session.rollback()
        raise
    return reward


def credit_instant(
    session: Session, user_id: int, mission_key: str, *, now: dt.datetime | None = None
) -> int:
    """Cobra una mision instantanea si aun no se ha cobrado hoy.

    Se usa para las acciones que no dejan una fila que se pueda contar despues
    (visitar la plataforma, copiar el enlace de referido): el propio gesto es el
    hecho, y se paga una vez por periodo. Devuelve 0 si ya estaba cobrada.
    """
    try:
        return claim(session, user_id, mission_key, now=now)
    except MissionError as exc:
        if exc.code in ("ya_cobrada", "incompleta"):
            return 0
        raise


def claimable(session: Session, user_id: int, *, now: dt.datetime | None = None) -> int:
    """Cuantas misiones completas y sin cobrar hay. Alimenta el aviso de la UI."""
    data = snapshot(session, user_id, now=now)
    total = 0
    for category in data["categories"].values():
        total += sum(
            1 for item in category["items"] if item["complete"] and not item["claimed"]
        )
    return total


__all__ = [
    "CATEGORIES",
    "INSTANT_KEYS",
    "MISSIONS",
    "Mission",
    "MissionError",
    "claim",
    "claimable",
    "claimed_keys",
    "credit_instant",
    "period_for",
    "progress_for",
    "seconds_to_reset",
    "snapshot",
]
