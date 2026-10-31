"""Like Verification Engine.

A module that turns *observations* of a like counter into a defensible verdict,
while refusing to overstate what it knows.

Why this is separate from the request pipeline
---------------------------------------------
The pipeline answers "what happened to this request". This engine answers a
different question: "given these readings, what can we honestly say". Keeping
them apart means a provider cannot mark its own homework, and it lets us test
the honesty rules in isolation.

The honesty rules, restated as code
-----------------------------------
1. A counter reading is evidence; a provider's ``success: true`` is not.
2. A reading must be attributed to a *source*. A value computed by the same
   system that dispatched the likes is not independent.
3. An increase is never automatically attributed to one request: other players
   give likes too. We report the delta and say so.
4. No source available -> ``no_verificable``. Never an invented confirmation.
5. Stale readings, impossible jumps and partial responses are flagged, not
   silently accepted.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum

from .domain import MAX_LIKES_PER_REQUEST


class ObservationSource(str, Enum):
    """Where a counter value came from.

    The distinction between ``PROVIDER_DISPATCH`` and everything else is the
    whole point: only a source that is not the dispatch path can confirm.
    """

    #: A read-only profile lookup (e.g. a public profile API). Independent.
    PROFILE_READ = "profile_read"
    #: A value reported by the provider that also dispatched the likes. Not
    #: independent, whatever it claims.
    PROVIDER_DISPATCH = "provider_dispatch"
    #: A human wrote it down (screenshot, manual check). Weak but independent.
    MANUAL = "manual"
    #: A simulation. Never real evidence.
    SIMULATED = "simulated"


#: Sources that can, in principle, confirm a delivery.
INDEPENDENT_SOURCES = frozenset(
    {ObservationSource.PROFILE_READ, ObservationSource.MANUAL}
)


class ObservationValidity(str, Enum):
    VALIDA = "valida"
    #: Older than the freshness window for its purpose.
    OBSOLETA = "obsoleta"
    #: A jump larger than any declared package allows.
    SOSPECHOSA = "sospechosa"
    #: The reading is internally inconsistent (e.g. non-integer, negative).
    INCONSISTENTE = "inconsistente"
    #: The source failed or returned a partial response.
    PARCIAL = "parcial"


class VerificationVerdict(str, Enum):
    """What we may honestly claim, given the available observations."""

    #: Two independent readings, before < after, no red flags.
    CONFIRMADO = "confirmado"
    #: Readings exist but show no increase.
    SIN_CAMBIO = "sin_cambio"
    #: The counter went *down*; not something a like delivery explains.
    DESCENSO = "descenso"
    #: The increase cannot be attributed to the request (weak/absent baseline,
    #: implausible jump, or a non-independent source).
    INCONCLUSO = "inconcluso"
    #: No usable reading at all.
    NO_VERIFICABLE = "no_verificable"


@dataclass(frozen=True)
class Observation:
    """One reading of a like counter, with its provenance."""

    uid: str
    region: str
    likes: int
    source: ObservationSource
    source_detail: str = ""
    observed_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.timezone.utc))
    #: The request this observation is meant to help evaluate, if any.
    request_id: int | None = None
    #: True when the source explicitly reported a partial/failed response.
    partial: bool = False
    validity: ObservationValidity = ObservationValidity.VALIDA
    notes: tuple[str, ...] = ()

    @property
    def is_independent(self) -> bool:
        return self.source in INDEPENDENT_SOURCES

    def age_seconds(self, now: dt.datetime | None = None) -> float:
        ref = now or dt.datetime.now(dt.timezone.utc)
        observed = self.observed_at
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=dt.timezone.utc)
        return (ref - observed).total_seconds()

    def to_dict(self) -> dict:
        return {
            "uid": self.uid,
            "region": self.region,
            "likes": self.likes,
            "source": self.source.value,
            "source_detail": self.source_detail,
            "observed_at": self.observed_at.isoformat(),
            "request_id": self.request_id,
            "partial": self.partial,
            "validity": self.validity.value,
            "is_independent": self.is_independent,
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class VerificationResult:
    """The engine's honest verdict."""

    verdict: VerificationVerdict
    delta: int | None = None
    before: Observation | None = None
    after: Observation | None = None
    reasons: tuple[str, ...] = ()
    #: True only for :attr:`VerificationVerdict.CONFIRMADO`.
    confirmed: bool = False

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict.value,
            "confirmed": self.confirmed,
            "delta": self.delta,
            "before": self.before.to_dict() if self.before else None,
            "after": self.after.to_dict() if self.after else None,
            "reasons": list(self.reasons),
        }


