"""M65 — Dependencias FastAPI reutilizables.

Aqui vive la autenticacion de licencia. Se apoya en lo que ya existe:

* ``app.security.require_client`` valida la API Key (HMAC + pepper, constante en
  tiempo) y devuelve el ``ApiClient``.
* ``app.licenses.check_license`` comprueba estado, revocacion y vencimiento.

**La dependencia no reserva cuota.** Reservar cuota en la dependencia seria un
read-then-write sin proteccion: dos peticiones concurrentes podrian leer "hay
sitio" y consumir de mas. La reserva ocurre dentro de la transaccion que acepta
la orden (:meth:`app.repository.SQLiteRepository.admit_order`).

La dependencia tampoco renueva la licencia: una peticion nunca la extiende.

Los errores son deliberadamente pobres en informacion: nunca incluyen la clave
recibida, su hash, ni SQL.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from .db import ApiClient, get_session
from .licenses import LicenseError, check_license, license_view
from .security import require_client


def authenticated_client(
    client: ApiClient = Depends(require_client),
) -> ApiClient:
    """Cliente con licencia **vigente**. 401 si la clave no autentica.

    Traduce un ``LicenseError`` a su HTTP correspondiente (403 vencida/revocada/
    suspendida) sin revelar detalles internos.
    """
    try:
        check_license(client)
    except LicenseError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail=exc.message,
            headers={"X-License-Error": exc.code},
        ) from None
    return client


def licensed_client_context(
    client: ApiClient = Depends(authenticated_client),
    session: Session = Depends(get_session),
) -> dict:
    """Contexto autenticado: identidad, plan, cuota y permisos del **servidor**.

    Devuelve un diccionario con la vista de licencia. El plan y el limite salen
    de la base de datos y de la politica, **nunca** de la peticion: un cliente no
    puede subirse la cuota enviando un campo.
    """
    view = license_view(client)
    return {
        "client": client,
        "session": session,
        "client_id": client.id,
        "client_name": client.name,
        "role": client.role,
        "plan_tier": view.plan_tier,
        "daily_limit": view.daily_limit,
        "reserved_today": view.reserved_today,
        "remaining_today": view.remaining_today,
        "license_status": view.status,
        "expires_at": view.expires_at,
    }


__all__ = ["authenticated_client", "licensed_client_context", "status"]
