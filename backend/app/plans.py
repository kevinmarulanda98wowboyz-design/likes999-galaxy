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

from dataclasses import dataclass, replace

from .config import settings


@dataclass(frozen=True)
class Plan:
    """Una membresia VIP. ``None`` en un limite significa "ilimitado"."""

    code: str
    name: str
    price_usd: float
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
    #: Cupo comercial publicado en la tienda. Se mantiene separado del tope
    #: operativo (``likes_per_day``) para no prometer capacidad que el pool aun
    #: no puede entregar; la tienda sigue desactivada hasta que haya entrega.
    published_likes: int = 0

    @property
    def daily_cap(self) -> int:
        """Tope diario de likes del plan (alias explicito de ``likes_per_day``)."""
        return self.likes_per_day

    @property
    def display_likes(self) -> int:
        """Cupo que ve el cliente: el publicado si existe, si no el operativo."""
        return self.published_likes or self.likes_per_day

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
            "likes_per_day": self.display_likes,
            "published_likes": self.display_likes,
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


#: Reparto del techo real entre los tres planes: 30 % / 30 % / 40 %.
#: La suma de los topes es **exactamente** ``techo_real``; con un techo menor
#: de 100 el reparto escala proporcional y ningun plan promete mas que el techo.
CAP_SHARES: tuple[int, int, int] = (30, 30, 40)

#: Forma de los planes (precio, consultas UID, textos, prioridad). El tope
#: diario **no** vive aqui: se calcula sobre el pool real en ``current_plans``.
_BASE_PLANS: tuple[Plan, ...] = (
    Plan(
        code="starter",
        name="Starter",
        price_usd=3.99,
        likes_per_day=0,
        published_likes=600,
        queue_priority=0,
        uid_queries_per_day=10,
        history="Historial basico",
        support="Soporte estandar",
        tagline="Ideal para empezar",
    ),
    Plan(
        code="pro",
        name="Pro",
        price_usd=5.99,
        likes_per_day=0,
        published_likes=1000,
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
        price_usd=7.99,
        likes_per_day=0,
        published_likes=2000,
        queue_priority=2,
        analytics=True,
        uid_queries_per_day=None,
        history="Historial avanzado",
        support="Soporte 24/7",
        tagline="Maximo rendimiento",
    ),
)


def split_caps(techo: int) -> tuple[int, int, int]:
    """Reparte ``techo`` en 30/30/40 con suma exacta y sin negativos.

    El resto de la division entera se asigna al ultimo plan, de modo que
    ``sum(split_caps(t)) == t`` para cualquier entero ``t >= 0``.
    """
    techo = max(0, int(techo))
    total = sum(CAP_SHARES)
    caps = [techo * share // total for share in CAP_SHARES]
    caps[-1] += techo - sum(caps)
    return (caps[0], caps[1], caps[2])


def techo_real() -> int:
    """Guests reclamables ahora mismo (0 sin pool)."""
    from .guests.pool import pool_health

    return int(pool_health().techo_real)


def techo_dia() -> int:
    """Capacidad diaria publicada: reclamables x 4 (cooldown de 6 h, T-13)."""
    from .guests.pool import pool_health

    return int(pool_health().techo_dia)


def capacity_in_calibration() -> bool:
    """Sin guests reclamables no se publica "0 likes/dia": se calibra."""
    return techo_dia() <= 0


def current_plans(techo: int | None = None) -> tuple[Plan, ...]:
    """Planes con el tope diario calculado sobre la capacidad del pool.

    ``techo=None`` lee ``pool_health().techo_dia``. Un techo de 0 produce
    planes de 0 likes/dia: no se promete capacidad que no existe.
    """
    caps = split_caps(techo_dia() if techo is None else techo)
    return tuple(
        replace(plan, likes_per_day=cap) for plan, cap in zip(_BASE_PLANS, caps)
    )


def get_plan(code: str) -> Plan | None:
    """Devuelve el plan vigente por codigo (sin distinguir mayusculas)."""
    wanted = str(code or "").strip().lower()
    for plan in current_plans():
        if plan.code == wanted:
            return plan
    return None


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

    Si dos planes comparten tope (pasa con techos muy bajos, p. ej. 0), no hay
    una etiqueta honesta y se devuelve ``None``.
    """
    matches = [p for p in current_plans() if p.likes_per_day == int(limit)]
    return matches[0] if len(matches) == 1 else None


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
    """Cobro activo solo con configuracion, contrato **y** canario verde.

    Un canario rojo (el contador no subio tras un like de prueba) apaga el cobro
    aunque exista un contrato: cobrar sin evidencia de entrega es un problema de
    proteccion al consumidor, no una funcion pendiente.
    """
    if not (settings.payments_enabled and settings.payments_paypal_base_url):
        return False
    if not provider_authorized():
        return False
    from .guests.canary import canary_green

    return canary_green()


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
    "CAP_SHARES",
    "current_plans",
    "split_caps",
    "capacity_in_calibration",
    "techo_dia",
    "techo_real",
    "get_plan",
    "daily_limit_for_plan",
    "plan_for_daily_limit",
    "checkout_enabled",
    "checkout_url",
    "provider_authorized",
    "sandbox_configured",
    "payment_mode",
]


def __getattr__(name: str):
    """Compatibilidad: ``plans.PLANS`` devuelve los planes vigentes.

    Los modulos de la app usan :func:`current_plans` para recalcular en cada
    render; este gancho solo evita romper importaciones antiguas.
    """
    if name == "PLANS":
        return current_plans()
    raise AttributeError(name)
