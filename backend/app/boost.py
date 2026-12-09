"""«Potenciar cuenta»: estado y envío de likes con créditos reales.

This is a presentation layer over machinery that already exists:

* the charge, the daily cap and the cooldown live in :mod:`app.credits`;
* the request lifecycle, deduplication and provider dispatch live in
  :func:`app.public_portal.submit_request`;
* the history rows come from :mod:`app.history`.

Nothing here creates a second balance, a second ledger or a second request
table. The module only reads those sources and reports them honestly: a
``simulated`` send is never presented as delivered, and a provider
acknowledgement is never a confirmation.

``detected_region`` is the single UID → region helper. ``app.main`` delegates to
it so the HTML console and the React app cannot disagree about a UID.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from . import credits
from . import history as history_mod
from .config import settings
from .db import User
from .providers.profile import ResolutionStatus
from .validation import ValidationError, normalize_region, normalize_uid

#: Extra rows kept for the compact history list on the page.
HISTORY_LIMIT = 8


def detected_region(uid: object) -> str:
    """Region the resolver is sure about, or ``""`` when it is not.

    Only ``RESUELTA`` yields a code. Ambiguity, an unknown UID or a resolver
    failure all return ``""``: the request is then stored as "not declared",
    exactly like the public lookup, where a region is never guessed.
    """
    from .providers import active_resolver

    try:
        norm = normalize_uid(uid)
    except ValidationError:
        return ""
    try:
        result = active_resolver().resolve(norm)
    except Exception:
        # A detection source being down must not break the send: it continues
        # without a region, which is a valid state.
        return ""
    if result.status is ResolutionStatus.RESUELTA and result.region:
        try:
            return normalize_region(result.region)
        except ValidationError:
            return ""
    return ""


def pool_ready(*, for_payment: bool = True) -> tuple[bool, str]:
    """Whether the measurement pool could dispatch right now (fail-closed).

    Es la puerta de *entrega* del modo MEDICION: endpoints capturados, pool con
    guests reclamables y canario verde. El contrato registrado
    (``provider_authorization``) es otra puerta distinta: la del cobro.

    T-57: ``for_payment`` (por defecto) exige ademas que la forma de los
    endpoints se haya verificado con una llamada real. ``for_payment=False``
    responde a la pregunta "se puede hacer una prueba?", que es mas laxa.
    """
    try:
        from .guests.adapter import dispatch_enabled
        from .guests.provider import GuestPoolProvider

        if not dispatch_enabled():
            return (False, "despacho_deshabilitado")
        provider = GuestPoolProvider()
        if for_payment:
            return provider.payment_allowed()
        return provider.gate()
    except Exception as exc:
        return (False, f"sin_pool:{type(exc).__name__}")


#: Motivo de la puerta -> frase que el usuario puede entender. Un codigo nuevo
#: cae en un texto generico: nunca se presenta como si la entrega existiera.
_REASON_TEXT: dict[str, str] = {
    "despacho_deshabilitado": "el despacho esta apagado en este servidor",
    "sin_clave_de_pool": "falta la clave del pool de invitados",
    "sin_guests": "el pool no tiene cuentas disponibles ahora mismo",
    "canario_rojo": "la prueba de entrega (canario) no esta en verde",
    "cortacircuitos": "el pool se detuvo tras varios fallos seguidos",
    "pool_bajo": "quedan muy pocas cuentas libres para aceptar pedidos",
}


def delivery_reason_text(reason: object) -> str:
    """Frase legible del motivo de la puerta de entrega.

    ``endpoint_pendiente:like,refresh`` se traduce nombrando lo que falta; el
    resto sale del diccionario. Un codigo desconocido no se disfraza: se dice
    que la configuracion esta incompleta.
    """
    text = str(reason or "").strip()
    if text.startswith("endpoint_pendiente:"):
        missing = ", ".join(p for p in text.split(":", 1)[1].split(",") if p)
        return f"faltan endpoints por capturar ({missing})"
    if text.startswith("sin_pool:"):
        return "el pool de medicion no esta configurado"
    if text.startswith("endpoint_no_verificado:"):
        missing = ", ".join(p for p in text.split(":", 1)[1].split(",") if p)
        return (
            "los endpoints se tomaron de repos y aun no se han verificado "
            f"con una llamada real ({missing})"
        )
    return _REASON_TEXT.get(text, "la configuracion de entrega esta incompleta")


def _endpoints_summary() -> dict:
    """Procedencia de cada endpoint, sin tokens (T-57). Un fallo no rompe la UI."""
    try:
        from .guests import garena

        status = garena.endpoints_status()
    except Exception:
        return {}
    return {
        name: {
            "procedencia": str(row.get("procedencia") or "desconocida"),
            "verificado": bool(row.get("verificado")),
            "verificado_en": str(row.get("verificado_en") or ""),
        }
        for name, row in status.items()
    }


def _procedencia_warning(endpoints: dict) -> str:
    """Aviso visible cuando el cobro depende de endpoints sin verificar."""
    pending = [
        name
        for name in ("refresh", "like")
        if (endpoints.get(name) or {}).get("procedencia") == "repos"
        and not (endpoints.get(name) or {}).get("verificado")
    ]
    if not pending:
        return ""
    return (
        "Endpoints tomados de repos de referencia sin verificar ("
        + ", ".join(pending)
        + "): permiten una prueba, no un cobro, hasta que una llamada real los "
        "confirme."
    )


def provider_state() -> dict:
    """What the dispatch gate is configured to do, in plain terms.

    ``real_delivery`` requires the global dry run off **and** a gate that would
    actually let dispatch (``dispatch_allowed``): a name in the settings is not
    authorization. ``delivery_ready`` is the stricter flag the UI uses to enable
    the button: since T-18 nothing is charged when the pool cannot deliver, so
    the button must not invite a payment that will be refused.

    T-57 separa dos preguntas que antes eran una: ``delivery_ready`` (¿se puede
    cobrar?) y ``test_dispatch_ready`` (¿se puede probar?). Un endpoint copiado
    de repos responde que si a la segunda y que no a la primera.
    """
    from . import public_portal

    name = str(settings.active_provider or "")
    dry = bool(settings.dry_run)
    authorized = public_portal.has_authorized_provider()
    pool_ok, pool_reason = pool_ready()
    # T-57: la prueba solo se consulta cuando el cobro se cerro por procedencia;
    # para cualquier otro motivo la respuesta es la misma y no hace falta.
    if pool_ok:
        test_ok, test_reason = True, ""
    elif str(pool_reason or "").startswith("endpoint_no_verificado"):
        test_ok, test_reason = pool_ready(for_payment=False)
    else:
        test_ok, test_reason = False, str(pool_reason or "")
    endpoints = _endpoints_summary()
    real = (not dry) and (authorized or pool_ok)
    ready = (not dry) and pool_ok

    if ready:
        note = (
            "Entrega real medida: el pool de medicion despacha y el contador "
            "del perfil se lee antes y despues. Solo se marca confirmada si "
            "sube; si no sube, se devuelven los creditos."
        )
        reason = ""
        delivery_note = ""
    elif dry:
        reason = "dry_run"
        note = "Modo simulado: no se envia nada a Free Fire y no se cobra nada."
        delivery_note = "Entrega no disponible: el servidor esta en modo simulado."
    elif authorized:
        # Hay contrato (camino del dinero), pero nada despacha todavia: el pool
        # es el unico que entrega, asi que el boton sigue cerrado.
        reason = str(pool_reason or "sin_pool")
        note = (
            "Proveedor autorizado. La entrega solo se marca confirmada cuando "
            "el contador medido sube; el pool de medicion aun no puede entregar."
        )
        delivery_note = f"Entrega no disponible: {delivery_reason_text(reason)}."
    else:
        reason = str(pool_reason or "sin_pool")
        if test_ok and reason.startswith("endpoint_no_verificado"):
            note = (
                "Endpoints sin verificar: el despacho de prueba esta disponible, "
                "pero no se cobra nada hasta que una llamada real los confirme."
            )
            delivery_note = f"Cobro cerrado: {delivery_reason_text(reason)}."
        else:
            note = (
                "No hay proveedor autorizado ni pool operativo: la solicitud se "
                "rechaza sin cobrar creditos."
            )
            delivery_note = f"Entrega no disponible: {delivery_reason_text(reason)}."
    return {
        "name": name or "ninguno",
        "dry_run": dry,
        "real_delivery": real,
        "delivery_ready": ready,
        "delivery_reason": reason,
        "delivery_note": delivery_note,
        "note": note,
        # T-57: la prueba tecnica y el cobro son puertas distintas.
        "test_dispatch_ready": test_ok,
        "test_dispatch_reason": "" if test_ok else str(test_reason or ""),
        "endpoints": endpoints,
        "procedencia_warning": _procedencia_warning(endpoints),
    }


def pool_agotamiento(uid: object) -> dict:
    """Capacidad del pool para un UID, en hechos medidos (T-30).

    Solo lectura. Sin pool, o con un pool sin región conocida, devuelve ceros y
    una frase que lo dice: la capacidad no se estima ni se rellena con un
    número plausible.
    """
    target = str(uid or "").strip()
    size = int(settings.send_likes)
    try:
        from .guests.pool import agotamiento

        return agotamiento(target, n=size)
    except Exception:
        return {
            "target_uid": target,
            "likes_por_pedido": size,
            "regiones": {},
            "pedidos_totales": 0,
            "frase": "No se pudo leer el pool: la capacidad no se inventa.",
        }


def autonomia(uid: object) -> dict:
    """Dias que aguanta el pool al ritmo de un pedido diario (T-36).

    Solo lectura. El volumen es el tamaño del pedido configurado. Sin pool no
    se estima: ``0`` dias y estado ``sin_pool``.
    """
    size = int(settings.send_likes)
    try:
        from .guests.pool import autonomia as _autonomia

        return _autonomia(size)
    except Exception:
        return {
            "volumen_diario": size,
            "regiones": {},
            "dias": 0,
            "estado": "sin_datos",
            "frase": "No se pudo leer el pool: la autonomia no se inventa.",
        }


def _delivery_chain() -> list[dict]:
    """T-49: capas de entrega y cuota restante. Un fallo no tumba la pantalla."""
    try:
        from .guests import chain

        return chain.layers()
    except Exception:
        return []


def state(session: Session, user: User) -> dict:
    """Everything the page needs, read from the canonical sources."""
    can, reason, remaining = credits.can_send(user)
    uid = str(user.game_uid or "")
    return {
        "balance": int(user.credits_balance or 0),
        "uid": uid,
        "region": detected_region(uid) if uid else "",
        "policy": {
            "cost": int(settings.send_cost_credits),
            "likes": int(settings.send_likes),
            "cooldown_seconds": int(settings.send_cooldown_seconds),
            "max_per_day": int(settings.max_sends_per_day),
            "currency": "creditos GRIID",
        },
        "sends_today": credits.sends_used_today(user),
        "cooldown_remaining": remaining,
        "can_send": can,
        "reason": reason,
        "provider": {**provider_state(), "chain": _delivery_chain()},
        "pool_agotamiento": pool_agotamiento(uid),
        "autonomia": autonomia(uid),
        "history": history_mod.for_user(session, user, limit=HISTORY_LIMIT),
    }


def send(
    session: Session,
    user: User,
    *,
    uid: object = "",
    idempotency_key: str = "",
) -> dict:
    """Charge and register one request, reusing :func:`app.credits.send_likes`.

    The region is detected here so the stored request carries the same value
    the console would store. A ``CreditError`` propagates unchanged: the
    caller maps its ``status_code`` and ``code`` to the API response.
    """
    target = str(uid or "").strip() or str(user.game_uid or "")
    region = detected_region(target)
    return credits.send_likes(
        session,
        user,
        uid=target,
        region=region,
        idempotency_key=idempotency_key,
        require_delivery=True,
    )


__all__ = [
    "HISTORY_LIMIT",
    "autonomia",
    "delivery_reason_text",
    "detected_region",
    "pool_agotamiento",
    "pool_ready",
    "provider_state",
    "send",
    "state",
]
