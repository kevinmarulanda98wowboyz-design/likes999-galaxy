"""Public classification of an operation's outcome (M48).

The verification engine (``app.verification``) answers the narrow question
"given two readings, what can we honestly claim". This module answers the
*operator-facing* question the app must display, in four categories, and it
composes the engine instead of re-implementing its rules:

* ``sin_cambio``      — two comparable, valid readings with no variation.
* ``cambio_observado``— the counter moved, but the engine's contract for
  *causal* confirmation is not met (weak baseline, non-independent source, an
  implausible jump). The change is reported; it is NOT attributed to us.
* ``confirmado``      — the engine's contract is met: independent, fresh, same
  uid/region, in-order readings showing an increase. Only here do we say the
  delivery was verified.
* ``inconcluso``      — readings exist but cannot support any claim.
* ``error``           — a reading was invalid or failed.

The distinction the mission demands is explicit in the type: a *change observed*
is never silently promoted to *confirmed*. ``cambio_observado`` exists precisely
so the app can show "the counter moved" without claiming "we caused it".
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from enum import Enum

from .evidence import DispatchEvidence, EvidenceKind, caller_claim
from .verification import (
    LikeVerificationEngine,
    Observation,
    ObservationValidity,
    VerificationResult,
    VerificationVerdict,
)


class OperationOutcome(str, Enum):
    """The four operator-facing categories, plus the engine's confirmed case."""

    SIN_CAMBIO = "sin_cambio"
    CAMBIO_OBSERVADO = "cambio_observado"
    CONFIRMADO = "confirmado"
    INCONCLUSO = "inconcluso"
    ERROR = "error"


@dataclass(frozen=True)
class OperationClassification:
    """The honest, displayable result of one operation's verification."""

    outcome: OperationOutcome
    #: The measured delta, when the two readings were comparable.
    delta: int | None
    likes_before: int | None
    likes_after: int | None
    #: True only for :attr:`OperationOutcome.CONFIRMADO`.
    causal: bool
    reasons: tuple[str, ...]
    engine: VerificationResult
    #: The dispatch this comparison is meant to verify, when one was evidenced.
    #: Empty means no dispatch was claimed, so no movement can be attributed.
    dispatch_ref: str = ""
    #: The typed evidence behind ``dispatch_ref``. ``None`` means none was
    #: supplied (equivalent to no evidence). The kind decides whether a
    #: confirmation is even possible.
    evidence: DispatchEvidence | None = None

    def to_dict(self) -> dict:
        return {
            "outcome": self.outcome.value,
            "delta": self.delta,
            "likes_before": self.likes_before,
            "likes_after": self.likes_after,
            "causal": self.causal,
            "dispatch_ref": self.dispatch_ref,
            "evidence": self.evidence.to_dict() if self.evidence else None,
            "reasons": list(self.reasons),
            "engine": self.engine.to_dict(),
        }


def _is_error_reading(
    obs: Observation | None,
    engine: LikeVerificationEngine,
    now: dt.datetime | None,
) -> bool:
    if obs is None:
        return False
    # ``partial`` is set by the source itself; structural validity (negative,
    # non-integer) is only annotated by the engine, so the reading is assessed
    # here rather than trusting an unset ``validity`` field.
    if obs.partial:
        return True
    assessed = engine.assess(obs, now=now)
    return assessed.validity in {
        ObservationValidity.INCONSISTENTE,
        ObservationValidity.PARCIAL,
    }


