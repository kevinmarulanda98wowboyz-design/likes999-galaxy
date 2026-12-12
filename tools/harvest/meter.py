#!/usr/bin/env python3
"""Importa un token de medidor existente y lo guarda 0600.

Uso:
    PYTHONPATH=backend python tools/harvest/meter.py --from-curl cap.txt --out ~/.ff_meter.json

T-58: este modulo NO registra invitados. El medidor debe venir de una sesion
ya existente (captura de curl o ``~/.ff_meter.json``). El token se usa solo
para leer el perfil publico antes y despues del like; no se imprime.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))


def from_curl(text: str) -> dict:
    token = re.search(r"Bearer\s+(eyJ[A-Za-z0-9_.-]{40,})", text)
    if not token:
        raise SystemExit("sin Authorization Bearer eyJ...")
    host = re.search(r"https://([a-z0-9.-]*freefiremobile\.com)", text, re.IGNORECASE)
    return {
        "access_token": token.group(1),
        "open_id": "",
        "server_url": f"https://{host.group(1)}" if host else "",
        "region": "",
        "kind": "jwt",
    }


def mint(region: str) -> dict:
    """Deshabilitado por T-58: el medidor no crea invitados.

    Se conserva el nombre para que los llamadores fallen con un mensaje claro
    en vez de intentar registrar cuentas automaticamente.
    """
    raise SystemExit(
        "T-58: meter no registra invitados. Usa --from-curl con una sesion "
        "existente o un ~/.ff_meter.json ya acunado."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", default="US")
    parser.add_argument("--from-curl", default="")
    parser.add_argument("--out", default=os.path.expanduser("~/.ff_meter.json"))
    args = parser.parse_args()
    if args.from_curl:
        data = from_curl(Path(args.from_curl).read_text(encoding="utf-8"))
    else:
        data = mint(args.region)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.chmod(out, 0o600)
    print("ok", out, "region=", data.get("region") or "?", "jwt=", bool(data.get("access_token")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
