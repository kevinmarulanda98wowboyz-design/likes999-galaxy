"""HTTP surface for the internal supply layer.

Two audiences, deliberately separated:

* ``/api/v1/services`` — commercial catalog for authenticated API clients.
  It reports what the platform can actually offer *now*: simulated capacity is
  labelled as such and never presented as real delivery.
* ``/api/admin/supply/*`` — provider, service, point and assignment management.
  Mutations require the ``admin`` role.

No authorization reference or API key is returned by these endpoints.
"""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from ..config import settings
from ..db import ApiClient
from ..domain import Role
from ..ratelimit import check_admin_read
from ..security import require_role
from . import engine
from .models import ProviderState, ServiceState
from .store import get_supply_store

router = APIRouter(prefix="/api")

_PROVIDER_STATES = {state.value for state in ProviderState}
_SERVICE_STATES = {state.value for state in ServiceState}


def _store():
    return get_supply_store()


def _admin_read_guard(
    client: ApiClient = Depends(require_role(Role.VIEWER)),
) -> ApiClient:
    """Role check plus the same per-client read cap as the legacy admin panel."""
    allowed, retry_after = check_admin_read(client.name)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "limite_lecturas",
                "message": "Demasiadas consultas administrativas.",
            },
            headers={"Retry-After": str(retry_after)},
        )
    return client


def _state_or_422(value: str, allowed: set[str], field: str) -> str:
    candidate = str(value or "").strip()
    if candidate not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"{field} invalido; valores permitidos: {sorted(allowed)}",
        )
    return candidate


def _as_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() not in {"0", "false", "no", "off", ""}


def _availability(service, providers, points) -> dict:
    """Summarise real/simulated availability without claiming a delivery."""
    by_id = {p.id: p for p in providers}
    now = dt.datetime.now(dt.timezone.utc)
    candidates: list[dict] = []
    simulated = False
    for provider_id in service.provider_ids:
        provider = by_id.get(provider_id)
        if provider is None:
            continue
        region = service.region if service.region not in {"", "*"} else (
            provider.regions[0] if provider.regions else ""
        )
        candidate = engine.evaluate(
            service,
            provider,
            amount=int(service.min_amount),
            region=region,
            dry_run=True,
            now=now,
            concurrent=0,
            points=points.get(provider.id),
        )
        candidates.append(
            {
                "eligible": candidate.eligible,
                "score": candidate.score,
                "reasons": list(candidate.reasons),
            }
        )
        if candidate.eligible and provider.provider_type == "simulated":
            simulated = True

    real = False
    for provider_id in service.provider_ids:
        provider = by_id.get(provider_id)
        if provider is None or not provider.real_capacity:
            continue
        region = service.region if service.region not in {"", "*"} else (
            provider.regions[0] if provider.regions else ""
        )
        candidate = engine.evaluate(
            service,
            provider,
            amount=int(service.min_amount),
            region=region,
            dry_run=False,
            now=now,
            concurrent=0,
            points=points.get(provider.id),
        )
        candidates.append(
            {
                "eligible": candidate.eligible,
                "score": candidate.score,
                "reasons": list(candidate.reasons),
            }
        )
        if candidate.eligible:
            real = True

    reason = ""
    if not simulated and not real and candidates:
        reason = candidates[0].get("reasons", [""])[0]
    return {
        "service_id": service.id,
        "available_simulated": simulated,
        "available_real": real,
        "delivery_mode": "real" if real else ("simulated" if simulated else "unavailable"),
        "reason": reason,
        "candidates": candidates,
    }


_PUBLIC_SERVICE_FIELDS = (
    "id",
    "name",
    "description",
    "category",
    "platform",
    "operation_type",
    "region",
    "min_amount",
    "max_amount",
    "commercial_price",
    "currency",
    "commercial_unit",
    "estimated_seconds",
    "requirements",
    "state",
)


def _public_service(service) -> dict:
    """Catalog view: the buyer sees price and limits, never our internal cost."""
    data = service.to_dict()
    return {key: data[key] for key in _PUBLIC_SERVICE_FIELDS}


