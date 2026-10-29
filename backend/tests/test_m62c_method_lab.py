"""M62C — tests for the Galaxy Method Lab and the eight-state result taxonomy.

Everything here is offline: loopback only, no external host, no key, no account
and no dispatch. The tests pin the two things M62C adds:

1. :mod:`app.result_taxonomy` maps the pipeline's real outputs onto the eight
   states, and **never** promotes a provider claim to a confirmed delivery.
2. The lab composes the real modules (sandbox -> read path -> engine -> ledger)
   and its scenarios reach the states it claims.
"""

from __future__ import annotations

import dataclasses
import datetime as dt

from app.evidence import provider_ack
from app.observation_ledger import ObservationLedger
from app.operation_verification import classify_operation_result
from app.result_taxonomy import (
    NON_CONFIRMING,
    ORDER,
    ResultInputs,
    ResultState,
    classify,
    from_classification,
)
from scripts.m62c_method_lab import run

# --------------------------------------------------------------------------- #
# The taxonomy
# --------------------------------------------------------------------------- #


def test_order_lists_the_eight_states():
    assert len(ORDER) == 8
    assert ResultState.CONFIRMADO_INDEPENDIENTEMENTE.value in ORDER


def test_provider_claim_alone_is_never_confirmed():
    """The whole point: ``aceptado`` is a claim, not a delivery."""
    result = classify(ResultInputs(provider_outcome="aceptado"))
    assert result.state == ResultState.ACEPTADO_POR_PROVEEDOR.value
    assert result.state in NON_CONFIRMING
    assert result.to_dict()["is_confirmed"] is False


def test_two_hundred_style_success_with_no_reading_is_not_confirmed():
    """A ``success: true`` with no measurement stays unconfirmed."""
    result = classify(ResultInputs(provider_outcome="aceptado", measured_delta=None))
    assert result.state == ResultState.ACEPTADO_POR_PROVEEDOR.value
    assert not result.to_dict()["is_confirmed"]


def test_caller_claim_cannot_confirm_even_with_an_increase():
    result = classify(
        ResultInputs(
            provider_outcome="aceptado",
            engine_verdict="confirmado",
            measured_delta=100,
            evidence_kind="caller_claim",
            independent_reading=True,
        )
    )
    assert result.state == ResultState.CAMBIO_OBSERVADO.value


def test_non_independent_reading_cannot_confirm():
    result = classify(
        ResultInputs(
            provider_outcome="aceptado",
            engine_verdict="confirmado",
            measured_delta=100,
            evidence_kind="provider_ack",
            independent_reading=False,
        )
    )
    assert result.state == ResultState.CAMBIO_OBSERVADO.value


def test_confirmation_requires_independent_reading_and_strong_evidence():
    result = classify(
        ResultInputs(
            provider_outcome="aceptado",
            engine_verdict="confirmado",
            measured_delta=100,
            evidence_kind="provider_ack",
            independent_reading=True,
            identity_matches=True,
        )
    )
    assert result.state == ResultState.CONFIRMADO_INDEPENDIENTEMENTE.value
    assert result.to_dict()["is_confirmed"] is True


def test_declared_mismatch_beats_confirmation():
    """A confirmed measurement that contradicts the claim is a discrepancy."""
    result = classify(
        ResultInputs(
            provider_outcome="aceptado",
            engine_verdict="confirmado",
            measured_delta=50,
            declared_added=100,
            evidence_kind="provider_ack",
            independent_reading=True,
        )
    )
    assert result.state == ResultState.DISCREPANCIA.value
    assert not result.to_dict()["is_confirmed"]


def test_agreement_with_the_claim_still_confirms():
    result = classify(
        ResultInputs(
            provider_outcome="aceptado",
            engine_verdict="confirmado",
            measured_delta=100,
            declared_added=100,
            evidence_kind="provider_ack",
            independent_reading=True,
        )
    )
    assert result.state == ResultState.CONFIRMADO_INDEPENDIENTEMENTE.value


def test_zero_delta_with_a_claim_is_a_discrepancy():
    result = classify(ResultInputs(provider_outcome="aceptado", measured_delta=0, declared_added=100))
    assert result.state == ResultState.DISCREPANCIA.value


def test_zero_delta_without_a_claim_is_sin_datos():
    result = classify(ResultInputs(provider_outcome="aceptado", measured_delta=0))
    assert result.state == ResultState.SIN_DATOS.value


def test_decreasing_counter_is_a_discrepancy():
    result = classify(ResultInputs(measured_delta=-5))
    assert result.state == ResultState.DISCREPANCIA.value


def test_transport_error_is_error():
    result = classify(ResultInputs(transport_error=True))
    assert result.state == ResultState.ERROR.value


