"""Centro de notificaciones in-app (M94).

De donde salen las alertas
--------------------------
No hay una tabla de "notificaciones" que alguien rellene: cada alerta se **deriva**
de un hecho que ya existe en la base.

* Un :class:`~app.db.Follow` nuevo  -> "X empezo a seguirte".
* Un :class:`~app.db.PostComment` sobre una publicacion mia -> "X comento tu
  publicacion".
* Un :class:`~app.db.PostLike` sobre una publicacion mia -> "X reacciono a tu
  publicacion".

Eso tiene una consecuencia que importa: no se puede inventar una notificacion.
Si no hay fila, no hay alerta. Y como las filas se borran cuando se retira la
reaccion, la alerta desaparece con ella.

Leido / no leido
----------------
``users.notifications_seen_at`` guarda cuando el usuario abrio el panel por
ultima vez. Una alerta esta sin leer si su ``created_at`` es posterior. Es una
marca de tiempo y no un ``flag`` por fila porque las filas no son nuestras: la
reaccion es del que reacciona, y marcarla como leida desde aqui seria escribir
en el registro de otro.

Nunca se notifica al propio autor de una accion: si comento mi propia
publicacion, eso no es una novedad para mi.
"""

from __future__ import annotations

import datetime as dt
import time

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import presence
from . import push as push_mod
from .db import AppNotification, Follow, PostComment, PostLike, SocialPost, User

