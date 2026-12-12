"""Envío público de un like: el visitante aporta su Turnstile, el servidor su sesión.

El endpoint no usa el proveedor ``simulated`` ni el ``dry_run`` global: llama a
la capa ``wire`` (ADR-0007/0010), que exige medidor independiente y falla
cerrado. La credencial operadora (refresh token de likesffx) vive solo en el
entorno del servidor; el token Turnstile lo aporta el navegador en cada envío y
nunca se guarda.

Deduplicación: un UID puede recibir como máximo un envío confirmado por día UTC.
El contador se apoya en ``rate_limit_counters`` (persistente y atómico), no en
memoria del proceso.
"""

from __future__ import annotations

import datetime as dt
import logging
import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .config import settings
from .providers.tier_registry import TierRegistry
from .ratelimit import check_public_write
from .shared_state import check_and_increment, peek

logger = logging.getLogger("likes999.public_like")

router = APIRouter(prefix="/api/public", tags=["public"])

SURFACE = "likesffx"
DAY_SECONDS = 86_400
REGIONS = ("US", "BR", "SAC", "NA")

#: Un mismo UID no puede tener dos envíos en vuelo en este proceso. El estado
#: persistente (``rate_limit_counters``) cubre reinicios y otros workers; este
#: candado solo evita la carrera de dos peticiones simultáneas del mismo UID.
_inflight: set[tuple[str, str]] = set()
_inflight_lock = threading.Lock()


class LikeIn(BaseModel):
    uid: str = Field(min_length=5, max_length=14, pattern=r"^\d+$")
    region: str = Field(default="US", max_length=3)
    turnstile_token: str = Field(min_length=20, max_length=4096)


def _client_ip(request: Request) -> str:
    """IP de origen con la misma política que el resto de límites públicos."""
    if settings.trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            hops = int(settings.forwarded_for_hops or 0)
            parts = [part.strip() for part in forwarded.split(",") if part.strip()]
            if parts and hops > 0:
                index = len(parts) - min(hops, len(parts))
                return parts[index]
    return request.client.host if request.client else ""


def _uid_bucket(uid: str) -> str:
    return f"public-like:uid:{uid}"


def _seconds_to_utc_midnight(now: dt.datetime | None = None) -> int:
    moment = now or dt.datetime.now(dt.timezone.utc)
    tomorrow = (moment + dt.timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, int((tomorrow - moment).total_seconds()))


def _error(status_code: int, code: str, **extra: object) -> HTTPException:
    detail: dict[str, object] = {"error": code}
    detail.update(extra)
    headers = None
    if status_code == 409:
        retry = _seconds_to_utc_midnight()
        detail["retry_after"] = retry
        headers = {"Retry-After": str(retry)}
    return HTTPException(status_code=status_code, detail=detail, headers=headers)


def _already_seen(uid: str) -> bool:
    try:
        return peek(_uid_bucket(uid), window_seconds=DAY_SECONDS) > 0
    except Exception:
        # Sin lectura del contador no se puede afirmar que sea duplicado; el
        # candado en proceso y el dedup del pipeline siguen protegiendo.
        logger.warning("No se pudo leer el contador público de UID %s", uid)
        return False


@router.post("/like")
def public_like(body: LikeIn, request: Request) -> dict:
    region = str(body.region or "").strip().upper()
    if region not in REGIONS:
        raise _error(400, "region_no_soportada", region=region)

    allowed, retry = check_public_write(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={"error": "limite_ip", "retry_after": retry},
            headers={"Retry-After": str(retry)},
        )

    if _already_seen(body.uid):
        raise _error(409, "duplicado_hoy", uid=body.uid)

    day = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    key = (body.uid, day)
    with _inflight_lock:
        if key in _inflight:
            raise _error(409, "duplicado_hoy", uid=body.uid)
        _inflight.add(key)

    try:
        try:
            registry = TierRegistry.from_env()
        except Exception as exc:  # configuración incompleta no es un 500 mudo
            logger.warning("Registro wire no construible: %s", type(exc).__name__)
            raise _error(503, "config_incompleta", reason=type(exc).__name__)
        entry = registry.get(SURFACE)
        if entry is None or entry.adapter is None:
            missing = list(entry.missing) if entry is not None else ["registro"]
            raise _error(503, "sin_adaptador", surface=SURFACE, missing=missing)

        result = registry.route(
            body.uid,
            region,
            mode="probing",
            surface=SURFACE,
            turnstile=body.turnstile_token,
        )
        status = str(result.get("status") or "")

        if status == "ok":
            measured = result.get("measured")
            if not isinstance(measured, int) or measured <= 0:
                raise _error(502, "sin_delta", status=status)
            try:
                check_and_increment(
                    _uid_bucket(body.uid), 1, window_seconds=DAY_SECONDS
                )
            except Exception:
                logger.warning(
                    "El envío público fue ok pero no se pudo marcar el UID como usado"
                )
            return {
                "ok": True,
                "measured": measured,
                "reported": result.get("reported"),
                "surface": SURFACE,
                "operation_id": str(result.get("operation_id") or ""),
            }

        if status == "duplicado":
            raise _error(409, "duplicado_hoy", uid=body.uid)
        if status in {"en_cola", "ventana_cerrada"}:
            raise _error(
                503, "ventana_cerrada", next_open=result.get("next_open")
            )
        if status == "bloqueado_por_puerta":
            raise _error(
                503,
                str(result.get("error_code") or "bloqueado_por_puerta"),
                surface=SURFACE,
            )
        if status in {"sin_adaptador", "sin_adaptador_disponible"}:
            raise _error(503, "sin_adaptador", surface=SURFACE)

        code = str(result.get("error_code") or status or "error")
        raise _error(502, code, status=status)
    finally:
        with _inflight_lock:
            _inflight.discard(key)


__all__ = ["router", "LikeIn", "SURFACE"]
