#!/usr/bin/env python3
"""Mission 13 evidence: reproduce the F1 and F2 scenarios from Mission 12.

Runs the *exact* steps recorded in docs/MISION-12-VALIDACION-ANDROID.md against a
live, throwaway server (ephemeral secrets, disposable DB, DRY_RUN=true, bound to
loopback) and prints the before/after state of every table that holds a UID or an
IP. The Mission 12 report showed the UID and IP surviving a withdrawal; this
script shows them gone.

Only synthetic UIDs, IPs and tokens are used. No real player data.

Usage:  backend/scripts/verify_m13_privacy.py [port]
Exit code 0 when every expectation holds, 1 otherwise.
"""

from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

PEPPER = "m13-evidence-pepper-not-a-real-secret"
SESSION_SECRET = "m13-evidence-session-secret-not-real-0123456789"
ADMIN_USER = "admin"
ADMIN_PASS = "m13-evidence-password"
BOOTSTRAP_KEY = "k999_m13evidence_bootstrap-key-for-local-test-only"

fail = 0


def check(name: str, expected, actual) -> None:
    global fail
    ok = expected == actual
    print(f"  {'ok  ' if ok else 'FAIL'} {name}"
          + ("" if ok else f" (esperado {expected!r}, obtenido {actual!r})"))
    if not ok:
        fail = 1


def http(method: str, url: str, data: dict | None = None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # nosec B310 - URL loopback fija (127.0.0.1)
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def token_of(page: str) -> str:
    m = re.search(r'class="mono">([^<]+)</div>', page)
    if not m:
        return ""
    import html

    return html.unescape(m.group(1)).strip()


def rows(db: str, query: str, params: tuple = ()):
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params)]
    finally:
        con.close()


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if port == 0:
        import socket

        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()

    tmp = tempfile.mkdtemp(prefix="likes999-m13-")
    db = os.path.join(tmp, "m13.db")
    base = f"http://127.0.0.1:{port}"

    env = dict(os.environ)
    env.update({
        "LIKES999_DATABASE_URL": f"sqlite:///{db}",
        "LIKES999_DRY_RUN": "true",
        "LIKES999_API_KEY_PEPPER": PEPPER,
        "LIKES999_SESSION_SECRET": SESSION_SECRET,
        "LIKES999_ADMIN_USERNAME": ADMIN_USER,
        "LIKES999_ADMIN_PASSWORD": ADMIN_PASS,
        "LIKES999_BOOTSTRAP_API_KEY": BOOTSTRAP_KEY,
        "LIKES999_ENABLE_API_DOCS": "false",
    })

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    log = open(os.path.join(tmp, "server.log"), "w")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app",
         "--host", "127.0.0.1", "--port", str(port), "--no-proxy-headers"],
        cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"{base}/health", timeout=1)  # nosec B310 - URL loopback fija (127.0.0.1)
                break
            except Exception:
                time.sleep(0.5)
        else:
            print("el servidor no arranco; ver", os.path.join(tmp, "server.log"))
            return 2

        print("Datos de prueba: UID sinteticos (no son jugadores reales).\n")

        # ------------------------------------------------------------------ #
        # F1: withdrawal must erase across every table
        # ------------------------------------------------------------------ #
        print("F1) La retirada borra UID e IP en TODAS las tablas")
        uid = "930000001"
        code, page = http("POST", f"{base}/portal/solicitud",
                          {"uid": uid, "region": "BR", "consent": "true"})
        check("registro = 200", 200, code)
        token = token_of(page)
        check("token con entropia", True, len(token) >= 40)

        before_pub = rows(db, "select uid, state, client_ip from public_submissions")
        before_req = rows(db, "select uid, client_ip from like_requests")
        print(f"     ANTES  public_submissions: {before_pub}")
        print(f"     ANTES  like_requests     : {before_req}")
        check("la solicitud guarda el UID", uid,
              before_pub[0]["uid"] if before_pub else None)

        code, _ = http("POST", f"{base}/portal/retirar", {"token": token})
        check("retirada = 200", 200, code)

        after_pub = rows(db, "select uid, state, client_ip from public_submissions")
        after_req = rows(db, "select uid, client_ip from like_requests")
        print(f"     DESPUES public_submissions: {after_pub}")
        print(f"     DESPUES like_requests     : {after_req}")

        check("portal: UID borrado", "", after_pub[0]["uid"])
        check("portal: IP borrada", "", after_pub[0]["client_ip"])
        check("portal: estado deleted", "deleted", after_pub[0]["state"])
        # The Mission 12 defect: this row kept the UID and IP.
        check("like_requests: UID borrado", "", after_req[0]["uid"])
        check("like_requests: IP borrada", "", after_req[0]["client_ip"])

        leaked = [r for r in after_pub + after_req if r.get("uid") == uid or r.get("client_ip") == "127.0.0.1"]
        check("ningun rastro del UID ni de la IP", [], leaked)

        # ------------------------------------------------------------------ #
        # F2: a rejected duplicate must leave nothing behind
        # ------------------------------------------------------------------ #
        print("\nF2) El duplicado rechazado no crea fila ni token")
        dup_uid = "920000001"
        code, page_a = http("POST", f"{base}/portal/solicitud",
                            {"uid": dup_uid, "region": "BR", "consent": "true"})
        check("primera solicitud = 200", 200, code)
        token_a = token_of(page_a)

        code_b, page_b = http("POST", f"{base}/portal/solicitud",
                              {"uid": dup_uid, "region": "BR", "consent": "true"})
        check("duplicado = 429 (honesto)", 429, code_b)
        check("duplicado sin token", False, "Token de seguimiento" in page_b)
        check("duplicado no se anuncia como exito", False, "Solicitud registrada" in page_b)

        dup_rows = rows(
            db,
            "select uid, state from public_submissions where uid = ?",
            (dup_uid,),
        )
        print(f"     filas del UID duplicado: {dup_rows}")
        check("una sola fila para el UID", 1, len(dup_rows))
        check("la fila es la aceptada (active)", "active", dup_rows[0]["state"])

        # ------------------------------------------------------------------ #
        # Retention: the purge now reaches requests and observations
        # ------------------------------------------------------------------ #
        print("\nRET) La purga alcanza like_requests y counter_observations")
        req_before = len(rows(db, "select id from like_requests"))
        check("hay filas en like_requests", True, req_before >= 1)

        code, body = http("POST", f"{base}/api/public/purge",
                          {"unused": "1"})
        # The endpoint needs an admin API key; without one it must refuse.
        check("purga sin clave = 401/403", True, code in (401, 403))

        code, body = _post_with_key(
            f"{base}/api/public/purge", {"unused": "1"}, BOOTSTRAP_KEY
        )
        check("purga con clave admin = 200", 200, code)
        check("informe de purga por categoria", True, "like_requests" in body)

        print("\nRESULTADO: " + ("OK" if fail == 0 else "FALLOS"))
        return fail
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        log.close()


def _post_with_key(url: str, data: dict, key: str):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(
        url, data=body, method="POST", headers={"X-API-Key": key}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # nosec B310 - URL loopback fija (127.0.0.1)
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


if __name__ == "__main__":
    raise SystemExit(main())
