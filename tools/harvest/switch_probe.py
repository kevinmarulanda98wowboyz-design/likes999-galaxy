#!/usr/bin/env python3
"""Clasifica el estado del interruptor de una superficie sin prometer entrega.

Uso:
    python tools/harvest/switch_probe.py --surface likeff --anon <KEY> \
        --uid <UID> --region US

La URL, el método, las regiones y el límite salen de
``contracts/mirror.surfaces.yaml``; este comando no mantiene su propia copia de
los endpoints. Antes de enviar pasa por ``allow_dispatch`` (ADR-0008): la sonda
no exige evidencia ni delta, pero sí host/URL, región soportada, límite
declarado y cupo. ``--dry-run`` muestra la petición y la decisión sin enviar.

El endpoint puede entregar al instante: usa un UID propio y un UID por
superficie. Este comando no mide delta ni promueve evidencia.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import urllib.parse
import uuid
from pathlib import Path
from typing import Callable

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.wire.contracts import SurfaceContract, load_surface_contracts  # noqa: E402
from backend.app.wire.gate import allow_dispatch  # noqa: E402
from backend.app.wire.quota import Quota  # noqa: E402

DEFAULT_CONTRACT = REPO_ROOT / "contracts" / "mirror.surfaces.yaml"
PAYLOADS = {
    "likeff": {"player_id": "$uid", "device_id": "$dev"},
    "likesff": {"id": "$uid", "region": "$region"},
    "limitelike": {"target_uid": "$uid"},
    "likesffx": {"uid": "$uid", "operationId": "$dev"},
}
Transport = Callable[..., object]


def _surface(name: str, contract_path: str | Path) -> SurfaceContract:
    for surface in load_surface_contracts(Path(contract_path)):
        if surface.name == str(name or "").strip():
            return surface
    raise KeyError(f"superficie no declarada: {name}")


def _body(surface: str, uid: str, region: str) -> dict[str, str]:
    template = PAYLOADS.get(surface, {})
    device = str(uuid.uuid4())
    return {
        key: value.replace("$uid", uid)
        .replace("$region", region)
        .replace("$dev", device)
        for key, value in template.items()
    }


def _headers(surface: SurfaceContract, anon: str) -> dict[str, str]:
    origin = urllib.parse.urlparse(surface.url).netloc
    headers = {
        "Content-Type": "application/json",
        "Origin": f"https://{origin}",
    }
    if anon:
        headers.update({"apikey": anon, "Authorization": f"Bearer {anon}"})
    return headers


def _send(
    transport: Transport,
    method: str,
    url: str,
    body: dict[str, str],
    headers: dict[str, str],
) -> object:
    if method.upper() == "GET":
        return transport("GET", url, params=body, headers=headers, timeout=40)
    return transport(method.upper() or "POST", url, json=body, headers=headers, timeout=40)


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


def probe(
    surface: SurfaceContract,
    *,
    uid: str,
    region: str,
    anon: str = "",
    dry_run: bool = False,
    quota: Quota | None = None,
    transport: Transport = httpx.request,
) -> dict:
    region = str(region or "").strip().upper()
    active_quota = quota or Quota(Path(tempfile.gettempdir()) / "likes999-wire-quota")
    gate = allow_dispatch(surface, region=region, quota=active_quota)
    body = _body(surface.name, uid, region)
    headers = _headers(surface, anon)
    report = {
        "surface": surface.name,
        "method": surface.method or "POST",
        "url": surface.url,
        "body": body,
        "header_names": sorted(headers),
        "gate": {"allowed": gate.allowed, "reason": gate.reason},
    }
    if not gate.allowed:
        return {**report, "estado": "bloqueado"}
    if dry_run:
        return {**report, "estado": "dry_run"}
    try:
        response = _send(transport, surface.method or "POST", surface.url, body, headers)
        status = int(getattr(response, "status_code", 0) or 0)
        text = str(getattr(response, "text", "") or "")
        active_quota.consume(surface.name)
        return {
            **report,
            "estado": clasificar(status, text),
            "http": status,
            "body": text[:200],
        }
    except Exception as exc:
        return {**report, "estado": "red", "error": type(exc).__name__}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--surface", required=True, choices=list(PAYLOADS))
    parser.add_argument("--uid", required=True)
    parser.add_argument("--region", default="US")
    parser.add_argument("--anon", default="")
    parser.add_argument("--contract", default=str(DEFAULT_CONTRACT))
    parser.add_argument("--state-dir", default="", help="Directorio de cupo del pipeline")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        surface = _surface(args.surface, args.contract)
    except (OSError, KeyError) as exc:
        print(json.dumps({"estado": "error", "error": str(exc)}, ensure_ascii=False))
        return 2
    quota = Quota(Path(args.state_dir or tempfile.gettempdir()) / "likes999-wire-quota")
    report = probe(
        surface,
        uid=args.uid,
        region=args.region,
        anon=args.anon,
        dry_run=args.dry_run,
        quota=quota,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["estado"] == "bloqueado":
        return 4
    if report["estado"] == "red":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
