"""Ingesta interna de JWT para el pool de Garena.

El endpoint es agnóstico a la fuente (``native``, ``farm``, ``limitelike`` o
``manual``). No intenta reemplazar al cliente: valida el token contra el
perfil, aplica la política de device y actualiza el mismo vault que usa el
pool. La fuente queda registrada para el tablero de salud.

Sólo se acepta desde loopback o desde una IP de ``LIKES999_INGEST_ALLOWED_IPS``;
el proxy público no debe enrutar ``/internal`` hacia aquí.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import random
import re
import time
import urllib.parse
from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .wire import garena_link, like_pool
from .wire.user_vault import STATUS_ACTIVE, UserCreds, UserCredsError

router = APIRouter(prefix="/internal/auth", tags=["ingest"])
logger = logging.getLogger("likes999.ingest")

PROVIDER = "garena"
INGEST_KEY_ENV = "LIKES999_INGEST_KEY"
FALLBACK_KEY_ENV = "LIKES999_FARM_TOKEN"
ALLOWED_IPS_ENV = "LIKES999_INGEST_ALLOWED_IPS"
SCHEDULER_ENABLED_ENV = "LIKES999_SCHEDULER_ENABLED"
SCHEDULER_INTERVAL = 600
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


def _success(
    creds: UserCreds,
    *,
    alias: str,
    exp: int,
    source: str,
    idempotent: bool = False,
) -> dict:
    return {
        "ok": True,
        "alias": alias,
        "state": creds.effective_state(alias),
        "jwt_exp": exp,
        "capacity": int(like_pool.capacity(creds).get("capacidad", 0)),
        "source": source,
        "idempotent": idempotent,
    }


def _validate_and_store(body: IngestIn, creds: UserCreds, ip: str) -> dict:
    """Validación compartida por el ingest HTTP y el renovador interno."""
    row = creds.find_by_alias(PROVIDER, body.alias)
    if row is None:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code="alias_no_registrado")
    if str(row["uid"]) != body.uid:
        _fail(creds, ip=ip, alias=body.alias, source=body.source, status=409, code="uid_mismatch")

    _header, claims = _jwt_parts(body.jwt)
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
    existing = creds.find_by_jwt_hash(PROVIDER, jwt_hash)
    if existing is not None:
        if existing["alias"].casefold() == row["alias"].casefold() and existing["uid"] == body.uid:
            # El mismo token del mismo alias es una reingesta idempotente, no
            # un replay de otra cuenta.
            return _success(creds, alias=body.alias, exp=exp, source=body.source, idempotent=True)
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
    return _success(creds, alias=body.alias, exp=exp, source=body.source)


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
    return _validate_and_store(body, creds, ip)


#: Resolvers por fuente. ``native`` se registra abajo; farm/limitelike se
#: enchufan cuando exista un cliente real que devuelva un JWT verificable.
SOURCE_RESOLVERS: dict[str, Callable[[str], object]] = {}


def register_source_resolver(source: str, resolver: Callable[[str], object]) -> None:
    if source not in {"native", "farm", "limitelike", "manual"}:
        raise ValueError("fuente_desconocida")
    SOURCE_RESOLVERS[source] = resolver


def _native_resolver(alias: str) -> object:
    """Refresca la sesión existente; es el camino nativo ya soportado."""
    creds = UserCreds.from_env()
    row = creds.find_by_alias(PROVIDER, alias)
    if row is None:
        return None
    raw = creds.get_session_store(alias)
    if not raw:
        raise garena_link.GarenaLinkRejected("sin_sesion")
    session = garena_link.GarenaSession.from_store(raw)
    if not session.jwt or not garena_link.session_is_fresh(session):
        if session.refresh_token:
            garena_link.refresh_session(session)
        else:
            password = creds.get_password(row["user_id"], PROVIDER, alias)
            if not password:
                raise garena_link.GarenaLinkRejected("sin_refresh")
            session = garena_link.link_guest(session.uid or row["uid"], password)
    return session


register_source_resolver("native", _native_resolver)


def _body_from_session(value: object, row: dict, source: str, creds: UserCreds) -> IngestIn:
    if isinstance(value, str):
        value = garena_link.GarenaSession.from_store(value)
    if not isinstance(value, garena_link.GarenaSession):
        raise ValueError("resolver_sin_sesion")
    uid = str(value.uid or row["uid"]).strip()
    device = creds.device_for(uid)
    if not device:
        raise ValueError("device_ausente")
    claims = garena_link.jwt_claims(value.jwt)
    return IngestIn(
        alias=row["alias"],
        uid=uid,
        jwt=value.jwt,
        server_url=value.server_url,
        lock_region=value.region or str(row.get("region") or ""),
        device_id=device,
        source=source,
        issued_at=int(claims.get("iat") or 0),
        exp=int(claims.get("exp") or 0),
    )


def _detail_code(exc: HTTPException) -> str:
    detail = exc.detail if isinstance(exc.detail, dict) else {}
    return str(detail.get("error") or "error")


def renew_alias(
    alias: str,
    *,
    source: str | None = None,
    creds: UserCreds | None = None,
    scheduler: bool = False,
) -> dict:
    """Fuerza la renovación de un alias por una fuente o por la lista."""
    vault = creds or UserCreds.from_env()
    row = vault.find_by_alias(PROVIDER, alias)
    if row is None:
        return {"ok": False, "alias": alias, "error": "alias_no_registrado", "attempts": []}
    if source and source not in {"native", "farm", "limitelike", "manual"}:
        raise _error(422, "fuente_invalida")
    sources = [source] if source else like_pool.configured_sources()
    attempts: list[dict] = []
    for current in sources:
        resolver = SOURCE_RESOLVERS.get(current)
        if not callable(resolver):
            attempts.append({"source": current, "error": "sin_resolver"})
            vault.record_source_result(current, False, "sin_resolver")
            continue
        try:
            value = resolver(alias)
            if value is None:
                raise ValueError("sin_sesion")
            body = _body_from_session(value, row, current, vault)
            result = _validate_and_store(body, vault, "scheduler" if scheduler else "manual")
            vault.record_source_result(current, True)
            return {"ok": True, "alias": alias, "source": current, **result, "attempts": attempts}
        except HTTPException as exc:
            code = _detail_code(exc)
            attempts.append({"source": current, "error": code})
            vault.record_source_result(current, False, code)
        except Exception as exc:  # noqa: BLE001 — una fuente no frena a las demás
            code = type(exc).__name__
            attempts.append({"source": current, "error": code})
            vault.record_source_result(current, False, code)
    if scheduler and any(item["source"] in SOURCE_RESOLVERS for item in attempts):
        vault.mark(row["user_id"], PROVIDER, "needs_relink", alias=alias)
    return {"ok": False, "alias": alias, "error": "sin_fuente", "attempts": attempts}


def renew_due_sources(creds: UserCreds | None = None, *, within: int = 7200) -> dict:
    """Barrido del cron: pendientes, salto de 5 min y una fuente por alias."""
    vault = creds or UserCreds.from_env()
    now = int(time.time())
    result = {"attempted": 0, "renewed": 0, "failed": 0, "skipped": 0, "accounts": []}
    for account in vault.list_expiring(PROVIDER, within=within):
        alias = str(account["alias"])
        row = vault.find_by_alias(PROVIDER, alias)
        if row and row.get("ingested_at") and now - int(row["ingested_at"]) < 300:
            result["skipped"] += 1
            continue
        result["attempted"] += 1
        outcome = renew_alias(alias, creds=vault, scheduler=True)
        if outcome.get("ok"):
            result["renewed"] += 1
        else:
            result["failed"] += 1
        result["accounts"].append(outcome)
    return result


_scheduler_task: asyncio.Task | None = None


def _scheduler_enabled() -> bool:
    return str(os.environ.get(SCHEDULER_ENABLED_ENV, "")).strip().lower() in {
        "1",
        "true",
        "yes",
    }


async def _scheduler_loop() -> None:
    while True:
        await asyncio.sleep(SCHEDULER_INTERVAL + random.uniform(0, 60))
        try:
            summary = await asyncio.to_thread(renew_due_sources)
            logger.info("Renovador de fuentes: %s", summary)
        except Exception:  # noqa: BLE001 — la tarea no debe morir
            logger.exception("Renovador de fuentes fallido")


def start_scheduler() -> bool:
    """Arranca la tarea asyncio sólo con el flag explícito."""
    global _scheduler_task
    if _scheduler_task is not None and not _scheduler_task.done():
        return False
    if not _scheduler_enabled():
        return False
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return False
    _scheduler_task = loop.create_task(_scheduler_loop(), name="garena-source-renewer")
    return True


@router.post("/renew/{alias}")
def renew(
    alias: str,
    request: Request,
    source: str | None = None,
    x_ingest_key: str | None = Header(default=None, alias="X-Ingest-Key"),
    x_farm_token: str | None = Header(default=None, alias="X-Farm-Token"),
) -> dict:
    _require_access(request, x_ingest_key or x_farm_token)
    try:
        creds = UserCreds.from_env()
    except UserCredsError as exc:
        raise _error(503, exc.code or "creds_error") from exc
    result = renew_alias(alias, source=source, creds=creds)
    if not result.get("ok"):
        raise _error(502, str(result.get("error") or "sin_fuente"), attempts=result.get("attempts", []))
    return result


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
    return {
        "ok": True,
        **creds.ingest_health(),
        "scheduler": {
            "enabled": _scheduler_enabled(),
            "running": bool(_scheduler_task is not None and not _scheduler_task.done()),
        },
    }
