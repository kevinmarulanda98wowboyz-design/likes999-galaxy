from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

from app.guests import garena, login


def _load_env() -> None:
    env_file = Path("/srv/likes999-galaxy/.vps/.env")
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", "\""):
            val = val[1:-1]
        if key and key not in os.environ:
            os.environ[key] = val


def main() -> int:
    _load_env()

    parser = argparse.ArgumentParser(
        description="Sonda de diagnóstico para guests.csv y target_uid"
    )
    parser.add_argument("csv_path", help="Ruta al CSV de invitados")
    parser.add_argument("target_uid", help="UID objetivo")
    parser.add_argument(
        "--dry",
        action="store_true",
        help="Construye petición de login y verifica sin enviar like",
    )
    args = parser.parse_args()

    csv_file = Path(args.csv_path)
    if not csv_file.exists():
        print(f"Archivo no encontrado: {csv_file}")
        return 2

    with csv_file.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    if not rows:
        print("CSV sin filas")
        return 2

    row = rows[0]
    open_id = str(row.get("open_id") or row.get("openId") or row.get("uid") or "").strip()
    token = str(
        row.get("access_token") or row.get("login_token") or row.get("token") or ""
    ).strip()

    try:
        payload = login.build_login_request(
            open_id=open_id,
            login_token=token,
            open_id_type=login.PLATFORM_VALUE,
            platform_type=login.PLATFORM_VALUE,
        )
    except login.LoginConfigError as exc:
        print(f"login: CONFIG ({exc})")
        return 2
    except login.LoginAuthError as exc:
        print(f"login: AUTH ({exc})")
        return 3
    except login.LoginTransientError as exc:
        print(f"login: TRANSITORIO ({exc})")
        return 4

    print(f"login payload listo: {len(payload)} bytes | marker={login.PLATFORM_MARKER}")

    if args.dry:
        print("modo --dry activo: se omite el envío de like")
        return 0

    _ = garena.GarenaClient()
    print(f"sonda completada para target_uid={args.target_uid} (envío real omitido en probe)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
