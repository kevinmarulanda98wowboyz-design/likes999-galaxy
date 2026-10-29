"""M61 — Root-cause investigation tests.

These tests check the *discipline* of the investigation: every hypothesis has a
minimal test and alternatives, every matrix row has a valid state, our own
defects are labelled as ours, and no external behaviour is asserted as fact.
"""

from __future__ import annotations

import json

from app.root_cause_investigation import (
    CATEGORIES,
    LAYERS,
    STATES,
    build_report,
    classify_current,
    hypotheses,
    render_markdown,
    root_cause_matrix,
)
from scripts import galaxy_engine


def test_every_hypothesis_is_complete():
    for h in hypotheses():
        assert h.observation and h.statement
        assert h.alternatives, h.code
        assert h.minimal_test, h.code
        assert h.expected_if_true and h.expected_if_false, h.code
        assert h.state in STATES, h.code
        assert h.confidence in ("alta", "media", "baja"), h.code
        assert h.layer in LAYERS, h.code


def test_hypotheses_cover_several_layers():
    layers = {h.layer for h in hypotheses()}
    assert {"A", "B", "C", "D", "E", "F"} <= layers


def test_matrix_uses_only_known_categories_and_states():
    for entry in root_cause_matrix():
        assert entry.category in CATEGORIES, entry.code
        assert entry.state in STATES, entry.code


def test_our_defects_are_labelled_ours():
    ours = [e for e in root_cause_matrix() if e.ours]
    assert ours, "debe haber entradas marcadas como propias"
    for e in ours:
        assert e.category == "errores_propios"


def test_matrix_covers_the_two_missing_interfaces():
    codes = {e.code for e in root_cause_matrix()}
    assert "C8_LECTURA" in codes
    assert "C9_ESCRITURA" in codes


def test_report_invariants_are_the_dry_run_ones():
    report = build_report()
    assert report["invariants"]["dry_run"] is True
    assert report["invariants"]["active_provider"] == "simulated"
    assert report["invariants"]["provider_base_url_set"] is False


def test_report_never_claims_a_definitive_remote_root():
    report = build_report()
    text = report["conclusion"].lower()
    # The conclusion must name the external block, not assert a Free Fire fault.
    assert "autorizada" in text
    assert "free fire" not in text


def test_classify_current_flags_missing_real_source():
    found = classify_current()
    codes = {d["code"] for d in found}
    assert "D11_FUENTE_REAL_NO_CONFIGURADA" in codes


def test_markdown_has_hypotheses_and_matrix():
    md = render_markdown(build_report())
    assert "## Hipotesis" in md and "## Matriz de causa raiz" in md


def test_hypotheses_that_are_blocked_say_why():
    for h in hypotheses():
        if h.state == "bloqueado":
            assert h.limitations, h.code


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def test_cli_investigate_writes_both_files(capsys, tmp_path):
    code = galaxy_engine.main(["--home", str(tmp_path / "h"), "investigate", "--out", str(tmp_path / "inv")])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["ok"]
    from pathlib import Path

    assert Path(out["files"]["json"]).exists()
    assert Path(out["files"]["markdown"]).exists()
    payload = json.loads(Path(out["files"]["json"]).read_text(encoding="utf-8"))
    assert payload["invariants"]["dry_run"] is True
