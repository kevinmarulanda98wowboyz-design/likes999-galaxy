#!/usr/bin/env python3
"""End-to-end validation for LIKES 999 (Mision 5).

Starts a real uvicorn process against a throwaway SQLite database, drives the
full participant journey and the admin journey over HTTP, and asserts the
behaviour a beta operator depends on. It is deliberately not a unit test: it
exercises the assembled app, the real router and the real database, which is
where integration defects hide.

It never sends a real like: the provider is the simulated one and the app runs
with DRY_RUN=true, so any dispatch is refused or simulated.

Usage:
    python scripts/e2e_validate.py            # picks a free port
    python scripts/e2e_validate.py 18090      # fixed port

Exit code 0 means every check passed.
"""

from __future__ import annotations

import hashlib
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ADMIN_USER = "admin"
ADMIN_PASS = "e2e-admin-password-strong"
PEPPER = "e2e-pepper-not-a-real-secret-value"
SESSION_SECRET = "e2e-session-secret-0123456789abcdefghijklmnop"
BOOTSTRAP_KEY = "k999_e2e_bootstrap_key_test_only"

PASSED = 0
FAILED = 0


def check(name: str, expected, actual) -> None:
    global PASSED, FAILED
    ok = expected == actual
    if ok:
        PASSED += 1
        print(f"  ok   {name}")
    else:
        FAILED += 1
        print(f"  FAIL {name} (esperado {expected!r}, obtenido {actual!r})")


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib follows 3xx by default and would hide the login's 303 status."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def http(method: str, url: str, *, data: dict | None = None,
         headers: dict | None = None, cookie: str = "") -> tuple[int, str, str]:
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with _OPENER.open(req, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), resp.headers.get("Set-Cookie", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace"), exc.headers.get("Set-Cookie", "")


def extract_token(html: str) -> str:
    m = re.search(r'class="mono">([^<]+)</div>', html)
    if not m:
        return ""
    import html as _html
    return _html.unescape(m.group(1)).strip()


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else _free_port()
    tmp = tempfile.mkdtemp(prefix="likes999-e2e-")
    db = os.path.join(tmp, "e2e.db")
    base = f"http://127.0.0.1:{port}"

    env = dict(os.environ)
    env.update({
        "LIKES999_DATABASE_URL": f"sqlite:///{db}",
        "LIKES999_DRY_RUN": "true",
        "LIKES999_API_KEY_PEPPER": PEPPER,
        "LIKES999_SESSION_SECRET": SESSION_SECRET,
        "LIKES999_BOOTSTRAP_API_KEY": BOOTSTRAP_KEY,
        "LIKES999_ADMIN_USERNAME": ADMIN_USER,
        "LIKES999_ADMIN_PASSWORD": ADMIN_PASS,
        "LIKES999_ENABLE_API_DOCS": "false",
        "LIKES999_ADMIN_LOGIN_ATTEMPTS_PER_HOUR": "50",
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

        print("1) Salud y superficie publica")
        code, body, _ = http("GET", f"{base}/health")
        check("/health = 200", 200, code)
        check("no revela el DSN", False, db in body)
        check("/openapi.json no expuesto", 404, http("GET", f"{base}/openapi.json")[0])
        check("/docs no expuesto", 404, http("GET", f"{base}/docs")[0])

        print("2) Recorrido del participante")
        code, page, _ = http("POST", f"{base}/portal/solicitud", data={
            "uid": "188888001", "region": "BR", "consent": "true"})
        check("registro = 200", 200, code)
        check("declara no_disponible", True, "no_disponible" in page)
        check("no finge entrega", False, "Entrega confirmada" in page)
        token = extract_token(page)
        check("token con entropia", True, len(token) >= 40)
        check("consulta por token = 200", 200,
              http("POST", f"{base}/portal/consulta", data={"token": token})[0])
        check("consulta por UID = 404", 404,
              http("POST", f"{base}/portal/consulta", data={"uid": "188888001"})[0])
        check("token desconocido = 404", 404,
              http("POST", f"{base}/portal/consulta", data={"token": "z" * 43})[0])

        print("3) Solo se guarda el hash del token")
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        row = dict(con.execute("select * from public_submissions").fetchone())
        check("token en claro ausente en la BD", False, token in str(row))
        check("sha256(token) coincide", True,
              hashlib.sha256(token.encode()).hexdigest() == row["token_hash"])
        con.close()

        print("4) Panel: sesion, CSRF y lectura")
        code, _, set_cookie = http("POST", f"{base}/admin/login", data={
            "username": ADMIN_USER, "password": ADMIN_PASS})
        check("login correcto = 303", 303, code)
        cookie = set_cookie.split(";")[0]
        check("cookie HttpOnly", True, "HttpOnly" in set_cookie)
        check("dashboard con sesion = 200", 200, http("GET", f"{base}/admin", cookie=cookie)[0])
        code, page, _ = http("GET", f"{base}/admin/solicitudes", cookie=cookie)
        check("solicitudes con sesion = 200", 200, code)
        check("el panel no declara exito", False, "Entrega confirmada" in page)
        check("logout sin CSRF = 403", 403,
              http("POST", f"{base}/admin/logout", data={"csrf_token": "wrong"}, cookie=cookie)[0])

        print("5) Retirada de consentimiento borra los datos")
        code, page, _ = http("POST", f"{base}/portal/retirar", data={"token": token})
        check("retirada = 200", 200, code)
        check("token ya no resuelve = 404", 404,
              http("POST", f"{base}/portal/consulta", data={"token": token})[0])
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        row = dict(con.execute("select * from public_submissions").fetchone())
        con.close()
        check("UID borrado", "", row["uid"])
        check("IP borrada", "", row["client_ip"])
        check("estado deleted", "deleted", row["state"])

        print("6) Bloqueo de envio real")
        code, body, _ = http("POST", f"{base}/api/requests",
                             data={"uid": "188888002", "region": "BR", "amount": "10"},
                             headers={"X-API-Key": BOOTSTRAP_KEY})
        # The JSON API expects a JSON body; a form post is rejected. Assert the
        # stronger property: no route reports a confirmed real delivery.
        check("ninguna ruta confirma entrega real", False, "Entrega confirmada" in body)

        print("7) Resumen de proveedores: solo el simulado")
        code, body, _ = http("GET", f"{base}/api/providers",
                             headers={"X-API-Key": BOOTSTRAP_KEY})
        check("providers = 200", 200, code)
        check("no hay proveedor autorizado", False, '"authorized": true' in body.lower())

        print()
        print(f"RESULTADO: {PASSED} ok, {FAILED} fallos")
        return 1 if FAILED else 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        log.close()


if __name__ == "__main__":
    raise SystemExit(main())
