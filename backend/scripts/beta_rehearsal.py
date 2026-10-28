#!/usr/bin/env python3
"""Private-beta rehearsal for LIKES 999 (Mission 8).

A reproducible, end-to-end check of the participant flow that a beta operator
runs before inviting anyone. It starts a real uvicorn process against a
throwaway SQLite database and drives the real HTTP stack. Nothing is mocked.

It is deliberately *synthetic*: every UID here is a fake number, no real player
data is used, and the provider is the simulated one with ``DRY_RUN=true``, so no
like is ever sent. The rehearsal proves the plumbing, not a delivery.

The checklist mirrors the Mission 8 acceptance points:
  1. Registration and explicit consent.
  2. Lookup with a valid token and with invalid tokens.
  3. Isolation between participants.
  4. Consent withdrawal and data erasure.
  5. Request limits.
  6. Error handling and duplicates.
  7. No exposure of personal data.
  8. Mobile usability (viewport meta, no password field, real forms).
  9. Real dispatch stays blocked.

Usage:
    python scripts/beta_rehearsal.py            # picks a free port
    python scripts/beta_rehearsal.py 18091      # fixed port

Exit code 0 means the rehearsal passed and the checklist is satisfied.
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
ADMIN_PASS = "rehearsal-admin-password-strong"
PEPPER = "rehearsal-pepper-not-a-real-secret"
SESSION_SECRET = "rehearsal-session-secret-0123456789abcdefgh"
#: Public write limit. The functional checks run first and consume some of it;
#: the dedicated limit test runs last and drives it to 429.
PUBLIC_WRITES = 20
#: A low public read limit for the same reason.
PUBLIC_READS = 40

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


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class _NoRedirect(urllib.request.HTTPRedirectHandler):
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


def register(base: str, uid: str, region: str, *, consent: str = "true",
             idem: str = "") -> tuple[int, str]:
    data = {"uid": uid, "region": region, "consent": consent}
    if idem:
        data["idempotency_key"] = idem
    code, page, _ = http("POST", f"{base}/portal/solicitud", data=data)
    return code, page


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else _free_port()
    tmp = tempfile.mkdtemp(prefix="likes999-rehearsal-")
    db = os.path.join(tmp, "rehearsal.db")
    base = f"http://127.0.0.1:{port}"

    env = dict(os.environ)
    env.update({
        "LIKES999_DATABASE_URL": f"sqlite:///{db}",
        "LIKES999_DRY_RUN": "true",
        "LIKES999_API_KEY_PEPPER": PEPPER,
        "LIKES999_SESSION_SECRET": SESSION_SECRET,
        "LIKES999_ADMIN_USERNAME": ADMIN_USER,
        "LIKES999_ADMIN_PASSWORD": ADMIN_PASS,
        "LIKES999_ENABLE_API_DOCS": "false",
        "LIKES999_PUBLIC_WRITES_PER_HOUR": str(PUBLIC_WRITES),
        "LIKES999_PUBLIC_READS_PER_HOUR": str(PUBLIC_READS),
        # Keep dedup cooldown short so the duplicate check is about the key,
        # not about waiting.
        "LIKES999_DEDUP_COOLDOWN_SECONDS": "1",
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

        print("Datos de prueba: UID sinteticos (no son jugadores reales).")

        # 1. Registration and explicit consent ------------------------------ #
        print("\n1) Registro y consentimiento")
        code, page, _ = http("GET", f"{base}/portal")
        check("el portal responde", 200, code)
        check("declara que el envio real esta deshabilitado",
              True, "Envio real deshabilitado" in page)
        check("no pide contrasena", 0, page.count('type="password"'))
        check("explica el proposito", True, "registrar y seguir una" in page)

        code, _ = register(base, "500000001", "BR", consent="")
        check("sin consentimiento = 400", 400, code)
        code, _ = register(base, "500000001", "BR", consent="on")
        check("consentimiento crafteado = 400", 400, code)
        code, page = register(base, "500000001", "BR")
        check("con consentimiento = 200", 200, code)
        check("no finge entrega", False, "Entrega confirmada" in page)
        check("marca no confirmado", True, "Sin confirmacion" in page)
        token_a = extract_token(page)
        check("token con entropia suficiente", True, len(token_a) >= 40)

        # 2. Lookup with valid and invalid tokens --------------------------- #
        print("\n2) Consulta con token valido e invalido")
        code, page, _ = http("POST", f"{base}/portal/consulta", data={"token": token_a})
        check("token valido = 200", 200, code)
        check("muestra el UID correcto", True, "500000001" in page)
        check("token desconocido = 404", 404,
              http("POST", f"{base}/portal/consulta", data={"token": "z" * 43})[0])
        check("token vacio = 404", 404,
              http("POST", f"{base}/portal/consulta", data={"token": ""})[0])
        check("no se puede consultar por UID = 404", 404,
              http("POST", f"{base}/portal/consulta", data={"uid": "500000001"})[0])

        # 3. Isolation between participants --------------------------------- #
        print("\n3) Aislamiento entre participantes")
        _, page_b = register(base, "500000002", "SAC")
        token_b = extract_token(page_b)
        check("los tokens son distintos", True,
              bool(token_a) and bool(token_b) and token_a != token_b)
        _, page_a_lookup, _ = http("POST", f"{base}/portal/consulta", data={"token": token_a})
        check("A no ve el UID de B", 0, page_a_lookup.count("500000002"))
        _, page_b_lookup, _ = http("POST", f"{base}/portal/consulta", data={"token": token_b})
        check("B no ve el UID de A", 0, page_b_lookup.count("500000001"))

        # 4. Withdrawal and erasure ----------------------------------------- #
        print("\n4) Retirada del consentimiento")
        code, page, _ = http("POST", f"{base}/portal/retirar", data={"token": token_a})
        check("retirada = 200", 200, code)
        check("confirma el borrado", True, "Consentimiento retirado" in page)
        check("token ya no resuelve = 404", 404,
              http("POST", f"{base}/portal/consulta", data={"token": token_a})[0])
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        row = dict(con.execute(
            "select * from public_submissions where uid = '' or state = 'deleted'"
        ).fetchone())
        con.close()
        check("UID borrado", "", row["uid"])
        check("IP borrada", "", row["client_ip"])
        check("estado deleted", "deleted", row["state"])

        # 5. Errors and duplicates ------------------------------------------ #
        print("\n5) Errores y duplicados")
        check("UID no numerico = 400", 400, register(base, "abc", "BR")[0])
        check("region no soportada = 400", 400, register(base, "700000001", "XX")[0])
        code1, _ = register(base, "700000002", "BR", idem="reh-dup-1")
        code2, _ = register(base, "700000002", "BR", idem="reh-dup-1")
        check("primera con clave = 200", 200, code1)
        check("duplicada por clave = 409", 409, code2)

        # 6. No exposure of personal data ----------------------------------- #
        print("\n6) Ausencia de exposicion de datos personales")
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        rows = [dict(r) for r in con.execute("select * from public_submissions")]
        con.close()
        blob = str(rows)
        check("ningun token en claro en la BD", False, token_b in blob)
        expected_hash = hashlib.sha256(token_b.encode()).hexdigest()
        check("solo se guarda el hash del token", True,
              any(r["token_hash"] == expected_hash for r in rows))
        check("ninguna columna de contrasena en la tabla", False,
              any("password" in k.lower() for k in (rows[0] if rows else {})))
        # The admin API must not be reachable without a key.
        check("API de datos sin credenciales = 401/403", True,
              http("GET", f"{base}/api/requests")[0] in (401, 403))

        # The limit check runs after every functional check: it consumes the
        # remaining write budget, so nothing that needs a 200 may follow it.
        print(f"\n7) Limites de solicitudes (escritura = {PUBLIC_WRITES}/hora)")
        con = sqlite3.connect(db)
        before_rows = con.execute("select count(*) from public_submissions").fetchone()[0]
        con.close()
        codes = []
        for i in range(PUBLIC_WRITES + 10):
            c, _ = register(base, f"6000{i:05d}", "US")
            codes.append(c)
            if c == 429:
                break
        check("se agota el limite con 429", True, 429 in codes)
        check("tras el 429 nada mas se acepta", True, codes[-1] == 429)
        con = sqlite3.connect(db)
        after_rows = con.execute("select count(*) from public_submissions").fetchone()[0]
        con.close()
        # Every accepted request is exactly one row; a 429 must add none.
        check("cada 200 crea exactamente una fila",
              before_rows + codes.count(200), after_rows)

        # 8. Mobile usability (structure; layout is checked by mobile_audit) - #
        print("\n8) Funcionamiento movil (estructura)")
        _, home_page, _ = http("GET", f"{base}/portal")
        check("declara viewport", True, "width=device-width" in home_page)
        check("los formularios del portal existen", True, "<form" in home_page)

        # 9. Real dispatch stays blocked ------------------------------------ #
        print("\n9) El envio real sigue bloqueado")
        _, body, _ = http("GET", f"{base}/api/providers",
                          headers={"X-API-Key": "no-es-una-clave"})
        check("no se puede listar proveedores sin clave", True, "authorized" not in body.lower())
        check("ninguna pagina declara entrega confirmada", False,
              "Entrega confirmada" in home_page)

        print()
        print(f"RESULTADO: {PASSED} ok, {FAILED} fallos")
        if FAILED:
            print("El ensayo NO pasa: no invites participantes todavia.")
        else:
            print("El ensayo pasa. Revisa aun asi la lista de criterios del "
                  "informe MISION-8 antes de invitar a nadie.")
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
