"""M62C — the eight-state result taxonomy, and its mapping onto real engines.

The mission names eight operator-facing results. They are **not** a new
vocabulary to compete with the existing ones; they are the *union* of the states
the pipeline already produces, given stable names, plus an explicit rule for how
each maps onto the canonical classifiers:

* :mod:`app.verification` — the engine that refuses to confirm without an
  independent, fresh, same-uid/region, in-order increase.
* :mod:`app.operation_verification` — the four operator categories
  (``sin_cambio``, ``cambio_observado``, ``confirmado``, ``inconcluso``,
  ``error``).
* :mod:`app.observation_ledger` — the forensic chain
  (``sin_datos``, ``cambio_observado``, ``correlacion_temporal``,
  ``discrepancia``, ``inconcluso``, ``error``).
* :class:`app.domain.ProviderOutcome` — what the adapter reported
  (``aceptado``, ``rechazado``, ``error``, ``simulado``).

Why a mapping module instead of another classifier
--------------------------------------------------
Writing a second classifier would let the two disagree, and the disagreement
would be invisible. Instead this module is a **pure function** from
``(provider outcome, engine verdict, measured delta, evidence kind)`` to one of
the eight names, and it is tested against the real engines' outputs. The rule
that matters is enforced once, here:

    A provider saying ``aceptado`` (or a 2xx, or ``success: true``, or a claimed
    count, or ``before + added == after``) is **never** ``confirmado_independientemente``.
    Only a measured change on an *independent* source, with matching identity and
    region, is.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ResultState(str, Enum):
    """The eight results the mission requires, with honest semantics."""

    #: No reading at all: the source was never consulted or returned nothing.
    SIN_DATOS = "sin_datos"
    #: A reading or the transport failed (auth, rate limit, 5xx, timeout...).
    ERROR = "error"
    #: Readings exist but cannot support any claim (stale, weak baseline,
    #: mismatched identity, out-of-order, or a jump too large to attribute).
    INCONCLUSO = "inconcluso"
    #: The provider explicitly refused the operation.
    SOLICITUD_RECHAZADA = "solicitud_rechazada"
    #: The provider accepted it. This is the provider's *claim*, never proof.
    ACEPTADO_POR_PROVEEDOR = "aceptado_por_proveedor"
    #: The counter moved, but the change is not attributable to us.
    CAMBIO_OBSERVADO = "cambio_observado"
    #: What was declared and what was measured disagree.
    DISCREPANCIA = "discrepancia"
    #: An independent source measured a change we can attribute: the only state
    #: that says the delivery happened.
    CONFIRMADO_INDEPENDIENTEMENTE = "confirmado_independientemente"


#: States, strongest last. Used to keep "never promote" assertions readable.
ORDER = tuple(state.value for state in ResultState)

#: States that may never be reached from a provider claim alone.
NON_CONFIRMING = frozenset(
    {
        ResultState.SIN_DATOS.value,
        ResultState.ERROR.value,
        ResultState.INCONCLUSO.value,
        ResultState.SOLICITUD_RECHAZADA.value,
        ResultState.ACEPTADO_POR_PROVEEDOR.value,
        ResultState.CAMBIO_OBSERVADO.value,
        ResultState.DISCREPANCIA.value,
    }
)


@dataclass(frozen=True)
class ResultInputs:
    """Everything the mapping is allowed to look at. Nothing is inferred."""

    #: Provider adapter outcome, as a plain string (``aceptado`` etc.).
    provider_outcome: str = ""
    #: Canonical engine verdict, as a plain string (``confirmado`` etc.).
    engine_verdict: str = ""
    #: The operator-facing outcome (``app.operation_verification``), as a plain
    #: string. Needed because the engine returns *no* verdict when a reading pair
    #: is not comparable (e.g. a uid mismatch), while the operator outcome still
    #: distinguishes "consulted but inconclusive" from "never consulted".
    operator_outcome: str = ""
    #: Ledger verdict, when the forensic chain is what is being classified.
    ledger_state: str = ""
    #: Measured delta, when two comparable readings exist.
    measured_delta: int | None = None
    #: Declared amount, when the provider stated one.
    declared_added: int | None = None
    #: Evidence kind: ``none``, ``caller_claim``, ``provider_ack``, ``signed``.
    evidence_kind: str = ""
    #: Whether the reading that measured the change was independent of the
    #: dispatch path. ``False`` (or unknown) forbids confirmation.
    independent_reading: bool = False
    #: Whether the two readings share uid and region.
    identity_matches: bool = True
    #: Whether the transport itself failed.
    transport_error: bool = False


@dataclass
class ResultClassification:
    """The mapped state, with the reasons that produced it."""

    state: str
    reasons: tuple[str, ...] = ()
    measured_delta: int | None = None
    declared_added: int | None = None

    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "reasons": list(self.reasons),
            "measured_delta": self.measured_delta,
            "declared_added": self.declared_added,
            "is_confirmed": self.state == ResultState.CONFIRMADO_INDEPENDIENTEMENTE.value,
        }


def _reject(reason: str) -> ResultClassification:
    return ResultClassification(ResultState.SOLICITUD_RECHAZADA.value, (reason,))


def classify(inputs: ResultInputs) -> ResultClassification:
    """Map the pipeline's outputs onto exactly one of the eight states.

    The order of the checks *is* the policy, and it is fail-closed:

    1. a transport error is ``error``;
    2. an explicit provider refusal is ``solicitud_rechazada``;
    3. nothing to look at is ``sin_datos``;
    4. an independent, attributable increase is the *only* confirmation;
    5. a measured change without attribution is ``cambio_observado``;
    6. declared-vs-measured disagreement is ``discrepancia``;
    7. a provider acceptance with no measurement is ``aceptado_por_proveedor``;
    8. anything left is ``inconcluso``.
    """
    outcome = (inputs.provider_outcome or "").strip().lower()
    verdict = (inputs.engine_verdict or "").strip().lower()
    operator = (inputs.operator_outcome or "").strip().lower()
    ledger = (inputs.ledger_state or "").strip().lower()
    evidence = (inputs.evidence_kind or "none").strip().lower()

    if inputs.transport_error or verdict == "error" or ledger == "error":
        return ResultClassification(
            ResultState.ERROR.value,
            ("el transporte o la lectura fallo",),
            inputs.measured_delta,
            inputs.declared_added,
        )

    if outcome == "rechazado" or ledger == "solicitud_rechazada":
        return _reject("el proveedor rechazo la operacion")

    consulted = bool(operator) or verdict not in ("", "no_verificable")
    no_reading = (
        not consulted
        and ledger in ("", "sin_datos")
        and inputs.measured_delta is None
        and not outcome
    )
    if no_reading:
        return ResultClassification(
            ResultState.SIN_DATOS.value,
            ("no hay ninguna lectura con la que decidir",),
        )

    delta = inputs.measured_delta
    identity_ok = inputs.identity_matches

    if delta is not None and delta > 0 and identity_ok:
        # Confirmation needs BOTH an independent reading and real evidence of a
        # dispatch. A caller's own string is not evidence; neither is the
        # provider merely saying it accepted.
        strong_evidence = evidence in ("provider_ack", "signed")
        agrees = inputs.declared_added is None or inputs.declared_added == delta
        if (
            inputs.independent_reading
            and strong_evidence
            and verdict == "confirmado"
            and agrees
        ):
            return ResultClassification(
                ResultState.CONFIRMADO_INDEPENDIENTEMENTE.value,
                (
                    "lectura independiente",
                    f"evidencia={evidence}",
                    "identidad y region coinciden",
                    "lo medido coincide con lo declarado",
                ),
                delta,
                inputs.declared_added,
            )
        # A confirmed measurement that disagrees with the declared amount is a
        # discrepancy, not a confirmation: the provider's claim is falsified by
        # our own measurement.
        if inputs.declared_added is not None and not agrees:
            return ResultClassification(
                ResultState.DISCREPANCIA.value,
                (
                    f"se declaro {inputs.declared_added} y se midio {delta}",
                    "la medicion manda",
                ),
                delta,
                inputs.declared_added,
            )
        reasons = ["el contador aumento"]
        if not inputs.independent_reading:
            reasons.append("la lectura no es independiente del envio")
        if not strong_evidence:
            reasons.append(f"evidencia insuficiente ({evidence})")
        return ResultClassification(
            ResultState.CAMBIO_OBSERVADO.value,
            tuple(reasons),
            delta,
            inputs.declared_added,
        )

    if delta == 0:
        if inputs.declared_added:
            return ResultClassification(
                ResultState.DISCREPANCIA.value,
                ("se declaro un envio y el contador no se movio",),
                0,
                inputs.declared_added,
            )
        return ResultClassification(
            ResultState.SIN_DATOS.value,
            ("contador sin movimiento",),
            0,
            inputs.declared_added,
        )

    if delta is not None and delta < 0:
        return ResultClassification(
            ResultState.DISCREPANCIA.value,
            ("el contador disminuyo",),
            delta,
            inputs.declared_added,
        )

    if (
        delta is not None
        and inputs.declared_added is not None
        and delta != inputs.declared_added
    ):
        return ResultClassification(
            ResultState.DISCREPANCIA.value,
            ("lo medido no coincide con lo declarado",),
            delta,
            inputs.declared_added,
        )

    if ledger == "discrepancia":
        return ResultClassification(
            ResultState.DISCREPANCIA.value,
            ("el libro forense lo clasifica como discrepancia",),
            delta,
            inputs.declared_added,
        )

    if outcome == "aceptado":
        return ResultClassification(
            ResultState.ACEPTADO_POR_PROVEEDOR.value,
            ("el proveedor acepto; no es prueba de entrega",),
            delta,
            inputs.declared_added,
        )

    if outcome == "simulado":
        return ResultClassification(
            ResultState.ACEPTADO_POR_PROVEEDOR.value,
            ("modo simulado: no hubo efecto real",),
            delta,
            inputs.declared_added,
        )

    return ResultClassification(
        ResultState.INCONCLUSO.value,
        ("las lecturas no permiten ninguna afirmacion",),
        delta,
        inputs.declared_added,
    )


def from_classification(obj: object, **overrides: object) -> ResultClassification:
    """Adapt an :class:`app.operation_verification.OperationClassification`.

    Kept as a thin adapter so the mapping stays a pure function and the engine
    keeps owning its own rules.
    """
    outcome = getattr(getattr(obj, "outcome", None), "value", "")
    engine = getattr(getattr(obj, "engine", None), "verdict", None)
    verdict = getattr(engine, "value", "")
    evidence = getattr(getattr(obj, "evidence", None), "kind", None)
    evidence_kind = getattr(evidence, "value", "none")
    delta = getattr(obj, "delta", None)
    inputs = ResultInputs(
        provider_outcome=str(overrides.get("provider_outcome", "")),
        engine_verdict=str(verdict),
        measured_delta=delta,
        evidence_kind=str(evidence_kind),
        independent_reading=bool(overrides.get("independent_reading", False)),
        identity_matches=bool(overrides.get("identity_matches", True)),
        transport_error=bool(overrides.get("transport_error", False)),
    )
    result = classify(inputs)
    return ResultClassification(
        state=result.state,
        reasons=tuple(result.reasons) + (f"motor={outcome}",),
        measured_delta=result.measured_delta,
        declared_added=result.declared_added,
    )


__all__ = [
    "NON_CONFIRMING",
    "ORDER",
    "ResultClassification",
    "ResultInputs",
    "ResultState",
    "classify",
    "from_classification",
]
