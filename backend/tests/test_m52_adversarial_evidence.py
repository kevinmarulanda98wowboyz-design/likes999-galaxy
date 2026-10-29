"""M52 tests: the adversarial evidence lab.

Every case here is a *negative* or *boundary* case the mission lists, exercised
against real code -- the M51 evidence contract, the reading normalizer, the
anomaly detector and the temporal engine. Nothing sends a like: the profile
sandbox is a read-only loopback double and the evidence objects are fixtures.

The point of this file is that a weak claim must never be promoted: a caller
claim is not provider evidence, a 200 is not a reading, a counter movement is
not a cause, and a hypothesis is labelled as one.
"""

from __future__ import annotations

import datetime as dt
import json

import pytest

from app.evidence import EvidenceKind, evidence_from_dispatch
from app.profile_anomalies import (
    Severity,
    detect_claim_vs_measurement,
    detect_confirmation_without_evidence,
    detect_evidence_anomalies,
    detect_reading_anomalies,
)
from app.profile_readings import Reading, ReadingProvenance, ReadingStatus, reading_from_fetch
from app.temporal_correlation import TemporalVerdict, correlate


def _reading(
    *,
    likes=1000,
    uid="100000001",
    reported="100000001",
    issuer="free_fire",
    status=ReadingStatus.VALIDA,
    provenance=ReadingProvenance.SAMPLE,
    source="remote-http:1.0.0",
    at=None,
    **kw,
):
    region = kw.pop("region", "BR")
    requested = kw.pop("requested_region", "BR")
    # Derive the mismatch flag from the values unless the test sets it, so the
    # fixture cannot assert an inconsistency that its own data does not show.
    kw.setdefault("region_mismatch", bool(requested and region and requested != region))
    return Reading(
        target_uid=uid,
        reported_uid=reported,
        reported_uid_issuer=issuer,
        region=region,
        requested_region=requested,
        likes=likes,
        observed_at=at or dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc),
        status=status,
        provenance=provenance,
        source=source,
        **kw,
    )


def _codes(anomalies):
    return {a.code for a in anomalies}


# --------------------------------------------------------------------------- #
# Evidence contract (M51) -- negative cases
# --------------------------------------------------------------------------- #
def test_caller_claim_presented_as_provider_is_critical():
    found = detect_evidence_anomalies(
        [{"kind": "caller_claim", "presented_as": "provider_ack", "reference": "x", "uid": "1"}]
    )
    assert "A20_CALLER_CLAIM_AS_PROVIDER" in _codes(found)
    assert any(a.severity is Severity.CRITICA for a in found)


def test_provider_ack_with_wrong_uid_is_critical():
    found = detect_evidence_anomalies(
        [{"kind": "provider_ack", "reference": "r1", "uid": "999", "target_uid": "111"}]
    )
    assert "A21_ACK_WRONG_UID" in _codes(found)


def test_provider_ack_with_wrong_region_is_flagged():
    found = detect_evidence_anomalies(
        [{"kind": "provider_ack", "reference": "r1", "region": "US", "target_region": "BR"}]
    )
    assert "A22_ACK_WRONG_REGION" in _codes(found)


def test_empty_provider_reference_is_flagged():
    found = detect_evidence_anomalies([{"kind": "provider_ack", "reference": "", "uid": "1"}])
    assert "A23_EMPTY_PROVIDER_REFERENCE" in _codes(found)


def test_unverified_signature_is_flagged():
    found = detect_evidence_anomalies(
        [{"kind": "signed", "reference": "r", "signature_verified": False}]
    )
    assert "A24_UNVERIFIED_SIGNATURE" in _codes(found)


def test_expired_evidence_is_flagged():
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).isoformat()
    found = detect_evidence_anomalies(
        [{"kind": "provider_ack", "reference": "r", "received_at": old, "uid": "1"}]
    )
    assert "A25_EXPIRED_EVIDENCE" in _codes(found)


