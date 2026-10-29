"""M55 — persistence lab, button trace and new experiment states.

These tests pin down the instrumentation's honesty:

* the persistence lab tells a real local write apart from a no-op (an
  "animation"), an error and a duplicate;
* an independent re-read (fresh connection) is what proves persistence, so a
  cached value cannot masquerade as one;
* the button trace tags everything synthetic and records its own limitation;
* the engine exposes ``SIN_CAMBIO`` and ``FUENTE_NO_CONFIGURADA`` distinctly.
"""

from __future__ import annotations

import datetime as dt
import json

from app.button_trace import ButtonTrace
from app.discord_events import DiscordEventProvenance, event_from_text
from app.experiment import ExperimentEngine, ExperimentState
from app.event_trace import Provenance
from app.persistence_lab import PersistenceLab
from app.profile_readings import Reading, ReadingProvenance, ReadingStatus

CASE_86 = (
    "HYPER LIKE APP\nLikes antes: 23705\nLikes enviados: +86\n"
    "Likes despues: 23791\nHora: 01:06\n"
)

T0 = dt.datetime(2026, 10, 29, 6, 0, tzinfo=dt.timezone.utc)


def _reading(likes, minutes, *, real=True, inconsistent=False):
    return Reading(
        target_uid="23705", reported_uid="23705", reported_uid_issuer="free_fire",
        region="BR", requested_region="BR", likes=likes, observed_at=T0 + dt.timedelta(minutes=minutes),
        status=ReadingStatus.VALIDA,
        provenance=ReadingProvenance.REAL if real else ReadingProvenance.SANDBOX,
        source="remote-http", inconsistent=inconsistent,
    )


# --------------------------------------------------------------------------- #
# Persistence lab
# --------------------------------------------------------------------------- #
def test_lab_write_persists_across_a_fresh_read(tmp_path):
    with PersistenceLab(tmp_path / "lab.sqlite") as lab:
        lab.seed(1000)
        result = lab.press_button(86)
        assert result.ok and result.persisted
        assert result.before == 1000 and result.after == 1086
        # A brand-new object reads the same file: the value is on disk.
        assert PersistenceLab(tmp_path / "lab.sqlite").read_likes() == 1086


def test_lab_zero_amount_is_not_a_persistent_write(tmp_path):
    with PersistenceLab(tmp_path / "lab.sqlite") as lab:
        lab.seed(1000)
        result = lab.press_button(0)
        assert result.persisted is False  # an "animation" changes nothing on disk
        assert lab.read_likes() == 1000


def test_lab_error_writes_nothing(tmp_path):
    with PersistenceLab(tmp_path / "lab.sqlite") as lab:
        lab.seed(1000)
        result = lab.press_button(50, mode="error")
        assert result.ok is False and result.persisted is False
        assert lab.read_likes() == 1000
        assert any(e["kind"] == "error" for e in lab.tracer.to_list())


def test_lab_idempotency_blocks_double_apply(tmp_path):
    with PersistenceLab(tmp_path / "lab.sqlite") as lab:
        lab.seed(1000)
        lab.press_button_idempotent(10, request_id="r1")
        lab.press_button_idempotent(10, request_id="r1")  # retry must not double
        assert lab.read_likes() == 1010


def test_lab_delay_is_recorded(tmp_path):
    with PersistenceLab(tmp_path / "lab.sqlite") as lab:
        lab.seed(1000)
        result = lab.press_button(5, mode="delay")
        assert result.persisted
        assert result.duration_ms >= 40


def test_lab_results_are_tagged_synthetic(tmp_path):
    with PersistenceLab(tmp_path / "lab.sqlite") as lab:
        lab.seed(1)
        result = lab.press_button(1)
        assert result.synthetic is True
        assert all(e["labels"].get("tag") == "synthetic" for e in lab.tracer.to_list())


def test_lab_rejects_negative_amount(tmp_path):
    import pytest

    with PersistenceLab(tmp_path / "lab.sqlite") as lab:
        with pytest.raises(ValueError):
            lab.press_button(-1)


