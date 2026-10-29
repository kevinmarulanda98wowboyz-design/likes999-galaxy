"""M62 — Response-to-verdict pipeline.

Ties together the pieces we can build without any external authorization:

1. **Normalise** the provider's response into a typed object
   (:mod:`app.providers.response_schema`).
2. **Verify** it against *independent* counter readings, using the existing
   :class:`LikeVerificationEngine` — the provider never grades its own work.
3. **Classify** whatever does not line up, using the M61 classifier, so a
   mismatch keeps its alternatives instead of collapsing into "provider bug".

The pipeline is deliberately a pure function of its inputs: it makes no request,
opens no socket and invents no value. Feed it a response and readings; it returns
a verdict and a list of discrepancies.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.discrepancy_classifier import (
    Discrepancy,
    DiscrepancyContext,
    classify,
)
from app.providers.response_schema import NormalizedResponse, normalize
from app.verification import (
    LikeVerificationEngine,
    Observation,
    ObservationSource,
    VerificationPolicy,
)


@dataclass
class PipelineResult:
    """Everything the pipeline concluded, with its inputs kept visible."""

    normalized: NormalizedResponse
    verification_verdict: str
    confirmed: bool
    measured_delta: int | None
    discrepancies: list[Discrepancy] = field(default_factory=list)
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "normalized": self.normalized.to_dict(),
            "verification_verdict": self.verification_verdict,
            "confirmed": self.confirmed,
            "measured_delta": self.measured_delta,
            "discrepancies": [d.to_dict() for d in self.discrepancies],
            "notes": list(self.notes),
        }


def _reading(
    *, uid: str, region: str, likes: int, source: ObservationSource, independent: bool
) -> Observation:
    """Build an observation. ``independent`` only ever *labels* the source.

    A caller that marks a provider-dispatch value as independent is misusing
    this function; the verification engine still refuses to confirm on a
    non-independent source, so the label cannot force a false confirmation.
    """
    return Observation(
        uid=uid,
        region=region,
        likes=likes,
        source=source,
        source_detail="pipeline M62",
    )


def run(
    payload: dict,
    *,
    uid: str = "",
    region: str = "",
    before: int | None = None,
    after: int | None = None,
    before_independent: bool = False,
    after_independent: bool = False,
    policy: VerificationPolicy | None = None,
) -> PipelineResult:
    """Normalise a provider response and judge it honestly.

    ``before``/``after`` are *independent* counter readings supplied by the
    caller (a profile read, a manual check). When they are absent, the pipeline
    can only normalise — it will not claim a confirmation.
    """
    normalized = normalize(payload)
    notes: list[str] = []

    real_uid = uid or normalized.uid
    real_region = region or normalized.region

    # If the caller gave no independent readings, fall back to the provider's
    # own before/after *only to normalise*, never to confirm.
    if before is None and normalized.likes_before is not None:
        before = normalized.likes_before
        notes.append("El 'before' proviene de la respuesta del proveedor; no es independiente.")
    if after is None and normalized.likes_after is not None:
        after = normalized.likes_after
        notes.append("El 'after' proviene de la respuesta del proveedor; no es independiente.")

    engine = LikeVerificationEngine(policy)
    verdict = "no_verificable"
    confirmed = False
    measured_delta = normalized.measured_delta

    if before is not None and after is not None:
        obs_before = _reading(
            uid=real_uid, region=real_region, likes=before,
            source=ObservationSource.PROFILE_READ if before_independent else ObservationSource.PROVIDER_DISPATCH,
            independent=before_independent,
        )
        obs_after = _reading(
            uid=real_uid, region=real_region, likes=after,
            source=ObservationSource.PROFILE_READ if after_independent else ObservationSource.PROVIDER_DISPATCH,
            independent=after_independent,
        )
        result = engine.compare(obs_before, obs_after)
        verdict = result.verdict.value
        confirmed = result.confirmed
        measured_delta = result.delta

    # Classify whatever does not add up.
    ctx = DiscrepancyContext(
        visual_likes=normalized.likes_after,
        reading_likes=after,
        requested_uid=real_uid or None,
        returned_uid=normalized.uid or None,
        declared_region=region or None,
        returned_region=normalized.region or None,
        independent_reading=(after_independent if after is not None else None),
        usable_evidence_count=sum(1 for v in (before, after) if v is not None),
    )
    discrepancies = classify(ctx)

    # Arithmetic disagreement is its own, explicit finding.
    if normalized.arithmetic_consistent is False:
        notes.append(
            f"El proveedor declara {normalized.likes_added_claimed} likes pero la "
            f"diferencia de contadores es {normalized.measured_delta}. No cuadra."
        )

    return PipelineResult(
        normalized=normalized,
        verification_verdict=verdict,
        confirmed=confirmed,
        measured_delta=measured_delta,
        discrepancies=discrepancies,
        notes=tuple(notes),
    )


__all__ = ["PipelineResult", "run"]
