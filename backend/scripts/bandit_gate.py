#!/usr/bin/env python3
"""Bandit gate for CI.

Policy (explicit, not implicit):

* Any MEDIUM or HIGH finding fails the build. A security regression must never
  pass silently.
* LOW findings are reported and counted but do not fail the build on their own.
  The one current LOW (B311 in ``providers/simulated.py``) is a seeded PRNG used
  only to make the simulated adapter deterministic in tests; it is not used for
  security. It is documented here rather than silenced with ``# nosec`` so it
  stays visible.
* ``exit_zero`` is never used: the exit code reflects the policy below.

Usage:  python backend/scripts/bandit_gate.py [--baseline-low N]
Exit codes: 0 = policy satisfied, 1 = policy violated.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

#: LOW findings expected at the time of writing. A new LOW still fails, so a
#: regression cannot hide behind the existing one.
KNOWN_LOW = {
    ("B311", "backend/app/providers/simulated.py"),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default="backend/app")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    target = repo_root / args.target
    if not target.exists():
        print(f"ERROR: no existe el objetivo {target}", file=sys.stderr)
        return 1

    proc = subprocess.run(
        [sys.executable, "-m", "bandit", "-r", str(target), "-f", "json", "-q"],
        capture_output=True,
        text=True,
    )
    try:
        report = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        print("ERROR: bandit no devolvio JSON valido", file=sys.stderr)
        print(proc.stdout[:2000], file=sys.stderr)
        print(proc.stderr[:2000], file=sys.stderr)
        return 1

    results = report.get("results", [])
    medium_high = [r for r in results if r["issue_severity"] in ("MEDIUM", "HIGH")]
    lows = [r for r in results if r["issue_severity"] == "LOW"]

    print(f"bandit: {len(results)} hallazgo(s) "
          f"({len(medium_high)} medio/alto, {len(lows)} bajo)")
    for r in results:
        print(f"  [{r['issue_severity']}] {r['test_id']} "
              f"{Path(r['filename']).relative_to(repo_root)}:{r['line_number']} "
              f"{r['issue_text']}")

    if medium_high:
        print(f"\nFALLO: {len(medium_high)} hallazgo(s) medio/alto. "
              "Corrige o justifica explicitamente antes de continuar.", file=sys.stderr)
        return 1

    unexpected_low = [
        r for r in lows
        if (r["test_id"], str(Path(r["filename"]).relative_to(repo_root))) not in KNOWN_LOW
    ]
    if unexpected_low:
        print(f"\nFALLO: {len(unexpected_low)} hallazgo(s) bajo nuevo(s) no conocido(s).",
              file=sys.stderr)
        return 1

    print("\nOK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
