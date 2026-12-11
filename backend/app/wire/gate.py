"""Puerta de cobro y confirmación para capa de transporte (ADR-0007)."""

from __future__ import annotations

from dataclasses import dataclass

from .contracts import SurfaceContract


@dataclass(frozen=True)
class ChargeDecision:
    allowed: bool
    reason: str


def evaluate_charge_gate(
    surface: SurfaceContract,
    *,
    likes_before: int | None = None,
    likes_after: int | None = None,
) -> ChargeDecision:
    """Evalúa si una superficie puede cobrar/confirmar según ADR-0007.

    Invariantes:
    1. Procedencia debe ser exactamente "observado".
    2. Debe tener billing_enabled=True y al menos una evidencia registrada.
    3. Debe existir evidencia medible de aumento real (likes_before < likes_after).
    """
    if surface.provenance != "observado":
        return ChargeDecision(allowed=False, reason=f"procedencia_{surface.provenance}")

    if not surface.billing_enabled:
        return ChargeDecision(allowed=False, reason="cobro_deshabilitado")

    if not surface.evidence:
        return ChargeDecision(allowed=False, reason="sin_evidencia")

    if likes_before is None or likes_after is None:
        return ChargeDecision(allowed=False, reason="sin_delta_contador")

    if not (likes_after > likes_before):
        return ChargeDecision(allowed=False, reason="delta_insuficiente")

    return ChargeDecision(allowed=True, reason="ok")
