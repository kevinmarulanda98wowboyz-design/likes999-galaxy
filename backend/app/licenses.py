"""M65 — Licencias anuales, cuotas diarias y reserva transaccional.

Este modulo es la **politica** de licencias: define que significa que una
licencia este vigente, cuanto puede consumir hoy un cliente y como se reserva
esa cuota de forma atomica. No abre red, no conoce proveedores y no confirma
entregas.

Semantica de las cuentas
------------------------
Hay tres cantidades distintas y **no** se usa un solo contador para todas:

* ``requested_amount``  — lo que el cliente pidio (en la orden).
* ``likes_reserved_today`` — cuota **consumida al aceptar** una orden.
* ``likes_added`` / ``is_confirmed`` — lo unico que seria una entrega real, y
  que el motor simulado **nunca** produce.

Por eso el contador diario se llama ``likes_reserved_today`` y no
``likes_sent_today``: con el proveedor simulado no se envia nada.

Politica temporal (UTC)
-----------------------
* Todo instante persistido y comparado es UTC **con zona explicita**.
* Una fecha sin zona se **rechaza** (``LicenseError``); nunca se interpreta
  segun la zona local del servidor.
* Una licencia esta vencida cuando ``now_utc >= expires_at`` (el instante exacto
  del vencimiento ya cuenta como vencido).
* Una licencia revocada o suspendida no autentica aunque no haya vencido.
* Los 365 dias se cuentan desde una fecha de inicio **autorizada**, no desde la
  fecha de cada peticion; una peticion nunca extiende la licencia.
* Anio bisiesto: se suman 365 dias exactos (no "un anio natural"), de modo que
  una licencia que empieza el 1 de enero vence el 1 de enero siguiente en un ano
  comun y el 31 de diciembre en el ano previo a un bisiesto. Se documenta para
  que no se lea como un error.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from enum import Enum

from sqlalchemy.orm import Session

from .db import ApiClient

#: Duracion de la licencia anual, en dias exactos.
ANNUAL_LICENSE_DAYS = 365

#: Plan por defecto cuando el cliente no tiene uno asignado.
DEFAULT_PLAN_TIER = "VIP_ANUAL_2026"

#: Cuota diaria por defecto cuando el cliente no tiene una asignada.
DEFAULT_DAILY_LIMIT = 100


class LicenseStatus(str, Enum):
    """Estado persistido de la licencia. ``expired`` no se guarda: se deriva."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    REVOKED = "revoked"


#: Estados persistidos aceptados. Un valor fuera de esta lista es corrupcion y
#: se rechaza de forma segura en vez de asumirse activo.
VALID_LICENSE_STATUSES = frozenset(s.value for s in LicenseStatus)


class LicenseErrorCode(str, Enum):
    """Codigos internos. Cada condicion tiene el suyo: no se reutilizan."""

    API_KEY_INVALID = "API_KEY_INVALID"
    LICENSE_EXPIRED = "LICENSE_EXPIRED"
    LICENSE_REVOKED = "LICENSE_REVOKED"
    LICENSE_SUSPENDED = "LICENSE_SUSPENDED"
    DAILY_QUOTA_EXCEEDED = "DAILY_QUOTA_EXCEEDED"
    TARGET_COOLDOWN_ACTIVE = "TARGET_COOLDOWN_ACTIVE"
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
    INVALID_REQUEST = "INVALID_REQUEST"
    INVALID_LICENSE_DATA = "INVALID_LICENSE_DATA"


#: Texto historico exigido por el contrato del cliente para la expiracion.
#: Es un mensaje heredado: el codigo semantico real es ``LICENSE_EXPIRED``.
LEGACY_EXPIRED_MESSAGE = "TARGET_COOLDOWN_ACTIVE: Contrato Anual 2026 Expirado"


class LicenseError(Exception):
    """Error de licencia con codigo interno propio y mensaje publico."""

    def __init__(self, code: LicenseErrorCode, message: str, *, http_status: int = 403) -> None:
        super().__init__(message)
        self.code = code.value
        self.message = message
        self.http_status = http_status

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message}


def utcnow() -> dt.datetime:
    """Reloj del modulo. Inyectable por las funciones que lo aceptan."""
    return dt.datetime.now(dt.timezone.utc)


