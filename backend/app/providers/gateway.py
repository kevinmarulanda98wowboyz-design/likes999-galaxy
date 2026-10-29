"""Provider gateway: capability checks, error classification and retry policy.

The gateway is the *policy* layer between the request pipeline and a provider
adapter. It answers questions the pipeline must not guess at:

* May this provider be asked to do X at all?
* Is the cost known before we spend anything?
* Is this error safe to retry, or could a retry duplicate a side effect?

Design rules
------------
* **Fail closed.** Every "unknown" answers *no*. An unknown region, an
  unpublished price, a missing capability and an undeclared authorization all
  resolve to refusal.
* **Never retry an uncertain result.** A timeout after a dispatch may or may
  not have taken effect. Retrying could double-charge, so the gateway forbids
  it and demands a read-only status check first.
* **Never turn unknown into success.** An ambiguous outcome stays
  :class:`ErrorClass.INCIERTO` and can never be mapped to a confirmed state.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .capabilities import Capability, CostEstimate, Package, ProviderCapabilities


class ErrorClass(str, Enum):
    """How a failure should be treated.

    The distinction that matters is between an error that is *known* to have
    had no effect (safe to retry) and one that is *uncertain* (never retried
    automatically).
    """

    #: Transient and provably side-effect-free (e.g. request never sent).
    TRANSITORIO_SEGURO = "transitorio_seguro"
    #: Transient but the side effect may already have happened. Do not retry.
    INCIERTO = "incierto"
    #: Permanent for this request; retrying cannot help.
    PERMANENTE = "permanente"
    #: Our own validation refused it before any network call.
    VALIDACION = "validacion"


#: Mapping from the error codes adapters use to a retry classification.
#: Codes not listed here are treated as PERMANENTE, the safe default: an
#: unrecognised failure is not assumed to be harmless.
_ERROR_CLASSES: dict[str, ErrorClass] = {
    # Provably nothing happened: the request was rejected before acting.
    "cuota_excedida": ErrorClass.TRANSITORIO_SEGURO,
    "limite_uso": ErrorClass.TRANSITORIO_SEGURO,
    "cola_llena": ErrorClass.TRANSITORIO_SEGURO,
    "no_autorizado": ErrorClass.PERMANENTE,
    "clave_invalida": ErrorClass.PERMANENTE,
    "uid_invalido": ErrorClass.PERMANENTE,
    "region_no_soportada": ErrorClass.PERMANENTE,
    "pack_not_exist": ErrorClass.PERMANENTE,
    "proveedor_no_configurado": ErrorClass.PERMANENTE,
    "proveedor_no_autorizado": ErrorClass.PERMANENTE,
    # No output mechanism is configured: nothing left the process, so this is a
    # confirmed non-delivery, not an uncertain one.
    "salida_no_configurada": ErrorClass.PERMANENTE,
    # The dangerous ones: the operation may or may not have taken effect.
    "timeout": ErrorClass.INCIERTO,
    "respuesta_no_interpretable": ErrorClass.INCIERTO,
    "proveedor_error": ErrorClass.INCIERTO,
    "servicio_no_disponible": ErrorClass.INCIERTO,
    "conexion_interrumpida": ErrorClass.INCIERTO,
}


def classify_error(code: str, http_status: int | None = None) -> ErrorClass:
    """Classify a provider error code, defaulting to the safe option.

    An unknown code is ``PERMANENTE`` rather than ``TRANSITORIO_SEGURO``: we
    must not assume an unfamiliar failure was harmless.

    ``429`` is special-cased as safe because a rate limiter refuses the
    operation outright; nothing was dispatched.
    """
    if code in _ERROR_CLASSES:
        return _ERROR_CLASSES[code]
    if http_status == 429:
        return ErrorClass.TRANSITORIO_SEGURO
    if http_status is not None and 500 <= http_status < 600:
        # A 5xx may have been produced after the side effect was applied.
        return ErrorClass.INCIERTO
    return ErrorClass.PERMANENTE


@dataclass(frozen=True)
class GatewayDecision:
    """The gateway's verdict on one proposed action."""

    allowed: bool
    code: str = ""
    reason: str = ""
    #: When a status check is required before retrying, this names the
    #: read-only operation to use. Empty means no such path exists.
    requires_status_check: bool = False

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "code": self.code,
            "reason": self.reason,
            "requires_status_check": self.requires_status_check,
        }


_ALLOWED = GatewayDecision(allowed=True)


def check_capability(
    caps: ProviderCapabilities, capability: Capability, *, what: str = ""
) -> GatewayDecision:
    """Refuse unless the provider *explicitly* declares ``capability``."""
    if caps.supports(capability):
        return _ALLOWED
    label = what or capability.value
    return GatewayDecision(
        allowed=False,
        code="capacidad_no_declarada",
        reason=(
            f"El proveedor no declara la capacidad '{label}'. No se asume "
            "compatible por defecto."
        ),
    )


