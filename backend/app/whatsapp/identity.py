"""M66 — Identidad de WhatsApp: numero autorizado -> cliente.

Un numero de WhatsApp **no** hereda permisos de una licencia. Para ejecutar
comandos protegidos, el numero debe estar vinculado explicitamente a un cliente
(:class:`app.db.WhatsappIdentity`). La vinculacion la crea un administrador; el
bot no puede crearla ni modificarla desde un mensaje.

Reglas:

* El numero se **normaliza** (solo digitos) antes de buscar: ``+57 300 123 4567``
  y ``573001234567`` son el mismo remitente.
* Un numero sin vinculacion activa es **no autorizado**: no ejecuta comandos.
* El remitente **nunca** elige un ``client_id``: sale de la vinculacion.
* No se acepta una API Key por WhatsApp, ni se devuelven secretos al remitente.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import ApiClient, WhatsappIdentity

logger = logging.getLogger(__name__)


def normalize_wa_number(raw: object) -> str:
    """Normaliza un numero de WhatsApp a solo digitos.

    Acepta prefijos de Meta (``wa_id``) y numeros con ``+``, espacios, guiones o
    parentesis. Devuelve ``""`` si no queda ningun digito: un numero vacio no es
    un remitente valido.
    """
    if raw is None:
        return ""
    text = str(raw).strip()
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits


def find_identity(session: Session, wa_number: object) -> WhatsappIdentity | None:
    """Devuelve la vinculacion **activa** del numero, o ``None``."""
    normalized = normalize_wa_number(wa_number)
    if not normalized:
        return None
    row = session.execute(
        select(WhatsappIdentity).where(WhatsappIdentity.wa_number == normalized)
    ).scalars().first()
    if row is None or not row.active:
        return None
    return row


def resolve_client(session: Session, wa_number: object) -> ApiClient | None:
    """Cliente autorizado del numero, o ``None`` si no esta vinculado.

    No valida la licencia: de eso se encarga :func:`app.licenses.check_license`
    en la capa de servicio, de modo que un cliente revocado o vencido siga siendo
    identificable pero no pueda operar.
    """
    identity = find_identity(session, wa_number)
    if identity is None:
        return None
    return session.get(ApiClient, identity.client_id)


def link_number(session: Session, wa_number: object, client_id: int) -> WhatsappIdentity:
    """Crea o reactiva la vinculacion de un numero con un cliente.

    Solo la invoca un endpoint de administracion. Reactivar una vinculacion
    revocada limpia ``revoked_at`` y la vuelve a marcar activa.
    """
    normalized = normalize_wa_number(wa_number)
    if not normalized:
        raise ValueError("Numero de WhatsApp invalido.")
    row = session.execute(
        select(WhatsappIdentity).where(WhatsappIdentity.wa_number == normalized)
    ).scalars().first()
    if row is None:
        row = WhatsappIdentity(wa_number=normalized, client_id=client_id, active=True)
        session.add(row)
    else:
        row.client_id = client_id
        row.active = True
        row.revoked_at = None
    session.commit()
    session.refresh(row)
    return row


def unlink_number(session: Session, wa_number: object) -> bool:
    """Revoca la vinculacion. Devuelve ``True`` si existia una activa."""
    row = find_identity(session, wa_number)
    if row is None:
        return False
    import datetime as dt

    row.active = False
    row.revoked_at = dt.datetime.now(dt.timezone.utc)
    session.commit()
    return True


__all__ = [
    "find_identity",
    "link_number",
    "normalize_wa_number",
    "resolve_client",
    "unlink_number",
]