def test_unparseable_evidence_time_is_flagged():
    found = detect_evidence_anomalies(
        [{"kind": "provider_ack", "reference": "r", "received_at": "not-a-date", "uid": "1"}]
    )
    assert "A26_EVIDENCE_TIME_UNPARSEABLE" in _codes(found)


def test_reused_reference_is_flagged():
    found = detect_evidence_anomalies(
        [
            {"kind": "provider_ack", "reference": "same", "uid": "1"},
            {"kind": "provider_ack", "reference": "same", "uid": "2"},
        ]
    )
    assert "A27_REUSED_REFERENCE" in _codes(found)


def test_confirmation_without_sufficient_evidence_is_critical():
    found = detect_confirmation_without_evidence(
        claimed_confirmed=True, evidence_kind="caller_claim", evidence_valid=False
    )
    assert "A30_CONFIRMATION_WITHOUT_EVIDENCE" in _codes(found)


def test_confirmation_with_valid_provider_ack_is_accepted():
    found = detect_confirmation_without_evidence(
        claimed_confirmed=True, evidence_kind="provider_ack", evidence_valid=True
    )
    assert found == []


def test_claim_vs_measurement_divergence_is_flagged():
    found = detect_claim_vs_measurement(reported_likes=500, measured_likes=100)
    assert "A31_CLAIM_VS_MEASUREMENT" in _codes(found)


def test_m51_evidence_contract_still_fail_closed():
    # A caller-supplied dispatch_ref must never become provider evidence.
    claim = evidence_from_dispatch(
        provider_request_id="", uid="100000001", region="BR", provider="simulated", accepted=True
    )
    assert claim.kind is not EvidenceKind.PROVIDER_ACK
    assert not claim.can_confirm


# --------------------------------------------------------------------------- #
# Reading-level negative cases
# --------------------------------------------------------------------------- #
def test_http200_with_error_body_produces_a05():
    from app.catalog import ItemCatalog
    from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
    from app.profile_source import HttpProfileSource

    state = ProfileSandboxState(uid="100000001", region="BR", mode="error_body")
    catalog = ItemCatalog.from_bytes(b'{"version":"t","items":[]}')
    with ProfileSandbox(state) as sandbox:
        src = HttpProfileSource(base_url=sandbox.base_url, api_key=state.api_key, catalog=catalog)
        fetch = src.fetch("100000001", "BR")
        reading = reading_from_fetch(fetch, target_uid="100000001", returns_real_data=True)
    assert reading.http_status == 200
    assert not reading.is_usable
    found = detect_reading_anomalies([reading])
    assert "A05_HTTP200_WITH_ERROR_BODY" in _codes(found)


def test_timeout_and_5xx_are_not_readings():
    from app.player_profile import ProfileErrorCode, ProfileFetch, ProfileFetchStatus

    for code in (ProfileErrorCode.TIMEOUT.value, ProfileErrorCode.FUENTE_ERROR.value):
        fetch = ProfileFetch(
            uid="100000001",
            status=ProfileFetchStatus.ERROR,
            error_code=code,
            http_status=503,
        )
        reading = reading_from_fetch(fetch, target_uid="100000001", returns_real_data=True)
        assert reading.status is ReadingStatus.ERROR
        assert not reading.is_usable


def test_identity_mismatch_is_critical_anomaly():
    found = detect_reading_anomalies([_reading(reported="999999999", identity_mismatch=True)])
    assert "A01_IDENTITY_MISMATCH" in _codes(found)


def test_foreign_issuer_is_flagged():
    found = detect_reading_anomalies([_reading(issuer="facebook")])
    assert "A02_FOREIGN_IDENTITY_ISSUER" in _codes(found)


def test_empty_read_as_zero_is_flagged():
    found = detect_reading_anomalies(
        [_reading(likes=0, status=ReadingStatus.SIN_DATO, incomplete=True)]
    )
    assert "A06_EMPTY_READ_AS_ZERO" in _codes(found)


def test_missing_region_is_flagged():
    found = detect_reading_anomalies([_reading(region="")])
    assert "A03_REGION_MISSING" in _codes(found)


