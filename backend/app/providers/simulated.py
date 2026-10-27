"""Simulated provider.

This adapter never contacts any network service. It exists so the whole
pipeline (validation -> dedup -> dispatch -> verify -> audit) can be exercised
and tested end to end without performing a real operation on anyone's account.

Its behaviour is deterministic and configurable, which makes it useful for
testing failure paths: pass ``fail_mode`` to force timeouts, rejections or
"provider says success but nothing changed" situations.
"""

from __future__ import annotations

import hashlib
import random
import time

from ..domain import ProviderOutcome
from .base import CounterReading, DispatchResult, LikeProvider, ProviderError
from .capabilities import Capability, Package, ProviderCapabilities


def _seeded_rng(uid: str, region: str) -> random.Random:
    digest = hashlib.sha256(f"{uid}:{region}".encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


class SimulatedProvider(LikeProvider):
    key = "simulated"
    display_name = "Proveedor simulado (sin efectos reales)"
    version = "1.0.0"
    supports_reading = True
    supports_dispatch = True
    regions = ("BR", "SAC", "US", "NA")

    #: What the simulation *models*. This is a test double, so the declaration
    #: describes the fake provider's shape, not a real service's promises. The
    #: counters it exposes are in-memory and cost nothing; ``INDEPENDENT_
    #: VERIFICATION`` is declared because ``read_counter`` and ``request_likes``
    #: are separate operations here, which is exactly the shape the pipeline's
    #: before/after logic needs to be exercised. It is a simulation of
    #: independence, not real evidence.
    capabilities = ProviderCapabilities(
        capabilities=frozenset(
            {
                Capability.READ_COUNTER,
                Capability.DISPATCH,
                Capability.REGION_DETECTION,
                Capability.UID_VALIDATION,
                Capability.PACKAGE_CATALOG,
                Capability.COST_ESTIMATE,
                Capability.STATUS_QUERY,
                Capability.IDEMPOTENCY,
                Capability.INDEPENDENT_VERIFICATION,
            }
        ),
        regions=("BR", "SAC", "US", "NA"),
        packages=(
            Package(code="sim-100", likes=100, price_minor=0, currency="SIM"),
            Package(code="sim-500", likes=500, price_minor=0, currency="SIM"),
            Package(code="sim-1000", likes=1000, price_minor=0, currency="SIM"),
        ),
    )

    #: Injected failure modes for tests. One of:
    #: None, "timeout", "reject", "error", "no_change", "read_unavailable".
    FAIL_MODES = (None, "timeout", "reject", "error", "no_change", "read_unavailable")

    def __init__(
        self,
        fail_mode: str | None = None,
        base_latency_ms: int = 5,
        delta_applied: int | None = None,
    ) -> None:
        if fail_mode not in self.FAIL_MODES:
            # Silently ignoring a typo would make a test assert against the
            # happy path while believing it forced a failure.
            raise ValueError(
                f"fail_mode desconocido: {fail_mode!r}. "
                f"Validos: {[m for m in self.FAIL_MODES if m]}."
            )
        self.fail_mode = fail_mode
        self.base_latency_ms = base_latency_ms
        #: When set, a "successful" dispatch moves the counter by exactly this
        #: many likes. ``None`` means "apply the full requested amount".
        self.delta_applied = delta_applied
        self._counters: dict[tuple[str, str], int] = {}

    def _counter(self, uid: str, region: str) -> int:
        key = (uid, region)
        if key not in self._counters:
            # Deterministic baseline so tests are reproducible.
            self._counters[key] = _seeded_rng(uid, region).randint(50, 5000)
        return self._counters[key]

    def _sleep(self) -> None:
        if self.base_latency_ms:
            time.sleep(self.base_latency_ms / 1000.0)

    def read_counter(self, uid: str, region: str) -> CounterReading:
        if self.fail_mode == "read_unavailable":
            raise ProviderError("lectura_no_disponible", "Contador no disponible.")
        self._sleep()
        likes = self._counter(uid, region)
        return CounterReading(
            uid=uid,
            region=region,
            likes=likes,
            source=f"{self.key}:{self.version}",
            raw={"simulated": True, "likes": likes},
        )

    def request_likes(
        self, uid: str, region: str, amount: int, *, dry_run: bool
    ) -> DispatchResult:
        start = time.perf_counter()
        self._sleep()
        latency = int((time.perf_counter() - start) * 1000)

        if dry_run:
            return DispatchResult(
                outcome=ProviderOutcome.SIMULADO,
                http_status=None,
                latency_ms=latency,
                raw_response={
                    "simulated": True,
                    "dry_run": True,
                    "uid": uid,
                    "region": region,
                    "requested_amount": amount,
                },
                requested_amount=amount,
            )

        mode = self.fail_mode
        if mode == "timeout":
            raise ProviderError("timeout", "El proveedor no respondio a tiempo.")
        if mode == "error":
            return DispatchResult(
                outcome=ProviderOutcome.ERROR,
                http_status=502,
                latency_ms=latency,
                error_code="proveedor_error",
                error_message="Error simulado del proveedor.",
                raw_response={"simulated": True, "error": "upstream_5xx"},
                requested_amount=amount,
            )
        if mode == "reject":
            return DispatchResult(
                outcome=ProviderOutcome.RECHAZADO,
                http_status=429,
                latency_ms=latency,
                error_code="cuota_excedida",
                error_message="Cuota simulada excedida.",
                raw_response={"simulated": True, "error": "quota"},
                requested_amount=amount,
            )

        # Accepted path. Apply delta (all of it, or a configured partial amount,
        # or none when simulating "provider lies about success").
        if mode == "no_change":
            applied = 0
        elif self.delta_applied is not None:
            applied = self.delta_applied
        else:
            applied = amount

        key = (uid, region)
        self._counters[key] = self._counter(uid, region) + applied

        return DispatchResult(
            outcome=ProviderOutcome.ACEPTADO,
            http_status=200,
            latency_ms=latency,
            raw_response={
                "simulated": True,
                "uid": uid,
                "region": region,
                "requested_amount": amount,
                "applied_amount": applied,
                "success": True,
            },
            requested_amount=amount,
        )
