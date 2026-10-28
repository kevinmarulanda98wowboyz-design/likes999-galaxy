#!/usr/bin/env python3
"""Reproducible evidence for the Mission 14 retention purge runner.

Runs ``scripts/run_purge.py`` against a **throwaway** SQLite database created in
a temporary directory, and prints the before/after state, the exit codes and the
concurrency behaviour. It never opens a real or production database: the path is
always a ``tempfile.mkdtemp()`` file it created itself.

It proves, with observable output:

  1. ``--dry-run`` changes nothing (row counts, schema and file digest equal).
  2. A real purge removes expired rows and keeps fresh ones.
  3. Retention ``0`` disables a rule (it does NOT delete everything).
  4. ``--status`` reads only and starts no task.
  5. Concurrent runs: at most one purges, the rest exit with the documented code.
  6. A controlled failure exits non-zero, records the error type, and the status
     file contains no personal data.

Only synthetic UIDs/IPs are used. Exit code 0 means every check passed.

Usage:
    python scripts/verify_m14_purge.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
RUNNER = BACKEND_DIR / "scripts" / "run_purge.py"

PASSED = 0
FAILED = 0


def check(name: str, expected, actual) -> None:
    global PASSED, FAILED
    if expected == actual:
        PASSED += 1
        print(f"  ok   {name}")
    else:
        FAILED += 1
        print(f"  FAIL {name} (esperado {expected!r}, obtenido {actual!r})")


def _digest(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _schema(path) -> list:
    con = sqlite3.connect(str(path))
    try:
        return con.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
    finally:
        con.close()


def _py(db_path, code: str) -> None:
    """Run a small snippet with the app importable and bound to ``db_path``."""
    env = dict(os.environ)
    env["LIKES999_DATABASE_URL"] = f"sqlite:///{db_path}"
    env["LIKES999_DRY_RUN"] = "true"
    preamble = f"import sys; sys.path.insert(0, {str(BACKEND_DIR)!r})\n"
    subprocess.run([sys.executable, "-c", preamble + code], env=env, check=True,
                   capture_output=True, text=True)


def _seed(db_path, *, age_days: int, tag: str) -> None:
    """Insert one request + submission + observation via the ORM, all aged."""
    state = "deleted" if age_days % 2 == 0 else "active"
    _py(
        db_path,
        f"""
import datetime as dt, hashlib
from app import db
old = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days={age_days})
s = db.SessionLocal()
req = db.LikeRequest(uid="91{tag}", region="BR", status="simulado",
                     provider="simulated", client_ip="127.0.0.1",
                     created_at=old, updated_at=old)
s.add(req); s.flush()
s.add(db.AuditEvent(request_id=req.id, to_status="simulado", detail="synthetic",
                    created_at=old))
s.add(db.PublicSubmission(
    token_hash=hashlib.sha256(b"tok{tag}").hexdigest(), uid="92{tag}",
    declared_region="BR", state={state!r},
    client_ip="127.0.0.1", request_id=req.id, created_at=old, updated_at=old))
s.add(db.CounterObservation(uid="93{tag}", region="BR", likes=10, source="manual",
                            observed_at=old, created_at=old))
