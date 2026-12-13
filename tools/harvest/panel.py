#!/usr/bin/env python3
"""Inventario y repetición sobre un panel autenticado (ADR-0011).

La sesión es la del operador: se carga un ``cookies.txt`` de Netscape y no se
imprime ningún valor. ``--map`` lista rutas ``/api/`` y nombres de CSRF sin
gastar cupo; ``--replay`` hace **una** petición para inspeccionar una ruta. Un
método que no sea ``GET`` exige ``--allow-send`` y sigue siendo un único envío
por ejecución. ``401`` se reporta ``needs_relink``, ``409`` es cooldown de 24 h
por UID y ``419`` indica que falta ``X-XSRF-TOKEN``.

    python tools/harvest/panel.py --cookies cookies.txt \
        --base https://likeff.com.br --page /painel/autolike --map
    python tools/harvest/panel.py --cookies cookies.txt \
        --base https://likeff.com.br --replay "GET /api/autolike?uid=999999999999"
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.wire.panel import redact_text  # noqa: E402

UA = (
    "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
    "Chrome/120 Mobile Safari/537.36"
)
API_PAT = re.compile(r"""["'](/api/[a-zA-Z0-9/_.-]{2,60})["']""")
CSRF_META_PAT = re.compile(r"""csrf-token[^>]*content=["']([^"']+)["']""", re.I)
CSRF_HEADER_PAT = re.compile(r"""["'](X-XSRF-TOKEN|X-CSRF-TOKEN)["']""", re.I)
JS_PAT = re.compile(r"""src=["']([^"']+\.js[^"']*)["']""")
MAX_BODY = 600


def _status_error(status: int) -> str:
    if status == 401:
        return "needs_relink"
    if status == 409:
        return "cooldown_24h"
    if status == 419:
        return "csrf_419"
    return f"http_{status}" if status else "red"


def client(cookies: str, *, timeout: float = 30.0) -> httpx.Client:
    jar = http.cookiejar.MozillaCookieJar(cookies)
    jar.load(ignore_discard=True, ignore_expires=True)
    return httpx.Client(
        headers={"User-Agent": UA},
        cookies=jar,
        timeout=timeout,
        follow_redirects=True,
    )


def _join(base: str, path: str) -> str:
    if path.startswith(("http://", "https://")):
        return path
    return base.rstrip("/") + (path if path.startswith("/") else "/" + path)


def map_page(c: httpx.Client, base: str, page: str = "/") -> dict[str, Any]:
    """Lee una página y sus bundles; devuelve rutas y nombres de CSRF."""
    url = _join(base, page)
    response = c.get(url)
    report: dict[str, Any] = {
        "url": url,
        "status": int(getattr(response, "status_code", 0) or 0),
        "bytes": len(str(getattr(response, "text", "") or "")),
        "bundles": [],
        "rutas": [],
        "csrf": [],
        "error": "",
    }
    if report["status"] != 200:
        report["error"] = _status_error(report["status"])
        return report

    text = str(response.text or "")
    hits: set[str] = set()
    csrf: set[str] = set()
    for match in API_PAT.finditer(text):
        hits.add(match.group(1))
    for match in CSRF_HEADER_PAT.finditer(text):
        csrf.add(match.group(1))
    if CSRF_META_PAT.search(text):
        csrf.add("csrf-token")

    for raw in JS_PAT.findall(text):
        js_url = _join(base, raw)
        bundle = c.get(js_url)
        report["bundles"].append(
            {
                "url": js_url,
                "status": int(getattr(bundle, "status_code", 0) or 0),
                "bytes": len(str(getattr(bundle, "text", "") or "")),
            }
        )
        body = str(getattr(bundle, "text", "") or "")
        for match in API_PAT.finditer(body):
            hits.add(match.group(1))
        for match in CSRF_HEADER_PAT.finditer(body):
            csrf.add(match.group(1))
    report["rutas"] = sorted(hits)
    report["csrf"] = sorted(csrf)
    return report


def replay(
    c: httpx.Client,
    base: str,
    spec: str,
    *,
    allow_send: bool = False,
    csrf: str = "",
) -> dict[str, Any]:
    """Hace una petición y devuelve el resultado sin secretos."""
    method, _, path = spec.strip().partition(" ")
    method = (method or "GET").upper()
    path = path.strip()
    if not path:
        return {"error": "ruta_vacia", "method": method}
    if method != "GET" and not allow_send:
        return {
            "error": "envio_requiere_allow_send",
            "method": method,
            "detail": "ADR-0011: un solo envío por prueba",
        }
    url = _join(base, path)
    token = str(csrf or c.cookies.get("XSRF-TOKEN") or "").strip()
    headers = {"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"}
    if token:
        # Laravel devuelve 419 en POST si falta este header.
        headers["X-XSRF-TOKEN"] = unquote(token)
    response = c.request(method, url, headers=headers)
    status = int(getattr(response, "status_code", 0) or 0)
    body = redact_text(str(getattr(response, "text", "") or ""))
    error = _status_error(status) if status >= 400 else ""
    return {
        "method": method,
        "url": url,
        "status": status,
        "content_type": str((getattr(response, "headers", {}) or {}).get("content-type", "")),
        "body": body[:MAX_BODY],
        "body_bytes": len(body),
        "error": error,
        "needs_relink": error == "needs_relink",
        "cooldown": error == "cooldown_24h",
        "csrf": error == "csrf_419",
        "ok": not error,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--cookies", required=True, help="cookies.txt de Netscape")
    parser.add_argument("--base", required=True)
    parser.add_argument("--page", default="/")
    parser.add_argument("--map", action="store_true")
    parser.add_argument("--replay", default="", help='p. ej. "GET /api/ruta?uid=1"')
    parser.add_argument("--allow-send", action="store_true")
    parser.add_argument("--csrf", default="", help="X-XSRF-TOKEN; por defecto sale de la cookie")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        with client(args.cookies, timeout=args.timeout) as c:
            if args.replay:
                report: Any = replay(
                    c,
                    args.base,
                    args.replay,
                    allow_send=args.allow_send,
                    csrf=args.csrf,
                )
            else:
                report = map_page(c, args.base, args.page)
    except (OSError, httpx.HTTPError) as exc:
        report = {"error": type(exc).__name__}
        print(json.dumps(report, ensure_ascii=False))
        return 2

    if args.json or not isinstance(report, dict):
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for key, value in report.items():
            print(f"{key}: {value}")
    error = str(report.get("error") or "") if isinstance(report, dict) else ""
    if error == "needs_relink":
        return 4
    if error:
        return 2 if error.startswith("http_") else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
