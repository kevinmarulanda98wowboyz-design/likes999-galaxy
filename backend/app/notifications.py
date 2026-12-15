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

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import presence
from .db import Follow, PostComment, PostLike, SocialPost, User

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


__all__ = ["MAX_NOTIFICATIONS", "collect", "mark_seen", "unread_count"]
