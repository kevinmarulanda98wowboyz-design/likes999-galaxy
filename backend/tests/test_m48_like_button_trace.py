"""Mission 48: the like-button trace's two testable findings.

1. Independence is declared, never assumed (the D48-1 defect): the audited
   public code reads and writes the counter through the *same* host, so its
   counter read is a self-report. The transport must refuse to claim
   independence in that shape.
2. The operator-facing classifier: a *change observed* is never silently
   promoted to *confirmed*.
"""

from __future__ import annotations

import datetime as dt

from app.evidence import caller_claim, provider_ack
from app.operation_verification import OperationOutcome, classify_operation_result
from app.providers.capabilities import Capability
from app.providers.gateway import can_confirm
from app.providers.native import HttpJsonTransport, Likes999NativeProvider
from app.verification import Observation, ObservationSource

NOW = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)


def _obs(likes, *, seconds_ago=60, source=ObservationSource.PROFILE_READ, region="BR", uid="1", partial=False):
    return Observation(
        uid=uid,
        region=region,
        likes=likes,
        source=source,
        observed_at=NOW - dt.timedelta(seconds=seconds_ago),
        partial=partial,
    )


# --------------------------------------------------------------------------- #
# D48-1 — independence must be declared AND structurally real
# --------------------------------------------------------------------------- #
def _transport(*, read_path, dispatch_path, independent=False):
    return HttpJsonTransport(
        base_url="https://same-service.example",
        api_key="k",
        read_path=read_path,
        dispatch_path=dispatch_path,
        independent_reads=independent,
    )


def test_same_path_transport_is_not_independent_even_if_requested():
    t = _transport(
        read_path="/v1/counter", dispatch_path="/v1/counter", independent=True
    )
    assert t.independent_reads is False


def test_same_host_different_path_can_be_independent_when_asserted():
    t = _transport(
        read_path="/GetPlayerPersonalShow", dispatch_path="/LikeProfile", independent=True
    )
    assert t.independent_reads is True


def test_independence_defaults_to_false():
    t = _transport(read_path="/a", dispatch_path="/b")
    assert t.independent_reads is False


def test_provider_does_not_declare_independent_verification_by_default():
    t = _transport(read_path="/GetPlayerPersonalShow", dispatch_path="/LikeProfile")
    provider = Likes999NativeProvider(transport=t, authorized=True)
    assert Capability.INDEPENDENT_VERIFICATION not in provider.declared_capabilities().capabilities
    assert can_confirm(provider.declared_capabilities()).allowed is False


def test_provider_declares_independent_verification_only_when_asserted():
    t = _transport(
        read_path="/GetPlayerPersonalShow", dispatch_path="/LikeProfile", independent=True
    )
    provider = Likes999NativeProvider(transport=t, authorized=True)
    assert Capability.INDEPENDENT_VERIFICATION in provider.declared_capabilities().capabilities


# --------------------------------------------------------------------------- #
# The classifier — the four operator-facing categories
# --------------------------------------------------------------------------- #
def test_confirmed_only_for_the_engine_contract():
    # Confirmation needs both the engine's contract *and* provider-produced
    # evidence (M51). A bare dispatch_ref is only a caller claim.
    c = classify_operation_result(
        _obs(1000),
        _obs(1100, seconds_ago=0),
        now=NOW,
        evidence=provider_ack("op-1", uid="1", region="BR", provider="sim", received_at=NOW),
    )
    assert c.outcome is OperationOutcome.CONFIRMADO
    assert c.causal is True
    assert c.delta == 100
    assert c.dispatch_ref == "op-1"


def test_increase_without_an_evidenced_dispatch_is_not_confirmed():
    # Same readings, no dispatch claimed: the movement is observed, not ours.
    c = classify_operation_result(_obs(1000), _obs(1100, seconds_ago=0), now=NOW)
    assert c.outcome is OperationOutcome.CAMBIO_OBSERVADO
    assert c.causal is False
    assert c.delta == 100


def test_sin_cambio_is_reported_as_no_change():
    c = classify_operation_result(_obs(1000), _obs(1000, seconds_ago=0), now=NOW)
    assert c.outcome is OperationOutcome.SIN_CAMBIO
    assert c.causal is False


def test_provider_self_report_is_cambio_observado_not_confirmed():
    c = classify_operation_result(
        _obs(1000),
        _obs(1100, seconds_ago=0, source=ObservationSource.PROVIDER_DISPATCH),
        now=NOW,
    )
    assert c.outcome is OperationOutcome.CAMBIO_OBSERVADO
    assert c.causal is False
    assert c.delta == 100  # the movement is shown, not attributed


def test_decrease_is_cambio_observado_not_confirmed():
    c = classify_operation_result(_obs(1000), _obs(900, seconds_ago=0), now=NOW)
    assert c.outcome is OperationOutcome.CAMBIO_OBSERVADO
    assert c.causal is False


def test_partial_reading_is_an_error():
    c = classify_operation_result(_obs(1000), _obs(1100, seconds_ago=0, partial=True), now=NOW)
    assert c.outcome is OperationOutcome.ERROR
    assert c.causal is False


def test_negative_reading_is_an_error():
    c = classify_operation_result(_obs(1000), _obs(-5, seconds_ago=0), now=NOW)
    assert c.outcome is OperationOutcome.ERROR


def test_no_readings_is_inconcluso():
    c = classify_operation_result(None, None, now=NOW)
    assert c.outcome is OperationOutcome.INCONCLUSO
    assert c.causal is False


def test_cross_region_is_inconcluso():
    c = classify_operation_result(_obs(1000), _obs(1100, seconds_ago=0, region="US"), now=NOW)
    assert c.outcome is OperationOutcome.INCONCLUSO


def test_classification_serialises_stably():
    payload = classify_operation_result(_obs(1000), _obs(1100, seconds_ago=0), now=NOW).to_dict()
    assert set(payload) == {
        "outcome",
        "delta",
        "likes_before",
        "likes_after",
        "causal",
        "dispatch_ref",
        "evidence",
        "reasons",
        "engine",
    }