#: Cuantas alertas se devuelven como maximo. El panel es un resumen, no un
#: historial: mas de esto no se lee, se scrollea.
MAX_NOTIFICATIONS = 40


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _as_aware(value: dt.datetime | None) -> dt.datetime | None:
    """Normaliza a UTC consciente de zona.

    SQLite devuelve los ``DATETIME`` sin zona aunque se hayan guardado con
    ella; comparar un naive con un aware lanza ``TypeError``. Aqui se asume UTC,
    que es como se escriben todos los instantes del proyecto.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc)


def _actor(session: Session, user_id: int) -> dict:
    user = session.get(User, user_id)
    if user is None:
        return {"id": 0, "display_name": "Cuenta retirada", "is_verified": False, "is_online": False}
    return {
        "id": user.id,
        "display_name": (user.display_name or user.first_name or "").strip() or "Jugador",
        "is_verified": bool(user.is_verified),
        "is_online": presence.is_online(user),
    }


def collect(session: Session, user_id: int, *, limit: int = MAX_NOTIFICATIONS) -> list[dict]:
    """Alertas del usuario, mas recientes primero, derivadas de hechos reales.

    Se resuelven tres consultas y se mezclan en memoria: son como mucho
    ``limit`` por fuente, y tres consultas fijas baten a una union con tres
    ``ORDER BY`` distintos en SQLite.
    """
    uid = int(user_id)
    cap = max(1, min(int(limit), MAX_NOTIFICATIONS))

    # Marca de "ya leido": la misma que usa ``unread_count``. Se resuelve una vez
    # para poder marcar cada fila en la propia lista, sin repetir la consulta.
    viewer = session.get(User, uid)
    since = _as_aware(viewer.notifications_seen_at) if viewer is not None else None

    def _seen(at: dt.datetime | None) -> bool:
        # Sin marca previa nada esta leido; con marca, todo lo anterior a ella.
        return bool(since is not None and at is not None and at <= since)

    items: list[dict] = []

    follows = session.execute(
        select(Follow)
        .where(Follow.followee_id == uid)
        .order_by(Follow.created_at.desc(), Follow.id.desc())
        .limit(cap)
    ).scalars()
    for row in follows:
        items.append(
            {
                "kind": "seguidor",
                "actor": _actor(session, row.follower_id),
                "text": "empezo a seguirte.",
                "href": f"/u/{row.follower_id}",
                "at": _as_aware(row.created_at),
                "seen": _seen(_as_aware(row.created_at)),
            }
        )

    comments = session.execute(
        select(PostComment, SocialPost.user_id)
        .join(SocialPost, SocialPost.id == PostComment.post_id)
        .where(
            SocialPost.user_id == uid,
            PostComment.deleted_at.is_(None),
            PostComment.user_id != uid,
        )
        .order_by(PostComment.created_at.desc(), PostComment.id.desc())
        .limit(cap)
    ).all()
    for comment, _owner in comments:
        items.append(
            {
                "kind": "comentario",
                "actor": _actor(session, comment.user_id),
                "text": "comento tu publicacion.",
                "href": f"/p/{comment.post_id}?comment={comment.id}",
                "at": _as_aware(comment.created_at),
                "seen": _seen(_as_aware(comment.created_at)),
            }
        )

    likes = session.execute(
        select(PostLike, SocialPost.user_id)
        .join(SocialPost, SocialPost.id == PostLike.post_id)
        .where(SocialPost.user_id == uid, PostLike.user_id != uid)
        .order_by(PostLike.created_at.desc(), PostLike.id.desc())
        .limit(cap)
    ).all()
    for like, _owner in likes:
        items.append(
            {
                "kind": "reaccion",
                "actor": _actor(session, like.user_id),
                "text": "reacciono a tu publicacion.",
                "href": f"/p/{like.post_id}",
                "at": _as_aware(like.created_at),
                "seen": _seen(_as_aware(like.created_at)),
            }
        )

    items.sort(key=lambda n: n["at"] or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True)
    return items[:cap]


def unread_count(session: Session, user_id: int) -> int:
    """Alertas posteriores a la ultima vez que se abrio el panel."""
    user = session.get(User, int(user_id))
    if user is None:
        return 0
    since = _as_aware(user.notifications_seen_at)
    if since is None:
        # Nunca se abrio el panel: todo lo que hay es nuevo.
        return len(collect(session, user_id))
    return sum(
        1 for n in collect(session, user_id) if n["at"] is not None and n["at"] > since
    )


def mark_seen(session: Session, user_id: int) -> None:
    """Marca el panel como visto ahora. Idempotente y sin efecto si no hay cuenta."""
    user = session.get(User, int(user_id))
    if user is None:
        return
    user.notifications_seen_at = _utcnow()
    session.commit()


ACCOUNT_KIND = "cuenta"
ACCOUNT_EXPIRY_WINDOW = 45 * 60


def _create_alert(
    session: Session,
    user_id: int,
    *,
    title: str,
    body: str,
    link: str,
    dedupe_key: str,
) -> bool:
    if int(user_id) <= 0:
        return False
    exists = session.execute(
        select(AppNotification.id).where(
            AppNotification.user_id == int(user_id),
            AppNotification.dedupe_key == dedupe_key,
        )
    ).scalar_one_or_none()
    if exists is not None:
        return False
    session.add(
        AppNotification(
            user_id=int(user_id),
            kind=ACCOUNT_KIND,
            title=title[:120],
            body=body[:280],
            link=link[:255],
            dedupe_key=dedupe_key[:120],
        )
    )
    push_mod.queue_notification(
        session,
        int(user_id),
        kind=ACCOUNT_KIND,
        title=title,
        body=body,
        link=link,
        tag=dedupe_key,
    )
    return True


def notify_account_alerts(
    session: Session,
    user_id: int,
    accounts: list[dict],
    *,
    now: int | None = None,
    window: int = ACCOUNT_EXPIRY_WINDOW,
) -> int:
    """Crea avisos de token caducado, próximo a caducar o cuenta a revincular.

    La clave de deduplicación incluye el alias y, para las cuentas que aún
    pueden renovarse, el instante exacto de caducidad. Así el mismo aviso no
    se repite en cada consulta del panel, pero sí aparece uno nuevo cuando la
    cuenta se renueva y vuelve a acercarse al límite.
    """
    if session.get(User, int(user_id)) is None:
        return 0
    moment = int(now if now is not None else time.time())
    created = 0
    for item in accounts:
        alias = str(item.get("alias") or item.get("uid") or "").strip()
        if not alias:
            continue
        status = str(item.get("status") or "").strip().lower()
        state = str(item.get("state") or "").strip().lower()
        expires = int(item.get("jwt_exp") or 0)
        generation = int(item.get("last_verified_at") or 0)
        cycle = f":{generation}" if generation else ""
        needs_relink = (status and status != "activo") or state == "needs_relink"
        if needs_relink:
            key = f"cuenta:{user_id}:{alias}:relink{cycle}"
            title = f"Revincular {alias}"
            body = (
                "El token de esta cuenta ya no es válido. Vuelve a vincularla "
                "desde Potenciar cuenta para seguir enviando likes."
            )
        elif state == "quarantine":
            key = f"cuenta:{user_id}:{alias}:quarantine{cycle}"
            title = f"La cuenta {alias} necesita atención"
            body = (
                "Garena rechazó la renovación. Revisa la contraseña o vuelve a "
                "vincularla desde Potenciar cuenta antes de que se desvincule."
            )
        elif expires and expires <= moment + max(0, int(window)):
            key = f"cuenta:{user_id}:{alias}:expira:{expires}"
            if expires <= moment:
                title = f"El token de {alias} caducó"
                body = (
                    "Renuévalo o vuelve a vincular la cuenta desde Potenciar "
                    "cuenta para que siga disponible."
                )
            else:
                title = f"El token de {alias} caduca pronto"
                body = (
                    "Añade la contraseña o renueva el token desde Potenciar "
                    "cuenta para que se renueve solo."
                )
        else:
            continue
        if _create_alert(
            session,
            user_id,
            title=title,
            body=body,
            link="/perfil/potenciador",
            dedupe_key=key,
        ):
            created += 1
    if created:
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            return 0
    return created


def notify_account_alerts_from_vault(creds, *, window: int = ACCOUNT_EXPIRY_WINDOW) -> int:
    """Barrido para el renovador: avisa a cada dueño de sus cuentas en riesgo."""
    rows = list(creds.list_expiring("garena", within=window))
    rows.extend(creds.list_relink("garena"))
    by_user: dict[int, list[dict]] = {}
    for item in rows:
        try:
            user_id = int(item.get("user_id") or 0)
        except (TypeError, ValueError):
            continue
        if user_id > 0:
            by_user.setdefault(user_id, []).append(item)
    if not by_user:
        return 0
    from . import db as db_module

    session = db_module.SessionLocal()
    created = 0
    try:
        for user_id, accounts in by_user.items():
            created += notify_account_alerts(session, user_id, accounts, window=window)
    finally:
        session.close()
    return created


__all__ = [
    "ACCOUNT_EXPIRY_WINDOW",
    "ACCOUNT_KIND",
    "MAX_NOTIFICATIONS",
    "collect",
    "mark_seen",
    "notify_account_alerts",
    "notify_account_alerts_from_vault",
    "unread_count",
]
