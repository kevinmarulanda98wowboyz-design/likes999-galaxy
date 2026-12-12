#!/usr/bin/env python3
"""Despacha un like Tier B con baseline/delta Garena propio.

No usa la base de guests ni envía likes de terceros. Requiere una credencial
Garena propia para leer el perfil antes y después. Ejemplo:

    WIRE_ACCESS_TOKEN='<TOKEN_REDACTADO>' WIRE_OPEN_ID='<OPEN_ID>' \
      WIRE_UID=449151906 WIRE_REGION=US \
      PYTHONPATH=backend python tools/wire_send.py --provider limitelike

El code de LimiteLike se lee de ``LIMITELIKE_CODE``. ``likesff`` y ``likesffx``
leen sus variables habituales. Solo imprime el resultado; nunca imprime tokens.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from app.guests import garena, login, register
from app.providers.tier_registry import build_entries
from app.wire.contracts import load_surface_contracts
from app.wire.gate import allow_dispatch
from app.wire.keypool import KeyPool, KeyPoolError
from app.wire.quota import Quota

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(REPO_ROOT, "contracts", "mirror.surfaces.yaml")
METER_FILE = os.path.expanduser("~/.ff_meter.json")


def _args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True, help="likeff, limitelike, likesff o likesffx")
    parser.add_argument("--uid", default=os.environ.get("WIRE_UID", ""))
    parser.add_argument("--region", default=os.environ.get("WIRE_REGION", "US"))
    parser.add_argument("--token", default=os.environ.get("WIRE_ACCESS_TOKEN", ""))
    parser.add_argument("--open-id", default=os.environ.get("WIRE_OPEN_ID", ""))
    parser.add_argument("--open-id-type", default=os.environ.get("WIRE_OPEN_ID_TYPE", "4"))
    parser.add_argument("--operation-id", default="")
    parser.add_argument("--meter-file", default=METER_FILE, help="JSON con access_token/open_id")
    parser.add_argument(
        "--refresh-meter",
        action="store_true",
        help="Acuna un medidor nuevo antes de enviar (requiere GARENA_MAIN_KEY/IV)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Valida sin enviar ni medir")
    parser.add_argument(
        "--mode",
        default=os.environ.get("WIRE_MODE", "live"),
        choices=("live", "probing"),
        help="probing permite sondear sin evidencia ni delta; live exige contrato observado",
    )
    return parser.parse_args(argv)


def _load_meter(path: str) -> dict:
    try:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _refresh_meter(region: str, path: str) -> dict:
    try:
        from harvest.meter import mint
    except ImportError:
        from tools.harvest.meter import mint
    data = mint(region)
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.chmod(target, 0o600)
    return data


def _keypool() -> KeyPool | None:
    try:
        return KeyPool()
    except KeyPoolError:
        return None


def _measure_from_garena(token: str, open_id: str, open_id_type: str):
    client = garena.GarenaClient()
    try:
        session = client.major_login(
            open_id=open_id,
            login_token=token,
            access_token=token,
            open_id_type=open_id_type,
        )
    except login.LoginError as exc:
        raise SystemExit(f"login: {type(exc).__name__}: {exc}") from exc
    if session.server_url:
        client.base_url = session.server_url
    jwt = session.token

    def measure(uid: str, region: str) -> int | None:
        try:
            response = client.read_profile(uid, region, access_token=jwt)
            return register.decode_likes(getattr(response, "raw", b""))
        except Exception:
            return None

    return measure


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    uid = str(args.uid or "").strip()
    region = str(args.region or "").strip().upper()
    if not uid or not region:
        print("faltan --uid y --region", file=sys.stderr)
        return 2

    try:
        surface = next(
            item for item in load_surface_contracts(Path(CONTRACT)) if item.name == args.provider
        )
    except (OSError, StopIteration):
        print(f"superficie no declarada: {args.provider}", file=sys.stderr)
        return 2
    state_home = os.environ.get("LIKES999_STATE_HOME") or tempfile.gettempdir()
    gate = allow_dispatch(
        surface,
        mode=args.mode,
        region=region,
        quota=Quota(Path(state_home) / "wire-quota"),
    )
    if not gate.allowed:
        print(f"despacho bloqueado: {gate.reason}", file=sys.stderr)
        return 4

    if args.refresh_meter:
        try:
            _refresh_meter(region, args.meter_file)
        except SystemExit:
            raise
        except Exception as exc:
            print(f"no se pudo refrescar el medidor: {type(exc).__name__}", file=sys.stderr)
            return 5

    if not args.token or not args.open_id:
        meter = _load_meter(args.meter_file)
        args.token = args.token or str(meter.get("access_token") or "")
        args.open_id = args.open_id or str(meter.get("open_id") or "")

    pool = _keypool()
    if args.dry_run:
        entries = build_entries(env=dict(os.environ), measure=None, keypool=pool)
        entry = next((item for item in entries if item.spec.name == args.provider), None)
        if entry is None:
            print(f"proveedor desconocido: {args.provider}", file=sys.stderr)
            return 2
        print(
            json.dumps(
                {
                    "provider": args.provider,
                    "surface": surface.name,
                    "uid": uid,
                    "region": region,
                    "mode": args.mode,
                    "gate": {"allowed": gate.allowed, "reason": gate.reason},
                    "ready": bool(entry.ready and entry.adapter),
                    "missing": list(entry.missing),
                    "meter_file": str(Path(args.meter_file).expanduser()),
                    "has_token": bool(args.token),
                    "has_open_id": bool(args.open_id),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0

    if not args.token or not args.open_id:
        print(
            f"faltan --token y --open-id o un {Path(args.meter_file).expanduser()} válido",
            file=sys.stderr,
        )
        return 2

    measure = _measure_from_garena(args.token, args.open_id, args.open_id_type)
    entries = build_entries(env=dict(os.environ), measure=measure, keypool=pool)
    entry = next((item for item in entries if item.spec.name == args.provider), None)
    if entry is None:
        print(f"proveedor desconocido: {args.provider}", file=sys.stderr)
        return 2
    if not entry.ready or entry.adapter is None:
        print(
            f"{args.provider} no está listo; falta: {', '.join(entry.missing) or 'salud'}",
            file=sys.stderr,
        )
        return 3

    result = entry.adapter.send(uid, region, operation_id=args.operation_id)
    print(json.dumps(result.to_dict(), ensure_ascii=False, sort_keys=True))
    return 0 if result.status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
