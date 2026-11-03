"""Moderacion y permisos de elite (M105): roles, silencios y archivado.

Que resuelve
------------
``app.moderation`` ya filtra el *texto* (antispam). Este modulo es la otra mitad:
el **permiso** de moderar y las **acciones** que conlleva —silenciar una cuenta
y archivar una publicacion—, cada una con su rastro en ``moderation_actions``.
Se separa del filtro a proposito: una cosa es que un texto no pase, y otra que
una persona pueda decidir sobre el contenido de otra.

Principios
----------
* **El permiso no se autoconcede.** ``is_moderator`` solo lo enciende
  :func:`grant_moderator`, y quien llama es el operador del panel. Ninguna ruta
  de usuario puede activarselo.
* **Nada se borra.** Silenciar pone fecha de fin; archivar marca la publicacion.
  Ambas cosas se levantan, y levantar tambien se registra.
* **Fail-closed.** Sin actor moderador, sin cuenta destino o con una duracion no
  positiva, no se toca nada y se explica por que.
* **Honestidad de estado.** ``mute_state`` devuelve lo que se mide: si el
  silencio ya vencio, la cuenta puede publicar aunque la columna siga escrita.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import ModerationAction, SocialPost, User

#: Tipos de accion que se pueden registrar. Cualquier valor fuera de este
#: conjunto se rechaza: el libro no admite texto libre que luego nadie sabe leer.
ACTION_KINDS: frozenset[str] = frozenset(
    {"mute", "unmute", "archive", "unarchive", "report", "report_resolved", "grant_mod"}
)

#: Duraciones de silencio ofrecidas, en horas. Se declaran aqui (y no en la vista)
#: para que la interfaz y la validacion no puedan divergir.
MUTE_PRESETS: tuple[tuple[str, int, str], ...] = (
    ("1h", 1, "1 hora"),
    ("24h", 24, "24 horas"),
    ("7d", 24 * 7, "7 dias"),
    ("30d", 24 * 30, "30 dias"),
)

#: Motivos de archivado ofrecidos. El ultimo deja escribir uno propio.
ARCHIVE_REASONS: tuple[tuple[str, str], ...] = (
    ("spam", "Spam o enlaces enganosos"),
    ("abuso", "Lenguaje abusivo"),
    ("fuera_de_tema", "Fuera de tema"),
    ("datos_personales", "Datos personales de terceros"),
    ("otro", "Otro motivo"),
)

#: Motivos de reporte ofrecidos a la comunidad.
REPORT_REASONS: tuple[tuple[str, str], ...] = (
    ("spam", "Es spam"),
    ("abuso", "Es abusivo"),
    ("suplantacion", "Suplanta a alguien"),
    ("otro", "Otro motivo"),
)

_MAX_REASON = 200


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _aware(moment: dt.datetime | None) -> dt.datetime | None:
    """Normaliza una fecha de la base a UTC consciente.

    SQLite devuelve las fechas sin zona aunque la columna sea ``timezone=True``.
    Comparar una fecha ingenua con una consciente lanza ``TypeError``, asi que se
    asume UTC, que es como se escriben.
    """
    if moment is None:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=dt.timezone.utc)
    return moment


def clean_reason(raw: object, *, fallback: str = "") -> str:
    """Recorta y normaliza un motivo. Sin saltos de linea y con tope de largo."""
    text = " ".join(str(raw or "").split())
    if len(text) > _MAX_REASON:
        text = text[:_MAX_REASON].rstrip()
    return text or fallback


def reason_label(key: str, catalog: tuple[tuple[str, str], ...]) -> str:
    """Traduce una clave del catalogo a su etiqueta, o ``""`` si no existe."""
    for candidate, label in catalog:
        if candidate == key:
            return label
    return ""


# --------------------------------------------------------------------------- #
# Permisos
# --------------------------------------------------------------------------- #
def is_moderator(user: object) -> bool:
    """True si la cuenta tiene permiso de moderacion.

    Acepta tanto un ORM :class:`~app.db.User` como un diccionario (el chip de
    sesion). No consulta la base: el permiso ya viaja en la fila o en el chip.
    """
    if user is None:
        return False
    if isinstance(user, dict):
        return bool(user.get("is_moderator"))
    return bool(getattr(user, "is_moderator", False))


def can_moderate(user: object) -> bool:
    """Solo un moderador modera. Se a�sla para tener un unico punto de decision."""
    return is_moderator(user)


def grant_moderator(session: Session, *, user_id: int, granted: bool) -> bool:
    """Enciende o apaga el permiso de moderacion. ``False`` si la cuenta no existe.

    Se registra como accion del sistema (sin actor humano) para que el cambio de
    permiso tambien sea auditable.
    """
    user = session.get(User, int(user_id))
    if user is None:
        return False
    if bool(user.is_moderator) == bool(granted):
        return True
    user.is_moderator = bool(granted)
    session.add(
        ModerationAction(
            kind="grant_mod",
            actor_id=None,
            target_user_id=user.id,
            reason="Concedido" if granted else "Retirado",
        )
    )
    session.commit()
    return True


# --------------------------------------------------------------------------- #
# Silencio
# --------------------------------------------------------------------------- #
def mute_state(user: object, *, now: dt.datetime | None = None) -> dict:
    """Estado de silencio medido de la cuenta.

    Devuelve ``{"muted", "until", "reason", "seconds_left"}``. ``muted`` es
    ``False`` cuando la fecha ya paso, aunque la columna siga escrita: el estado
    es lo que se mide ahora, no lo que se escribio una vez.
    """
    if user is None:
        return {"muted": False, "until": None, "reason": "", "seconds_left": 0}
    until = _aware(
        user.get("muted_until")
        if isinstance(user, dict)
        else getattr(user, "muted_until", None)
    )
    reason = (
        str(user.get("mute_reason") or "")
        if isinstance(user, dict)
        else str(getattr(user, "mute_reason", "") or "")
    )
    if until is None:
        return {"muted": False, "until": None, "reason": reason, "seconds_left": 0}
    moment = now or _utcnow()
    left = int((until - moment).total_seconds())
    if left <= 0:
        return {"muted": False, "until": until, "reason": reason, "seconds_left": 0}
    return {"muted": True, "until": until, "reason": reason, "seconds_left": left}


def mute(
    session: Session,
    *,
    actor: User,
    target_user_id: int,
    hours: int,
    reason: str = "",
) -> dict:
    """Silencia a una cuenta durante ``hours``. Devuelve un resultado explicito.

    Fail-closed: sin actor moderador, sin cuenta destino o con una duracion no
    positiva, no se toca nada. Un moderador no se silencia a si mismo, ni a otro
    moderador: lo segundo seria una via para desactivar la moderacion desde
    dentro.
    """
    if not can_moderate(actor):
        return {"ok": False, "error": "sin_permiso"}
    if int(target_user_id) == int(actor.id):
        return {"ok": False, "error": "a_ti_mismo"}
    if int(hours) <= 0:
        return {"ok": False, "error": "duracion"}
    target = session.get(User, int(target_user_id))
    if target is None:
        return {"ok": False, "error": "no_existe"}
    if can_moderate(target):
        return {"ok": False, "error": "es_moderador"}

    until = _utcnow() + dt.timedelta(hours=int(hours))
    clean = clean_reason(reason, fallback="Sin motivo declarado")
    target.muted_until = until
    target.mute_reason = clean
    session.add(
        ModerationAction(
            kind="mute",
            actor_id=actor.id,
            target_user_id=target.id,
            reason=clean,
            until=until,
        )
    )
    session.commit()
    return {"ok": True, "until": until, "reason": clean}


def unmute(session: Session, *, actor: User, target_user_id: int) -> dict:
    """Levanta el silencio. El levantamiento tambien se registra."""
    if not can_moderate(actor):
        return {"ok": False, "error": "sin_permiso"}
    target = session.get(User, int(target_user_id))
    if target is None:
        return {"ok": False, "error": "no_existe"}
    if target.muted_until is None:
        return {"ok": False, "error": "no_silenciada"}
    target.muted_until = None
    target.mute_reason = ""
    session.add(
        ModerationAction(
            kind="unmute",
            actor_id=actor.id,
            target_user_id=target.id,
            reason="Levantado por moderacion",
        )
    )
    session.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Archivado de publicaciones
# --------------------------------------------------------------------------- #
def archive_post(
    session: Session, *, actor: User, post_id: int, reason: str = ""
) -> dict:
    """Archiva una publicacion: deja de pintarse, sigue siendo auditable.

    Se distingue del borrado del autor (``deleted_at``): aqui manda un moderador
    y el motivo queda escrito en la propia fila y en el libro de acciones.
    """
    if not can_moderate(actor):
        return {"ok": False, "error": "sin_permiso"}
    post = session.get(SocialPost, int(post_id))
    if post is None:
        return {"ok": False, "error": "no_existe"}
    if post.archived_at is not None:
        return {"ok": False, "error": "ya_archivada"}
    clean = clean_reason(reason, fallback="Sin motivo declarado")
    post.archived_at = _utcnow()
    post.archived_by_id = actor.id
    post.archived_reason = clean
    session.add(
        ModerationAction(
            kind="archive",
            actor_id=actor.id,
            target_user_id=post.user_id,
            post_id=post.id,
            reason=clean,
        )
    )
    session.commit()
    return {"ok": True, "reason": clean}


def unarchive_post(session: Session, *, actor: User, post_id: int) -> dict:
    """Devuelve una publicacion archivada al feed."""
    if not can_moderate(actor):
        return {"ok": False, "error": "sin_permiso"}
    post = session.get(SocialPost, int(post_id))
    if post is None:
        return {"ok": False, "error": "no_existe"}
    if post.archived_at is None:
        return {"ok": False, "error": "no_archivada"}
    post.archived_at = None
    post.archived_by_id = None
    post.archived_reason = ""
    session.add(
        ModerationAction(
            kind="unarchive",
            actor_id=actor.id,
            target_user_id=post.user_id,
            post_id=post.id,
            reason="Restaurada por moderacion",
        )
    )
    session.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Reportes
# --------------------------------------------------------------------------- #
def report_post(
    session: Session, *, reporter: User | None, post_id: int, reason: str = ""
) -> dict:
    """Registra un reporte sobre una publicacion.

    No requiere permiso de moderacion: reportar es lo que hace la comunidad. Si
    no hay cuenta (visitante), el reporte se guarda igual pero sin autor, y se
    dice: un reporte anonimo es un reporte, no una acusacion firmada.
    """
    post = session.get(SocialPost, int(post_id))
    if post is None:
        return {"ok": False, "error": "no_existe"}
    clean = clean_reason(reason, fallback="Sin motivo declarado")
    session.add(
        ModerationAction(
            kind="report",
            actor_id=int(reporter.id) if reporter is not None else None,
            target_user_id=post.user_id,
            post_id=post.id,
            reason=clean,
        )
    )
    session.commit()
    return {"ok": True}


def resolve_report(
    session: Session, *, actor: User, action_id: int, note: str = ""
) -> dict:
    """Cierra un reporte. Solo un moderador puede darlo por resuelto."""
    if not can_moderate(actor):
        return {"ok": False, "error": "sin_permiso"}
    row = session.get(ModerationAction, int(action_id))
    if row is None or row.kind != "report":
        return {"ok": False, "error": "no_existe"}
    clean = clean_reason(note, fallback="Resuelto")
    session.add(
        ModerationAction(
            kind="report_resolved",
            actor_id=actor.id,
            target_user_id=row.target_user_id,
            post_id=row.post_id,
            reason=clean,
        )
    )
    session.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Lectura para el panel
# --------------------------------------------------------------------------- #
def _resolved_post_ids(session: Session) -> set[int]:
    """Ids de publicacion con al menos un reporte ya resuelto."""
    rows = session.execute(
        select(ModerationAction.post_id).where(
            ModerationAction.kind == "report_resolved",
            ModerationAction.post_id.is_not(None),
        )
    ).all()
    return {int(pid) for (pid,) in rows if pid is not None}


def pending_reports(session: Session, *, limit: int = 50) -> list[dict]:
    """Reportes abiertos, mas recientes primero.

    Un reporte esta abierto si su publicacion no tiene ningun ``report_resolved``.
    El criterio es por publicacion, no por fila de reporte: si tres personas
    reportan el mismo posteo, resolverlo cierra los tres.
    """
    resolved = _resolved_post_ids(session)
    rows = session.execute(
        select(ModerationAction)
        .where(ModerationAction.kind == "report")
        .order_by(ModerationAction.created_at.desc(), ModerationAction.id.desc())
    ).scalars()
    out: list[dict] = []
    seen: set[int] = set()
    for row in rows:
        pid = int(row.post_id) if row.post_id is not None else 0
        if pid in resolved or pid in seen:
            continue
        seen.add(pid)
        item = row.to_dict()
        post = session.get(SocialPost, pid) if pid else None
        item["post_body"] = (post.body or "") if post is not None else ""
        item["post_archived"] = bool(post.archived_at) if post is not None else False
        reporter = session.get(User, int(row.actor_id)) if row.actor_id else None
        item["reporter_name"] = (
            (reporter.display_name or reporter.first_name or "Jugador")
            if reporter is not None
            else ""
        )
        item["report_count"] = int(
            session.execute(
                select(func.count())
                .select_from(ModerationAction)
                .where(
                    ModerationAction.kind == "report",
                    ModerationAction.post_id == pid,
                )
            ).scalar_one()
        )
        out.append(item)
        if len(out) >= int(limit):
            break
    return out


def recent_actions(session: Session, *, limit: int = 60) -> list[dict]:
    """Ultimas acciones de moderacion, para la consola de seguridad."""
    rows = session.execute(
        select(ModerationAction)
        .order_by(ModerationAction.created_at.desc(), ModerationAction.id.desc())
        .limit(max(1, int(limit)))
    ).scalars()
    out: list[dict] = []
    for row in rows:
        item = row.to_dict()
        actor = session.get(User, int(row.actor_id)) if row.actor_id else None
        item["actor_name"] = (
            (actor.display_name or actor.first_name or "Jugador")
            if actor is not None
            else "Sistema"
        )
        target = (
            session.get(User, int(row.target_user_id)) if row.target_user_id else None
        )
        item["target_name"] = (
            (target.display_name or target.first_name or "Jugador")
            if target is not None
            else ""
        )
        out.append(item)
    return out


def muted_accounts(session: Session, *, limit: int = 50) -> list[dict]:
    """Cuentas con silencio vigente, mas recientes primero.

    Solo las vigentes: un silencio vencido no es una sancion activa y pintarlo
    como tal seria enganar al moderador.
    """
    now = _utcnow()
    rows = session.execute(
        select(User)
        .where(User.muted_until.is_not(None), User.muted_until > now)
        .order_by(User.muted_until.desc())
        .limit(max(1, int(limit)))
    ).scalars()
    out: list[dict] = []
    for user in rows:
        state = mute_state(user, now=now)
        if not state["muted"]:
            continue
        out.append(
            {
                "id": int(user.id),
                "name": user.display_name or user.first_name or "Jugador",
                "until": state["until"].isoformat() if state["until"] else None,
                "seconds_left": state["seconds_left"],
                "reason": state["reason"],
            }
        )
    return out


def counts(session: Session) -> dict[str, int]:
    """Contadores del panel: reportes abiertos, silencios vigentes, archivadas."""
    now = _utcnow()
    muted = int(
        session.execute(
            select(func.count())
            .select_from(User)
            .where(User.muted_until.is_not(None), User.muted_until > now)
        ).scalar_one()
    )
    archived = int(
        session.execute(
            select(func.count())
            .select_from(SocialPost)
            .where(SocialPost.archived_at.is_not(None))
        ).scalar_one()
    )
    return {
        "reports": len(pending_reports(session, limit=1000)),
        "muted": muted,
        "archived": archived,
    }


__all__ = [
    "ACTION_KINDS",
    "ARCHIVE_REASONS",
    "MUTE_PRESETS",
    "REPORT_REASONS",
    "archive_post",
    "can_moderate",
    "clean_reason",
    "counts",
    "grant_moderator",
    "is_moderator",
    "mute",
    "mute_state",
    "muted_accounts",
    "pending_reports",
    "reason_label",
    "recent_actions",
    "report_post",
    "resolve_report",
    "unarchive_post",
    "unmute",
]
