"""Entrega Web Push de las notificaciones centrales.

La notificación se guarda siempre en ``app_notifications``. Este módulo solo
intenta además entregarla al navegador/PWA suscrito. Si faltan las claves VAPID
o la dependencia, el push queda apagado y la app conserva el centro de
notificaciones y los avisos en pantalla; nunca se simula una entrega.
"""

from __future__ import annotations

import base64
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from cryptography.hazmat.primitives import serialization
from sqlalchemy import delete, event, select

from . import fcm
from .config import settings
from . import db as db_module
from .db import PushDevice, PushSubscription

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="griid-push")


def enabled() -> bool:
    return bool(settings.vapid_private_key and settings.vapid_public_key) or fcm.enabled()


def public_key() -> str:
    return settings.vapid_public_key


def _vapid_private_key() -> str:
    """Normaliza la clave al DER base64url que espera ``pywebpush``."""
    raw = settings.vapid_private_key.replace("\\n", "\n").strip()
    if not raw:
        return ""
    if "BEGIN" not in raw:
        try:
            decoded = base64.b64decode(raw).decode("utf-8")
        except Exception:
            return raw
        if "BEGIN" not in decoded:
            return raw
        raw = decoded
    key = serialization.load_pem_private_key(raw.encode("utf-8"), password=None)
    der = key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return base64.urlsafe_b64encode(der).rstrip(b"=").decode("ascii")


def _subscription_info(row: PushSubscription) -> dict[str, Any]:
    return {
        "endpoint": row.endpoint,
        "keys": {"p256dh": row.p256dh, "auth": row.auth},
    }


def _delete_subscription(subscription_id: int) -> None:
    session = db_module.SessionLocal()
    try:
        session.execute(delete(PushSubscription).where(PushSubscription.id == subscription_id))
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("No se pudo borrar la suscripcion push %s", subscription_id)
    finally:
        session.close()


def _delete_device(device_id: int) -> None:
    session = db_module.SessionLocal()
    try:
        session.execute(delete(PushDevice).where(PushDevice.id == device_id))
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("No se pudo borrar el token FCM %s", device_id)
    finally:
        session.close()


def _deliver_device(device_id: int, token: str, payload: dict[str, Any]) -> None:
    delivered, invalid = fcm.send(token, payload)
    if invalid:
        _delete_device(device_id)
    elif not delivered:
        logger.warning("FCM no entrego la alerta al dispositivo %s", device_id)


def _deliver(subscription_id: int, info: dict[str, Any], payload: dict[str, Any]) -> None:
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        logger.warning("pywebpush no esta instalado; push desactivado")
        return
    try:
        webpush(
            subscription_info=info,
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=_vapid_private_key(),
            vapid_claims={"sub": settings.vapid_subject},
            timeout=settings.push_timeout_seconds,
        )
    except WebPushException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (404, 410):
            _delete_subscription(subscription_id)
        else:
            logger.warning("Push rechazado (%s): %s", status, exc)
    except Exception as exc:  # pragma: no cover - depende del servicio push
        logger.warning("Push fallido: %s", type(exc).__name__)


def notify_user(
    session,
    user_id: int,
    *,
    kind: str,
    title: str,
    body: str = "",
    link: str = "",
    tag: str = "",
) -> None:
    """Programa el push para todas las suscripciones activas del usuario."""
    if not enabled() or int(user_id) <= 0:
        return
    rows = session.execute(
        select(PushSubscription).where(PushSubscription.user_id == int(user_id))
    ).scalars().all()
    devices = session.execute(
        select(PushDevice).where(PushDevice.user_id == int(user_id))
    ).scalars().all()
    if not rows and not devices:
        return
    payload = {
        "title": title[:120],
        "body": body[:280],
        "link": link[:255],
        "kind": kind[:32],
        "tag": tag[:120] or f"{kind}:{user_id}",
        "icon": "/v2/assets/stitch/griid-app-icon-1024.png",
        "badge": "/v2/assets/stitch/griid-mark.png",
    }
    for row in rows:
        _executor.submit(_deliver, int(row.id), _subscription_info(row), payload)
    for device in devices:
        _executor.submit(_deliver_device, int(device.id), device.token, payload)


def _flush_pending(session) -> None:
    pending = session.info.pop("griid_push_pending", [])
    if not pending:
        return
    # ``after_commit`` todavía no admite SQL en la sesión original.
    worker = db_module.SessionLocal()
    try:
        for item in pending:
            try:
                notify_user(worker, item.pop("user_id"), **item)
            except Exception as exc:  # pragma: no cover - defensa ante fallos de BD
                logger.warning("No se pudo preparar el push: %s", type(exc).__name__)
    finally:
        worker.close()


def _clear_pending(session) -> None:
    session.info.pop("griid_push_pending", None)


def queue_notification(
    session,
    user_id: int,
    *,
    kind: str,
    title: str,
    body: str = "",
    link: str = "",
    tag: str = "",
) -> None:
    """Envía el push solo si la transacción que creó la alerta se confirma."""
    if not enabled() or int(user_id) <= 0:
        return
    session.info.setdefault("griid_push_pending", []).append(
        {
            "user_id": int(user_id),
            "kind": kind,
            "title": title,
            "body": body,
            "link": link,
            "tag": tag,
        }
    )
    if not session.info.get("griid_push_listener"):
        event.listen(session, "after_commit", _flush_pending)
        event.listen(session, "after_rollback", _clear_pending)
        session.info["griid_push_listener"] = True


__all__ = ["enabled", "notify_user", "public_key", "queue_notification"]
