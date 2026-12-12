#!/usr/bin/env python3
"""Extrae y valida constantes publicas de un sitio (anon keys, URLs, sitekeys).

Uso:
    python tools/harvest/consts.py https://sitio.tld

Solo reporta constantes que aparecen en el bundle publico. No las guarda en el
repositorio: la salida validada se copia a `.vps/.env` o al gestor de secretos.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.harvest.bundle import bundles, extract, fetch  # noqa: E402

# Salida compatible con la versión histórica del comando. ``bundle.py`` es la
# implementación única de extracción; este wrapper solo añade la validación de
# Supabase y el formato de reporte anterior.
LEGACY_KEYS = (
    "supabase_jwt",
    "firebase_key",
    "supabase_url",
    "worker",
    "turnstile",
    "fn_path",
)


def validate_supabase(url: str, key: str) -> bool:
    status, _ = fetch(
        f"{url}/auth/v1/settings",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
    )
    # 401 significa clave valida sin permiso de lectura; 403 no es concluyente.
    return status in (200, 401)


def main() -> int:
    if len(sys.argv) != 2:
        print("uso: consts.py https://sitio.tld", file=sys.stderr)
        return 2
    base = sys.argv[1].rstrip("/")
    _, html = fetch(base)
    found: dict[str, set[str]] = {name: set() for name in LEGACY_KEYS}
    for name, values in extract(html).items():
        if name in found:
            found[name].update(values)
    for bundle in bundles(html, base):
        _, body = fetch(bundle)
        for name, values in extract(body).items():
            if name in found:
                found[name].update(values)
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