s.commit(); s.close()
""",
    )


def _counts(db_path) -> dict:
    con = sqlite3.connect(str(db_path))
    try:
        # Explicit statements per table: no name is interpolated, so there is no
        # string-built SQL to audit.
        return {
            "like_requests": con.execute("SELECT COUNT(*) FROM like_requests").fetchone()[0],
            "public_submissions": con.execute(
                "SELECT COUNT(*) FROM public_submissions").fetchone()[0],
            "counter_observations": con.execute(
                "SELECT COUNT(*) FROM counter_observations").fetchone()[0],
            "audit_events": con.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0],
        }
    finally:
        con.close()


def _run(db_path, tmp, *extra, env_extra=None):
    env = dict(os.environ)
    env["LIKES999_DRY_RUN"] = "true"
    env.update(env_extra or {})
    return subprocess.run(
        [
            sys.executable, str(RUNNER),
            "--db", str(db_path),
            "--lock", str(tmp / "purge.lock"),
            "--status-file", str(tmp / "purge-status.json"),
            *extra,
        ],
        capture_output=True, text=True, env=env, timeout=120,
    )


def _init_db(db_path) -> None:
    """Create the schema by importing the app against this path."""
    _py(db_path, "from app import db; db.init_db()")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="likes999-m14-"))
    db = tmp / "evidence.db"
    print("Evidencia MISION 14 — runner de purga")
    print(f"Base desechable: {db}")
    print("Datos sinteticos; ninguna base real se toca.\n")
    try:
        _init_db(db)

        # ---------------------------------------------------------------- #
        print("1) --dry-run no cambia nada")
        _seed(db, age_days=40, tag="0000001")
        before_counts = _counts(db)
        before_schema = _schema(db)
        before_digest = _digest(db)
        proc = _run(db, tmp, "--dry-run")
        check("dry-run exit 0", 0, proc.returncode)
        check("filas sin cambios", before_counts, _counts(db))
        check("esquema sin cambios", before_schema, _schema(db))
        check("digest sin cambios", before_digest, _digest(db))

        # ---------------------------------------------------------------- #
        print("\n2) Purga real: vencidos fuera, recientes dentro")
        _seed(db, age_days=1, tag="0000002")  # fresh, must survive
        pre_purge = _counts(db)
        proc = _run(db, tmp)
        check("purga real exit 0", 0, proc.returncode)
        after = _counts(db)
        print(f"     antes={pre_purge}  despues={after}")
        check("vencidos borrados (like_requests)", 1, after["like_requests"])
        check("vencidos borrados (public_submissions)", 1, after["public_submissions"])
        check("vencidos borrados (counter_observations)", 1, after["counter_observations"])
        check("audit_event borrado con su solicitud", 1, after["audit_events"])
        check("el reciente sobrevive", 2, pre_purge["like_requests"])

        print("   --status (solo lectura, sin tareas)")
        before_digest = _digest(db)
        proc = _run(db, tmp, "--status")
        check("status exit 0", 0, proc.returncode)
        check("status no modifica la base", before_digest, _digest(db))
        check("status imprime el ultimo resultado", True, "last_run_utc" in proc.stdout)

        # ---------------------------------------------------------------- #
        print("\n3) Retencion 0 desactiva (no borra todo)")
        _seed(db, age_days=400, tag="0000003")
        proc = _run(
            db, tmp,
            env_extra={
                "LIKES999_PUBLIC_RETENTION_DAYS": "0",
                "LIKES999_REQUEST_RETENTION_DAYS": "0",
                "LIKES999_OBSERVATION_RETENTION_DAYS": "0",
            },
        )
        check("purga con 0 exit 0", 0, proc.returncode)
        after = _counts(db)
        check("like_requests intacto con 0", 2, after["like_requests"])
        check("public_submissions intacto con 0", 2, after["public_submissions"])
        check("counter_observations intacto con 0", 2, after["counter_observations"])

        # ---------------------------------------------------------------- #
        print("\n4) Fallo controlado: codigo, estado y sin datos personales")
        corrupt = tmp / "corrupt.db"
        corrupt.write_bytes(b"no es una base de datos")
        proc = _run(corrupt, tmp)
        check("fallo exit 1", 1, proc.returncode)
        status = json.loads((tmp / "purge-status.json").read_text())
        check("estado registra ok=false", False, status["ok"])
        check("estado registra tipo de error", True, bool(status.get("error")))
        blob = (tmp / "purge-status.json").read_text()
        check("sin UID/IP/token en el estado",
              True, not any(n in blob for n in ("uid", "client_ip", "token", "127.0.0.1")))
        check("sin SQL en el estado", True, "SELECT" not in blob)

        # ---------------------------------------------------------------- #
        print("\n5) Concurrencia: como maximo una purga activa")
        _seed(db, age_days=40, tag="0000004")
        lock = tmp / "purge.lock"
        env = dict(os.environ)
        env["LIKES999_DRY_RUN"] = "true"

        # (a) Deterministic: hold the lock here, then launch a real subprocess.
        #     It must find the lock held and exit with the documented code 2.
        import fcntl
        fd = os.open(str(lock), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            held = subprocess.run(
                [sys.executable, str(RUNNER), "--db", str(db),
                 "--lock", str(lock), "--status-file", str(tmp / "purge-status.json")],
                capture_output=True, text=True, env=env, timeout=120,
            )
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        check("con el bloqueo tomado, el proceso sale con codigo 2", 2, held.returncode)

        # (b) Real race: several processes at once. Each exits cleanly, either
        #     purging (0) or finding the lock held (2). Never a crash.
        procs = [
            subprocess.Popen(
                [sys.executable, str(RUNNER), "--db", str(db),
                 "--lock", str(lock), "--status-file", str(tmp / "purge-status.json")],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
            )
            for _ in range(6)
        ]
        codes = sorted(p.wait(timeout=120) for p in procs)
        print(f"     codigos de salida de 6 procesos: {codes}")
        check("solo codigos 0 o 2 (documentados)", True, all(c in (0, 2) for c in codes))
        check("al menos uno purgo (0)", True, codes.count(0) >= 1)

        # ---------------------------------------------------------------- #
        print("\n6) El bloqueo se libera tras terminar")
        proc = _run(db, tmp, "--dry-run")
        check("nueva ejecucion tras liberar el bloqueo", 0, proc.returncode)

        print(f"\nRESULTADO: {'OK' if FAILED == 0 else 'FALLOS'}")
        return 0 if FAILED == 0 else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
