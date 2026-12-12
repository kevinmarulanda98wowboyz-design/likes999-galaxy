#!/usr/bin/env python3
"""Extrae y valida constantes publicas de un sitio (anon keys, URLs, sitekeys).

Uso:
    python tools/harvest/consts.py https://sitio.tld

Solo reporta constantes que aparecen en el bundle publico. No las guarda en el
repositorio: la salida validada se copia a `.vps/.env` o al gestor de secretos.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request

UA = (
    "Mozilla/5.0 (Linux; Android 13; SM-A155F) AppleWebKit/537.36 "
    "Chrome/120 Mobile Safari/537.36"
)
PATS = {
    "supabase_jwt": re.compile(
        r"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\.[A-Za-z0-9_-]{30,}\.[A-Za-z0-9_-]{20,}"
    ),
    "firebase_key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "supabase_url": re.compile(r"https://[a-z]{20}\.supabase\.co"),
    "worker": re.compile(r"https://[A-Za-z0-9.-]+\.workers\.dev[^\"'\s]*"),
    "turnstile": re.compile(r"0x4AAAAAAA[A-Za-z0-9_-]{10,}"),
    "fn_path": re.compile(r"functions/v1/[a-z0-9-]+"),
}


def get(url: str, extra: dict | None = None) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(extra or {})})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:  # nosec B310
            return int(response.status), response.read(2_000_000).decode(
                "utf-8", "replace"
            )
    except Exception as exc:
        return int(getattr(exc, "code", 0) or 0), ""


def bundles(html: str, base: str) -> list[str]:
    out: list[str] = []
    for match in re.finditer(r'<script[^>]+src="([^"]+)"', html):
        url = match.group(1)
        out.append(
            url
            if url.startswith("http")
            else base.rstrip("/") + "/" + url.lstrip("/")
        )
    for match in re.finditer(r'"(/assets/[^"]+\.js)"', html):
        out.append(base.rstrip("/") + match.group(1))
    return list(dict.fromkeys(out))


def validate_supabase(url: str, key: str) -> bool:
    status, _ = get(
        f"{url}/auth/v1/settings",
        {"apikey": key, "Authorization": f"Bearer {key}"},
    )
    # 401 significa clave valida sin permiso de lectura; 403 no es concluyente.
    return status in (200, 401)


def main() -> int:
    if len(sys.argv) != 2:
        print("uso: consts.py https://sitio.tld", file=sys.stderr)
        return 2
    base = sys.argv[1].rstrip("/")
    _, html = get(base)
    found: dict[str, set[str]] = {name: set() for name in PATS}
    for name, pattern in PATS.items():
        found[name].update(pattern.findall(html))
    for bundle in bundles(html, base):
        _, body = get(bundle)
        for name, pattern in PATS.items():
            found[name].update(pattern.findall(body))
    report: dict[str, object] = {
        name: sorted(values) for name, values in found.items()
    }
    validated: dict[str, bool] = {}
    for key in report["supabase_jwt"]:
        for url in report["supabase_url"] or [""]:
            validated[key[:12]] = validate_supabase(url, key) if url else False
    report["validado"] = validated
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["supabase_jwt"] or report["worker"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