def ensure_aware(moment: dt.datetime) -> dt.datetime:
    """Normaliza a UTC exigiendo zona. Una fecha sin zona es un error.

    Se usa para valores de **entrada externa** o construidos por nosotros, donde
    una fecha sin zona indicaria un error de quien la envia. Las fechas que
    leemos de la base de datos pasan por :func:`from_store`, no por aqui.
    """
    if not isinstance(moment, dt.datetime):
        raise LicenseError(
            LicenseErrorCode.INVALID_LICENSE_DATA,
            "El vencimiento no es una fecha valida.",
        )
    if moment.tzinfo is None:
        raise LicenseError(
            LicenseErrorCode.INVALID_LICENSE_DATA,
            "La fecha de vencimiento no incluye zona horaria; se rechaza en vez "
            "de asumir la zona del servidor.",
        )
    return moment.astimezone(dt.timezone.utc)


def from_store(moment: dt.datetime) -> dt.datetime:
    """Normaliza una fecha **leida de la base de datos** a UTC consciente.

    SQLite no tiene tipo con zona: guarda el instante y devuelve un
    ``datetime`` sin ``tzinfo``. Como este proyecto **siempre escribe UTC**,
    aqui se interpreta un valor sin zona como UTC. Es una politica explicita,
    documentada y determinista: nunca se usa la zona local del servidor.

    Un valor con zona se respeta y se convierte a UTC.
    """
    if not isinstance(moment, dt.datetime):
        raise LicenseError(
            LicenseErrorCode.INVALID_LICENSE_DATA,
            "El vencimiento no es una fecha valida.",
        )
    if moment.tzinfo is None:
        # Politica explicita: lo que escribimos nosotros es UTC.
        return moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def utc_day(moment: dt.datetime) -> str:
    """Dia UTC (``YYYY-MM-DD``) al que pertenece un instante."""
    return ensure_aware(moment).date().isoformat()


def annual_expiry(start: dt.datetime, *, days: int = ANNUAL_LICENSE_DAYS) -> dt.datetime:
    """Vencimiento a ``days`` dias exactos de ``start``. Ambos UTC."""
    return ensure_aware(start) + dt.timedelta(days=int(days))


@dataclass(frozen=True)
class LicenseView:
    """Vista derivada de una licencia, sin exponer el hash de la clave."""

    client_id: int
    client_name: str
    plan_tier: str
    status: str
    expires_at: str
    daily_limit: int
    reserved_today: int
    remaining_today: int
    quota_day: str

    def to_dict(self) -> dict:
        return {
            "client_id": self.client_id,
            "client_name": self.client_name,
            "plan_tier": self.plan_tier,
            "status": self.status,
            "expires_at": self.expires_at,
            "daily_limit": self.daily_limit,
            "reserved_today": self.reserved_today,
            "remaining_today": self.remaining_today,
            "quota_day": self.quota_day,
        }


def effective_plan_tier(client: ApiClient) -> str:
    return client.plan_tier or DEFAULT_PLAN_TIER


def effective_daily_limit(client: ApiClient) -> int:
    """Limite diario del plan, **nunca** un valor enviado por el cliente."""
    limit = client.daily_limit or DEFAULT_DAILY_LIMIT
    if limit < 0:
        raise LicenseError(
            LicenseErrorCode.INVALID_LICENSE_DATA,
            "El limite diario configurado no es valido.",
        )
    return int(limit)


def check_license(client: ApiClient, *, now: dt.datetime | None = None) -> None:
    """Valida estado, revocacion y vencimiento. Lanza ``LicenseError`` si falla.

    No modifica nada: es una comprobacion pura, apta para una dependencia de
    autenticacion. **No renueva**: una peticion nunca extiende la licencia.
    """
    moment = ensure_aware(now or utcnow())

    if client is None:
        raise LicenseError(LicenseErrorCode.API_KEY_INVALID, "No autorizado.")

    if not client.active:
        raise LicenseError(LicenseErrorCode.API_KEY_INVALID, "No autorizado.")

    if client.revoked_at is not None:
        raise LicenseError(
            LicenseErrorCode.LICENSE_REVOKED,
            "La licencia de este cliente ha sido revocada.",
        )

    status = (client.license_status or LicenseStatus.ACTIVE.value).lower()
    if status not in VALID_LICENSE_STATUSES:
        raise LicenseError(
            LicenseErrorCode.INVALID_LICENSE_DATA,
            "El estado de la licencia no es valido; se rechaza de forma segura.",
        )
    if status == LicenseStatus.REVOKED.value:
        raise LicenseError(
            LicenseErrorCode.LICENSE_REVOKED,
            "La licencia de este cliente ha sido revocada.",
        )
    if status == LicenseStatus.SUSPENDED.value:
        raise LicenseError(
            LicenseErrorCode.LICENSE_SUSPENDED,
            "La licencia de este cliente esta suspendida.",
        )

    if client.expires_at is not None:
        # ``from_store``: un valor sin zona leido de SQLite se interpreta como
        # UTC (politica explicita), nunca segun la zona local del servidor.
        expiry = from_store(client.expires_at)
        # El instante exacto del vencimiento ya cuenta como vencido.
        if moment >= expiry:
            # Texto historico por compatibilidad; el codigo real es LICENSE_EXPIRED.
            raise LicenseError(LicenseErrorCode.LICENSE_EXPIRED, LEGACY_EXPIRED_MESSAGE)


