#!/usr/bin/env python3
"""Prueba el canje SSO contra las rutas candidatas.

El code se lee de stdin (o se pide sin eco) para no dejarlo en el historial.
Nunca imprime tokens ni el code.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.guests import sso  # noqa: E402


def _read_code() -> str:
    if sys.stdin.isatty():
        return getpass.getpass("code SSO: ").strip()
    return sys.stdin.readline().strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        action="append",
        default=[],
        help="ruta de token a probar; por defecto usa TOKEN_CANDIDATES",
    )
    args = parser.parse_args()

    code = _read_code()
    if not code:
        print("falta el code", file=sys.stderr)
        return 2

    for url in (args.url or sso.TOKEN_CANDIDATES):
        try:
            data = sso.exchange(code, token_url=url)
        except sso.SsoError as exc:
            print(f"{url} fallo: {exc}")
            continue
        keys = data.get("_keys") or sorted(data)
        print(f"{url} ok; campos={keys}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
