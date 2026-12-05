"""GRIID.online — planes comerciales y activacion del cobro (M75).

Fuente unica de verdad de las membresias VIP. La pagina ``/planes`` y cualquier
futuro endpoint comercial leen de aqui, de modo que un precio o un limite nunca
puede divergir entre el backend y la interfaz.

Regla de cobro (fail-closed)
----------------------------
El boton "Elegir plan" solo enlaza a la pasarela cuando se cumplen **dos**
condiciones a la vez:

1. ``LIKES999_PAYMENTS_ENABLED=true`` y ``LIKES999_PAYPAL_BASE_URL`` configurado;
2. existe un proveedor de entrega **autorizado** (``has_authorized_provider``).

Mientras falte cualquiera de las dos, el boton queda inerte y la pagina lo dice.
Cobrar una suscripcion que el sistema no puede entregar —el despacho real esta
desactivado por diseno— seria un problema de proteccion al consumidor, no una
funcion pendiente.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import settings


@dataclass(frozen=True)
class Plan:
    """Una membresia VIP. ``None`` en un limite significa "ilimitado"."""

    code: str
    name: str
    price_usd: int
    likes_per_day: int
    uid_queries_per_day: int | None
    history: str
    support: str
    recommended: bool = False
    #: Etiqueta corta que resume el plan en una linea, para la rejilla de tres
    #: columnas de ``/planes``. Vive aqui, con el resto del plan, para que la
    #: vista no tenga que mantener su propio diccionario de textos.
    tagline: str = ""
    #: ``measured``: el tope se cuenta sobre entregas verificadas, no prometidas.
    delivery_basis: str = "measured"
    #: Posicion en la cola cuando hay mas demanda que capacidad (menor = antes).
    queue_priority: int = 0
    #: Panel de analitica del cliente.
    analytics: bool = False

    @property
    def daily_cap(self) -> int:
        """Tope diario de likes del plan (alias explicito de ``likes_per_day``)."""
        return self.likes_per_day

    @property
    def uid_queries_label(self) -> str:
        return (
            "Ilimitadas"
            if self.uid_queries_per_day is None
            else str(self.uid_queries_per_day)
        )

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "price_usd": self.price_usd,
            "likes_per_day": self.likes_per_day,
            "daily_cap": self.daily_cap,
            "delivery_basis": self.delivery_basis,
            "queue_priority": self.queue_priority,
            "analytics": self.analytics,
            "uid_queries_per_day": self.uid_queries_per_day,
            "uid_queries_label": self.uid_queries_label,
            "history": self.history,
            "support": self.support,
            "recommended": self.recommended,
            "tagline": self.tagline,
        }


#: Planes oficiales. El tope diario de likes es un limite de seguridad del
#: servidor y de proteccion de la cuenta, no una promesa de entrega: la entrega
#: real sigue dependiendo de un proveedor autorizado.
PLANS: tuple[Plan, ...] = (
    Plan(
        code="starter",
        name="Starter",
        price_usd=4,
        likes_per_day=1500,
        queue_priority=0,
        uid_queries_per_day=10,
        history="Historial basico",
        support="Soporte estandar",
        tagline="Ideal para empezar",
    ),
    Plan(
        code="pro",
        name="Pro",
        price_usd=8,
        likes_per_day=3500,
        queue_priority=1,
        uid_queries_per_day=None,
        history="Historial completo",
        support="Soporte prioritario",
        recommended=True,
        tagline="El equilibrio perfecto",
    ),
    Plan(
        code="elite",
        name="Elite",
        price_usd=15,
        likes_per_day=6000,
        queue_priority=2,
        analytics=True,
        uid_queries_per_day=None,
        history="Historial avanzado",
        support="Soporte 24/7",
        tagline="Maximo rendimiento",
    ),
)

_BY_CODE = {plan.code: plan for plan in PLANS}


def get_plan(code: str) -> Plan | None:
    """Devuelve el plan por codigo (sin distinguir mayusculas), o ``None``."""
    return _BY_CODE.get(str(code or "").strip().lower())


def daily_limit_for_plan(code: str) -> int | None:
    """Cuota diaria de likes del plan, o ``None`` si el codigo no existe.

    Es el puente entre la membresia que se muestra en ``/planes`` y el
    ``daily_limit`` que se graba en la licencia del cliente. Un solo mapa, de
    modo que el limite que promete la pagina y el que aplica el servidor no
    pueden divergir. Un plan desconocido devuelve ``None`` en vez de un valor
    por defecto: adjudicar una cuota a un codigo que no existe seria inventarla.
    """
    plan = get_plan(code)
    return None if plan is None else plan.likes_per_day


def plan_for_daily_limit(limit: int) -> Plan | None:
    """Plan cuyo tope diario coincide exactamente con ``limit``, o ``None``.

    Se usa para etiquetar una licencia con el plan que le corresponde. Si el
    limite no coincide con ningun plan oficial, devuelve ``None``: una licencia
    a medida no debe presentarse como Starter, Pro o Elite.
    """
    for plan in PLANS:
        if plan.likes_per_day == int(limit):
            return plan
    return None


def provider_authorized() -> bool:
    """True solo si existe un contrato de proveedor registrado y vigente.

    El flag ``authorized`` de un adaptador no cuenta: la autorizacion es un
    registro (``provider_registration``) con referencia de contrato, evidencia
    y canario verde de menos de 24 h. Fail-closed por defecto.
    """
    from .provider_authorization import any_valid

    ok, _ = any_valid()
    return ok


def checkout_enabled() -> bool:
    """Cobro activo solo con la configuracion completa **y** entrega real posible."""
    return (
        bool(settings.payments_enabled and settings.payments_paypal_base_url)
        and provider_authorized()
    )


def checkout_url(code: str) -> str:
    """URL de cobro de un plan, o ``''`` si el cobro no esta habilitado.

    Nunca construye un enlace a partir de un codigo desconocido: un plan que no
    existe no puede generar un boton de pago.
    """
    plan = get_plan(code)
    if plan is None or not checkout_enabled():
        return ""
    return f"{settings.payments_paypal_base_url.rstrip('/')}/{plan.code}"


def sandbox_configured() -> bool:
    """True si hay credenciales de PayPal Sandbox en el entorno.

    Es un diagnostico, **no** un interruptor: tener credenciales no habilita el
    cobro (eso lo decide :func:`checkout_enabled`, que ademas exige un proveedor
    autorizado). Sirve para que la interfaz diga la verdad sobre su estado.
    """
    return bool(
        settings.payments_paypal_client_id
        and settings.payments_paypal_client_secret
    )


def payment_mode() -> str:
    """Estado del cobro, en una palabra, para mostrarlo sin ambiguedad.

    ``live``  — cobro real habilitado (pasarela + proveedor autorizado).
    ``sandbox`` — hay credenciales de PayPal Sandbox, pero la entrega no esta
                  autorizada: se puede ensayar, nunca cobrar de verdad.
    ``off``   — sin pasarela ni credenciales: el cobro esta cerrado.
    """
    if checkout_enabled():
        return "live"
    if sandbox_configured():
        return "sandbox"
    return "off"


__all__ = [
    "Plan",
    "PLANS",
    "get_plan",
    "daily_limit_for_plan",
    "plan_for_daily_limit",
    "checkout_enabled",
    "checkout_url",
    "provider_authorized",
    "sandbox_configured",
    "payment_mode",
]
