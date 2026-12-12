#!/usr/bin/env python3
"""Acuna un token de medidor con un guest propio y lo guarda 0600.

Uso:
    PYTHONPATH=backend python tools/harvest/meter.py --region US --out ~/.ff_meter.json
    PYTHONPATH=backend python tools/harvest/meter.py --from-curl cap.txt --out ~/.ff_meter.json

Requiere GARENA_CLIENT_SECRET, GARENA_MAIN_KEY y GARENA_MAIN_IV. El token se
usa solo para leer el perfil publico antes y despues del like; no se imprime.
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

from app.guests import oauth  # noqa: E402
from app.guests.garena import GarenaClient  # noqa: E402


def from_curl(text: str) -> dict:
    token = re.search(r"Bearer\s+(eyJ[A-Za-z0-9_.-]{40,})", text)
    if not token:
        raise SystemExit("sin Authorization Bearer eyJ...")
    return {"access_token": token.group(1), "open_id": "", "server_url": "", "region": ""}


def mint(region: str) -> dict:
    uid, password = oauth.register_guest()
    token = oauth.grant_token(uid=uid, password=password)
    client = GarenaClient()
    session = client.major_login(
        open_id=token.open_id,
        login_token=token.access_token,
        access_token=token.access_token,
    )
    return {
        "uid": uid,
        "password": password,
        "access_token": session.token,
        "open_id": token.open_id,
        "server_url": session.server_url,
        "region": (session.lock_region or region).upper(),
    }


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