def test_provider_rejection_is_rejection():
    result = classify(ResultInputs(provider_outcome="rechazado"))
    assert result.state == ResultState.SOLICITUD_RECHAZADA.value


def test_no_readings_is_sin_datos():
    assert classify(ResultInputs()).state == ResultState.SIN_DATOS.value


def test_consulted_but_incomparable_is_inconcluso_not_sin_datos():
    """A uid mismatch was consulted; it must not look like 'never asked'."""
    result = classify(
        ResultInputs(
            operator_outcome="inconcluso",
            engine_verdict="",
            identity_matches=False,
            measured_delta=None,
        )
    )
    assert result.state == ResultState.INCONCLUSO.value


def test_identity_mismatch_is_inconcluso_even_with_a_delta():
    """A change measured on a different account is not a change for this uid."""
    result = classify(
        ResultInputs(
            operator_outcome="inconcluso",
            engine_verdict="confirmado",
            measured_delta=100,
            evidence_kind="provider_ack",
            independent_reading=True,
            identity_matches=False,
        )
    )
    assert result.state == ResultState.INCONCLUSO.value


def test_no_state_outside_order_is_ever_returned():
    probes = [
        ResultInputs(),
        ResultInputs(provider_outcome="aceptado"),
        ResultInputs(provider_outcome="rechazado"),
        ResultInputs(transport_error=True),
        ResultInputs(measured_delta=0),
        ResultInputs(measured_delta=-1),
        ResultInputs(measured_delta=7),
        ResultInputs(ledger_state="correlacion_temporal"),
        ResultInputs(ledger_state="discrepancia"),
    ]
    for probe in probes:
        assert classify(probe).state in ORDER


def test_simulated_outcome_never_confirms():
    result = classify(ResultInputs(provider_outcome="simulado"))
    assert result.to_dict()["is_confirmed"] is False


# --------------------------------------------------------------------------- #
# The adapter onto the canonical classifier
# --------------------------------------------------------------------------- #


def _reading(likes: int, uid: str = "7340922937", region: str = "BR"):
    from app.verification import Observation, ObservationSource

    return Observation(
        uid=uid,
        region=region,
        likes=likes,
        source=ObservationSource.PROFILE_READ,
        observed_at=dt.datetime.now(dt.timezone.utc),
    )


def test_adapter_reads_the_real_engine_verdict():
    cls = classify_operation_result(
        _reading(1000),
        _reading(1100),
        evidence=provider_ack("p-1", uid="7340922937", region="BR", provider="sandbox", received_at=dt.datetime.now(dt.timezone.utc)),
    )
    mapped = from_classification(cls, independent_reading=True)
    assert mapped.state == ResultState.CONFIRMADO_INDEPENDIENTEMENTE.value


def test_adapter_downgrades_a_change_with_no_evidence():
    cls = classify_operation_result(_reading(1000), _reading(1100), dispatch_ref="typed-by-caller")
    mapped = from_classification(cls, independent_reading=False)
    assert mapped.state == ResultState.CAMBIO_OBSERVADO.value


# --------------------------------------------------------------------------- #
# The lab
# --------------------------------------------------------------------------- #


def test_lab_runs_offline_and_all_scenarios_match():
    report = run()
    assert report["summary"]["total"] >= 13
    assert report["summary"]["failed"] == 0, report["summary"]
    assert report["invariants"]["dry_run"] is True
    assert report["invariants"]["ready_for_real_dispatch"] is False


def test_lab_never_claims_a_real_dispatch():
    report = run()
    assert report["invariants"]["provider"] == "simulated"
    for scenario in report["scenarios"]:
        assert scenario["state"] in ORDER


def test_lab_ledger_refuses_to_confirm_on_a_non_real_source():
    report = run()
    ledger = next(s for s in report["scenarios"] if s["scenario"] == "libro_forense_encadenado")
    assert ledger["state"] == "inconcluso"
    assert ledger["chain_ok"] is True


def test_lab_detects_tampering():
    report = run()
    tamper = next(s for s in report["scenarios"] if s["scenario"] == "manipulacion_detectada")
    assert tamper["match"] is True


def test_lab_reaches_every_state_the_mission_names():
    report = run()
    reached = {s["state"] for s in report["scenarios"]}
    # The lab demonstrates all eight, either directly or through the ledger.
    for state in ORDER:
        assert state in reached, f"el laboratorio no alcanza {state}"


def test_ledger_records_are_immutable():
    ledger = ObservationLedger(uid="1", region="BR")
    ledger.add_note("una observacion")
    with __import__("pytest").raises(dataclasses.FrozenInstanceError):
        ledger.records[0].note = "alterado"  # type: ignore[misc]
