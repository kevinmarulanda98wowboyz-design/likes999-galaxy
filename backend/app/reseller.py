"""Catalogo mayorista para revendedores (M86).

Por que un catalogo aparte
--------------------------
La web tiene sus propios planes VIP (``app.plans``: Starter $4, Pro $8, Elite
$15), pensados para un jugador que entra a la pagina. La API mayorista es otro
producto: se vende a revendedores, sin saldo de creditos de la web, y con su
propio precio y cuota. Mezclar ambos catalogos en una sola tabla obligaria a
elegir un unico precio para "Starter", y los dos precios son correctos para su
canal. Por eso viven separados y esta claro cual aplica a cada uno.

Las claves de este canal usan el prefijo ``sec_`` y se autentican igual que las
demas (HMAC del secreto), pero **no** consumen el saldo de creditos de la web:
su limite es la cuota diaria del plan mayorista.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

#: Prefijo de las claves de la API mayorista.
RESELLER_KEY_PREFIX = "sec"


@dataclass(frozen=True)
class ResellerPlan:
    """Un plan mayorista: cuota diaria de peticiones y precio mensual."""

    code: str
    name: str
    requests_per_day: int
    price_usd: int
    tagline: str = ""
    recommended: bool = False

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "requests_per_day": self.requests_per_day,
            "price_usd": self.price_usd,
            "tagline": self.tagline,
            "recommended": self.recommended,
        }


#: Catalogo oficial mayorista. La cuota es de **peticiones** a la API, no de
#: likes ni de creditos: un revendedor que envia 5.000 peticiones consume 5.000,
#: y el tope es un limite de seguridad del servidor, no una promesa de entrega.
RESELLER_PLANS: tuple[ResellerPlan, ...] = (
    ResellerPlan(
        code="api_starter",
        name="API Starter",
        requests_per_day=1500,
        price_usd=15,
        tagline="Arranca tu bot o tu tienda y empieza a revender",
    ),
    ResellerPlan(
        code="api_business",
        name="API Business",
        requests_per_day=5000,
        price_usd=40,
        tagline="Volumen para una tienda activa que ya vende todos los dias",
        recommended=True,
    ),
    ResellerPlan(
        code="api_enterprise",
        name="API Enterprise",
        requests_per_day=12000,
        price_usd=85,
        tagline="Maximo volumen para operaciones grandes y varios bots",
    ),
)

_BY_CODE = {plan.code: plan for plan in RESELLER_PLANS}


def get_reseller_plan(code: str) -> ResellerPlan | None:
    """Devuelve el plan mayorista por codigo, o ``None``."""
    return _BY_CODE.get(str(code or "").strip().lower())


def reseller_plan_for_requests(requests_per_day: int) -> ResellerPlan | None:
    """Inverso de la cuota: permite deducir el plan desde un limite guardado."""
    try:
        value = int(requests_per_day)
    except (TypeError, ValueError):
        return None
    for plan in RESELLER_PLANS:
        if plan.requests_per_day == value:
            return plan
    return None


class ResellerError(Exception):
    """Error de negocio del canal mayorista, con codigo y estado HTTP."""

    def __init__(self, code: str, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def issue_reseller_key(session, *, name: str, plan_code: str) -> tuple[str, ResellerPlan]:
    """Emite una clave ``sec_`` para un revendedor, atada a la cuota del plan.

    La cuota se copia del catalogo mayorista al campo ``daily_limit`` del
    cliente: queda fijada en la fila, de modo que un cambio posterior del
    catalogo no altera la licencia ya vendida. Devuelve la clave en claro
    **una sola vez**; despues solo existe su hash.
    """
    from .db import ApiClient
    from .domain import Role
    from .security import generate_api_key

    plan = get_reseller_plan(plan_code)
    if plan is None:
        raise ResellerError("plan_desconocido", "Plan mayorista desconocido.")

    clean = str(name or "").strip()
    if not clean:
        raise ResellerError("nombre_requerido", "El nombre del revendedor es obligatorio.")

    from sqlalchemy import select

    if session.execute(select(ApiClient).where(ApiClient.name == clean)).scalar_one_or_none():
        raise ResellerError(
            "nombre_ya_usado", "Ya existe un cliente con ese nombre.", status_code=409
        )

    full_key, prefix, key_hash = generate_api_key(RESELLER_KEY_PREFIX)
    session.add(
        ApiClient(
            name=clean,
            role=Role.OPERATOR.value,
            key_prefix=prefix,
            key_hash=key_hash,
            plan_tier=plan.code,
            daily_limit=plan.requests_per_day,
            license_status="active",
        )
    )
    session.commit()
    return full_key, plan


def license_payload(client) -> dict:
    """Vista publica de una licencia mayorista, sin hash ni secreto.

    ``key_issued_at`` distingue una licencia aprovisionada de una que ya tiene
    una clave visible para su titular. No se inventa un estado "activo" solo
    porque exista la fila: la vigencia la decide :mod:`app.licenses`.
    """
    from .licenses import license_view

    view = license_view(client).to_dict()
    plan = get_reseller_plan(client.plan_tier)
    key_active = bool(
        client.active and client.revoked_at is None and client.key_issued_at is not None
    )
    status = str(view.get("status", "active"))
    if status == "active" and not key_active:
        api_status = "sin_clave"
    else:
        api_status = status
    return {
        **view,
        "license_id": int(client.id),
        "plan": plan.to_dict() if plan else None,
        "key_active": key_active,
        "key_prefix": client.key_prefix if key_active else "",
        "key_issued_at": client.key_issued_at.isoformat() if client.key_issued_at else None,
        "last_used_at": client.last_used_at.isoformat() if client.last_used_at else None,
        "api_status": api_status,
    }


def issue_key_for_license(session, client, *, name: str) -> tuple[str, dict]:
    """Emite (o rota) la clave visible de una licencia mayorista.

    La clave anterior deja de autenticar en el acto. Se devuelve en claro una
    sola vez; la fila conserva solo el hash. La licencia debe seguir vigente:
    una licencia revocada no puede recuperar acceso por esta via.
    """
    from .licenses import LicenseError, check_license
    from .security import generate_api_key

    try:
        check_license(client)
    except LicenseError as exc:
        raise ResellerError(exc.code, exc.message, status_code=409) from exc
    if not client.active or client.revoked_at is not None:
        raise ResellerError("licencia_inactiva", "La licencia no esta activa.", status_code=409)
    clean = str(name or "").strip()
    if not clean:
        raise ResellerError("nombre_requerido", "El nombre de la clave es obligatorio.")
    if len(clean) > 64:
        raise ResellerError("nombre_largo", "El nombre no puede pasar de 64 caracteres.")

    full_key, prefix, key_hash = generate_api_key(RESELLER_KEY_PREFIX)
    client.name = f"reseller-{client.owner_user_id or client.id}-{clean[:40]}"
    client.key_prefix = prefix
    client.key_hash = key_hash
    client.key_issued_at = dt.datetime.now(dt.timezone.utc)
    session.commit()
    session.refresh(client)
    return full_key, license_payload(client)


def revoke_key_for_license(session, client) -> dict:
    """Revoca la licencia y su clave activa. No borra historial ni pedidos."""
    client.active = False
    client.revoked_at = dt.datetime.now(dt.timezone.utc)
    client.license_status = "revoked"
    session.commit()
    session.refresh(client)
    return license_payload(client)


def assign_license_to_user(
    session, *, user_id: int, plan_code: str, days: int = 365
) -> dict:
    """Aprovisiona una licencia mayorista a una cuenta web (accion admin).

    No activa ningun cobro: el operador concede la licencia de forma explicita.
    Si la cuenta ya tenia una licencia, se actualiza y se invalida su clave
    anterior; el titular debera emitir una nueva desde el portal.
    """
    from sqlalchemy import select

    from .db import ApiClient, User
    from .licenses import annual_expiry
    from .security import generate_api_key

    plan = get_reseller_plan(plan_code)
    if plan is None:
        raise ResellerError("plan_desconocido", "Plan mayorista desconocido.")
    user = session.get(User, int(user_id))
    if user is None:
        raise ResellerError("usuario_no_existe", "La cuenta no existe.", status_code=404)
    if days < 1 or days > 3650:
        raise ResellerError("dias_invalidos", "Los dias deben estar entre 1 y 3650.")

    client = session.execute(
        select(ApiClient).where(ApiClient.owner_user_id == user.id)
    ).scalar_one_or_none()
    if client is None:
        base_name = f"reseller-user-{user.id}"
        name = base_name
        suffix = 1
        while session.execute(
            select(ApiClient).where(ApiClient.name == name)
        ).scalar_one_or_none():
            suffix += 1
            name = f"{base_name}-{suffix}"
        client = ApiClient(name=name, role="operator", owner_user_id=user.id)
        session.add(client)

    _full_key, prefix, key_hash = generate_api_key(RESELLER_KEY_PREFIX)
    client.key_prefix = prefix
    client.key_hash = key_hash
    client.key_issued_at = None
    client.plan_tier = plan.code
    client.daily_limit = plan.requests_per_day
    client.license_status = "active"
    client.active = True
    client.revoked_at = None
    client.expires_at = annual_expiry(
        dt.datetime.now(dt.timezone.utc), days=int(days)
    )
    client.likes_reserved_today = 0
    client.quota_day = ""
    session.commit()
    session.refresh(client)
    return license_payload(client)


__all__ = [
    "RESELLER_KEY_PREFIX",
    "RESELLER_PLANS",
    "ResellerError",
    "ResellerPlan",
    "assign_license_to_user",
    "get_reseller_plan",
    "issue_key_for_license",
    "issue_reseller_key",
    "license_payload",
    "reseller_plan_for_requests",
    "revoke_key_for_license",
]
