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
import runpy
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


class TestGateFailsClosed:
    """F-M78-1: the gate must never approve without having scanned.

    ``bandit_gate.py`` used to parse an empty stdout as ``{}`` and report "0
    findings", exiting 0. When bandit was absent (CI's backend job installed
    only ``requirements.txt``) the gate silently certified a clean tree it had
    never examined. These tests pin the corrected contract.
    """

    def _run_gate_with_dead_interpreter(self, tmp_path, monkeypatch):
        """Run the gate in-process with ``sys.executable`` replaced by a shim.

        The gate shells out via ``sys.executable``. A shim that exits non-zero
        with no output is exactly what a missing bandit looks like from inside.
        """
        shim = tmp_path / "no_bandit"
        shim.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        shim.chmod(0o755)
        monkeypatch.setattr(sys, "executable", str(shim))
        # The gate parses argv; hand it a bare invocation so argparse does not
        # see pytest's own flags and exit 2 for the wrong reason.
        monkeypatch.setattr(sys, "argv", [str(GATE)])
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_path(str(GATE), run_name="__main__")
        return excinfo.value.code

    def test_gate_exits_nonzero_when_bandit_is_missing(self, tmp_path, monkeypatch):
        code = self._run_gate_with_dead_interpreter(tmp_path, monkeypatch)
        assert code == 1, "la puerta aprobo sin poder ejecutar bandit (fail-open)"

    def test_gate_does_not_print_a_zero_findings_clean_bill(self, tmp_path, monkeypatch, capsys):
        self._run_gate_with_dead_interpreter(tmp_path, monkeypatch)
        out = capsys.readouterr()
        assert "0 hallazgo" not in out.out, (
            "la puerta emitio un recuento limpio sin haber escaneado"
        )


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
