#!/usr/bin/env python3
"""Prueba ``open_id_type`` 1..5 con un token SSO ya canjeado.

No imprime el token, el open_id completo ni el JWT. Uso:

    SSO_TOKEN='<TOKEN_REDACTADO>' SSO_UID='<UID>' \
      PYTHONPATH=backend python tools/sso_login_probe.py

El token se lee de ``SSO_TOKEN``; el open_id de ``SSO_UID`` o del primer
argumento. El primer tipo que devuelve JWT se considera el válido.
"""

from __future__ import annotations

import os
import sys

from app.guests import garena


def main() -> int:
    token = str(os.environ.get("SSO_TOKEN") or "").strip()
    arg_open_id = sys.argv[1] if len(sys.argv) > 1 else ""
    open_id = str(os.environ.get("SSO_UID") or arg_open_id).strip()
    if not token or not open_id:
        print("faltan SSO_TOKEN y SSO_UID (o el argumento open_id)", file=sys.stderr)
        return 2

    client = garena.GarenaClient()
    for open_id_type in ("1", "2", "3", "4", "5"):
        try:
            session = client.major_login(
                open_id=open_id,
                login_token=token,
                access_token=token,
                open_id_type=open_id_type,
            )
        except Exception as exc:  # noqa: BLE001 - la sonda clasifica, no revienta
            print(f"type={open_id_type} -> {type(exc).__name__}: {exc}")
            continue
        print(
            f"type={open_id_type} -> JWT len={len(session.token)} "
            f"lock={session.lock_region!r}"
        )
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
