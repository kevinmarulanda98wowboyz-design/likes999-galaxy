#!/usr/bin/env python3
"""Bandit gate for CI.

Policy (explicit, not implicit):

* Any MEDIUM or HIGH finding fails the build. A security regression must never
  pass silently.
* LOW findings are reported and counted but do not fail the build on their own,
  as long as they match the known, justified set below.
* ``exit_zero`` is never used: the exit code reflects the policy below.

Scope: ``backend/app`` **and** ``backend/scripts``. The scripts were previously
out of scope, which let ten MEDIUM findings (B310 urlopen, B608 string-built SQL)
sit unexamined. They are covered now; the ones that remain are either fixed or
explicitly exempted with a reason.

Usage:  python backend/scripts/bandit_gate.py [--target DIR ...]
Exit codes: 0 = policy satisfied, 1 = policy violated.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

#: LOW findings expected at the time of writing, as (test_id, relative path).
#: A new LOW still fails, so a regression cannot hide behind these.
KNOWN_LOW = {
    # Seeded PRNG to make the simulated adapter deterministic in tests; not used
    # for anything security-relevant.
    ("B311", "backend/app/providers/simulated.py"),
    # The verification/rehearsal scripts import subprocess and urllib to drive
    # local processes and loopback URLs. Each call site that flagged is either a
    # fixed command list or a literal 127.0.0.1 URL; the remaining findings are
    # the import notices themselves.
    ("B404", "backend/scripts/bandit_gate.py"),
    ("B603", "backend/scripts/bandit_gate.py"),
    ("B404", "backend/scripts/beta_rehearsal.py"),
    ("B603", "backend/scripts/beta_rehearsal.py"),
    ("B105", "backend/scripts/beta_rehearsal.py"),
    ("B404", "backend/scripts/e2e_validate.py"),
    ("B603", "backend/scripts/e2e_validate.py"),
    ("B105", "backend/scripts/e2e_validate.py"),
    ("B404", "backend/scripts/mobile_audit.py"),
    ("B603", "backend/scripts/mobile_audit.py"),
    ("B607", "backend/scripts/mobile_audit.py"),
    ("B110", "backend/scripts/mobile_audit.py"),
    ("B404", "backend/scripts/resolve-matrix.py"),
    ("B603", "backend/scripts/resolve-matrix.py"),
    ("B105", "backend/scripts/resolve-matrix.py"),
    ("B404", "backend/scripts/verify_m13_privacy.py"),
    ("B603", "backend/scripts/verify_m13_privacy.py"),
    ("B105", "backend/scripts/verify_m13_privacy.py"),
    ("B404", "backend/scripts/verify_m14_purge.py"),
    ("B603", "backend/scripts/verify_m14_purge.py"),
    # The M52 observer CLI spawns its own monitor process. The command is a
    # fixed argument list built from sys.executable plus literal flags and
    # operator-provided UID/region strings; it never executes a shell and never
    # runs anything the caller did not already control.
    ("B404", "backend/scripts/profile_observer.py"),
    ("B603", "backend/scripts/profile_observer.py"),
    # The M59 Android agent runs only fixed, read-only system queries (``pm
    # list packages``, ``getprop``, ``dumpsys package``, ``ps -A``) built from
    # literal strings; it never executes a shell, never takes a command from the
    # caller and never reads app data. The B404 is the import notice.
    ("B404", "backend/app/android_agent.py"),
    ("B603", "backend/app/android_agent.py"),
    # Una cuenta abierta solo con Google no tiene contrasena local: la fila se
    # crea con el hash vacio y el acceso por email queda cerrado para ella (el
    # login comprueba que haya hash antes de comparar). No es una credencial
    # filtrada, es la ausencia deliberada de una.
    ("B106", "backend/app/accounts.py"),
    # B105/B106 en garena_link: una URL publica de token, el client_secret
    # publico del cliente Free Fire 100067 (sobrescribible) y un refresh_token
    # vacio deliberado; no son credenciales de usuario.
    ("B105", "backend/app/wire/garena_link.py"),
    ("B106", "backend/app/wire/garena_link.py"),
    # B110: marcar la cookie para relink es best-effort; si el vault falla, el
    # resultado ya es needs_relink y no debe enmascararlo.
    ("B110", "backend/app/wire/panel.py"),
    # B105 on the task queue is a SQL fragment (``TEXT NOT NULL DEFAULT ''``)
    # detected as a password because of the word "TEXT"; it is schema, not a
    # credential.
    ("B105", "backend/app/task_queue.py"),
    # B105 en oauth/sso: el charset de contrasenas invitadas, el valor vacio
    # deliberado y una URL publica se detectan por nombre, no son secretos.
    ("B105", "backend/app/guests/oauth.py"),
    ("B105", "backend/app/guests/sso.py"),
    # B112: el parser recorre offsets pequenos hasta encontrar el JWT; un offset
    # invalido es esperado y no debe abortar la busqueda.
    ("B112", "backend/app/guests/login.py"),
    # B311: la huella de dispositivo usa un PRNG sembrado para ser reproducible
    # en pruebas; no protege secretos ni decide autenticacion.
    ("B311", "backend/app/guests/device_blob.py"),
}

#: MEDIUM findings that are knowingly accepted, with the reason. Kept tiny: a
#: MEDIUM should be fixed, not exempted. Each entry is
#: (test_id, relative path, line_number).
KNOWN_MEDIUM: set[tuple[str, str, int]] = set()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--target",
        action="append",
        default=None,
        help="Directorio a escanear (repetible). Por defecto: app y scripts.",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    targets = args.target or ["backend/app", "backend/scripts"]

    results: list[dict] = []
    for rel in targets:
        target = repo_root / rel
        if not target.exists():
            print(f"ERROR: no existe el objetivo {target}", file=sys.stderr)
            return 1
        proc = subprocess.run(
            [sys.executable, "-m", "bandit", "-r", str(target), "-f", "json", "-q"],
            capture_output=True,
            text=True,
        )
        # Fail closed. If bandit is missing or died, ``stdout`` is empty; parsing
        # that as ``{}`` would report "0 findings" and pass the gate — a security
        # scan that certifies a clean tree without ever running. A gate must never
        # approve in the absence of evidence.
        stdout = (proc.stdout or "").strip()
        if not stdout:
            print(
                "ERROR: bandit no produjo salida "
                f"(exit {proc.returncode}); ¿esta instalado? "
                "La puerta falla en cerrado y no aprueba sin haber escaneado.",
                file=sys.stderr,
            )
            print(proc.stderr[:2000], file=sys.stderr)
            return 1
        try:
            report = json.loads(stdout)
        except json.JSONDecodeError:
            print("ERROR: bandit no devolvio JSON valido", file=sys.stderr)
            print(stdout[:2000], file=sys.stderr)
            print(proc.stderr[:2000], file=sys.stderr)
            return 1
        # Bandit reports per-target read failures here instead of failing the
        # process (it exits 0 even for a directory that does not exist). Treat
        # any such error as a gate failure: an unscanned target is not a pass.
        scan_errors = report.get("errors") or []
        if scan_errors:
            print(
                f"ERROR: bandit no pudo escanear {len(scan_errors)} objetivo(s)",
                file=sys.stderr,
            )
            for err in scan_errors:
                print(f"  {err.get('filename')}: {err.get('reason')}", file=sys.stderr)
            return 1
        results.extend(report.get("results", []))

    def relpath(r: dict) -> str:
        return str(Path(r["filename"]).resolve().relative_to(repo_root))

    medium_high = [r for r in results if r["issue_severity"] in ("MEDIUM", "HIGH")]
    lows = [r for r in results if r["issue_severity"] == "LOW"]

    print(f"bandit: {len(results)} hallazgo(s) "
          f"({len(medium_high)} medio/alto, {len(lows)} bajo)")
    for r in results:
        print(f"  [{r['issue_severity']}] {r['test_id']} "
              f"{relpath(r)}:{r['line_number']} {r['issue_text']}")

    unexpected_medium = [
        r for r in medium_high
        if (r["test_id"], relpath(r), r["line_number"]) not in KNOWN_MEDIUM
    ]
    if unexpected_medium:
        print(f"\nFALLO: {len(unexpected_medium)} hallazgo(s) medio/alto. "
              "Corrige o justifica explicitamente antes de continuar.", file=sys.stderr)
        return 1

    unexpected_low = [
        r for r in lows
        if (r["test_id"], relpath(r)) not in KNOWN_LOW
    ]
    if unexpected_low:
        print(f"\nFALLO: {len(unexpected_low)} hallazgo(s) bajo nuevo(s) no conocido(s).",
              file=sys.stderr)
        return 1

    print("\nOK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
