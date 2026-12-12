"""Rutas de lectura y despacho del registro Tier A/B/C."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..db import ApiClient
from ..domain import Role
from ..schemas import TierProviderOut
from ..security import require_role
from .tier_registry import TierRegistry, resolver_measure

router = APIRouter(prefix="/api/providers", tags=["providers"])


@router.get("/tiers", response_model=list[TierProviderOut])
def list_tiers(
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> list[TierProviderOut]:
    registry = TierRegistry.from_config(measure=resolver_measure)
    return [TierProviderOut(**item) for item in registry.describe()]


@router.post("/tiers/route")
def route_tier(
    payload: dict,
    _: ApiClient = Depends(require_role(Role.OPERATOR)),
) -> dict:
    uid = str(payload.get("uid") or "").strip()
    region = str(payload.get("region") or "").strip().upper()
    if not uid or not region:
        raise HTTPException(status_code=422, detail="uid y region son obligatorios")
    operation_id = str(payload.get("operation_id") or "").strip()
    mode = str(payload.get("mode") or "probing").strip()
    surface = str(payload.get("surface") or "").strip()
    registry = TierRegistry.from_config(measure=resolver_measure)
    return registry.route(
        uid,
        region,
        operation_id=operation_id,
        mode=mode,
        surface=surface,
    )


__all__ = ["router"]
