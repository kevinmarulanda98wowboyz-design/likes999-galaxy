"""M53 — Hyperlikes / Discord event adapter tests.

These tests pin down the honesty rules that matter for the M53 expediente:

* a card the user supplied is recorded with its provenance, never as a live read;
* the arithmetic of a card is checked and reported, and a self-consistent card
  is still not evidence that the game counter moved;
* a card plus a matching measured increase is at most ``correlacion_temporal``;
* with no real readings the verdict is ``sin_datos`` and the label is
  ``fuente_real_no_configurada``;
* the observer records and re-reads events from its own forensic store.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.discord_events import (
    DiscordEventProvenance,
    HyperlikeFields,
    check_arithmetic,
    compare_event_with_readings,
    detect_event_anomalies,
    event_from_text,
    parse_hyperlike_card,
)
from app.profile_observer import (
    ObserverConfig,
    ObserverMode,
    ProfileObserver,
    SessionPaths,
)
from app.profile_readings import (
    Reading,
    ReadingProvenance,
    ReadingStatus,
)

CARD_ES = """HYPER LIKE APP
Apodo: Kevin999
Likes antes: 23511
Likes enviados: +194
Likes despues: 23705
Cuota diaria: 1/3
"""

CARD_PT = """Apelido: Jogador
Likes Antes: 100
Likes Enviados: +50
Likes Depois: 150
"""


def _reading(likes: int, at: dt.datetime, *, real: bool = True) -> Reading:
    return Reading(
        target_uid="100000001",
        reported_uid="100000001",
        reported_uid_issuer="free_fire",
        region="BR",
        requested_region="BR",
        likes=likes,
        observed_at=at,
        status=ReadingStatus.VALIDA,
        provenance=ReadingProvenance.REAL if real else ReadingProvenance.SANDBOX,
        source="remote-http",
    )


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def test_parse_spanish_card_fields():
    fields = parse_hyperlike_card(CARD_ES)
    assert fields.nickname == "Kevin999"
    assert fields.likes_before == 23511
    assert fields.likes_added == 194
    assert fields.likes_after == 23705
    assert fields.quota_used == 1
    assert fields.quota_limit == 3


def test_parse_portuguese_card_fields():
    fields = parse_hyperlike_card(CARD_PT)
    assert fields.nickname == "Jogador"
    assert (fields.likes_before, fields.likes_added, fields.likes_after) == (100, 50, 150)


def test_unlabelled_number_is_not_a_counter():
    """A stray figure in prose must not become a counter."""
    fields = parse_hyperlike_card("HYPER LIKE APP\nTotal de la comunidad: 999999\n")
    assert fields.likes_before is None
    assert fields.likes_after is None


def test_thousands_separator_is_read():
    fields = parse_hyperlike_card("Likes antes: 23.511\nLikes despues: 23.705\n")
    assert fields.likes_before == 23511
    assert fields.likes_after == 23705


# --------------------------------------------------------------------------- #
# Arithmetic
# --------------------------------------------------------------------------- #
def test_arithmetic_consistent_marks_after_as_derived():
    check = check_arithmetic(parse_hyperlike_card(CARD_ES))
    assert check.checked is True
    assert check.consistent is True
    assert check.derived_after is True
    assert "no es evidencia independiente" in check.detail.lower()


def test_arithmetic_inconsistent_is_flagged():
    fields = parse_hyperlike_card("Likes antes: 100\nLikes enviados: +50\nLikes despues: 999\n")
    check = check_arithmetic(fields)
    assert check.consistent is False
    assert check.derived_after is False


def test_arithmetic_without_three_counters_is_not_checked():
    check = check_arithmetic(parse_hyperlike_card("Likes antes: 100\n"))
    assert check.checked is False
    assert check.consistent is None


# --------------------------------------------------------------------------- #
# Provenance and event anomalies
# --------------------------------------------------------------------------- #
def test_event_sha_is_over_the_exact_text():
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.USER_TRANSCRIPTION)
    assert len(ev.source_sha256) == 64
    ev2 = event_from_text(CARD_ES + "\n", provenance=DiscordEventProvenance.USER_TRANSCRIPTION)
    assert ev.source_sha256 != ev2.source_sha256


def test_event_extracts_channel_ids_from_link():
    ev = event_from_text(
        CARD_ES,
        provenance=DiscordEventProvenance.USER_TRANSCRIPTION,
        source_ref="https://discord.com/channels/1429128806559649794/1532523791681589271/999",
    )
    assert ev.guild_id == "1429128806559649794"
    assert ev.channel_id == "1532523791681589271"
    assert ev.message_id == "999"


def test_unknown_provenance_is_an_anomaly():
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.UNKNOWN)
    codes = {a.code for a in detect_event_anomalies(ev)}
    assert "A40_EVENT_WITHOUT_PROVENANCE" in codes


def test_live_session_provenance_is_refused():
    """There is no authorized live session, so claiming one is an anomaly."""
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.LIVE_SESSION)
    codes = {a.code for a in detect_event_anomalies(ev)}
    assert "A41_LIVE_SESSION_NOT_AUTHORIZED" in codes


def test_derived_after_is_reported_as_anomaly():
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.USER_TRANSCRIPTION)
    codes = {a.code for a in detect_event_anomalies(ev)}
    assert "A43_AFTER_IS_DERIVED" in codes


def test_zero_sent_is_a_hypothesis_about_quota():
    ev = event_from_text(
        "Likes antes: 100\nLikes enviados: 0\nLikes despues: 100\n",
        provenance=DiscordEventProvenance.USER_TRANSCRIPTION,
    )
    zero = [a for a in detect_event_anomalies(ev) if a.code == "A44_ZERO_SENT_MAY_MEAN_QUOTA"]
    assert zero and zero[0].hypothesis is True


def test_inconsistent_card_raises_high_severity():
    ev = event_from_text(
        "Likes antes: 100\nLikes enviados: +50\nLikes despues: 999\n",
        provenance=DiscordEventProvenance.USER_TRANSCRIPTION,
    )
    sev = {a.code: a.severity.value for a in detect_event_anomalies(ev)}
    assert sev.get("A42_CARD_ARITHMETIC_INCONSISTENT") == "alta"


# --------------------------------------------------------------------------- #
# Comparison with readings
# --------------------------------------------------------------------------- #
def test_no_readings_yields_sin_datos_and_missing_source_label():
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.USER_TRANSCRIPTION)
    cmp = compare_event_with_readings(ev, [])
    assert cmp.verdict == "sin_datos"
    assert "fuente_real_no_configurada" in cmp.labels
    assert cmp.measured_delta is None


def test_matching_increase_is_only_temporal_correlation():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.USER_TRANSCRIPTION)
    cmp = compare_event_with_readings(
        ev,
        [_reading(23511, t), _reading(23705, t + dt.timedelta(minutes=3))],
    )
    assert cmp.verdict == "correlacion_temporal"
    assert "causalidad_no_demostrada" in cmp.labels
    assert "coincide_con_lo_declarado" in cmp.labels
    assert cmp.measured_delta == 194


def test_card_never_becomes_confirmado():
    """The strongest verdict a Discord card can reach is provider evidence."""
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.USER_TRANSCRIPTION)
    cmp = compare_event_with_readings(
        ev,
        [_reading(23511, t), _reading(23705, t + dt.timedelta(minutes=3))],
        provider_evidence_valid=True,
    )
    assert cmp.verdict == "evidencia_de_proveedor"
    assert "confirmado" not in cmp.verdict


def test_flat_counter_is_a_discrepancy_not_a_delivery():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.USER_TRANSCRIPTION)
    cmp = compare_event_with_readings(ev, [_reading(23511, t), _reading(23511, t + dt.timedelta(minutes=3))])
    assert cmp.measured_delta == 0
    assert "discrepancia_contador_declarado" in cmp.labels
    assert any("no se movio" in lim for lim in cmp.limitations)


def test_claim_vs_measurement_anomaly_is_added():
    t = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
    ev = event_from_text(CARD_ES, provenance=DiscordEventProvenance.USER_TRANSCRIPTION)
    cmp = compare_event_with_readings(ev, [_reading(1000, t), _reading(1200, t + dt.timedelta(minutes=1))])
    codes = {a.code for a in cmp.anomalies}
    assert "A31_CLAIM_VS_MEASUREMENT" in codes


# --------------------------------------------------------------------------- #
# Observer integration
# --------------------------------------------------------------------------- #
@pytest.fixture()
def observer(tmp_path):
    config = ObserverConfig(
        uid="100000001",
        region="BR",
        mode=ObserverMode.LAB,
        interval_seconds=15,
        lab_initial_likes=1000,
    )
    obs = ProfileObserver(SessionPaths(tmp_path / "s"), config)
    obs.start()
    yield obs
    obs.stop()


def test_observer_records_event_with_provenance(observer):
    result = observer.record_event(
        text=CARD_ES,
        provenance="user_transcription",
        source_ref="https://discord.com/channels/1/2",
        bot_name="HYPER LIKE APP",
    )
    assert result["recorded"] is True
    assert result["event"]["provenance"] == "user_transcription"
    assert result["event"]["source_sha256"]


def test_observer_rejects_empty_event(observer):
    with pytest.raises(ValueError):
        observer.record_event(text="   ")


def test_observer_rejects_unknown_provenance(observer):
    with pytest.raises(ValueError):
        observer.record_event(text=CARD_ES, provenance="invented")


def test_observer_persists_and_rereads_events(observer):
    observer.record_event(text=CARD_ES, provenance="user_transcription")
    events = observer._events_from_store()
    assert len(events) == 1
    assert events[0].fields.likes_before == 23511
    assert events[0].provenance is DiscordEventProvenance.USER_TRANSCRIPTION


def test_report_includes_events_and_comparisons(observer):
    observer.snapshot(reason="before")
    observer.record_event(text=CARD_ES, provenance="user_transcription")
    observer.lab_set_likes(23705)
    observer.snapshot(reason="after")
    report = observer.report()
    assert len(report["discord_events"]) == 1
    assert len(report["discord_event_comparisons"]) == 1
    assert report["discord_event_comparisons"][0]["verdict"] in {
        "correlacion_temporal", "cambio_observado",
    }
    assert report["honesty"]["dispatch_performed"] is False


def test_report_without_events_has_empty_section(observer):
    observer.snapshot(reason="only")
    report = observer.report()
    assert report["discord_events"] == []
    assert report["discord_event_comparisons"] == []


def test_markdown_report_renders_event_section(observer):
    from app.profile_observer import render_report_markdown

    observer.snapshot(reason="before")
    observer.record_event(text=CARD_ES, provenance="user_transcription")
    report = observer.report()
    md = render_report_markdown(report)
    assert "Eventos de Discord / Hyperlikes" in md
    assert "despues_derivado=True" in md
    assert "no es evidencia del servidor del juego" in md.lower() or "afirmacion" in md.lower()


def test_event_record_is_chained_in_store(observer):
    observer.record_event(text=CARD_ES, provenance="user_transcription")
    assert observer.store.verify().ok is True


def test_handle_dispatches_record_event(observer):
    result = observer.handle("RECORD_EVENT", text=CARD_ES, provenance="user_screenshot")
    assert result["recorded"] is True
    assert result["event"]["provenance"] == "user_screenshot"


def test_secrets_in_card_text_are_redacted_in_store(observer):
    """A pasted card that happens to contain a token must not persist it."""
    observer.record_event(
        text="Likes antes: 1\nLikes despues: 2\nAuthorization: Bearer sk_live_ABCDEF1234567890\n",
        provenance="user_transcription",
    )
    raw = observer.paths.records.read_text(encoding="utf-8")
    assert "sk_live_ABCDEF1234567890" not in raw


def test_integrity_digest_survives_but_sensitive_key_still_wins(observer):
    """A digest under an integrity key is evidence; a credential is not."""
    from app.forensic_store import sanitise_payload

    digest = "a" * 64
    kept = sanitise_payload({"source_sha256": digest})
    assert kept["source_sha256"] == digest
    # A sensitive key name still wins even when the value is a hex digest.
    hidden = sanitise_payload({"api_key_hash": digest})
    assert hidden["api_key_hash"] == "<redactado>"

