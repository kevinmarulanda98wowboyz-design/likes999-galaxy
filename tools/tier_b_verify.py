#!/usr/bin/env python3
"""Baseline Garena estable -> envío Tier B -> veredicto por delta.

Solo devuelve 0 cuando Garena observa un aumento real de ``likes``. Un 2xx
aislado del proveedor no verifica nada. No imprime tokens.

Uso:
    WIRE_ACCESS_TOKEN='<TOKEN_REDACTADO>' WIRE_OPEN_ID='<OPEN_ID>' \
      PYTHONPATH=backend python tools/tier_b_verify.py \
      --provider likesff --uid <uid_limpio> --region US --confirm

Exit: 0 delta medido; 1 baseline inestable; 2 falta credencial/configuración;
3 enviado o rechazado sin delta.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone

from app.guests import garena, login, register
from app.providers.tier_registry import build_entries


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--uid", required=True)
    parser.add_argument("--region", default="US")
    parser.add_argument("--token", default=os.environ.get("WIRE_ACCESS_TOKEN", ""))
    parser.add_argument("--open-id", default=os.environ.get("WIRE_OPEN_ID", ""))
    parser.add_argument("--open-id-type", default=os.environ.get("WIRE_OPEN_ID_TYPE", "4"))
    parser.add_argument("--baseline-wait", type=float, default=6.0)
    parser.add_argument("--poll-attempts", type=int, default=24)
    parser.add_argument("--poll-interval", type=float, default=5.0)
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="obligatorio: autoriza el envío de un like real",
    )
    return parser.parse_args()


def _measure(client: garena.GarenaClient, jwt: str, uid: str, region: str) -> int | None:
    try:
        response = client.read_profile(uid, region, access_token=jwt)
        return register.decode_likes(getattr(response, "raw", b""))
    except Exception:
        return None


def main() -> int:
    args = _args()
    uid = str(args.uid or "").strip()
    region = str(args.region or "").strip().upper()
    if not uid or not region:
        print("faltan --uid y --region", file=sys.stderr)
        return 2
    if not args.token or not args.open_id:
        print("faltan --token y --open-id", file=sys.stderr)
        return 2
    if not args.confirm:
        print("rechazado: añade --confirm para enviar un like real", file=sys.stderr)
        return 2

    client = garena.GarenaClient()
    try:
        session = client.major_login(
            open_id=args.open_id,
            login_token=args.token,
            access_token=args.token,
            open_id_type=args.open_id_type,
        )
    except login.LoginError as exc:
        print(f"login: {type(exc).__name__}", file=sys.stderr)
        return 2
    if session.server_url:
        client.base_url = session.server_url
    jwt = session.token

    first = _measure(client, jwt, uid, region)
    if first is None:
        print("baseline: sin lectura de Garena", file=sys.stderr)
        return 2
    time.sleep(max(0.0, args.baseline_wait))
    second = _measure(client, jwt, uid, region)
    if second is None:
        print("baseline: segunda lectura vacía", file=sys.stderr)
        return 2
    if first != second:
        print(f"baseline inestable {first}->{second}", file=sys.stderr)
        return 1
    baseline = second
    print(f"baseline={baseline}")

    entries = build_entries(
        env=dict(os.environ),
        measure=lambda target, target_region: _measure(client, jwt, target, target_region),
    )
    entry = next((item for item in entries if item.spec.name == args.provider), None)
    if entry is None:
        print(f"proveedor desconocido: {args.provider}", file=sys.stderr)
        return 2
    if not entry.ready or entry.adapter is None:
        print(
            f"{args.provider} no está listo; falta: {', '.join(entry.missing) or 'salud'}",
            file=sys.stderr,
        )
        return 2

    operation_id = "verify-{}-{}".format(
        uid, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    )
    result = entry.adapter.send(uid, region, operation_id=operation_id)
    print(
        "proveedor: status={} motivo={} measured={}".format(
            result.status, result.error_code or "-", result.measured
        )
    )
    if isinstance(result.measured, int) and result.measured > 0:
        print(f"OK delta=+{result.measured} ({baseline}->{baseline + result.measured})")
        return 0

    for _ in range(max(0, args.poll_attempts)):
        time.sleep(max(0.0, args.poll_interval))
        after = _measure(client, jwt, uid, region)
        if after is not None and after > baseline:
            print(f"OK delta=+{after - baseline} ({baseline}->{after})")
            return 0
    print(f"sin delta (sigue {_measure(client, jwt, uid, region)})")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
