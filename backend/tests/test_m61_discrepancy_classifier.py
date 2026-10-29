"""M61 — Discrepancy classifier tests.

Every context here is constructed by hand. Nothing contacts a network, and no
synthetic value is ever presented as a real observation.
"""

from __future__ import annotations

from app.discrepancy_classifier import (
    KINDS,
    DiscrepancyContext,
    classify,
    summarize,
)
from app.profile_anomalies import Severity


def _kinds(ctx: DiscrepancyContext) -> set[str]:
    return {d.kind for d in classify(ctx)}


# --------------------------------------------------------------------------- #
# Silence when facts are missing
# --------------------------------------------------------------------------- #
def test_empty_context_produces_no_findings():
    assert classify(DiscrepancyContext()) == []


def test_no_invention_when_only_one_side_known():
    # visual known, reading unknown -> cannot claim a mismatch
    assert classify(DiscrepancyContext(visual_likes=10)) == []
    assert classify(DiscrepancyContext(reading_likes=10)) == []


# --------------------------------------------------------------------------- #
# Each kind, in isolation
# --------------------------------------------------------------------------- #
def test_counter_mismatch():
    ctx = DiscrepancyContext(visual_likes=100, reading_likes=98)
    found = classify(ctx)
    assert any(d.code == "D01_CONTADOR_VISUAL_DIFIERE" for d in found)
    assert "D01_CONTADOR_VISUAL_DIFIERE" and found[0].alternatives


def test_counter_match_is_silent():
    assert _kinds(DiscrepancyContext(visual_likes=100, reading_likes=100)) == set()


def test_stale_reading_by_age():
    ctx = DiscrepancyContext(reading_age_seconds=1200, stale_after_seconds=900)
    assert "lectura_posiblemente_antigua" in _kinds(ctx)


def test_stale_reading_by_cache_provenance():
    ctx = DiscrepancyContext(reading_provenance="cache")
    found = [d for d in classify(ctx) if d.kind == "lectura_posiblemente_antigua"]
    assert found and found[0].confidence == "media"


def test_fresh_reading_is_not_stale():
    ctx = DiscrepancyContext(reading_age_seconds=10, reading_provenance="real")
    assert "lectura_posiblemente_antigua" not in _kinds(ctx)


def test_region_mismatch():
    ctx = DiscrepancyContext(declared_region="BR", returned_region="SAC")
    found = [d for d in classify(ctx) if d.kind == "region_declarada_distinta"]
    assert found and found[0].severity == Severity.ALTA


def test_region_same_case_insensitive_is_silent():
    assert "region_declarada_distinta" not in _kinds(
        DiscrepancyContext(declared_region="br", returned_region="BR")
    )


def test_identity_mismatch():
    ctx = DiscrepancyContext(requested_uid="100", returned_uid="200")
    assert "uid_identidad_inconsistente" in _kinds(ctx)


def test_derived_reading_flagged():
    ctx = DiscrepancyContext(independent_reading=False, reading_source_key="derived")
    assert "lectura_independiente_vs_derivada" in _kinds(ctx)


def test_independent_reading_not_flagged():
    assert "lectura_independiente_vs_derivada" not in _kinds(
        DiscrepancyContext(independent_reading=True)
    )


def test_http_ok_with_app_error():
    ctx = DiscrepancyContext(http_status=200, app_error="rate_limit")
    found = [d for d in classify(ctx) if d.kind == "http_ok_con_error_aplicacion"]
    assert found and found[0].confidence == "alta"


def test_http_ok_without_app_error_is_silent():
    assert "http_ok_con_error_aplicacion" not in _kinds(DiscrepancyContext(http_status=200))


def test_http_error_status_is_not_this_kind():
    assert "http_ok_con_error_aplicacion" not in _kinds(
        DiscrepancyContext(http_status=500, app_error="boom")
    )


def test_uncertain_outcome():
    ctx = DiscrepancyContext(outcome_uncertain=True)
    found = [d for d in classify(ctx) if d.kind == "timeout_resultado_incierto"]
    assert found and "contador" in found[0].next_test


def test_process_without_session():
    ctx = DiscrepancyContext(process_running=True, session_evidence=False)
    assert "proceso_activo_sin_sesion" in _kinds(ctx)


def test_process_with_session_is_silent():
    assert "proceso_activo_sin_sesion" not in _kinds(
        DiscrepancyContext(process_running=True, session_evidence=True)
    )


def test_ui_event_without_counter_change():
    ctx = DiscrepancyContext(ui_event=True, counter_changed=False)
    found = [d for d in classify(ctx) if d.kind == "evento_ui_sin_cambio_contador"]
    assert found and found[0].confidence == "baja"


def test_ui_event_with_counter_change_is_silent():
    assert "evento_ui_sin_cambio_contador" not in _kinds(
        DiscrepancyContext(ui_event=True, counter_changed=True)
    )


def test_unattributed_connection():
    assert "conexion_sin_atribucion" in _kinds(DiscrepancyContext(connection_attributed=False))


def test_real_source_missing_is_critical():
    ctx = DiscrepancyContext(real_source_configured=False)
    found = [d for d in classify(ctx) if d.kind == "fuente_real_no_configurada"]
    assert found and found[0].severity == Severity.CRITICA


def test_inconclusive_by_low_evidence():
    ctx = DiscrepancyContext(usable_evidence_count=1)
    assert "inconcluso_por_falta_de_evidencia" in _kinds(ctx)


def test_enough_evidence_is_not_inconclusive():
    assert "inconcluso_por_falta_de_evidencia" not in _kinds(
        DiscrepancyContext(usable_evidence_count=2)
    )


# --------------------------------------------------------------------------- #
# Independence: two causes stay two findings
# --------------------------------------------------------------------------- #
def test_two_causes_are_not_merged():
    ctx = DiscrepancyContext(declared_region="BR", returned_region="SAC", http_status=200, app_error="limit")
    kinds = _kinds(ctx)
    assert "region_declarada_distinta" in kinds
    assert "http_ok_con_error_aplicacion" in kinds


def test_every_discrepancy_carries_next_test_and_alternatives():
    ctx = DiscrepancyContext(
        visual_likes=1, reading_likes=2, declared_region="BR", returned_region="SAC",
        http_status=200, app_error="x", real_source_configured=False,
    )
    for d in classify(ctx):
        assert d.next_test, d.code
        assert d.alternatives, d.code
        assert d.confidence in ("alta", "media", "baja")
        assert d.kind in KINDS


# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #
def test_summary_counts_and_honesty_note():
    ctx = DiscrepancyContext(declared_region="BR", returned_region="SAC", real_source_configured=False)
    summary = summarize(classify(ctx))
    assert summary["total"] == 2
    assert summary["by_kind"]["region_declarada_distinta"] == 1
    assert "no" in summary["note"].lower()