def _reset_counter_if_new_day(client: ApiClient, moment: dt.datetime) -> str:
    """Pone el contador a cero al cambiar de dia UTC. Devuelve el dia vigente."""
    today = utc_day(moment)
    if client.quota_day != today:
        client.quota_day = today
        client.likes_reserved_today = 0
    return today


def reserve_quota(
    session: Session,
    client: ApiClient,
    amount: int,
    *,
    now: dt.datetime | None = None,
) -> int:
    """Reserva ``amount`` creditos del dia. Debe llamarse **dentro** de la
    transaccion que acepta la orden (con el bloqueo de escritura ya tomado).

    Devuelve el total reservado hoy tras la reserva. Lanza
    ``DAILY_QUOTA_EXCEEDED`` (HTTP 429) si no cabe. La comprobacion y la
    escritura viven en la misma transaccion, de modo que dos peticiones
    concurrentes no pueden superar el limite.
    """
    moment = ensure_aware(now or utcnow())
    check_license(client, now=moment)

    if amount < 0:
        raise LicenseError(
            LicenseErrorCode.INVALID_REQUEST, "La cantidad solicitada no es valida.", http_status=422
        )

    limit = effective_daily_limit(client)
    _reset_counter_if_new_day(client, moment)
    reserved = int(client.likes_reserved_today or 0)

    if reserved + int(amount) > limit:
        raise LicenseError(
            LicenseErrorCode.DAILY_QUOTA_EXCEEDED,
            f"Cuota diaria agotada: {reserved} de {limit} creditos reservados hoy.",
            http_status=429,
        )

    client.likes_reserved_today = reserved + int(amount)
    session.flush()
    return client.likes_reserved_today


def release_quota(
    session: Session, client: ApiClient, amount: int, *, now: dt.datetime | None = None
) -> int:
    """Devuelve ``amount`` creditos reservados (compensacion explicita).

    Se usa cuando una orden aceptada se cancela antes de ejecutarse. No se llama
    automaticamente al fallar un despacho: una orden que llego a reservarse y
    fallo se trata segun la politica documentada en ``docs/MISSION65_LICENSES.md``.
    """
    moment = ensure_aware(now or utcnow())
    _reset_counter_if_new_day(client, moment)
    client.likes_reserved_today = max(0, int(client.likes_reserved_today or 0) - int(amount))
    session.flush()
    return client.likes_reserved_today


def license_view(client: ApiClient, *, now: dt.datetime | None = None) -> LicenseView:
    """Vista de solo lectura para el panel. Sin secretos."""
    moment = ensure_aware(now or utcnow())
    limit = effective_daily_limit(client)
    reserved = int(client.likes_reserved_today or 0)
    if client.quota_day != utc_day(moment):
        reserved = 0
    status = (client.license_status or LicenseStatus.ACTIVE.value).lower()
    if client.expires_at is not None and moment >= from_store(client.expires_at):
        status = "expired"
    return LicenseView(
        client_id=client.id,
        client_name=client.name,
        plan_tier=effective_plan_tier(client),
        status=status,
        expires_at=client.expires_at.isoformat() if client.expires_at else "",
        daily_limit=limit,
        reserved_today=reserved,
        remaining_today=max(0, limit - reserved),
        quota_day=client.quota_day,
    )


__all__ = [
    "ANNUAL_LICENSE_DAYS",
    "DEFAULT_DAILY_LIMIT",
    "DEFAULT_PLAN_TIER",
    "LEGACY_EXPIRED_MESSAGE",
    "LicenseError",
    "LicenseErrorCode",
    "LicenseStatus",
    "LicenseView",
    "VALID_LICENSE_STATUSES",
    "annual_expiry",
    "check_license",
    "effective_daily_limit",
    "effective_plan_tier",
    "ensure_aware",
    "from_store",
    "license_view",
    "release_quota",
    "reserve_quota",
    "utc_day",
    "utcnow",
]