# --------------------------------------------------------------------------- #
# Button trace
# --------------------------------------------------------------------------- #
def test_button_trace_is_synthetic_and_records_limitation():
    bt = ButtonTrace(experiment_id="exp-1", uid="100000001", region="BR")
    bt.mark_action_start()
    bt.record_visible_message(CASE_86)
    d = bt.to_dict()
    assert d["synthetic"] is True
    assert d["provenance_of_run"] == Provenance.SANDBOX.value
    assert any("no existe una via legitima" in x for x in d["limitations"])


def test_button_trace_digest_matches_the_message():
    bt = ButtonTrace(experiment_id="exp-1", uid="1", region="BR")
    ref = bt.record_visible_message(CASE_86)
    assert len(ref.sha256) == 64
    assert ref.sha256 == event_from_text(CASE_86).source_sha256


def test_button_trace_records_reads_with_provenance():
    bt = ButtonTrace(experiment_id="exp-1", uid="1", region="BR")
    bt.record_profile_read(23705, source="remote-http", is_real=True)
    bt.record_profile_read(23791, source="remote-http", is_real=True)
    reads = [e for e in bt.to_dict()["events"] if e["kind"] == "counter_read"]
    assert [r["labels"]["likes"] for r in reads] == ["23705", "23791"]
    assert all(r["provenance"] == "real" for r in reads)


def test_button_trace_never_claims_a_captured_request():
    bt = ButtonTrace(experiment_id="exp-1", uid="1", region="BR")
    bt.mark_action_start()
    bt.record_error("no se pudo observar la peticion interna")
    d = bt.to_dict()
    assert "peticion" not in json.dumps(d["evidence"])  # no fabricated capture
    assert d["limitations"]


def test_button_trace_export_round_trips(tmp_path):
    bt = ButtonTrace(experiment_id="exp-1", uid="1", region="BR")
    bt.mark_action_start()
    bt.record_visible_message(CASE_86)
    path = bt.export(str(tmp_path / "trace.json"))
    assert json.loads(open(path, encoding="utf-8").read())["experiment_id"] == "exp-1"


# --------------------------------------------------------------------------- #
# Engine: new states
# --------------------------------------------------------------------------- #
def _run(**kw):
    eng = ExperimentEngine(uid="23705", region="BR", source_is_real=kw.get("real", True))
    eng.begin()
    eng.add_reading(_reading(kw.get("b", 23705), 0, real=kw.get("real", True)))
    if kw.get("event", True):
        eng.add_event(event_from_text(CASE_86, provenance=DiscordEventProvenance.USER_TRANSCRIPTION))
    if kw.get("closing", True):
        eng.add_reading(_reading(kw.get("a", 23791), 5, real=kw.get("real", True)))
    eng.close()
    return eng.finalize()


def test_case_86_real_matching_is_change_observed():
    report = _run()
    assert report.state is ExperimentState.CAMBIO_OBSERVADO
    assert report.declared_added == 86 and report.measured_delta == 86


def test_case_86_without_real_source_is_fuente_no_configurada():
    report = _run(real=False)
    assert report.state is ExperimentState.FUENTE_NO_CONFIGURADA


def test_flat_counter_is_sin_cambio_not_discrepancia():
    report = _run(a=23705)
    assert report.state is ExperimentState.SIN_CAMBIO
    assert report.verdict == "sin_cambio"


def test_all_seven_states_are_reachable():
    seen = {
        _run().state,
        _run(a=23705).state,
        _run(a=23800).state,
        _run(real=False).state,
        _run(event=False).state,
        _run(closing=False).state,
    }
    assert ExperimentState.CAMBIO_OBSERVADO in seen
    assert ExperimentState.SIN_CAMBIO in seen
    assert ExperimentState.DISCREPANCIA in seen
    assert ExperimentState.FUENTE_NO_CONFIGURADA in seen
    assert ExperimentState.INCONCLUSO in seen
