"""Ingesta interna de JWT para el pool de Garena.

El endpoint es agnóstico a la fuente (``native``, ``farm``, ``limitelike`` o
``manual``). No intenta reemplazar al cliente: valida el token contra el
perfil, aplica la política de device y actualiza el mismo vault que usa el
pool. La fuente queda registrada para el tablero de salud.

Sólo se acepta desde loopback o desde una IP de ``LIKES999_INGEST_ALLOWED_IPS``;
el proxy público no debe enrutar ``/internal`` hacia aquí.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.parse
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .wire import garena_link, like_pool
from .wire.user_vault import STATUS_ACTIVE, UserCreds, UserCredsError

router = APIRouter(prefix="/internal/auth", tags=["ingest"])

PROVIDER = "garena"
INGEST_KEY_ENV = "LIKES999_INGEST_KEY"
FALLBACK_KEY_ENV = "LIKES999_FARM_TOKEN"
ALLOWED_IPS_ENV = "LIKES999_INGEST_ALLOWED_IPS"
_SOURCE = Literal["native", "farm", "limitelike", "manual"]
_SERVER_RE = re.compile(
    r"^(client|clientbp)(?:[.-][a-z0-9-]+)+\.(?:freefiremobile\.com|ggblueshark\.com)$"
)


class IngestIn(BaseModel):
    alias: str = Field(min_length=1, max_length=64)
    uid: str = Field(min_length=5, max_length=20, pattern=r"^\d+$")
    jwt: str = Field(min_length=20, max_length=16384)
    server_url: str = Field(default="", max_length=512)
    lock_region: str = Field(default="", max_length=8)
    device_id: str = Field(min_length=8, max_length=256)
    source: _SOURCE
    issued_at: int | None = Field(default=None, ge=0)
    exp: int | None = Field(default=None, ge=0)


def _error(status: int, code: str, **extra: object) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": code, **extra})


def _key() -> str:
    return str(
        os.environ.get(INGEST_KEY_ENV)
        or os.environ.get(FALLBACK_KEY_ENV)
        or ""
    ).strip()


def _client_allowed(request: Request) -> bool:
    host = str(request.client.host if request.client else "")
    if not host:
        return False
    # Un proxy agrega X-Forwarded-For/X-Real-IP. Si aparece, el request no
    # llegó directo por loopback y no se acepta, aunque el peer sea 127.0.0.1.
    if request.headers.get("x-forwarded-for") or request.headers.get("x-real-ip"):
        return False
    if host in {"127.0.0.1", "::1"}:
        return True
    allowed = {
        item.strip()
        for item in str(os.environ.get(ALLOWED_IPS_ENV, "") or "").split(",")
        if item.strip()
    }
    return host in allowed


def _require_access(request: Request, key: str | None) -> None:
    expected = _key()
    if not expected:
        raise _error(503, "ingest_no_configurado")
    if not key or not hmac.compare_digest(str(key).strip(), expected):
        raise _error(401, "ingest_no_autorizado")
    if not _client_allowed(request):
        raise _error(403, "ingest_origen_no_permitido")


def _decode_segment(value: str) -> dict:
    padded = value + "=" * (-len(value) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded))
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise _error(422, "jwt_invalido") from exc
    if not isinstance(data, dict):
        raise _error(422, "jwt_invalido")
    return data


def _jwt_parts(jwt: str) -> tuple[dict, dict]:
    parts = str(jwt or "").strip().split(".")
    if len(parts) != 3:
        raise _error(422, "jwt_invalido")
    header = _decode_segment(parts[0])
    claims = _decode_segment(parts[1])
    if str(header.get("alg") or "") != "HS256":
        raise _error(422, "jwt_alg_invalido")
    return header, claims


def _allowed_server_url(raw: str) -> bool:
    value = str(raw or "").strip()
    if not value:
        return False
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"}:
        return False
    if host.replace(".", "").isdigit():
        return False
    return bool(_SERVER_RE.fullmatch(host))


def _uid_from_claims(claims: dict) -> str:
    return str(
        claims.get("account_id")
        or claims.get("external_uid")
        or claims.get("uid")
        or ""
    ).strip()


def _exp_from_claims(claims: dict, body: IngestIn) -> tuple[int, int]:
    try:
        exp = int(claims.get("exp") or body.exp or 0)
        iat = int(claims.get("iat") or body.issued_at or 0)
    except (TypeError, ValueError) as exc:
        raise _error(422, "jwt_fechas_invalidas") from exc
    if exp > 10_000_000_000:
        exp //= 1000
    if iat > 10_000_000_000:
        iat //= 1000
    if body.exp is not None and int(body.exp) != exp:
        raise _error(422, "exp_mismatch")
    if body.issued_at is not None and int(body.issued_at) != iat:
        raise _error(422, "iat_mismatch")
    if exp <= int(time.time()) + 600:
        raise _error(400, "jwt_expired")
    if iat <= 0 or exp - iat > 36 * 3600:
        raise _error(422, "jwt_vida_invalida")
    return iat, exp


def _session(
    *,
    uid: str,
    jwt: str,
    server_url: str,
    region: str,
    claims: dict,
) -> garena_link.GarenaSession:
    platform = str(claims.get("platform") or claims.get("platform_type") or "1")
    return garena_link.GarenaSession(
        access_token="",
        refresh_token="",
        open_id="",
        uid=uid,
        platform=platform,
        jwt=jwt,
        server_url=server_url.rstrip("/"),
        region=region,
        platform_type=platform,
    )


def _fail(
    creds: UserCreds,
    *,
    ip: str,
    alias: str,
    source: str,
    status: int,
    code: str,
    **extra: object,
) -> None:
    creds.record_ingest(ip=ip, alias=alias, source=source, ok=False, code=code)
    raise _error(status, code, **extra)


@router.post("/ingest")
def ingest(
    body: IngestIn,
    request: Request,
    x_ingest_key: str | None = Header(default=None, alias="X-Ingest-Key"),
    x_farm_token: str | None = Header(default=None, alias="X-Farm-Token"),
) -> dict:
    _require_access(request, x_ingest_key or x_farm_token)
    ip = str(request.client.host if request.client else "")
    try:
        creds = UserCreds.from_env()
    except UserCredsError as exc:
        raise _error(503, exc.code or "creds_error") from exc

    row = creds.find_by_alias(PROVIDER, body.alias)
    if row is None:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code="alias_no_registrado")
    if str(row["uid"]) != body.uid:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code="uid_mismatch")

    header, claims = _jwt_parts(body.jwt)
    claim_uid = _uid_from_claims(claims)
    if claim_uid != body.uid:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code="account_id_mismatch")
    iat, exp = _exp_from_claims(claims, body)
    if not _allowed_server_url(body.server_url):
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=422, code="server_url_invalida")
    region = str(body.lock_region or claims.get("lock_region") or claims.get("region") or "").upper()
    if not region:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=422, code="lock_region_ausente")
    if row.get("region") and region != str(row["region"]).upper():
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code="region_mismatch")

    jwt_hash = hashlib.sha256(body.jwt.encode("utf-8")).hexdigest()
    if creds.has_jwt_hash(PROVIDER, jwt_hash):
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code="jwt_replay")
    allowed, retry = creds.ingest_rate_limited(body.alias, ip)
    if not allowed:
        _fail(
            creds,
            ip=ip,
            alias=body.alias,
            source=body.source,
            status=429,
            code="ingest_limitado",
            retry_after=retry,
        )

    session = _session(
        uid=body.uid,
        jwt=body.jwt,
        server_url=body.server_url,
        region=region,
        claims=claims,
    )
    try:
        level, verified_region = garena_link.verify_session(session)
    except garena_link.GarenaLinkRejected as exc:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=502, code="jwt_invalid", reason=str(exc)[:120])
    except garena_link.GarenaLinkError as exc:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=503, code="perfil_no_disponible", reason=str(exc)[:120])
    if level is not None and level < like_pool.min_level():
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=422, code="nivel_bajo", nivel=level)
    final_region = str(verified_region or region).upper()
    if row.get("region") and final_region != str(row["region"]).upper():
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code="region_mismatch")

    try:
        creds.bind_device(body.uid, body.device_id)
    except UserCredsError as exc:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code=str(exc))
    try:
        creds.ingest_jwt(
            row["user_id"],
            PROVIDER,
            body.alias,
            uid=body.uid,
            jwt=body.jwt,
            jwt_iat=iat,
            jwt_exp=exp,
            source=body.source,
            jwt_hash=jwt_hash,
            session_store=session.to_store(),
        )
    except UserCredsError as exc:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code=str(exc))
    creds.record_ingest(ip=ip, alias=body.alias, source=body.source, ok=True)
    return {
        "ok": True,
        "alias": body.alias,
        "state": creds.effective_state(body.alias),
        "jwt_exp": exp,
        "capacity": int(like_pool.capacity(creds).get("capacidad", 0)),
        "source": body.source,
    }


@router.get("/farm/pending")
def pending(
    request: Request,
    within: int = 7200,
    x_ingest_key: str | None = Header(default=None, alias="X-Ingest-Key"),
    x_farm_token: str | None = Header(default=None, alias="X-Farm-Token"),
) -> dict:
    _require_access(request, x_ingest_key or x_farm_token)
    try:
        creds = UserCreds.from_env()
    except UserCredsError as exc:
        raise _error(503, exc.code or "creds_error") from exc
    accounts = creds.list_expiring(PROVIDER, within=max(0, min(int(within), 86_400)))
    return {"ok": True, "count": len(accounts), "accounts": accounts}


@router.get("/health")
def health(
    request: Request,
    x_ingest_key: str | None = Header(default=None, alias="X-Ingest-Key"),
    x_farm_token: str | None = Header(default=None, alias="X-Farm-Token"),
) -> dict:
    _require_access(request, x_ingest_key or x_farm_token)
    try:
        creds = UserCreds.from_env()
    except UserCredsError as exc:
        raise _error(503, exc.code or "creds_error") from exc
    return {"ok": True, **creds.ingest_health()}