def classify_operation_result(
    before: Observation | None,
    after: Observation | None,
    *,
    now: dt.datetime | None = None,
    engine: LikeVerificationEngine | None = None,
    max_plausible_jump: int | None = None,
    dispatch_ref: str = "",
    evidence: DispatchEvidence | None = None,
) -> OperationClassification:
    """Classify one operation's before/after readings for the operator.

    Composes :class:`LikeVerificationEngine`; it never overrides the engine's
    refusal to confirm. The only promotion it performs is *downward*: a
    ``CONFIRMADO`` engine verdict is kept, everything else is reported as a
    non-causal observation, an inconclusive result or an error.

    Confirmation needs **provider-produced evidence** (see
    :mod:`app.evidence`): an identifier the provider itself returned, tied to
    the same (uid, region) and fresh. A bare ``dispatch_ref`` is a *caller
    claim* -- whatever string the caller typed -- and can never confirm. This
    closes the gap M50 left open, where a caller-invented reference produced a
    false confirmation.
    """
    eng = engine or LikeVerificationEngine()
    result = eng.compare(before, after, now=now, max_plausible_jump=max_plausible_jump)

    # Resolve the evidence. A bare ``dispatch_ref`` with no typed evidence is a
    # caller claim: recorded for the audit trail, but too weak to confirm.
    if evidence is None and dispatch_ref:
        evidence = caller_claim(dispatch_ref)
    ref_for_display = (
        evidence.reference if evidence and evidence.reference else dispatch_ref
    )

    # Validate the evidence against the operation it is meant to explain. We use
    # the "after" reading's identity: that is the reading the increase is
    # measured on. With no reading there is nothing to attribute, so evidence is
    # not even consulted.
    evidence_ok = False
    evidence_reason = ""
    if evidence is not None and after is not None:
        evidence_ok, evidence_reason = evidence.validate(
            uid=after.uid, region=after.region, now=now
        )

    # A reading that is structurally invalid (inconsistent or partial) is an
    # error, not a measurement: report it as such before anything else.
    if _is_error_reading(before, eng, now) or _is_error_reading(after, eng, now):
        return OperationClassification(
            outcome=OperationOutcome.ERROR,
            delta=result.delta,
            likes_before=before.likes if before else None,
            likes_after=after.likes if after else None,
            causal=False,
            reasons=tuple(result.reasons) + ("Una lectura es invalida o parcial.",),
            engine=result,
            dispatch_ref=ref_for_display,
            evidence=evidence,
        )

    if result.verdict is VerificationVerdict.CONFIRMADO:
        # Causality requires *provider-produced* evidence to attribute the
        # increase to. A caller's own reference is a claim, not proof, so it
        # downgrades here too: the movement is real but is not ours.
        if not evidence_ok:
            reason = evidence_reason or (
                "El contador aumento, pero no hay evidencia de un envio propio "
                "que lo explique; el cambio se observa, no se atribuye."
            )
            return OperationClassification(
                outcome=OperationOutcome.CAMBIO_OBSERVADO,
                delta=result.delta,
                likes_before=result.before.likes if result.before else None,
                likes_after=result.after.likes if result.after else None,
                causal=False,
                reasons=tuple(result.reasons) + (reason,),
                engine=result,
                dispatch_ref=ref_for_display,
                evidence=evidence,
            )
        return OperationClassification(
            outcome=OperationOutcome.CONFIRMADO,
            delta=result.delta,
            likes_before=result.before.likes if result.before else None,
            likes_after=result.after.likes if result.after else None,
            causal=True,
            reasons=tuple(result.reasons) + (evidence_reason,),
            engine=result,
            dispatch_ref=ref_for_display,
            evidence=evidence,
        )

    if result.verdict is VerificationVerdict.SIN_CAMBIO:
        return OperationClassification(
            outcome=OperationOutcome.SIN_CAMBIO,
            delta=0,
            likes_before=result.before.likes if result.before else None,
            likes_after=result.after.likes if result.after else None,
            causal=False,
            reasons=result.reasons,
            engine=result,
            dispatch_ref=ref_for_display,
            evidence=evidence,
        )

    if result.verdict is VerificationVerdict.DESCENSO:
        return OperationClassification(
            outcome=OperationOutcome.CAMBIO_OBSERVADO,
            delta=result.delta,
            likes_before=result.before.likes if result.before else None,
            likes_after=result.after.likes if result.after else None,
            causal=False,
            reasons=tuple(result.reasons)
            + ("El contador disminuyo; el cambio se observa, no se atribuye.",),
            engine=result,
            dispatch_ref=ref_for_display,
            evidence=evidence,
        )

    if result.verdict is VerificationVerdict.INCONCLUSO:
        # An increase exists but is not attributable. This is the case the
        # mission calls "cambio_observado": report the movement, refuse the
        # causal claim.
        delta = result.delta
        outcome = (
            OperationOutcome.CAMBIO_OBSERVADO
            if delta is not None and delta > 0
            else OperationOutcome.INCONCLUSO
        )
        return OperationClassification(
            outcome=outcome,
            delta=delta,
            likes_before=result.before.likes if result.before else None,
            likes_after=result.after.likes if result.after else None,
            causal=False,
            reasons=result.reasons,
            engine=result,
            dispatch_ref=ref_for_display,
            evidence=evidence,
        )

    # NO_VERIFICABLE: nothing usable to compare.
    return OperationClassification(
        outcome=OperationOutcome.INCONCLUSO,
        delta=result.delta,
        likes_before=result.before.likes if result.before else None,
        likes_after=result.after.likes if result.after else None,
        causal=False,
        reasons=result.reasons,
        engine=result,
        dispatch_ref=ref_for_display,
        evidence=evidence,
    )


__all__ = [
    "OperationClassification",
    "OperationOutcome",
    "classify_operation_result",
]
