"""Puerta de cobro y confirmación para capa de transporte (ADR-0007)."""
from __future__ import annotations
from dataclasses import dataclass
from .contracts import SurfaceContract
from .quota import Quota

@dataclass(frozen=True)
class ChargeDecision:
    allowed: bool
    reason: str

def evaluate_charge_gate(
    surface: SurfaceContract,
    *,
    likes_before: int | None = None,
    likes_after: int | None = None,
    quota: Quota | None = None,
    region: str | None = None,
) -> ChargeDecision:
    if surface.provenance != "observado":
        return ChargeDecision(False, f"procedencia_{surface.provenance}")
    if not surface.billing_enabled:
        return ChargeDecision(False, "cobro_deshabilitado")
    if not surface.evidence:
        return ChargeDecision(False, "sin_evidencia")
    if likes_before is None or likes_after is None:
        return ChargeDecision(False, "sin_delta_contador")
    if not (likes_after > likes_before):
        return ChargeDecision(False, "delta_insuficiente")
    if not surface.limite_dia:
        return ChargeDecision(False, "sin_limite_declarado")
    if quota is not None and quota.remaining(surface.name, surface.limite_dia) == 0:
        return ChargeDecision(False, "limite_dia_alcanzado")
    if surface.region_soportada:
        if not region or region.strip().upper() not in [r.upper() for r in surface.region_soportada]:
            return ChargeDecision(False, "region_no_soportada")
    return ChargeDecision(True, "ok")
