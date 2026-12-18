#!/usr/bin/env python3
"""Ingesta en el pool los JWT capturados por tools/garena.

No imprime tokens. Por defecto usa un usuario técnico ``farm:<uid>`` y alias
``farm-<uid>``; el pool global los carga igual que las cuentas del panel.

Uso:
    python3 tools/garena/pool_ingest.py --endpoint cap/endpoint.json
    python3 tools/garena/pool_ingest.py --endpoint cap/endpoint.json --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.wire import garena_link, like_pool  # noqa: E402
from app.wire.user_vault import UserCreds, UserCredsError  # noqa: E402

JWT = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
SERVER = re.compile(
    r"^(client|clientbp)(?:[.-][a-z0-9-]+)+\.(?:freefiremobile\.com|ggblueshark\.com)$"
)
OAUTH_ISS = ("accounts.google.com", "googleapis.com", "facebook.com", "appleid.apple.com")


def _is_oauth(token: str) -> bool:
    issuer = str(garena_link.jwt_claims(token).get("iss") or "").lower()
    return any(host in issuer for host in OAUTH_ISS)


def _token_candidates(payload: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for key in ("token_values", "bearers"):
        values.extend(str(item) for item in payload.get(key, []) if item)
    for item in payload.get("tokens", []):
        if isinstance(item, dict) and item.get("token"):
            values.append(str(item["token"]))
    for entry in payload.get("entries", []):
        if isinstance(entry, dict) and entry.get("bearer"):
            values.append(str(entry["bearer"]))
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        if JWT.fullmatch(value) and not _is_oauth(value) and value not in seen:
            seen.add(value)
            out.append(value)
    return out


def _server_for(token: str, payload: dict[str, Any], fallback: str = "") -> str:
    for entry in payload.get("entries", []):
        if not isinstance(entry, dict):
            continue
        if token not in (entry.get("bearer", ""), entry.get("body_text", "")):
            continue
        raw = str(entry.get("url") or "")
        host = urllib.parse.urlsplit(raw).hostname or ""
        if SERVER.fullmatch(host):
            return f"https://{host}"
    host = urllib.parse.urlsplit(fallback).hostname or ""
    return f"https://{host}" if SERVER.fullmatch(host) else ""


def _session(token: str, claims: dict, server_url: str) -> garena_link.GarenaSession:
    uid = str(claims.get("account_id") or claims.get("external_uid") or claims.get("uid") or "")
    region = str(claims.get("lock_region") or claims.get("region") or "").upper()
    platform = str(claims.get("platform") or claims.get("platform_type") or "1")
    return garena_link.GarenaSession(
        access_token="",
        refresh_token="",
        open_id=str(claims.get("open_id") or ""),
        uid=uid,
        platform=platform,
        jwt=token,
        server_url=server_url,
        region=region,
        platform_type=platform,
    )


def ingest_endpoint(
    payload: dict[str, Any],
    creds: UserCreds,
    *,
    user_id: str = "",
    alias: str = "",
    source: str = "manual",
    server_url: str = "",
    device_id: str = "",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Valida y guarda los JWT del endpoint.json. No devuelve tokens."""
    now = int(time.time())
    result: dict[str, Any] = {"tokens": 0, "ingested": [], "skipped": [], "capacity": None}
    for token in _token_candidates(payload):
        result["tokens"] += 1
        claims = garena_link.jwt_claims(token)
        uid = str(claims.get("account_id") or claims.get("external_uid") or claims.get("uid") or "")
        exp = int(claims.get("exp") or 0)
        region = str(claims.get("lock_region") or claims.get("region") or "").upper()
        label = {"uid": uid, "region": region, "exp": exp}
        if not uid or not region:
            result["skipped"].append({**label, "reason": "jwt_incompleto"})
            continue
        if exp <= now:
            result["skipped"].append({**label, "reason": "jwt_expired"})
            continue
        chosen_alias = alias or f"farm-{uid}"
        chosen_user = user_id or f"farm:{uid}"
        session = _session(token, claims, _server_for(token, payload, server_url))
        try:
            level, verified_region = garena_link.verify_session(session)
        except garena_link.GarenaLinkRejected as exc:
            result["skipped"].append({**label, "reason": f"jwt_invalid:{exc}"[:120]})
            continue
        except garena_link.GarenaLinkError as exc:
            result["skipped"].append({**label, "reason": f"perfil_no_disponible:{exc}"[:120]})
            continue
        region = str(verified_region or region).upper()
        item = {
            "alias": chosen_alias,
            "user_id": chosen_user,
            "uid": uid,
            "region": region,
            "nivel": level,
            "exp": exp,
            "server_url": session.server_url,
        }
        if dry_run:
            result["ingested"].append({**item, "dry_run": True})
            continue
        owner = creds.find_account_by_uid("garena", uid)
        if owner is not None and str(owner["user_id"]) != chosen_user:
            result["skipped"].append({**item, "reason": "cuenta_ya_en_pool"})
            continue
        try:
            if device_id:
                creds.bind_device(uid, device_id)
            creds.put(
                chosen_user,
                "garena",
                session.to_store(),
                alias=chosen_alias,
                uid=uid,
                nivel=level,
                region=region,
                external_uid=uid,
                lock_region=region,
                jwt_exp=exp,
            )
            try:
                creds.ingest_jwt(
                    chosen_user,
                    "garena",
                    chosen_alias,
                    uid=uid,
                    jwt=token,
                    jwt_iat=int(claims.get("iat") or now),
                    jwt_exp=exp,
                    source=source,
                    jwt_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
                    session_store=session.to_store(),
                )
            except UserCredsError as exc:
                if str(exc) != "jwt_replay":
                    raise
        except UserCredsError as exc:
            result["skipped"].append({**item, "reason": str(exc)})
            continue
        result["ingested"].append(item)
    try:
        result["capacity"] = like_pool.capacity(creds)
    except Exception as exc:  # la ingesta ya ocurrió; no la ocultes por el contador
        result["capacity_error"] = type(exc).__name__
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingesta JWT capturados al pool")
    parser.add_argument("--endpoint", type=Path, default=ROOT / "cap/endpoint.json")
    parser.add_argument("--user-id", default="", help="dueño; por defecto farm:<uid>")
    parser.add_argument("--alias", default="", help="alias fijo; por defecto farm-<uid>")
    parser.add_argument("--source", default="manual")
    parser.add_argument("--server-url", default="")
    parser.add_argument("--device-id", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.endpoint.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": f"endpoint_invalido:{type(exc).__name__}"}))
        return 2
    try:
        creds = UserCreds.from_env()
    except UserCredsError as exc:
        print(json.dumps({"error": exc.code or "creds_error"}))
        return 2
    result = ingest_endpoint(
        payload,
        creds,
        user_id=args.user_id,
        alias=args.alias,
        source=args.source,
        server_url=args.server_url,
        device_id=args.device_id,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["ingested"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
