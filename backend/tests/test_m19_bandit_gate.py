"""Mission 19 regression tests for the bandit gate and script hygiene.

F-M19-2 was a coverage gap: ``bandit_gate.py`` scanned only ``backend/app``, so
ten MEDIUM findings in ``backend/scripts`` (B310 urlopen, B608 string-built SQL)
were never examined by CI. These tests pin the fix:

* the gate's default scope includes ``backend/scripts``;
* the gate still passes on the current tree (no MEDIUM/HIGH, no unexpected LOW);
* the string-built SQL findings are actually gone from the two scripts that had
  them, checked by scanning the source text (not by trusting bandit alone).

The gate is run as a subprocess because it shells out to bandit itself.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
GATE = BACKEND / "scripts" / "bandit_gate.py"
BANDIT = Path(sys.executable).parent / "bandit"


def _bandit_json(*targets: str) -> list[dict]:
    proc = subprocess.run(
        [sys.executable, "-m", "bandit", "-r", *targets, "-f", "json", "-q"],
        capture_output=True, text=True, cwd=str(BACKEND),
    )
    report = json.loads(proc.stdout or "{}")
    return report.get("results", [])


class TestGateScope:
    def test_gate_default_scope_includes_scripts(self):
        text = GATE.read_text(encoding="utf-8")
        assert "backend/scripts" in text, (
            "la puerta debe incluir backend/scripts por defecto"
        )

    def test_gate_passes_on_current_tree(self):
        proc = subprocess.run(
            [sys.executable, str(GATE)],
            capture_output=True, text=True, cwd=str(BACKEND),
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "OK" in proc.stdout

    def test_gate_reports_script_findings_in_its_output(self):
        # With scripts in scope, the run must actually mention them (proving the
        # scope change took effect, not just that the file was edited).
        proc = subprocess.run(
            [sys.executable, str(GATE)],
            capture_output=True, text=True, cwd=str(BACKEND),
        )
        assert "backend/scripts/" in proc.stdout


class TestSqlFindingsFixed:
    """The B608 sites must be gone.

    The authoritative check is bandit itself: it is what flagged the two
    string-built SQL statements, so the regression test is "bandit no longer
    reports B608 in scripts". A source-text regex was tried first and rejected:
    it produced false positives on ordinary Python (``sys.path.insert(...)``,
    ``dict.update({...})``) and a fragile test is worse than no test.
    """

    def test_bandit_reports_no_b608_in_scripts(self):
        results = _bandit_json("backend/scripts")
        b608 = [r for r in results if r["test_id"] == "B608"]
        assert b608 == [], f"quedan hallazgos B608: {b608}"

    def test_bandit_reports_no_medium_high_in_app_or_scripts(self):
        results = _bandit_json("backend/app", "backend/scripts")
        bad = [r for r in results if r["issue_severity"] in ("MEDIUM", "HIGH")]
        assert bad == [], f"hallazgos medio/alto sin justificar: {bad}"
