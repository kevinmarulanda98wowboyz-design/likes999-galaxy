#!/usr/bin/env python3
"""Clasifica el estado del interruptor de una superficie sin prometer entrega.

Uso:
    python tools/harvest/switch_probe.py --surface likeff --anon <KEY> \
        --uid <UID> --region US

El endpoint puede entregar al instante: usa un UID propio y un UID por
superficie. `--dry-run` muestra la peticion sin enviarla.
"""
from __future__ import annotations

import argparse
import json
import uuid

import httpx

SURF = {
    "likeff": (
        "https://lalcekeemliomyugxfvx.supabase.co/functions/v1/free-likes-claim",
        {"player_id": "$uid", "device_id": "$dev"},
    ),
    "likesff": (
        "https://likesff.app/api/LIKE-SITE",
        {"id": "$uid", "region": "$region"},
    ),
    "limitelike": (
        "https://limitelike.app/api/enviar",
        {"target_uid": "$uid"},
    ),
    "likesffx": (
        "https://likesffx.com/api/likes/send",
        {"uid": "$uid", "operationId": "$dev"},
    ),
}


def clasificar(status: int, body: str) -> str:
    text = body.lower()
    if status == 0:
        return "red"
    if "free_disabled" in text or "disabled" in text:
        return "APAGADO"
    if "not_vip" in text:
        return "exige_vip"
    if status == 429 or "rate" in text:
        return "rate_limited"
    if status in (401, 403):
        return "auth"
    if status >= 500:
        return "servidor"
    if 200 <= status < 300:
        return "acepta"
    return f"http_{status}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--surface", required=True, choices=list(SURF))
    parser.add_argument("--uid", required=True)
    parser.add_argument("--region", default="US")
    parser.add_argument("--anon", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    url, template = SURF[args.surface]
    device = str(uuid.uuid4())
    body = {
        key: value.replace("$uid", args.uid)
        .replace("$region", args.region)
        .replace("$dev", device)
        for key, value in template.items()
    }
    headers = {
        "Content-Type": "application/json",
        "Origin": "https://" + url.split("/")[2],
    }
    if args.anon:
        headers.update({"apikey": args.anon, "Authorization": f"Bearer {args.anon}"})
    if args.dry_run:
        print(json.dumps({"url": url, "body": body, "header_names": sorted(headers)}, indent=2))
        return 0
    try:
        response = httpx.post(url, json=body, headers=headers, timeout=40)
        print(
            json.dumps(
                {
                    "estado": clasificar(response.status_code, response.text),
                    "http": response.status_code,
                    "body": response.text[:200],
                },
                indent=2,
            )
        )
        return 0
    except Exception as exc:
        print(json.dumps({"estado": "red", "error": type(exc).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
