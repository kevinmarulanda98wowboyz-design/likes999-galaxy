"""Ingesta interna de JWT emitidos por la granja Android.

La granja ejecuta el APK oficial, obtiene un JWT real de MajorLogin y lo
entrega aquí. Este módulo no intenta reemplazar al cliente: valida el JWT
contra el perfil, aplica la política de device y actualiza el mismo vault que
usa el pool de likes.

El endpoint queda fuera de ``/api`` y exige ``LIKES999_FARM_TOKEN``. Sin ese
secreto responde 503 y no acepta nada.
"""

from __future__ import annotations

import hmac
import os
import re
import time
import urllib.parse

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from .wire import garena_link, like_pool
from .wire.user_vault import STATUS_ACTIVE, UserCreds, UserCredsError

router = APIRouter(prefix="/internal/auth", tags=["farm"])

PROVIDER = "garena"
FARM_TOKEN_ENV = "LIKES999_FARM_TOKEN"
_ALIAS_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_ALLOWED_SERVER_SUFFIXES = (
    ".freefiremobile.com",
    ".garenanow.com",
    ".garena.com",
    ".ggblueshark.com",
    ".ppmainecoonghj.com",
)


class FarmIngestIn(BaseModel):
    uid: str = Field(min_length=5, max_length=20, pattern=r"^\d+$")
    jwt: str = Field(min_length=20, max_length=16384)
    device_id: str = Field(min_length=8, max_length=256)
    server_url: str = Field(default="", max_length=512)
    region: str = Field(default="", max_length=8)
    lock_region: str = Field(default="", max_length=8)
    alias: str = Field(default="", max_length=64)
    exp: int | None = Field(default=None, ge=0)


def _error(status: int, code: str, **extra: object) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": code, **extra})


def require_farm_token(
    authorization: str | None = Header(default=None),
    x_farm_token: str | None = Header(default=None, alias="X-Farm-Token"),
) -> None:
    expected = str(os.environ.get(FARM_TOKEN_ENV, "") or "").strip()
    if not expected:
        raise _error(503, "farm_no_configurado")
    presented = str(x_farm_token or "").strip()
    if not presented and authorization:
        prefix, _, value = str(authorization).partition(" ")
        if prefix.lower() == "bearer":
            presented = value.strip()
    if not presented or not hmac.compare_digest(presented, expected):
        raise _error(401, "farm_no_autorizado")


def _allowed_server_url(raw: str) -> bool:
    value = str(raw or "").strip()
    if not value:
        return True
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"} or host.replace(".", "").isdigit():
        return False
    return any(host.endswith(suffix) for suffix in _ALLOWED_SERVER_SUFFIXES)


def _normalise_exp(value: int | None, claims: dict) -> int:
    raw = value if value is not None else claims.get("exp")
    try:
        exp = int(raw or 0)
    except (TypeError, ValueError):
        return 0
    if exp > 10_000_000_000:
        exp //= 1000
    return exp


def _claim_uid(claims: dict) -> str:
    return str(claims.get("external_uid") or claims.get("uid") or "").strip()


def _claim_region(claims: dict, body: FarmIngestIn) -> str:
    return str(
        body.lock_region
        or body.region
        or claims.get("lock_region")
        or claims.get("region")
        or ""
    ).strip().upper()


def _clean_alias(value: str) -> str:
    alias = str(value or "").strip()
    return alias if _ALIAS_RE.fullmatch(alias) else ""


def _store(
    creds: UserCreds,
    session: garena_link.GarenaSession,
    *,
    level: int | None,
    region: str,
    exp: int,
    device_id: str,
    alias: str,
) -> dict:
    owner = creds.find_any_account_by_uid(PROVIDER, session.uid)
    if owner is not None:
        user_id = owner["user_id"]
        target_alias = owner["alias"] or alias or session.uid
    else:
        user_id = f"farm:{session.uid}"
        target_alias = alias or session.uid
    try:
        creds.bind_device(session.uid, device_id)
    except UserCredsError as exc:
        raise _error(409, str(exc)) from exc
    claims = garena_link.jwt_claims(session.jwt)
    try:
        creds.put(
            user_id,
            PROVIDER,
            session.to_store(),
            alias=target_alias,
            uid=session.uid,
            nivel=level,
            region=region or session.region,
            external_uid=str(claims.get("external_uid") or ""),
            lock_region=str(claims.get("lock_region") or region or session.region or ""),
            jwt_exp=exp or None,
        )
    except UserCredsError as exc:
        raise _error(409, str(exc)) from exc
    return {
        "ok": True,
        "uid": session.uid,
        "user_id": user_id,
        "alias": target_alias,
        "region": (region or session.region).upper(),
        "nivel": level,
        "jwt_exp": exp,
        "device_id": device_id,
    }


@router.post("/ingest")
def ingest(
    body: FarmIngestIn,
    authorization: str | None = Header(default=None),
    x_farm_token: str | None = Header(default=None, alias="X-Farm-Token"),
) -> dict:
    require_farm_token(authorization=authorization, x_farm_token=x_farm_token)

    raw = str(body.jwt or "").strip()
    if raw.count(".") != 2:
        raise _error(422, "jwt_invalido")
    claims = garena_link.jwt_claims(raw)
    exp = _normalise_exp(body.exp, claims)
    if exp <= int(time.time()):
        raise _error(400, "jwt_expired")
    claim_uid = _claim_uid(claims)
    if claim_uid and claim_uid != body.uid:
        raise _error(409, "uid_mismatch", claim_uid=claim_uid)
    region = _claim_region(claims, body)
    if not region:
        raise _error(422, "region_ausente")
    if not _allowed_server_url(body.server_url):
        raise _error(422, "server_url_invalida")
    alias = _clean_alias(body.alias)
    if body.alias and not alias:
        raise _error(422, "alias_invalido")

    platform = str(claims.get("platform") or claims.get("platform_type") or "1")
    session = garena_link.GarenaSession(
        access_token="",
        refresh_token="",
        open_id="",
        uid=body.uid,
        platform=platform,
        jwt=raw,
        server_url=str(body.server_url or "").strip().rstrip("/"),
        region=region,
        platform_type=platform,
    )
    try:
        level, verified_region = garena_link.verify_session(session)
    except garena_link.GarenaLinkRejected as exc:
        raise _error(502, "jwt_invalid", reason=str(exc)[:120]) from exc
    except garena_link.GarenaLinkError as exc:
        raise _error(503, "perfil_no_disponible", reason=str(exc)[:120]) from exc
    if level is not None and level < like_pool.min_level():
        raise _error(422, "nivel_bajo", nivel=level, minimo=like_pool.min_level())
    try:
        creds = UserCreds.from_env()
    except UserCredsError as exc:
        raise _error(503, exc.code or "creds_error") from exc
    return _store(
        creds,
        session,
        level=level,
        region=verified_region or region,
        exp=exp,
        device_id=body.device_id,
        alias=alias,
    )


@router.get("/farm/pending")
def pending(
    within: int = 7200,
    authorization: str | None = Header(default=None),
    x_farm_token: str | None = Header(default=None, alias="X-Farm-Token"),
) -> dict:
    require_farm_token(authorization=authorization, x_farm_token=x_farm_token)
    try:
        creds = UserCreds.from_env()
    except UserCredsError as exc:
        raise _error(503, exc.code or "creds_error") from exc
    accounts = creds.list_expiring(PROVIDER, within=max(0, min(int(within), 86_400)))
    return {"ok": True, "count": len(accounts), "accounts": accounts}