@dataclass
class VerificationPolicy:
    """Thresholds the engine applies. Explicit, so they can be reviewed."""

    #: A baseline older than this cannot support a confirmation.
    max_baseline_age_seconds: float = 3600.0
    #: The post reading must arrive reasonably soon after the dispatch.
    max_after_age_seconds: float = 3600.0
    #: Largest increase we accept without flagging, unless a package allows more.
    #: Sigue al tope por solicitud: si una orden legitima de 6.000 likes se
    #: marcara como salto inverosimil, la verificacion se contradiria sola.
    max_plausible_jump: int = MAX_LIKES_PER_REQUEST


class LikeVerificationEngine:
    """Compares observations and returns a defensible verdict."""

    def __init__(self, policy: VerificationPolicy | None = None) -> None:
        self.policy = policy or VerificationPolicy()

    # ------------------------------------------------------------------ #
    # Validity
    # ------------------------------------------------------------------ #
    def assess(
        self, obs: Observation, *, now: dt.datetime | None = None, max_jump: int | None = None
    ) -> Observation:
        """Return ``obs`` annotated with a validity judgement.

        Never mutates the input; returns a new :class:`Observation`.

        This method judges a *single* reading, so it can only see structural
        problems (negative, partial, stale). A plausible-jump check needs two
        readings and therefore lives in :meth:`compare`, where the delta is
        known. ``max_jump`` is accepted for backward compatibility and ignored
        here: comparing a counter's absolute value against a jump limit would
        flag every high-but-legitimate counter (counters above the limit are
        ordinary), which is the opposite of what the policy means.
        """
        notes: list[str] = list(obs.notes)
        validity = obs.validity

        if obs.likes < 0:
            validity = ObservationValidity.INCONSISTENTE
            notes.append("El contador no puede ser negativo.")
        elif obs.partial:
            validity = ObservationValidity.PARCIAL
            notes.append("La fuente devolvio una respuesta parcial.")

        age = obs.age_seconds(now)
        if validity is ObservationValidity.VALIDA:
            limit = (
                self.policy.max_after_age_seconds
                if obs.request_id is not None
                else self.policy.max_baseline_age_seconds
            )
            if age > limit:
                validity = ObservationValidity.OBSOLETA
                notes.append(
                    f"Observacion de hace {int(age)}s; el limite es {int(limit)}s."
                )

        return Observation(
            uid=obs.uid,
            region=obs.region,
            likes=obs.likes,
            source=obs.source,
            source_detail=obs.source_detail,
            observed_at=obs.observed_at,
            request_id=obs.request_id,
            partial=obs.partial,
            validity=validity,
            notes=tuple(notes),
        )

    # ------------------------------------------------------------------ #
    # Comparison
    # ------------------------------------------------------------------ #
    def compare(
        self,
        before: Observation | None,
        after: Observation | None,
        *,
        now: dt.datetime | None = None,
        max_plausible_jump: int | None = None,
    ) -> VerificationResult:
        """Compare two observations and say what may honestly be claimed."""
        if before is None or after is None:
            return VerificationResult(
                verdict=VerificationVerdict.NO_VERIFICABLE,
                reasons=(
                    "Falta al menos una observacion; no hay base para verificar.",
                ),
            )

        if before.uid != after.uid:
            return VerificationResult(
                verdict=VerificationVerdict.NO_VERIFICABLE,
                before=before,
                after=after,
                reasons=("Las observaciones son de UIDs distintos.",),
            )

        # Region is part of identity: a counter belongs to a (uid, region) pair.
        # Comparing a BR reading with a US reading of the same numeric uid would
        # compare two different servers' counters, so it is not comparable.
        b_region = (before.region or "").strip().upper()
        a_region = (after.region or "").strip().upper()
        if b_region != a_region:
            return VerificationResult(
                verdict=VerificationVerdict.NO_VERIFICABLE,
                before=before,
                after=after,
                reasons=(
                    "Las observaciones pertenecen a regiones distintas; "
                    "no son comparables.",
                ),
            )

        # Ordering is part of comparability: a "before" that was actually read
        # *after* the "after" cannot show an increase caused by the request.
        if before.observed_at > after.observed_at:
            return VerificationResult(
                verdict=VerificationVerdict.NO_VERIFICABLE,
                before=before,
                after=after,
                reasons=(
                    "La lectura previa es posterior a la lectura final; "
                    "el par esta fuera de orden y no es comparable.",
                ),
            )

        b = self.assess(before, now=now, max_jump=max_plausible_jump)
        a = self.assess(after, now=now, max_jump=max_plausible_jump)
        reasons: list[str] = []

        # A reading from the dispatch path itself can never confirm anything.
        if not a.is_independent:
            reasons.append(
                "La lectura posterior proviene del propio proveedor que envio; "
                "no es verificacion independiente."
            )
        if not b.is_independent:
            reasons.append(
                "La lectura previa proviene del propio proveedor; sirve como "
                "referencia, no como evidencia."
            )

        for obs in (b, a):
            if obs.validity is not ObservationValidity.VALIDA:
                reasons.append(
                    f"Observacion {obs.source.value} marcada como "
                    f"{obs.validity.value}."
                )

        delta = a.likes - b.likes

        if delta < 0:
            return VerificationResult(
                verdict=VerificationVerdict.DESCENSO,
                delta=delta,
                before=b,
                after=a,
                reasons=tuple(
                    reasons + ["El contador disminuyo; eso no lo explica un envio."]
                ),
            )

        if delta == 0:
            return VerificationResult(
                verdict=VerificationVerdict.SIN_CAMBIO,
                delta=0,
                before=b,
                after=a,
                reasons=tuple(reasons + ["El contador no cambio."]),
            )

        # delta > 0
        # A jump is judged on the *increase*, not on the counter's absolute
        # value: a legitimate counter can be far above the limit while the
        # increase stays small. Only the delta can be implausible.
        jump_limit = (
            max_plausible_jump
            if max_plausible_jump is not None
            else self.policy.max_plausible_jump
        )
        if delta > jump_limit:
            return VerificationResult(
                verdict=VerificationVerdict.INCONCLUSO,
                delta=delta,
                before=b,
                after=a,
                reasons=tuple(
                    reasons
                    + [
                        f"El aumento de {delta} supera el maximo plausible "
                        f"{jump_limit}; no puede atribuirse a esta solicitud.",
                    ]
                ),
            )

        blocking = [
            obs
            for obs in (b, a)
            if obs.validity
            in {
                ObservationValidity.INCONSISTENTE,
                ObservationValidity.PARCIAL,
                ObservationValidity.SOSPECHOSA,
            }
        ]
        if blocking or not a.is_independent or not b.is_independent:
            return VerificationResult(
                verdict=VerificationVerdict.INCONCLUSO,
                delta=delta,
                before=b,
                after=a,
                reasons=tuple(
                    reasons
                    + [
                        "Hay un aumento, pero no puede atribuirse a esta solicitud "
                        "con evidencia suficiente.",
                    ]
                ),
            )

        if b.validity is ObservationValidity.OBSOLETA or a.validity is ObservationValidity.OBSOLETA:
            return VerificationResult(
                verdict=VerificationVerdict.INCONCLUSO,
                delta=delta,
                before=b,
                after=a,
                reasons=tuple(
                    reasons + ["Alguna observacion esta fuera de la ventana de frescura."]
                ),
            )

        return VerificationResult(
            verdict=VerificationVerdict.CONFIRMADO,
            delta=delta,
            before=b,
            after=a,
            reasons=(
                f"Aumento medido de {delta} likes ({b.likes} -> {a.likes}) sobre "
                "lecturas independientes del canal de envio.",
            ),
            confirmed=True,
        )
