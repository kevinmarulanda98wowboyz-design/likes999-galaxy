#!/usr/bin/env python3
"""T-16 — verifica si la captura de Garena esta completa.

Uso::

    python tools/capture_check.py [--config config/garena.yaml] [--json]

Salida: exit 0 solo si **todos** los endpoints requeridos estan capturados.
Con ``--json`` imprime un objeto con ``listo``, ``faltan`` y ``pendientes``.

Reglas que comprueba (las mismas que aplica el adaptador):

* ``estado: capturado``.
* host ``https://`` (o ``http://`` en bucle local, solo para el banco T-16).
* ``method`` y ``path`` presentes; ``path`` empieza por ``/``.
* ``response_fields`` declarados.
* ningun host con credenciales embebidas (``user:pass@``).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.guests import garena  # noqa: E402

REQUIRED = ("refresh", "like", "profile")


def check(config: Path | None) -> dict:
    endpoints = garena.load_endpoints(config)
    faltan: list[dict] = []
    pendientes: list[str] = []
    for name in garena.GARENA_ENDPOINTS:
        ep = endpoints.get(name)
        if ep is None:
            faltan.append({"endpoint": name, "missing": ["endpoint_ausente"]})
            pendientes.append(name)
            continue
        missing = list(ep.missing())
        host = str(ep.host or "")
        if host and "@" in host.split("://", 1)[-1]:
            missing.append("host_sin_credenciales")
        if host:
            try:
                parts = urlsplit(host)
            except ValueError:
                missing.append("host_invalido")
            else:
                if parts.username or parts.password:
                    missing.append("host_sin_credenciales")
        if missing:
            faltan.append({"endpoint": name, "missing": missing})
            if name in REQUIRED:
                pendientes.append(name)
    listo = not any(item["endpoint"] in REQUIRED for item in faltan)
    return {
        "config": str(config) if config else "config/garena.yaml",
        "listo": listo,
        "faltan": faltan,
        "pendientes": pendientes,
        "requeridos": list(REQUIRED),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verifica la captura de Garena")
    parser.add_argument("--config", default="", help="ruta alternativa al YAML")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = check(Path(args.config) if args.config else None)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result["listo"]:
            print("CAPTURA COMPLETA: refresh, like y profile estan capturados.")
        else:
            print("CAPTURA INCOMPLETA. Faltan:")
            for item in result["faltan"]:
                print(f"  - {item['endpoint']}: {', '.join(item['missing'])}")
    return 0 if result["listo"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
