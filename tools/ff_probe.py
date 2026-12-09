#!/usr/bin/env python3
"""Prueba profile -> like -> profile usando el access_token ya presente en el CSV."""
import csv
import sys

sys.path.insert(0, "backend")
from app.guests import garena


def main() -> int:
    if len(sys.argv) < 3:
        print("Uso: python3 tools/ff_probe.py guests.csv <target_uid>")
        return 2

    csv_path = sys.argv[1]
    target = sys.argv[2]

    with open(csv_path, newline="", encoding="utf-8") as fh:
        row = next(csv.DictReader(fh), None)

    if not row:
        print("CSV vacio:", csv_path)
        return 1

    uid = (row.get("uid") or "").strip()
    region = (row.get("region") or "US").strip() or "US"
    token = (row.get("access_token") or "").strip()

    print("uid:", uid, "region:", region, "tiene_access_token:", bool(token))
    if not token:
        print("No hay access_token en guests.csv; revisemos token_blob o garena.yaml")
        return 1

    c = garena.GarenaClient(retries=0)
    before = c.read_profile(uid, region, access_token=token)
    print("profile antes:", before.status_code, before.data)

    like = c.send_like(token, target, region)
    print("like:", like.status_code, like.data)

    after = c.read_profile(uid, region, access_token=token)
    print("profile despues:", after.status_code, after.data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
