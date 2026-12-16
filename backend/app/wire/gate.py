"""Dos puertas para la capa de transporte (ADR-0007/0008).

``allow_dispatch`` es la puerta de prueba/ejecución. No exige evidencia ni
delta: la evidencia solo puede existir después de ejecutar. ``allow_charge`` es
la puerta de cobro: exige contrato observado, evidencia enlazada y delta > 0.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .contracts import SurfaceContract
from .quota import Quota, quota_key


class AuthVault(Protocol):
    def valid(self, auth: str, surface: str) -> bool: ...

    def expired(self, auth: str, surface: str) -> bool: ...

    def needs_relink(self, auth: str, surface: str) -> bool: ...


def _needs_relink(vault: AuthVault | None, surface: SurfaceContract) -> bool:
    """ADR-0011: una cookie caducada pide re-vincular, no un error opaco."""
    check = getattr(vault, "needs_relink", None)
    if check is None:
        return False
    try:
        return bool(check(surface.auth, surface.name))
    except Exception:
        return False


@dataclass(frozen=True)
class ChargeDecision:
    allowed: bool
    reason: str


#: Alias de compatibilidad con la documentación de ADR-0008.
Decision = ChargeDecision


def allow_dispatch(
    surface: SurfaceContract,
    *,
    region: str | None = None,
    quota: Quota | None = None,
    vault: AuthVault | None = None,
    account: str = "",
    provided_auth: str = "",
    **_ignored: object,
) -> ChargeDecision:
    """Permite ejecutar una sonda sin evidencia previa ni delta.

    Exige endpoint, región soportada, límite declarado y cupo disponible. La
    procedencia ``pendiente`` o ``probing`` no bloquea: es precisamente el
    estado de trabajo que produce la evidencia.

    ``provided_auth`` cubre la credencial explícita del operador (por ejemplo
    ``--cookie`` en la CLI) cuando no hay vault. Debe coincidir con el tipo
    declarado por la superficie.
    """
    if not surface.host or not surface.url:
        return ChargeDecision(False, "sin_host_url")
    if not surface.region_soportada or not region or region.strip().upper() not in [
        r.upper() for r in surface.region_soportada
    ]:
        return ChargeDecision(False, "region_no_soportada")
    if not surface.limite_dia:
        return ChargeDecision(False, "sin_limite_declarado")
    if quota is None:
        return ChargeDecision(False, "sin_quota")
    if quota.remaining(quota_key(surface.name, account), surface.limite_dia) == 0:
        return ChargeDecision(False, "limite_dia_alcanzado")
    if surface.auth != "none":
        explicit = str(provided_auth or "").strip().lower()
        if explicit:
            if explicit != str(surface.auth).strip().lower():
                return ChargeDecision(False, "sin_auth")
        elif vault is None:
            return ChargeDecision(False, "sin_auth")
        elif _needs_relink(vault, surface):
            return ChargeDecision(False, "needs_relink")
        elif not vault.valid(surface.auth, surface.name):
            return ChargeDecision(False, "sin_auth")
        elif vault.expired(surface.auth, surface.name):
            return ChargeDecision(False, "token_caducado")
    return ChargeDecision(True, "sonda")


def allow_charge(
    surface: SurfaceContract,
    *,
    region: str | None = None,
    quota: Quota | None = None,
    delta: int | None = None,
    likes_before: int | None = None,
    likes_after: int | None = None,
    vault: AuthVault | None = None,
    account: str = "",
    provided_auth: str = "",
    **_ignored: object,
) -> ChargeDecision:
    """Permite cobrar solo con observado + evidencia + delta medido > 0."""
    dispatch = allow_dispatch(
        surface,
        region=region,
        quota=quota,
        vault=vault,
        account=account,
        provided_auth=provided_auth,
    )
    if not dispatch.allowed:
        return dispatch
    if surface.provenance != "observado":
        return ChargeDecision(False, f"procedencia_{surface.provenance}")
    if not surface.billing_enabled:
        return ChargeDecision(False, "cobro_deshabilitado")
    if not surface.evidence:
        return ChargeDecision(False, "sin_evidencia")
    if delta is None and likes_before is not None and likes_after is not None:
        delta = likes_after - likes_before
    if delta is None or delta <= 0:
        return ChargeDecision(False, "sin_delta")
    # ``can_charge`` vuelve a comprobar el contrato completo. Es redundante con
    # las condiciones anteriores, pero cierra la puerta si mañana se añade un
    # campo nuevo a la definición de "cobrable".
    if not surface.can_charge():
        return ChargeDecision(False, "contrato_no_cobrable")
    return ChargeDecision(True, "cobro")


def evaluate_charge_gate(
    surface: SurfaceContract,
    *,
    likes_before: int | None = None,
    likes_after: int | None = None,
    quota: Quota | None = None,
    region: str | None = None,
    vault: AuthVault | None = None,
    account: str = "",
) -> ChargeDecision:
    """Compatibilidad con la puerta histórica de cobro.

    Se mantiene para llamadores antiguos; la API nueva es ``allow_charge``.
    """
    if surface.provenance != "observado":
        return ChargeDecision(False, f"procedencia_{surface.provenance}")
    if not surface.billing_enabled:
        return ChargeDecision(False, "cobro_deshabilitado")
    if surface.auth != "none":
        if vault is None:
            return ChargeDecision(False, "sin_auth")
        if _needs_relink(vault, surface):
            return ChargeDecision(False, "needs_relink")
        if not vault.valid(surface.auth, surface.name):
            return ChargeDecision(False, "sin_auth")
        if vault.expired(surface.auth, surface.name):
            return ChargeDecision(False, "token_caducado")
    if not surface.evidence:
        return ChargeDecision(False, "sin_evidencia")
    if likes_before is None or likes_after is None:
        return ChargeDecision(False, "sin_delta_contador")
    if not (likes_after > likes_before):
        return ChargeDecision(False, "delta_insuficiente")
    if not surface.limite_dia:
        return ChargeDecision(False, "sin_limite_declarado")
    if quota is None:
        return ChargeDecision(False, "sin_quota")
    if quota.remaining(quota_key(surface.name, account), surface.limite_dia) == 0:
        return ChargeDecision(False, "limite_dia_alcanzado")
    if surface.region_soportada:
        if not region or region.strip().upper() not in [
            r.upper() for r in surface.region_soportada
        ]:
            return ChargeDecision(False, "region_no_soportada")
    return ChargeDecision(True, "ok")


__all__ = [
    "AuthVault",
    "ChargeDecision",
    "Decision",
    "allow_charge",
    "allow_dispatch",
    "evaluate_charge_gate",
]
