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


__all__ = [
    "RESELLER_KEY_PREFIX",
    "RESELLER_PLANS",
    "ResellerError",
    "ResellerPlan",
    "get_reseller_plan",
    "issue_reseller_key",
    "reseller_plan_for_requests",
]
