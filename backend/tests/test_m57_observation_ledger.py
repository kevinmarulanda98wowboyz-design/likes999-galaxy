"""M57 — observation ledger tests: hash-chain integrity and the six verdicts."""

from __future__ import annotations

import datetime as dt

import pytest

from app.event_trace import Provenance
from app.observation_ledger import (
    LEDGER_STATES,
    ObservationLedger,
    RecordKind,
    provenance_for,
)
from app.profile_readings import Reading, ReadingProvenance, ReadingStatus

T0 = dt.datetime(2026, 10, 29, 6, 0, tzinfo=dt.timezone.utc)


def reading(likes, *, minutes=0, provenance=ReadingProvenance.REAL, source="remote-http"):
    return Reading(
        target_uid="23705",
        reported_uid="23705",
        reported_uid_issuer="free_fire",
        region="BR",
        requested_region="BR",
        likes=likes,
        observed_at=T0 + dt.timedelta(minutes=minutes),
        status=ReadingStatus.VALIDA,
        provenance=provenance,
        source=source,
    )


# --------------------------------------------------------------------------- #
# Integrity
# --------------------------------------------------------------------------- #
def test_empty_ledger_verifies():
    led = ObservationLedger(uid="23705", region="BR")
    assert led.verify() == (True, "cadena integra")


def test_chain_links_records():
    led = ObservationLedger(uid="23705", region="BR")
    r0 = led.add_reading(reading(23705), kind=RecordKind.BASELINE)
    r1 = led.add_reading(reading(23791, minutes=5), kind=RecordKind.CLOSING)
    assert r0.prev_hash == ""
    assert r1.prev_hash == r0.hash
    assert r0.hash != r1.hash
    assert led.verify()[0] is True


def test_editing_a_record_breaks_the_chain():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(23705), kind=RecordKind.BASELINE)
    led.add_reading(reading(23791, minutes=5), kind=RecordKind.CLOSING)
    # Tamper with the recorded counter without recomputing the hash.
    led.records[1] = type(led.records[1])(**{**led.records[1].__dict__, "likes": 99999})
    ok, reason = led.verify()
    assert ok is False
    assert "alterado" in reason


def test_reordering_breaks_the_chain():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(23705), kind=RecordKind.BASELINE)
    led.add_reading(reading(23791, minutes=5), kind=RecordKind.CLOSING)
    led.records.reverse()
    assert led.verify()[0] is False


def test_deterministic_hash():
    a = ObservationLedger(uid="1", region="BR")
    b = ObservationLedger(uid="1", region="BR")
    ra = a.add_reading(reading(100), kind=RecordKind.BASELINE)
    rb = b.add_reading(reading(100), kind=RecordKind.BASELINE)
    assert ra.hash == rb.hash


# --------------------------------------------------------------------------- #
# The six verdicts
# --------------------------------------------------------------------------- #
def test_sin_datos_when_no_readings():
    led = ObservationLedger(uid="23705", region="BR")
    assert led.classify().state == "sin_datos"


def test_sin_datos_when_counter_flat_without_claim():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(100), kind=RecordKind.BASELINE)
    led.add_reading(reading(100, minutes=5), kind=RecordKind.CLOSING)
    v = led.classify()
    assert v.state == "sin_datos"
    assert v.measured_delta == 0


def test_cambio_observado_when_change_without_claim():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(100), kind=RecordKind.BASELINE)
    led.add_reading(reading(186, minutes=5), kind=RecordKind.CLOSING)
    v = led.classify()
    assert v.state == "cambio_observado"
    assert v.measured_delta == 86


def test_correlacion_temporal_when_change_matches_claim():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(23705), kind=RecordKind.BASELINE)
    led.add_event(declared_added=86)
    led.add_reading(reading(23791, minutes=5), kind=RecordKind.CLOSING)
    v = led.classify()
    assert v.state == "correlacion_temporal"
    assert "no prueba que lo causara" in " ".join(v.limitations)


def test_discrepancia_when_measured_differs_from_claim():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(100), kind=RecordKind.BASELINE)
    led.add_event(declared_added=86)
    led.add_reading(reading(150, minutes=5), kind=RecordKind.CLOSING)
    v = led.classify()
    assert v.state == "discrepancia"
    assert v.measured_delta == 50 and v.declared_added == 86


def test_discrepancia_when_claim_but_no_movement():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(100), kind=RecordKind.BASELINE)
    led.add_event(declared_added=86)
    led.add_reading(reading(100, minutes=5), kind=RecordKind.CLOSING)
    v = led.classify()
    assert v.state == "discrepancia"
    assert "no se movio" in " ".join(v.limitations)


def test_inconcluso_when_only_baseline():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(100), kind=RecordKind.BASELINE)
    assert led.classify().state == "inconcluso"


def test_inconcluso_when_readings_not_real():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(100, provenance=ReadingProvenance.SANDBOX, source="lab"), kind=RecordKind.BASELINE)
    led.add_reading(reading(186, minutes=5, provenance=ReadingProvenance.SANDBOX, source="lab"), kind=RecordKind.CLOSING)
    v = led.classify()
    assert v.state == "inconcluso"
    assert "fuente_no_real" in v.labels


def test_error_when_all_reads_failed():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_error(error_code="timeout")
    v = led.classify()
    assert v.state == "error"


def test_error_when_chain_broken():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(100), kind=RecordKind.BASELINE)
    led.records[0] = type(led.records[0])(**{**led.records[0].__dict__, "likes": 1})
    assert led.classify().state == "error"


def test_all_six_states_are_reachable_names():
    assert set(LEDGER_STATES) == {
        "sin_datos",
        "cambio_observado",
        "correlacion_temporal",
        "discrepancia",
        "inconcluso",
        "error",
    }


# --------------------------------------------------------------------------- #
# Provenance mapping and no-network property
# --------------------------------------------------------------------------- #
def test_provenance_mapping():
    assert provenance_for(reading(1)) is Provenance.REAL
    assert provenance_for(reading(1, provenance=ReadingProvenance.SANDBOX)) is Provenance.SANDBOX
    assert provenance_for(reading(1, provenance=ReadingProvenance.CACHE)) is Provenance.CACHE
    assert provenance_for(reading(1, provenance=ReadingProvenance.SAMPLE)) is Provenance.SAMPLE


def test_ledger_has_no_network_capability():
    import ast
    import inspect

    import app.observation_ledger as mod

    tree = ast.parse(inspect.getsource(mod))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & {"socket", "requests", "httpx", "urllib", "http", "aiohttp"})


def test_to_dict_exposes_chain_state():
    led = ObservationLedger(uid="23705", region="BR")
    led.add_reading(reading(100), kind=RecordKind.BASELINE)
    payload = led.to_dict()
    assert payload["chain_ok"] is True
    assert payload["records"][0]["hash"]


def test_add_reading_rejects_bad_kind():
    led = ObservationLedger(uid="1", region="BR")
    with pytest.raises(ValueError):
        led.add_reading(reading(1), kind=RecordKind.EVENT)