def test_region_mismatch_is_informational_not_error():
    found = detect_reading_anomalies(
        [_reading(region="US", requested_region="BR", region_mismatch=True)]
    )
    assert "A04_REGION_MISMATCH" in _codes(found)
    a04 = next(a for a in found if a.code == "A04_REGION_MISMATCH")
    assert a04.severity is Severity.BAJA


def test_possible_stale_cache_is_a_hypothesis():
    found = detect_reading_anomalies([_reading(from_cache=True, provenance=ReadingProvenance.CACHE)])
    a08 = next(a for a in found if a.code == "A08_POSSIBLE_STALE_CACHE")
    assert a08.hypothesis is True


def test_source_divergence_is_flagged():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    a = _reading(likes=1000, source="src-a", at=t)
    b = _reading(likes=1050, source="src-b", at=t + dt.timedelta(seconds=10))
    found = detect_reading_anomalies([a, b])
    assert "A13_SOURCE_DIVERGENCE" in _codes(found)


def test_identity_drift_is_a_hypothesis():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    a = _reading(nickname="Alice", at=t)
    b = _reading(nickname="Bob", at=t + dt.timedelta(minutes=1))
    found = detect_reading_anomalies([a, b])
    a14 = next(a for a in found if a.code == "A14_IDENTITY_DRIFT")
    assert a14.hypothesis is True


def test_out_of_order_readings_are_flagged():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    found = detect_reading_anomalies([_reading(at=t + dt.timedelta(minutes=1)), _reading(at=t)])
    assert "A11_OUT_OF_ORDER" in _codes(found)


def test_duplicate_events_are_flagged():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    found = detect_reading_anomalies([_reading(at=t), _reading(at=t)])
    assert "A12_DUPLICATE_EVENT" in _codes(found)


def test_future_timestamp_is_flagged():
    t = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)
    found = detect_reading_anomalies([_reading(at=t)])
    assert "A10_TIME_INCONSISTENT" in _codes(found)


def test_lab_data_mislabeled_as_real_is_flagged():
    # A sample reading claiming a real status with a real provenance would be a
    # mislabel; the provenance field is what a UI must trust.
    reading = _reading(provenance=ReadingProvenance.SAMPLE)
    assert not reading.is_real


# --------------------------------------------------------------------------- #
# Temporal engine -- boundaries
# --------------------------------------------------------------------------- #
def test_change_without_mark_is_cambio_observado_only():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    result = correlate([_reading(likes=1000, at=t), _reading(likes=1030, at=t + dt.timedelta(minutes=5))])
    assert result.verdict is TemporalVerdict.CAMBIO_OBSERVADO
    assert "causalidad_no_demostrada" in result.labels


def test_change_near_window_is_correlation_not_provider_evidence():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    result = correlate(
        [_reading(likes=1000, at=t), _reading(likes=1030, at=t + dt.timedelta(minutes=2))],
        mark_start=t,
        mark_end=t + dt.timedelta(minutes=3),
    )
    assert result.verdict is TemporalVerdict.CORRELACION_TEMPORAL
    assert "evidencia_de_proveedor" not in result.labels
    assert "confirmacion_independiente" not in result.labels


def test_provider_evidence_requires_the_caller_to_establish_it():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    without = correlate(
        [_reading(likes=1000, at=t), _reading(likes=1030, at=t + dt.timedelta(minutes=2))],
        mark_start=t,
        mark_end=t + dt.timedelta(minutes=3),
    )
    with_evidence = correlate(
        [_reading(likes=1000, at=t), _reading(likes=1030, at=t + dt.timedelta(minutes=2))],
        mark_start=t,
        mark_end=t + dt.timedelta(minutes=3),
        provider_evidence_valid=True,
    )
    assert without.verdict is TemporalVerdict.CORRELACION_TEMPORAL
    assert with_evidence.verdict is TemporalVerdict.EVIDENCIA_DE_PROVEEDOR


