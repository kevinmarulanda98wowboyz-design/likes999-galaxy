"""M54 — controlled experiment engine tests.

The engine's whole value is that it does not over-claim. These tests pin down:

* every explicit state transition;
* that ``after == before + sent`` is flagged as a *derived* value, not a second
  counter read;
* that a real measurement is required before any non-inconclusive verdict;
* the data-quality cases the mission names: stale, duplicate, inconsistent
  counter, provider error, ambiguous identity, insufficient evidence;
* that the CLI blocks a ``real`` run when no real source is configured.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.discord_events import DiscordEventProvenance, event_from_text
from app.experiment import (
    ExperimentEngine,
    ExperimentState,
    detect_experiment_anomalies,
    render_experiment_markdown,
)
from app.profile_readings import Reading, ReadingProvenance, ReadingStatus

BACKEND = Path(__file__).resolve().parents[1]

CARD = """HYPER LIKE APP
Apodo: Kevin999
Likes antes: 23511
Likes enviados: +194
Likes despues: 23705
Cuota diaria: 1/3
"""

T0 = dt.datetime(2026, 10, 29, 6, 0, tzinfo=dt.timezone.utc)


def _reading(
    likes: int | None,
    minutes: float,
    *,
    real: bool = True,
    stale: bool = False,
    inconsistent: bool = False,
    status: ReadingStatus = ReadingStatus.VALIDA,
    error_code: str = "",
) -> Reading:
    return Reading(
        target_uid="23511",
        reported_uid="23511",
        reported_uid_issuer="free_fire",
        region="BR",
        requested_region="BR",
        likes=likes,
        observed_at=T0 + dt.timedelta(minutes=minutes),
        status=status,
        provenance=ReadingProvenance.REAL if real else ReadingProvenance.SANDBOX,
        source="remote-http",
        stale=stale,
        inconsistent=inconsistent,
        error_code=error_code,
    )


def _event() -> object:
    return event_from_text(CARD, provenance=DiscordEventProvenance.USER_TRANSCRIPTION)


def _run(
    *,
    source_is_real: bool = True,
    baseline: Reading | None = None,
    closing: Reading | None = None,
    event: bool = True,
) -> object:
    eng = ExperimentEngine(uid="23511", region="BR", source_is_real=source_is_real)
    eng.begin()
    if baseline is not None:
        eng.add_reading(baseline)
    if event:
        eng.add_event(_event())
    if closing is not None:
        eng.add_reading(closing)
    eng.close()
    return eng.finalize()


# --------------------------------------------------------------------------- #
# States
# --------------------------------------------------------------------------- #
def test_state_starts_preparado():
    eng = ExperimentEngine(uid="1", region="BR", source_is_real=True)
    assert eng.state is ExperimentState.PREPARADO


def test_state_becomes_observando_after_baseline():
    eng = ExperimentEngine(uid="1", region="BR", source_is_real=True)
    eng.begin()
    eng.add_reading(_reading(100, 0))
    assert eng.state is ExperimentState.OBSERVANDO


def test_state_becomes_evento_recibido_after_event():
    eng = ExperimentEngine(uid="1", region="BR", source_is_real=True)
    eng.begin()
    eng.add_reading(_reading(100, 0))
    eng.add_event(_event())
    assert eng.state is ExperimentState.EVENTO_RECIBIDO


def test_begin_twice_is_refused():
    eng = ExperimentEngine(uid="1", region="BR", source_is_real=True)
    eng.begin()
    with pytest.raises(ValueError):
        eng.begin()


def test_reading_before_begin_is_refused():
    eng = ExperimentEngine(uid="1", region="BR", source_is_real=True)
    with pytest.raises(ValueError):
        eng.add_reading(_reading(100, 0))


# --------------------------------------------------------------------------- #
# Verdicts
# --------------------------------------------------------------------------- #
def test_matching_real_increase_is_change_observed():
    report = _run(baseline=_reading(23511, 0), closing=_reading(23705, 5))
    assert report.state is ExperimentState.CAMBIO_OBSERVADO
    assert report.verdict == "correlacion_temporal"
    assert "coincide_con_lo_declarado" in report.labels
    assert report.measured_delta == 194


def test_after_is_flagged_as_derived():
    report = _run(baseline=_reading(23511, 0), closing=_reading(23705, 5))
    assert report.after_is_derived is True
    assert "despues_derivado" in report.labels


def test_flat_counter_is_sin_cambio():
    report = _run(baseline=_reading(23511, 0), closing=_reading(23511, 5))
    assert report.state is ExperimentState.SIN_CAMBIO
    assert report.verdict == "sin_cambio"
    assert "declara_envio_sin_cambio_medido" in report.labels
    assert "cambio_observado" not in report.labels


def test_other_delta_is_discrepancy():
    report = _run(baseline=_reading(23511, 0), closing=_reading(23600, 5))
    assert report.state is ExperimentState.DISCREPANCIA
    assert "discrepancia_contador_declarado" in report.labels


def test_lab_source_is_fuente_no_configurada():
    report = _run(
        source_is_real=False,
        baseline=_reading(23511, 0, real=False),
        closing=_reading(23705, 5, real=False),
    )
    assert report.state is ExperimentState.FUENTE_NO_CONFIGURADA
    assert report.verdict == "fuente_no_configurada"
    assert "fuente_real_no_configurada" in report.labels


def test_no_event_is_inconclusive():
    report = _run(baseline=_reading(23511, 0), closing=_reading(23705, 5), event=False)
    assert report.state is ExperimentState.INCONCLUSO
    assert "sin_evento" in report.labels


def test_single_reading_is_inconclusive():
    report = _run(baseline=_reading(23511, 0), closing=None)
    assert report.state is ExperimentState.INCONCLUSO
    assert "lecturas_insuficientes" in report.labels


def test_ambiguous_identity_is_inconclusive_even_with_change():
    report = _run(
        baseline=_reading(23511, 0, inconsistent=True),
        closing=_reading(23705, 5),
    )
    assert report.state is ExperimentState.INCONCLUSO
    assert "identidad_ambigua" in report.labels


def test_never_emits_confirmed_state():
    for report in (
        _run(baseline=_reading(23511, 0), closing=_reading(23705, 5)),
        _run(baseline=_reading(23511, 0), closing=_reading(23511, 5)),
        _run(source_is_real=False, baseline=_reading(23511, 0, real=False), closing=_reading(23705, 5, real=False)),
    ):
        assert "confirmado" not in report.state.value.lower()
        assert report.honesty["dispatch_performed"] is False
        assert "causalidad_no_demostrada" in report.labels


# --------------------------------------------------------------------------- #
# Data-quality anomalies
# --------------------------------------------------------------------------- #
def test_stale_readings_are_flagged():
    found = detect_experiment_anomalies([_reading(100, 0, stale=True)], source_is_real=True)
    assert "A51_STALE_READINGS" in {a.code for a in found}


def test_provider_errors_are_flagged():
    found = detect_experiment_anomalies(
        [_reading(None, 0, status=ReadingStatus.ERROR, error_code="fuente_error")],
        source_is_real=True,
    )
    assert "A52_PROVIDER_ERRORS" in {a.code for a in found}


def test_duplicate_readings_are_flagged():
    r = _reading(100, 0)
    found = detect_experiment_anomalies([r, r], source_is_real=True)
    assert "A54_DUPLICATE_READINGS" in {a.code for a in found}


def test_counter_decrease_is_flagged():
    found = detect_experiment_anomalies(
        [_reading(200, 0), _reading(150, 5)], source_is_real=True
    )
    assert "A55_COUNTER_DECREASE" in {a.code for a in found}


def test_ambiguous_identity_anomaly():
    found = detect_experiment_anomalies(
        [_reading(100, 0, inconsistent=True)], source_is_real=True
    )
    assert "A53_AMBIGUOUS_IDENTITY" in {a.code for a in found}


def test_non_real_source_anomaly():
    found = detect_experiment_anomalies([_reading(100, 0, real=False)], source_is_real=False)
    assert "A50_SOURCE_NOT_REAL" in {a.code for a in found}


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def test_report_keeps_message_declared_and_measured_separate():
    report = _run(baseline=_reading(23511, 0), closing=_reading(23705, 5))
    d = report.to_dict()
    assert d["provider_message_sha256"]
    assert d["declared_before"] == 23511 and d["declared_added"] == 194
    assert d["measured_before"] == 23511 and d["measured_after"] == 23705


def test_markdown_export_mentions_the_honesty_rule():
    report = _run(baseline=_reading(23511, 0), closing=_reading(23705, 5))
    md = render_experiment_markdown(report)
    assert "Estado:" in md
    assert "Despues derivado" in md
    assert "no prueban" in md or "no demuestra" in md


def test_report_anomalies_survive_serialisation():
    report = _run(baseline=_reading(23511, 0, stale=True), closing=_reading(23705, 5))
    d = report.to_dict()
    assert any(a["code"] == "A51_STALE_READINGS" for a in d["anomalies"])
    assert json.dumps(d)  # serialisable


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _cli(*args: str, cwd: Path = BACKEND) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "scripts.experiment", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_cli_lab_full_flow(tmp_path):
    session = tmp_path / "s"
    card = tmp_path / "card.txt"
    card.write_text(CARD, encoding="utf-8")
    base = ["--dir", str(session), "--uid", "100000001", "--region", "BR", "--mode", "lab"]

    start = _cli("start", *base)
    assert start.returncode == 0, start.stderr
    assert json.loads(start.stdout)["baseline_likes"] == 1000

    event = _cli("event", *base, "--text-file", str(card), "--source-ref", "https://discord.com/channels/1/2")
    assert event.returncode == 0, event.stderr
    payload = json.loads(event.stdout)
    assert payload["recorded"] is True
    assert payload["declared"]["added"] == 194
    assert payload["state"] == "EVENTO_RECIBIDO"

    close = _cli("close", *base)
    assert close.returncode == 0, close.stderr
    report = json.loads(close.stdout)
    # Lab source -> honest "no real source configured", never a fabricated delivery.
    assert report["state"] == "FUENTE_NO_CONFIGURADA"
    assert report["honesty"]["dispatch_performed"] is False
    assert Path(report["export_files"]["markdown"]).exists()


def test_cli_real_mode_blocks_without_source(tmp_path):
    session = tmp_path / "r"
    result = _cli(
        "start", "--dir", str(session), "--uid", "100000001",
        "--region", "BR", "--mode", "real",
    )
    assert result.returncode == 3
    payload = json.loads(result.stdout)
    assert payload["blocked"] is True
    assert payload["reason"] == "fuente_real_no_configurada"


def test_cli_event_requires_text(tmp_path):
    session = tmp_path / "s"
    result = _cli("event", "--dir", str(session), "--uid", "1")
    assert result.returncode == 2
    assert "text" in result.stderr
