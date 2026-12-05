"""Deterministic assignment engine for internal supply.

The engine is pure: it receives a service, a provider and a small snapshot of
runtime facts (concurrency, points, cooldowns) and returns an explainable
decision. The store owns transactions; this module owns policy.

Hard rules
----------
* A simulated provider is never eligible when ``dry_run`` is false.
* A provider declaring ``real_capacity`` needs an explicit authorization and a
  reference, even if it is ``active``.
* Capacity, points and cooldowns are checked before assignment. An operation is
  never marked as delivered by this module.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .models import InternalProvider, PointBalance, Service


@dataclass(frozen=True)
class Candidate:
    provider: InternalProvider
    service: Service
    eligible: bool
    score: float
    reasons: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "provider_id": self.provider.id,
            "provider_name": self.provider.name,
            "service_id": self.service.id,
            "eligible": self.eligible,
            "score": self.score,
            "reasons": list(self.reasons),
        }


def _cooldown_remaining(last: dt.datetime | None, seconds: int, now: dt.datetime) -> int:
    if last is None or seconds <= 0:
        return 0
    if last.tzinfo is None:
        last = last.replace(tzinfo=dt.timezone.utc)
    return max(0, int(seconds - (now - last).total_seconds()))


def evaluate(
    service: Service,
    provider: InternalProvider,
    *,
    amount: int,
    region: str,
    dry_run: bool,
    now: dt.datetime,
    concurrent: int = 0,
    points: PointBalance | None = None,
    provider_last_used: dt.datetime | None = None,
    service_last_used: dt.datetime | None = None,
) -> Candidate:
    reasons: list[str] = []

    if not service.is_active:
        reasons.append("servicio_no_activo")
    if not provider.is_active:
        reasons.append(f"proveedor_{provider.state}")
    if provider.health not in {"ok", "healthy", "degraded"}:
        reasons.append(f"salud_{provider.health}")
    if service.provider_ids and provider.id not in service.provider_ids:
        reasons.append("proveedor_no_declarado_para_servicio")
    if amount < int(service.min_amount) or amount > int(service.max_amount):
        reasons.append("cantidad_fuera_de_rango")
    service_region = str(service.region or "*").upper()
    if service_region not in {"*", "ALL"} and service_region != str(region or "").upper():
        reasons.append("region_de_servicio_incompatible")
    provider_regions = {str(r).upper() for r in provider.regions}
    if provider_regions:
        if not str(region or "").strip():
            if provider.provider_type != "simulated":
                reasons.append("region_no_declarada")
        elif str(region).upper() not in provider_regions:
            reasons.append("region_de_proveedor_incompatible")
    if int(provider.capacity_available) < 1:
        reasons.append("capacidad_agotada")
    elif provider.capacity_unit == "likes" and int(provider.capacity_available) < int(amount):
        reasons.append("capacidad_insuficiente_para_cantidad")
    if concurrent >= int(provider.max_concurrent):
        reasons.append("limite_concurrente")
    if points is not None and int(points.balance) < int(service.internal_cost_points):
        reasons.append("puntos_insuficientes")
    if _cooldown_remaining(provider_last_used, provider.cooldown_seconds, now) > 0:
        reasons.append("cooldown_proveedor")
    if _cooldown_remaining(service_last_used, service.cooldown_seconds, now) > 0:
        reasons.append("cooldown_servicio")

    if provider.real_capacity:
        if not provider.authorized:
            reasons.append("proveedor_real_no_autorizado")
        if not provider.authorization_reference:
            reasons.append("autorizacion_sin_referencia")
    if not dry_run and not provider.real_capacity:
        # A simulation cannot fill a real order. This is the line that prevents
        # a configuration mistake from being reported as a real delivery.
        reasons.append("capacidad_simulada_en_modo_real")

    score = (
        float(provider.priority) * 1000.0
        - float(provider.estimated_seconds)
        - float(service.internal_cost_points) * 10.0
        - float(concurrent) * 5.0
    )
    return Candidate(
        provider=provider,
        service=service,
        eligible=not reasons,
        score=score,
        reasons=tuple(reasons),
    )


def rank(
    services: list[Service],
    providers: list[InternalProvider],
    *,
    amount: int,
    region: str,
    dry_run: bool,
    now: dt.datetime,
    concurrent_by_provider: dict[str, int] | None = None,
    points_by_provider: dict[str, PointBalance] | None = None,
    provider_last_used: dict[str, dt.datetime] | None = None,
    service_last_used: dict[str, dt.datetime] | None = None,
) -> list[Candidate]:
    concurrent_by_provider = concurrent_by_provider or {}
    points_by_provider = points_by_provider or {}
    provider_last_used = provider_last_used or {}
    service_last_used = service_last_used or {}
    by_id = {p.id: p for p in providers}
    candidates: list[Candidate] = []
    for service in services:
        for provider_id in service.provider_ids:
            provider = by_id.get(provider_id)
            if provider is None:
                continue
            candidates.append(
                evaluate(
                    service,
                    provider,
                    amount=amount,
                    region=region,
                    dry_run=dry_run,
                    now=now,
                    concurrent=concurrent_by_provider.get(provider.id, 0),
                    points=points_by_provider.get(provider.id),
                    provider_last_used=provider_last_used.get(provider.id),
                    service_last_used=service_last_used.get(service.id),
                )
            )
    candidates.sort(
        key=lambda c: (
            not c.eligible,
            -c.score,
            c.provider.estimated_seconds,
            c.provider.id,
            c.service.id,
        )
    )
    return candidates


__all__ = ["Candidate", "evaluate", "rank"]