def check_region(caps: ProviderCapabilities, region: str) -> GatewayDecision:
    """Refuse unless the region is explicitly declared by the provider."""
    if caps.supports_region(region):
        return _ALLOWED
    declared = caps.normalized_regions()
    if not declared:
        return GatewayDecision(
            allowed=False,
            code="region_no_declarada",
            reason=(
                "El proveedor no declara ninguna region soportada; no se puede "
                "asumir que atienda esta."
            ),
        )
    return GatewayDecision(
        allowed=False,
        code="region_no_soportada",
        reason=(
            f"El proveedor no declara la region '{region}'. Declara: "
            f"{', '.join(declared)}."
        ),
    )


def estimate_cost(
    caps: ProviderCapabilities, amount: int, *, package_code: str = ""
) -> CostEstimate:
    """Estimate the cost of ``amount`` likes, or report that it is unknown.

    Returns ``known=False`` when the provider publishes no price. The caller
    must treat that as a refusal, not as "free".
    """
    if not caps.supports(Capability.COST_ESTIMATE):
        return CostEstimate(
            amount=amount,
            known=False,
            detail="El proveedor no declara la capacidad de estimar coste.",
        )

    pkg = _select_package(caps, amount, package_code)
    if pkg is None:
        return CostEstimate(
            amount=amount,
            known=False,
            detail="No hay un paquete declarado que cubra la cantidad solicitada.",
        )
    if not pkg.price_known:
        return CostEstimate(
            amount=amount,
            known=False,
            package_code=pkg.code,
            detail=(
                f"El paquete '{pkg.code}' no publica precio. No se puede "
                "presentar un coste antes de ejecutar."
            ),
        )
    return CostEstimate(
        amount=pkg.likes,
        price_minor=pkg.price_minor,
        currency=pkg.currency,
        known=True,
        package_code=pkg.code,
        detail=f"Paquete '{pkg.code}': {pkg.likes} likes.",
    )


def _select_package(
    caps: ProviderCapabilities, amount: int, package_code: str
) -> Package | None:
    if package_code:
        return caps.package(package_code)
    if not caps.packages:
        return None
    # Smallest package that covers the request; otherwise the largest declared.
    covering = [p for p in caps.packages if p.likes >= amount]
    if covering:
        return min(covering, key=lambda p: p.likes)
    return max(caps.packages, key=lambda p: p.likes)


def check_retry(
    caps: ProviderCapabilities,
    error_class: ErrorClass,
    *,
    attempts: int = 0,
    max_attempts: int = 1,
) -> GatewayDecision:
    """Decide whether a retry is safe.

    Only ``TRANSITORIO_SEGURO`` errors may be retried, and only when the
    provider declares :attr:`Capability.IDEMPOTENCY` or the operation is known
    to have had no effect. An ``INCIERTO`` error is **never** auto-retried: a
    status check must come first.
    """
    if error_class is ErrorClass.INCIERTO:
        return GatewayDecision(
            allowed=False,
            code="reintento_inseguro",
            reason=(
                "El resultado es incierto: la operacion puede haberse aplicado. "
                "No se reintenta automaticamente para no duplicar el envio."
            ),
            requires_status_check=True,
        )
    if error_class is ErrorClass.PERMANENTE:
        return GatewayDecision(
            allowed=False,
            code="reintento_inutil",
            reason="El error es permanente; reintentar no cambiaria el resultado.",
        )
    if error_class is ErrorClass.VALIDACION:
        return GatewayDecision(
            allowed=False,
            code="reintento_invalido",
            reason="La solicitud no supero la validacion; no se reintenta.",
        )
    if attempts >= max_attempts:
        return GatewayDecision(
            allowed=False,
            code="reintentos_agotados",
            reason=f"Se alcanzo el maximo de {max_attempts} intentos.",
        )
    if not caps.supports(Capability.IDEMPOTENCY):
        return GatewayDecision(
            allowed=False,
            code="sin_idempotencia",
            reason=(
                "El proveedor no declara idempotencia; un reintento podria "
                "duplicar la operacion."
            ),
            requires_status_check=True,
        )
    return _ALLOWED


def check_status_query(caps: ProviderCapabilities) -> GatewayDecision:
    """Whether a read-only status check is available before any retry."""
    return check_capability(
        caps, Capability.STATUS_QUERY, what="consulta de estado de solo lectura"
    )


def can_confirm(caps: ProviderCapabilities) -> GatewayDecision:
    """Whether this provider can ever produce a *confirmed* result.

    Confirmation needs a counter reading that is independent of the dispatch
    path. Without :attr:`Capability.INDEPENDENT_VERIFICATION` the best possible
    outcome is ``no_confirmado``.
    """
    return check_capability(
        caps,
        Capability.INDEPENDENT_VERIFICATION,
        what="verificacion independiente del contador",
    )
