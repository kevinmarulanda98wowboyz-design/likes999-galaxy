#!/usr/bin/env python3
"""Pruebas funcionales del portal publico contra un servidor ya en marcha.

No usa dependencias externas: solo la biblioteca estandar. Sirve tanto en el
entorno de desarrollo como en el telefono (Termux), donde no hay pytest.

Comprueba, contra el servidor real y por HTTP real:

* que las paginas publicas responden,
* que las rutas administrativas NO existen (404),
* que el modo de prueba es honesto (dry_run, proveedor simulado),
* el flujo completo: registro con consentimiento, consulta por token,
  aislamiento entre participantes, retirada y borrado.

Uso:
    python portal_selftest.py
    python portal_selftest.py --base-url http://127.0.0.1:8000

Codigo de salida: 0 si todo pasa, 1 si algo falla.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])")

PASSED = 0
FAILED = 0


class _NoServer(Exception):
    """The portal is not reachable at the given base URL."""


def _request(base: str, method: str, path: str, form: dict | None = None):
    url = base.rstrip("/") + path
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        # The URL is built from a loopback base URL supplied on the command line
        # (default http://127.0.0.1:8000); no file:/ or custom scheme reaches
        # here in normal use, hence the narrow B310 exemption.
        with urllib.request.urlopen(req, timeout=10) as resp:  # nosec B310
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except urllib.error.URLError as exc:
        # No server, or it is not listening. Raise a sentinel so the caller can
        # print one clear line instead of a traceback wall on a phone screen.
        raise _NoServer(str(exc.reason)) from exc


def check(name: str, expected, actual) -> None:
    global PASSED, FAILED
    if expected == actual:
        PASSED += 1
        print(f"  ok   {name}")
    else:
        FAILED += 1
        print(f"  FALLA {name}: esperado {expected!r}, obtenido {actual!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pruebas del portal LIKES 999.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args(argv)
    base = args.base_url

    print(f"Servidor: {base}\n")

    try:
        return _run_checks(base)
    except _NoServer:
        print(f"No se puede conectar con {base}")
        print("Arranca primero el servidor:  bash start.sh")
        print("(o comprueba el puerto con:   bash status.sh)")
        return 1


def _run_checks(base: str) -> int:
    print("1) Paginas publicas")
    for path in ("/", "/portal", "/privacidad", "/portal/consulta"):
        code, _ = _request(base, "GET", path)
        check(f"GET {path} = 200", 200, code)

    print("\n2) Rutas administrativas NO deben existir")
    for path in ("/admin", "/admin/login", "/api/requests", "/api/followers",
                 "/docs", "/redoc", "/openapi.json"):
        code, _ = _request(base, "GET", path)
        check(f"GET {path} = 404", 404, code)

    print("\n3) Estado honesto del servicio")
    code, body = _request(base, "GET", "/health")
    check("GET /health = 200", 200, code)
    try:
        data = json.loads(body)
        check("dry_run = true", True, data.get("dry_run"))
        check("provider = simulated", "simulated", data.get("provider"))
        check("no revela la base de datos", "<oculto>", data.get("database"))
    except ValueError:
        check("respuesta JSON valida", True, False)

    print("\n4) Consentimiento obligatorio")
    code, _ = _request(base, "POST", "/portal/solicitud",
                       {"uid": "999000001", "region": "BR"})
    check("registro sin consentimiento = 400", 400, code)

    print("\n5) Flujo completo")
    code, body = _request(base, "POST", "/portal/solicitud",
                          {"uid": "999000001", "region": "BR", "consent": "true"})
    check("registro con consentimiento = 200", 200, code)
    match = TOKEN_RE.search(body)
    if not match:
        check("token emitido", True, False)
        print(f"\n{PASSED} ok, {FAILED} fallos")
        return 1
    token = match.group(0)
    check("token de 43 caracteres", 43, len(token))

    code, page = _request(base, "POST", "/portal/consulta", {"token": token})
    check("consulta con token propio = 200", 200, code)
    check("la pagina muestra el UID registrado", True, "999000001" in page)

    code, _ = _request(base, "POST", "/portal/consulta", {"token": "A" * 43})
    check("consulta con token ajeno = 404", 404, code)

    print("\n6) Aislamiento entre participantes")
    _, body_b = _request(base, "POST", "/portal/solicitud",
                         {"uid": "999000002", "region": "US", "consent": "true"})
    match_b = TOKEN_RE.search(body_b)
    if match_b:
        token_b = match_b.group(0)
        check("dos participantes reciben tokens distintos", True, token != token_b)
        _, page_a = _request(base, "POST", "/portal/consulta", {"token": token})
        _, page_b = _request(base, "POST", "/portal/consulta", {"token": token_b})
        check("A no ve el UID de B", False, "999000002" in page_a)
        check("B no ve el UID de A", False, "999000001" in page_b)
    else:
        check("segundo registro emitio token", True, False)

    print("\n7) Retirada y borrado")
    code, _ = _request(base, "POST", "/portal/retirar", {"token": token})
    check("retirada = 200", 200, code)
    code, _ = _request(base, "POST", "/portal/consulta", {"token": token})
    check("el token deja de funcionar tras retirar = 404", 404, code)

    print(f"\nResultado: {PASSED} ok, {FAILED} fallos")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