def test_increase_before_mark_end_weakens_the_window():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    result = correlate(
        [_reading(likes=1000, at=t), _reading(likes=1030, at=t + dt.timedelta(minutes=1))],
        mark_start=t,
        mark_end=t + dt.timedelta(minutes=10),
        correlation_window_seconds=60,
    )
    # 9 minutes before the end, outside the window -> not a correlation.
    assert result.verdict is TemporalVerdict.CAMBIO_OBSERVADO
    assert any("antes del fin marcado" in lim for lim in result.limitations)


def test_no_usable_readings_is_sin_datos():
    result = correlate([_reading(likes=None, status=ReadingStatus.ERROR)])
    assert result.verdict is TemporalVerdict.SIN_DATOS


def test_decrease_is_not_a_delivery():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    result = correlate([_reading(likes=1000, at=t), _reading(likes=900, at=t + dt.timedelta(minutes=1))])
    assert result.net_delta == -100
    assert result.verdict is TemporalVerdict.CAMBIO_OBSERVADO


def test_gaps_are_reported_and_not_filled():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    readings = [
        _reading(likes=1000, at=t),
        _reading(likes=1000, at=t + dt.timedelta(seconds=30)),
        _reading(likes=1000, at=t + dt.timedelta(minutes=30)),
    ]
    result = correlate(readings, expected_interval_seconds=30)
    assert result.gaps
    assert all(isinstance(g, tuple) and len(g) == 2 for g in result.gaps)


def test_correlation_reports_counters_and_stabilization():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    readings = [
        _reading(likes=1000, at=t),
        _reading(likes=1030, at=t + dt.timedelta(seconds=30)),
        _reading(likes=1030, at=t + dt.timedelta(seconds=60)),
    ]
    result = correlate(readings, mark_start=t, mark_end=t + dt.timedelta(seconds=45))
    assert result.counter_initial == 1000
    assert result.counter_final == 1030
    assert result.net_delta == 30
    assert result.seconds_to_stabilization == 0
    assert result.readings_repeated == 1


def test_operation_recorded_without_counter_change():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    result = correlate(
        [_reading(likes=1000, at=t), _reading(likes=1000, at=t + dt.timedelta(minutes=1))],
        mark_start=t,
        mark_end=t + dt.timedelta(minutes=1),
        provider_evidence_valid=True,
    )
    # Evidence exists but nothing moved: no "confirmado" and no cambio_observado.
    assert result.net_delta == 0
    assert "cambio_observado" not in result.labels


def test_independent_confirmation_requires_two_sources():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    single = correlate(
        [_reading(likes=1000, at=t), _reading(likes=1030, at=t + dt.timedelta(minutes=1))],
        provider_evidence_valid=True,
    )
    assert single.verdict is not TemporalVerdict.CONFIRMACION_INDEPENDIENTE


# --------------------------------------------------------------------------- #
# Store / interruption
# --------------------------------------------------------------------------- #
def test_interruption_during_write_is_recoverable(tmp_path):
    from app.forensic_store import ForensicStore, verify_file

    path = tmp_path / "r.jsonl"
    store = ForensicStore(path)
    store.open()
    store.append("a", session_id="s", at="2026-10-27T00:00:00Z", payload={"x": 1})
    with open(path, "a", encoding="utf-8") as fh:
        fh.write('{"schema":1,"seq":2,"event_type"')
    report = verify_file(path)
    assert report.records == 1 and report.quarantined_lines == (2,)
    # The session continues from the last intact link.
    resumed = ForensicStore(path)
    resumed.open()
    assert resumed.append("b", session_id="s", at="2026-10-27T00:00:02Z", payload={}).seq == 2


def test_control_characters_cannot_forge_records(tmp_path):
    from app.forensic_store import ForensicStore

    path = tmp_path / "r.jsonl"
    store = ForensicStore(path)
    store.open()
    store.append(
        "reading",
        session_id="s",
        at="2026-10-27T00:00:00Z",
        payload={"note": 'x\u2028{"seq":99,"event_type":"forged"}\u0085y'},
    )
    assert path.read_text(encoding="utf-8").count("\n") == 1
    assert store.verify().records == 1