@router.get("/services")
def list_services(
    category: str = Query("", max_length=40),
    platform: str = Query("", max_length=40),
    region: str = Query("", max_length=20),
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> dict:
    """Commercial catalog with honest availability labels."""
    store = _store()
    providers = store.list_providers()
    points = {p.id: store.get_points(p.id) for p in providers}
    services = [s for s in store.list_services() if s.is_active]
    if category:
        services = [s for s in services if s.category == category]
    if platform:
        services = [s for s in services if s.platform == platform]
    if region:
        services = [
            s for s in services if s.region in {"", "*"} or s.region.upper() == region.upper()
        ]
    return {
        "services": [
            {**_public_service(s), **_availability(s, providers, points)}
            for s in services
        ],
        "count": len(services),
        "real_dispatch_enabled": not settings.dry_run,
        "note": (
            "La disponibilidad simulada no es una entrega real. Un servicio solo "
            "se marca available_real cuando existe un proveedor autorizado con "
            "capacidad declarada."
        ),
    }


@router.get("/services/{service_id}")
def get_service(
    service_id: str,
    _: ApiClient = Depends(require_role(Role.VIEWER)),
) -> dict:
    store = _store()
    service = store.get_service(service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Servicio no encontrado.")
    providers = store.list_providers()
    points = {p.id: store.get_points(p.id) for p in providers}
    return {**_public_service(service), **_availability(service, providers, points)}


@router.get("/admin/supply/providers")
def admin_list_providers(
    _: ApiClient = Depends(_admin_read_guard),
) -> dict:
    store = _store()
    providers = store.list_providers()
    return {
        "providers": [p.to_dict() for p in providers],
        "points": [store.get_points(p.id).to_dict() for p in providers],
    }


@router.post("/admin/supply/providers")
def admin_upsert_provider(
    payload: dict = Body(...),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    if not str(payload.get("id") or "").strip():
        raise HTTPException(status_code=422, detail="provider.id es obligatorio.")
    if payload.get("state"):
        _state_or_422(payload["state"], _PROVIDER_STATES, "state")
    provider = _store().upsert_provider(payload)
    return {"ok": True, "provider": provider.to_dict()}


@router.patch("/admin/supply/providers/{provider_id}")
def admin_patch_provider(
    provider_id: str,
    payload: dict = Body(...),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    store = _store()
    existing = store.get_provider(provider_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
    merged = existing.to_dict(include_authorization=True)
    merged.update(payload)
    merged["id"] = provider_id
    if merged.get("state"):
        _state_or_422(merged["state"], _PROVIDER_STATES, "state")
    provider = store.upsert_provider(merged)
    return {"ok": True, "provider": provider.to_dict()}


@router.post("/admin/supply/providers/{provider_id}/state")
def admin_provider_state(
    provider_id: str,
    payload: dict = Body(...),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    state = _state_or_422(str(payload.get("state") or ""), _PROVIDER_STATES, "state")
    provider = _store().set_provider_state(provider_id, state)
    if provider is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
    return {"ok": True, "provider": provider.to_dict()}


@router.get("/admin/supply/services")
def admin_list_services(
    _: ApiClient = Depends(_admin_read_guard),
) -> dict:
    store = _store()
    return {"services": [s.to_dict() for s in store.list_services()]}


@router.post("/admin/supply/services")
def admin_upsert_service(
    payload: dict = Body(...),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    if not str(payload.get("id") or "").strip():
        raise HTTPException(status_code=422, detail="service.id es obligatorio.")
    if payload.get("state"):
        _state_or_422(payload["state"], _SERVICE_STATES, "state")
    service = _store().upsert_service(payload)
    return {"ok": True, "service": service.to_dict()}


@router.patch("/admin/supply/services/{service_id}")
def admin_patch_service(
    service_id: str,
    payload: dict = Body(...),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    store = _store()
    existing = store.get_service(service_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Servicio no encontrado.")
    merged = existing.to_dict()
    merged.update(payload)
    merged["id"] = service_id
    if merged.get("state"):
        _state_or_422(merged["state"], _SERVICE_STATES, "state")
    service = store.upsert_service(merged)
    return {"ok": True, "service": service.to_dict()}


@router.post("/admin/supply/services/{service_id}/state")
def admin_service_state(
    service_id: str,
    payload: dict = Body(...),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    state = _state_or_422(str(payload.get("state") or ""), _SERVICE_STATES, "state")
    service = _store().set_service_state(service_id, state)
    if service is None:
        raise HTTPException(status_code=404, detail="Servicio no encontrado.")
    return {"ok": True, "service": service.to_dict()}


@router.get("/admin/supply/points")
def admin_points(
    provider_id: str = Query("", max_length=80),
    limit: int = Query(100, ge=1, le=500),
    _: ApiClient = Depends(_admin_read_guard),
) -> dict:
    store = _store()
    providers = store.list_providers()
    return {
        "balances": [store.get_points(p.id).to_dict() for p in providers],
        "entries": [
            e.to_dict()
            for e in store.list_point_entries(provider_id=provider_id, limit=limit)
        ],
    }


@router.post("/admin/supply/points/grant")
def admin_grant_points(
    payload: dict = Body(...),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    provider_id = str(payload.get("provider_id") or "").strip()
    if not provider_id:
        raise HTTPException(status_code=422, detail="provider_id es obligatorio.")
    if _store().get_provider(provider_id) is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
    try:
        amount = int(payload.get("amount"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="amount debe ser un entero.")
    if amount == 0:
        raise HTTPException(status_code=422, detail="amount no puede ser cero.")
    try:
        balance = _store().add_points(
            provider_id,
            amount,
            reason=str(payload.get("reason") or "manual_grant")[:80],
            idempotency_key=str(payload.get("idempotency_key") or "")[:128],
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "points": balance.to_dict()}


@router.get("/admin/supply/assignments")
def admin_assignments(
    state: str = Query("", max_length=40),
    limit: int = Query(100, ge=1, le=500),
    _: ApiClient = Depends(_admin_read_guard),
) -> dict:
    store = _store()
    return {
        "assignments": [
            a.to_dict() for a in store.list_assignments(state=state, limit=limit)
        ]
    }


@router.post("/admin/supply/assign")
def admin_assign(
    payload: dict = Body(...),
    _: ApiClient = Depends(require_role(Role.ADMIN)),
) -> dict:
    order_id = str(payload.get("order_id") or "").strip()
    if not order_id:
        raise HTTPException(status_code=422, detail="order_id es obligatorio.")
    try:
        amount = int(payload.get("amount"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="amount debe ser un entero.")
    decision = _store().assign_order(
        order_id=order_id,
        amount=amount,
        region=str(payload.get("region") or ""),
        service_id=str(payload.get("service_id") or ""),
        dry_run=_as_bool(payload.get("dry_run"), default=bool(settings.dry_run)),
    )
    if not decision.assigned:
        raise HTTPException(
            status_code=409,
            detail={"reason": decision.reason, "candidates": list(decision.candidates)},
        )
    return {"ok": True, "decision": decision.to_dict()}


@router.get("/admin/supply/stats")
def admin_stats(
    _: ApiClient = Depends(_admin_read_guard),
) -> dict:
    store = _store()
    return {
        **store.stats(),
        "real_dispatch_enabled": not settings.dry_run,
        "provider_details": [p.to_dict() for p in store.list_providers()],
    }


__all__ = ["router"]
