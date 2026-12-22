"""Envío público de un like: el visitante aporta su Turnstile, el servidor su sesión.

El endpoint no usa el proveedor ``simulated`` ni el ``dry_run`` global: llama a
la capa ``wire`` (ADR-0007/0010), que exige medidor independiente y falla
cerrado. La credencial operadora (refresh token de likesffx) vive solo en el
entorno del servidor; el token Turnstile lo aporta el navegador en cada envío y
nunca se guarda.

Deduplicación: un UID puede recibir como máximo un envío confirmado por ciclo
de likesffx. El ciclo reinicia a las 13:00 de America/Sao_Paulo, no a medianoche
UTC. El contador se apoya en ``rate_limit_counters`` (persistente y atómico), no
en memoria del proceso.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import threading
import time
import urllib.parse
from contextlib import nullcontext
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import credits, notifications as notifications_mod
from .api_v2 import Auth, auth_required, csrf_required, optional_user
from .config import settings
from .db import get_session
from .providers.tier_registry import TierRegistry, likesffx_public_config
from .ratelimit import check_login_attempt, check_public_write
from .shared_state import check_and_increment, peek
from .wire import garena_link, like_pool, provider_code, sso_attempts
from .wire.user_vault import STATUS_RELINK, UserCreds, UserCredsError

logger = logging.getLogger("likes999.public_like")

router = APIRouter(prefix="/api/public", tags=["public"])

SURFACE = "likesffx"
DAY_SECONDS = 86_400
REGIONS = ("US", "BR", "SAC", "NA")
BRT = ZoneInfo("America/Sao_Paulo")
CYCLE_RESET_HOUR = 13

#: Un mismo UID no puede tener dos envíos en vuelo en este proceso. El estado
#: persistente (``rate_limit_counters``) cubre reinicios y otros workers; este
#: candado solo evita la carrera de dos peticiones simultáneas del mismo UID.
_inflight: set[tuple[str, str]] = set()
_inflight_lock = threading.Lock()


class LikeIn(BaseModel):
    uid: str = Field(min_length=5, max_length=14, pattern=r"^\d+$")
    region: str = Field(default="US", max_length=3)
    turnstile_token: str = Field(min_length=20, max_length=4096)


class LinkIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class SsoIn(BaseModel):
    url: str = Field(default="", max_length=16384)
    alias: str = Field(default="", max_length=64)
    redirect: str = Field(default="", max_length=512)


class PoolOrderIn(BaseModel):
    uid: str = Field(min_length=5, max_length=14, pattern=r"^\d+$")
    region: str = Field(default="", max_length=3)
    objetivo: int = Field(default=1, ge=1, le=1000)


class GuestIn(BaseModel):
    uid: str = Field(min_length=5, max_length=14, pattern=r"^\d+$")
    password: str = Field(min_length=1, max_length=256)
    alias: str = Field(default="", max_length=64)


class JwtIn(BaseModel):
    jwt: str = Field(min_length=20, max_length=16384)
    alias: str = Field(default="", max_length=64)


class ProviderCodeIn(BaseModel):
    code: str = Field(min_length=8, max_length=16384)


class RefreshIn(BaseModel):
    # Acepta el refresh opaco o el JSON completo de ``sb-…-auth-token``.
    refresh_token: str = Field(min_length=8, max_length=16384)


class GoogleIn(BaseModel):
    #: Google puede devolver ambos. El access_token permite a Supabase validar
    #: contra la API de Google sin depender de la audiencia del id_token.
    id_token: str = Field(default="", max_length=8192)
    access_token: str = Field(default="", max_length=8192)


FALLBACK_ENV = "LIKES999_PUBLIC_LIKE_FALLBACK"
FALLBACKS = ("operador", "denegar", "cola")
DEFAULT_FALLBACK = "denegar"
GOOGLE_CACHE_SECONDS = 300
_google_cache: tuple[float, dict[str, object]] = (0.0, {})
_google_lock = threading.Lock()
MAILER_CACHE_SECONDS = 300
_mailer_cache: tuple[float, dict[str, object]] = (0.0, {})
_mailer_lock = threading.Lock()


def _fallback_policy() -> str:
    value = str(os.environ.get(FALLBACK_ENV, DEFAULT_FALLBACK) or "").strip().lower()
    return value if value in FALLBACKS else DEFAULT_FALLBACK


def _user_creds() -> UserCreds:
    try:
        return UserCreds.from_env()
    except UserCredsError as exc:
        raise _error(503, exc.code or "creds_error") from exc


def _refresh_value(raw: str) -> str:
    """Extrae el refresh de un token pegado o del JSON de localStorage."""
    value = str(raw or "").strip()
    if not value.startswith("{"):
        return value
    try:
        payload = json.loads(value)
    except ValueError:
        return value
    if not isinstance(payload, dict):
        return value
    direct = payload.get("refresh_token")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    for key, nested in payload.items():
        if not str(key).endswith("-auth-token") or not isinstance(nested, str):
            continue
        try:
            session = json.loads(nested)
        except ValueError:
            continue
        token = session.get("refresh_token") if isinstance(session, dict) else None
        if isinstance(token, str) and token.strip():
            return token.strip()
    return value


def _auth_grant(
    grant_type: str, body: dict[str, str], anon_key: str, supabase_url: str
) -> tuple[int, dict]:
    """Canjea una credencial por una sesión de Supabase. No persiste nada."""
    try:
        response = httpx.post(
            f"{supabase_url.rstrip('/')}/auth/v1/token",
            params={"grant_type": grant_type},
            headers={"apikey": anon_key, "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
    except httpx.HTTPError:
        return 0, {}
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    return response.status_code, payload if isinstance(payload, dict) else {}


def _password_grant(
    email: str, password: str, anon_key: str, supabase_url: str
) -> tuple[int, dict]:
    """Compatibilidad con el canje email/contraseña anterior."""
    return _auth_grant(
        "password",
        {"email": email, "password": password},
        anon_key,
        supabase_url,
    )


def _raise_grant_error(status: int, invalid_code: str) -> None:
    if status == 0:
        raise _error(502, "proveedor_no_disponible")
    if status == 429:
        raise _error(429, "proveedor_ocupado")
    if status >= 500:
        raise _error(502, "proveedor_error")
    if status != 200:
        # El cuerpo del proveedor puede contener datos de la cuenta. El código
        # propio basta para decidir el siguiente paso.
        raise _error(400, invalid_code)


def _guard_link(request: Request) -> None:
    allowed, retry = check_login_attempt(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={"error": "limite_intentos", "retry_after": retry},
            headers={"Retry-After": str(retry)},
        )


def _save_session(auth: Auth, payload: dict, incoming: str = "") -> bool:
    """Guarda el refresh rotado; si Supabase no rotó, conserva el entrante."""
    new_refresh = str(payload.get("refresh_token") or "").strip()
    refresh = new_refresh or str(incoming or "").strip()
    if not refresh:
        raise _error(502, "sin_refresh")
    _user_creds().put(auth.user.id, SURFACE, refresh)
    return bool(new_refresh)


def _google_redirect_state(public: dict[str, str]) -> dict[str, object]:
    """Comprueba si Supabase puede iniciar el OAuth de Google.

    Un proyecto puede tener ``external.google=true`` y aun así fallar al
    autorizar porque le falta el secreto OAuth. La comprobación no sigue la
    redirección: solo mira si Supabase responde con un destino.
    """
    global _google_cache
    anon = public["anon_key"]
    base = public["supabase_url"].rstrip("/")
    if not anon:
        return {"redirigible": False, "motivo": "sin_anon_key"}
    now = time.time()
    with _google_lock:
        cached_at, cached = _google_cache
        if cached and now - cached_at < GOOGLE_CACHE_SECONDS:
            return dict(cached)
    redirect_to = (
        f"{settings.google_redirect_base or 'https://griid.online'}"
        "/v2/vincular/retorno"
    )
    try:
        response = httpx.get(
            f"{base}/auth/v1/authorize",
            params={
                "provider": "google",
                "redirect_to": redirect_to,
                "apikey": anon,
            },
            follow_redirects=False,
            timeout=5,
        )
    except httpx.HTTPError:
        state = {"redirigible": None, "motivo": "proveedor_no_disponible"}
        with _google_lock:
            _google_cache = (now, dict(state))
        return state
    if response.status_code in (301, 302, 303, 307, 308):
        state: dict[str, object] = {"redirigible": True, "motivo": ""}
    else:
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        code = ""
        if isinstance(payload, dict):
            raw = str(
                payload.get("msg")
                or payload.get("error_description")
                or payload.get("error_code")
                or payload.get("error")
                or ""
            )
            code = (
                "missing_oauth_secret"
                if "missing oauth secret" in raw.lower()
                else raw
            )
        state = {
            "redirigible": False,
            "motivo": code or f"http_{response.status_code}",
        }
    with _google_lock:
        _google_cache = (now, dict(state))
    return state


def _mailer_state(public: dict[str, str]) -> dict[str, object]:
    """Lee la configuración pública del mailer; no envía ningún correo."""
    global _mailer_cache
    anon = public["anon_key"]
    base = public["supabase_url"].rstrip("/")
    if not anon:
        return {
            "email_habilitado": False,
            "autoconfirm": None,
            "estado": "sin_anon_key",
        }
    now = time.time()
    with _mailer_lock:
        cached_at, cached = _mailer_cache
        if cached and now - cached_at < MAILER_CACHE_SECONDS:
            return dict(cached)
    try:
        response = httpx.get(
            f"{base}/auth/v1/settings",
            params={"apikey": anon},
            timeout=5,
        )
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        state: dict[str, object] = {
            "email_habilitado": None,
            "autoconfirm": None,
            "estado": "no_disponible",
        }
    else:
        external = payload.get("external") if isinstance(payload, dict) else {}
        email = bool((external or {}).get("email"))
        state = {
            "email_habilitado": email,
            "autoconfirm": bool(payload.get("mailer_autoconfirm"))
            if isinstance(payload, dict)
            else None,
            "estado": "configurado_sin_verificar" if email else "email_deshabilitado",
        }
    with _mailer_lock:
        _mailer_cache = (now, dict(state))
    return state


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


def _cycle_start(moment: dt.datetime | None = None) -> dt.datetime:
    """Inicio del ciclo de likesffx que contiene ``moment`` (13:00 BRT)."""
    current = moment or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=dt.timezone.utc)
    local = current.astimezone(BRT)
    start = local.replace(hour=CYCLE_RESET_HOUR, minute=0, second=0, microsecond=0)
    if local < start:
        start -= dt.timedelta(days=1)
    return start


def _cycle_start_epoch(moment: dt.datetime | None = None) -> int:
    return int(_cycle_start(moment).timestamp())


def _cycle_day(moment: dt.datetime | None = None) -> str:
    """Día del ciclo, con el mismo formato que usa ``Quota`` y ``DailyDedup``."""
    return _cycle_start(moment).astimezone(BRT).strftime("%Y-%m-%d")


def _seconds_to_cycle_reset(now: dt.datetime | None = None) -> int:
    current = now or dt.datetime.now(dt.timezone.utc)
    next_reset = _cycle_start(current) + dt.timedelta(days=1)
    return max(1, int((next_reset - current).total_seconds()))


_ERROR_MESSAGES: dict[str, str] = {
    "cuenta_ya_vinculada": "Esa cuenta ya está vinculada a tu perfil.",
    "cuenta_ya_en_pool": "Esa cuenta ya está en el pool.",
    "alias_ocupado": "Ese nombre de cuenta ya está en uso.",
    "vincula_tu_cuenta": "Primero vincula una cuenta de Garena.",
    "sin_cuentas_disponibles": "No hay cuentas disponibles para ese UID hoy.",
    "par_usado_hoy": "Esa cuenta ya dio like a ese UID hoy.",
    "tu_cuenta_no_puede_likearse": (
        "No puedes pedir likes para la misma cuenta que los envía."
    ),
    "pool_no_disponible": "El pool no está disponible en este momento.",
    "garena_like_no_disponible": (
        "Garena no está entregando likes ahora mismo. No se cobraron créditos; "
        "inténtalo más tarde o añade un código de respaldo."
    ),
    "creditos_insuficientes": "No tienes créditos suficientes para este pedido.",
    "nivel_bajo": "La cuenta no alcanza el nivel mínimo para dar likes.",
    "guest_rechazado": "Garena rechazó la cuenta de invitado.",
    "guest_invalido": "Los datos de la cuenta de invitado no son válidos.",
    "sso_rechazado": "Garena rechazó el enlace. Pudo caducar o ya usarse; genera uno nuevo.",
    "enlace_ya_usado": (
        "Garena ya consumió ese enlace (invalid_grant). Genera uno nuevo y "
        "pégalo una sola vez, sin recargar la página."
    ),
    "sso_missing": "El enlace no trae un código de Garena válido.",
    "sso_denied": (
        "Cancelaste el permiso en Garena. Vuelve a intentarlo y pulsa Aceptar "
        "para vincular la cuenta."
    ),
    "sso_error": "Garena devolvió un error al autorizar. Genera un enlace nuevo.",
    "sso_expired": "El enlace de Garena caducó. Genera uno nuevo.",
    "sso_consumed": "Ese enlace ya se usó. Genera uno nuevo.",
    "jwt_expired": "Ese JWT ya caducó. Consigue uno nuevo.",
    "jwt_invalido": "El texto no parece un JWT de Garena.",
    "jwt_incompleto": "El JWT no trae UID o región de juego.",
    "codigo_invalido": "El código del proveedor no es válido.",
    "eat_failed": "Garena no devolvió el token de juego. Reintenta.",
    "eat_expired": "Garena tardó demasiado en entregar el token. Reintenta.",
    "token_incomplete": (
        "Garena no devolvió open_id y access_token en el canje. Genera un enlace nuevo."
    ),
    "jwt_invalid": (
        "Garena emitió el JWT pero no confirmó el perfil. Genera un enlace nuevo."
    ),
    "scope_missing": "El enlace no trae permiso de juego. Genera uno nuevo.",
    "platform_mismatch": "Esta cuenta ya no inicia sesión con la plataforma vinculada.",
    "limitelike_no_valido": (
        "El motor no pudo validar la cuenta. Si ya la verificaste antes, "
        "pide revisión; no generes otro código."
    ),
    "major_login_version": "La versión del cliente cambió. Estamos actualizando.",
    "major_login_500": (
        "Garena confirmó la caída del login de juego (HTTP 5xx). No es tu "
        "cuenta: pega un JWT ya emitido o usa el respaldo LimiteLike."
    ),
    "sso_en_proceso": "Ese enlace se está procesando. Espera un momento.",
    "link_error": "No se pudo completar la vinculación.",
    "sso_invalido": "El enlace de Garena no es válido o ya se usó. Genera uno nuevo.",
    "sso_no_configurado": "La vinculación con Garena no está configurada.",
    "sso_sin_uid": "Garena no devolvió el UID de la cuenta.",
    "url_invalida": "Pega la URL final completa de Garena (debe incluir eat= o code=).",
    "alias_invalido": "El nombre de cuenta solo admite letras, números, guion y guion bajo.",
    "datos_invalidos": "Revisa los datos del formulario.",
    "email_deshabilitado": "El acceso por email está deshabilitado.",
    "google_no_habilitado": "Google no está habilitado en el proveedor.",
    "limite_ip": "Demasiados intentos desde esta conexión. Espera un momento.",
    "pedido_no_encontrado": "Ese pedido no existe o no pertenece a tu cuenta.",
    "preflight_limitado": (
        "Ya validamos esa cuenta hace un momento. Puedes continuar con la vinculación."
    ),
}


def _error(status_code: int, code: str, **extra: object) -> HTTPException:
    message = str(
        extra.pop("message", "")
        or _ERROR_MESSAGES.get(code, "No se pudo completar la solicitud.")
    )
    detail: dict[str, object] = {"error": code}
    if message:
        detail["message"] = message
    detail.update(extra)
    headers = None
    if status_code == 409:
        retry = _seconds_to_cycle_reset()
        detail["retry_after"] = retry
        headers = {"Retry-After": str(retry)}
    return HTTPException(status_code=status_code, detail=detail, headers=headers)


_LINK_HTTP = {
    "sso_no_configurado": 503,
    "nivel_bajo": 422,
    "cuenta_ya_en_pool": 409,
    "alias_ocupado": 409,
    "sso_missing": 422,
    "sso_denied": 400,
    "sso_error": 400,
    "sso_expired": 400,
    "sso_consumed": 400,
    "jwt_expired": 400,
    "jwt_invalido": 422,
    "jwt_incompleto": 422,
    "eat_failed": 502,
    "eat_expired": 400,
    "token_incomplete": 502,
    "jwt_invalid": 502,
    "scope_missing": 422,
    "platform_mismatch": 409,
    "limitelike_no_valido": 409,
    "major_login_version": 503,
    "major_login_500": 502,
    "sso_en_proceso": 409,
    "link_error": 502,
}


def _link_http(code: str) -> int:
    return _LINK_HTTP.get(code, 400)


def _raise_link(code: str, reason: str = "", **diagnostic: object) -> None:
    raise _error(
        _link_http(code),
        code,
        reason=reason[:200],
        **{key: value for key, value in diagnostic.items() if value is not None},
    )


def _settle_pool_order(order: dict) -> None:
    """Devuelve la parte no entregada de un pedido cobrado por adelantado.

    El redondeo es hacia arriba, igual que ``refunds.refund_partial``: la
    fracción que falta se devuelve completa. La referencia incluye el total
    objetivo para que un reintento no abone dos veces y para que una entrega
    posterior pueda ajustar solo la diferencia.
    """
    order_id = int(order.get("id") or 0)
    user_id = int(order.get("user_id") or 0)
    cost = int(order.get("cost_credits") or 0)
    objetivo = int(order.get("objetivo") or 0)
    entregados = int(order.get("entregados") or 0)
    if (
        order_id <= 0
        or user_id <= 0
        or cost <= 0
        or objetivo <= 0
        or entregados >= objetivo
    ):
        return
    refund = -(-cost * (objetivo - entregados) // objetivo)
    if refund <= 0:
        return
    already = credits.pool_refunded_total(user_id, order_id)
    amount = max(0, refund - already)
    if amount > 0:
        credits.refund_pool_order(
            user_id,
            amount=amount,
            reference=f"pool:{order_id}:refund:{refund}",
        )
    total = credits.pool_refunded_total(user_id, order_id)
    like_pool.set_refunded(order_id, min(cost, total))


def reconcile_pool_refunds() -> int:
    """Liquida al arrancar los pedidos parciales que quedaron sin abono."""
    return like_pool.settle_pending(_settle_pool_order)


def _already_seen(uid: str, cycle_start: int) -> bool:
    try:
        return (
            peek(
                _uid_bucket(uid),
                window_seconds=DAY_SECONDS,
                window_start=cycle_start,
            )
            > 0
        )
    except Exception:
        # Sin lectura del contador no se puede afirmar que sea duplicado; el
        # candado en proceso y el dedup del pipeline siguen protegiendo.
        logger.warning("No se pudo leer el contador público de UID %s", uid)
        return False


@router.post("/like/link")
def link_like(
    body: LinkIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
) -> dict:
    """Compatibilidad: vincula con email/contraseña del proveedor."""
    _guard_link(request)
    email = str(body.email or "").strip().lower()
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise _error(400, "email_invalido")
    public = likesffx_public_config()
    anon = public["anon_key"]
    if not anon:
        raise _error(503, "sin_anon_key")
    status, payload = _password_grant(
        email, body.password, anon, public["supabase_url"]
    )
    _raise_grant_error(status, "credencial_invalida")
    _save_session(auth, payload)
    return {"ok": True, "vinculado": True, "provider": SURFACE}


@router.post("/like/link/refresh")
def link_refresh(
    body: RefreshIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
) -> dict:
    """Canjea y guarda un refresh token del proveedor (Google, pegado o web)."""
    _guard_link(request)
    public = likesffx_public_config()
    anon = public["anon_key"]
    if not anon:
        raise _error(503, "sin_anon_key")
    token = _refresh_value(body.refresh_token)
    if len(token) < 8:
        raise _error(400, "refresh_invalido")
    status, payload = _auth_grant(
        "refresh_token",
        {"refresh_token": token},
        anon,
        public["supabase_url"],
    )
    _raise_grant_error(status, "refresh_invalido")
    rotated = _save_session(auth, payload, token)
    return {
        "ok": True,
        "vinculado": True,
        "provider": SURFACE,
        "rotado": rotated,
    }


@router.post("/like/link/google")
def link_google(
    body: GoogleIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
) -> dict:
    """Canjea credenciales de Google por una sesión de likesffx.

    Orden de intentos: ``id_token`` + ``access_token``, ``id_token`` solo y
    ``access_token`` solo. El último evita el rechazo por audiencia cuando
    Supabase valida el access token contra la API de Google.
    """
    _guard_link(request)
    public = likesffx_public_config()
    anon = public["anon_key"]
    if not anon:
        raise _error(503, "sin_anon_key")

    id_token = str(body.id_token or "").strip()
    access_token = str(body.access_token or "").strip()
    if not id_token and not access_token:
        raise _error(400, "google_token_ausente")

    attempts: list[dict[str, str]] = []
    if id_token:
        if access_token:
            attempts.append(
                {
                    "provider": "google",
                    "id_token": id_token,
                    "access_token": access_token,
                }
            )
        attempts.append({"provider": "google", "id_token": id_token})
    if access_token:
        attempts.append({"provider": "google", "access_token": access_token})

    last_status = 0
    for payload in attempts:
        status, session = _auth_grant(
            "id_token", payload, anon, public["supabase_url"]
        )
        if 200 <= status < 300:
            _save_session(auth, session)
            return {"ok": True, "vinculado": True, "provider": SURFACE}
        last_status = status
    _raise_grant_error(last_status, "google_no_habilitado")


@router.get("/like/status")
def like_status(auth: Auth = Depends(auth_required)) -> dict:
    creds = _user_creds()
    state = creds.status(auth.user.id, SURFACE)
    policy = _fallback_policy()
    public = likesffx_public_config()
    google_state = _google_redirect_state(public)
    mailer_state = _mailer_state(public)
    anon = public["anon_key"]
    authorize_url = ""
    if anon:
        authorize_url = (
            f"{public['supabase_url'].rstrip('/')}/auth/v1/authorize"
            f"?provider=google&apikey={quote(anon, safe='')}"
        )
    return {
        "vinculado": state == "activo",
        "estado": state,
        "relink_requerido": state == STATUS_RELINK,
        "fallback": policy,
        "fallback_operador": policy == "operador",
        "fallback_implementado": policy != "cola",
        "google": {
            "redirigible": google_state.get("redirigible"),
            "motivo": google_state.get("motivo", ""),
            "authorize_url": authorize_url,
        },
        "mailer": mailer_state,
    }


def _account_rows(creds: UserCreds, user_id: str | int) -> list[dict]:
    """Todas las cuentas Garena del usuario, incluidas las que requieren relink."""
    method = getattr(creds, "list_user_accounts_with_status", None)
    if callable(method):
        return method(user_id, "garena")
    return [
        {**item, "status": "activo", "failures": 0, "last_error": ""}
        for item in creds.list_user_accounts(user_id, "garena")
    ]


def _callback_account_id(callback: str) -> str:
    try:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(callback).query)
    except ValueError:
        return ""
    return str((query.get("account_id") or [""])[0]).strip()


def _reuse_linked_session(
    creds: UserCreds, auth: Auth, uid: str, alias: str = ""
) -> dict | None:
    """Si la cuenta ya tiene un JWT vivo, no se vuelve a hacer MajorLogin."""
    target = str(uid or "").strip()
    if not target:
        return None
    owner = creds.find_account_by_uid("garena", target)
    if owner is None:
        return None
    if owner["user_id"] != str(auth.user.id):
        raise _error(409, "cuenta_ya_en_pool", alias=owner["alias"])
    raw = creds.get(auth.user.id, "garena", owner["alias"])
    if not raw or owner.get("nivel") is None:
        return None
    try:
        session = garena_link.GarenaSession.from_store(raw)
    except (ValueError, TypeError):
        return None
    if not garena_link.session_is_fresh(session):
        return None
    return {
        "ok": True,
        "vinculado": True,
        "uid": session.uid,
        "region": session.region,
        "platform": session.platform,
        "alias": alias or owner["alias"],
        "nivel": owner.get("nivel"),
        "already": True,
    }


def _clean_alias(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", str(value or "").strip())[:64]


def _allowed_sso_redirect(value: str, request: Request) -> bool:
    if value == garena_link.DEFAULT_REDIRECT:
        return True
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "https" or parsed.path.rstrip("/") != "/sso/done":
        return False
    hosts = {request.url.hostname}
    configured = urllib.parse.urlsplit(settings.google_redirect_base)
    if configured.hostname:
        hosts.add(configured.hostname)
    return parsed.hostname in hosts


_preflight_seen: dict[str, int] = {}
_preflight_lock = threading.Lock()
_PREFLIGHT_WINDOW = 30


def _preflight_allowed(key: str) -> bool:
    now = int(time.time())
    with _preflight_lock:
        last = int(_preflight_seen.get(key) or 0)
        if now - last < _PREFLIGHT_WINDOW:
            return False
        _preflight_seen[key] = now
        return True


@router.post("/like/link/preflight")
def link_preflight(
    body: SsoIn,
    request: Request,
    auth: Auth = Depends(auth_required),
) -> dict:
    """Valida identidad y plataforma sin hacer MajorLogin ni guardar nada."""
    raw = str(body.url or "").strip()
    eat = garena_link._extract_eat(raw)
    if not eat:
        identity = garena_link.callback_identity(raw)
        if identity.startswith(("code:", "facebook:")):
            # El flujo pagostore devuelve un ``code``, no un EAT. El preflight
            # no puede canjearlo sin gastarlo; la validación real la hace
            # /link/sso y devuelve el error concreto.
            return {"verdict": "ok", "detail": "code_pending", "uid": "", "account_id": ""}
        return {"verdict": "parse_failed", "detail": "eat_ausente"}
    try:
        token = garena_link._support_token(eat)
        inspect = garena_link._inspect_token(token["access_token"])
    except Exception as exc:  # noqa: BLE001 — el veredicto es un dato, no un 500
        return {"verdict": "inspect_failed", "detail": type(exc).__name__}
    uid = str(inspect.get("uid") or "").strip()
    account_id = str(token.get("account_id") or "").strip()
    if not uid or not account_id:
        return {"verdict": "parse_failed", "detail": "identidad_incompleta"}
    key = f"{auth.user.id}:{account_id}"
    if not _preflight_allowed(key):
        raise _error(429, "preflight_limitado", espera=_PREFLIGHT_WINDOW)
    creds = _user_creds()
    owner = creds.find_account_by_uid("garena", uid)
    if owner is not None and owner["user_id"] != str(auth.user.id):
        return {"verdict": "cuenta_ya_en_pool", "uid": uid, "account_id": account_id}
    result = {
        "verdict": "ok",
        "uid": uid,
        "account_id": account_id,
        "region": str(token.get("region") or "").upper(),
        "platform": str(inspect.get("platform") or ""),
        "main_active_platform": str(inspect.get("main_active_platform") or ""),
        "scope": inspect.get("scope") or [],
        "major_login": "not_attempted",
    }
    if (
        inspect.get("main_active_platform")
        and inspect.get("platform")
        and str(inspect["main_active_platform"]) != str(inspect["platform"])
    ):
        # Es una advertencia, no un bloqueo: la misma cuenta puede tener otra
        # plataforma principal y aun así entrar por Facebook/Google.
        result["platform_warning"] = "plataforma_principal_distinta"
    return result


@router.post("/like/link/sso")
def link_sso(
    body: SsoIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
) -> dict:
    _guard_link(request)
    callback = str(body.url or "").strip()
    if len(callback) < 10:
        raise _error(422, "url_invalida")
    alias = _clean_alias(body.alias)
    if body.alias and not alias:
        raise _error(422, "alias_invalido")
    redirect = str(body.redirect or "").strip()
    if redirect and not _allowed_sso_redirect(redirect, request):
        raise _error(422, "redirect_invalido")

    creds = _user_creds()
    reused = _reuse_linked_session(
        creds, auth, _callback_account_id(callback), alias
    )
    if reused is not None:
        return reused

    identity = garena_link.callback_identity(callback)
    if not identity:
        if "invalid_grant" in callback:
            raise _error(400, "sso_consumed", reason="invalid_grant")
        raise _error(422, "sso_missing")

    sso_attempts.init()
    code_hash = sso_attempts.digest(identity)

    def _row_diag(row: dict) -> dict:
        keys = (
            "region_used",
            "eat_ttl",
            "eat_age",
            "scope",
            "platform",
            "main_active_platform",
            "major_status",
            "major_len",
            "major_hex",
        )
        return {key: row.get(key) for key in keys if row.get(key) is not None}

    def _finish(result: dict, **fields: object) -> dict:
        sso_attempts.update(
            code_hash,
            state=sso_attempts.STATE_LINKED,
            result=result,
            **fields,
        )
        return result

    def _fail(code: str, reason: str = "", **diagnostic: object) -> None:
        sso_attempts.update(
            code_hash,
            state=sso_attempts.STATE_FAILED,
            error_code=code,
            **diagnostic,
        )
        _raise_link(code, reason, **diagnostic)

    claimed, row = sso_attempts.claim(code_hash)
    if not claimed and row is not None:
        state = str(row.get("state") or "")
        if state == sso_attempts.STATE_LINKED and isinstance(row.get("result"), dict):
            return {**row["result"], "replay": True}
        if state == sso_attempts.STATE_FAILED:
            code = str(row.get("error_code") or "link_error")
            if code == "sso_expired":
                code = "sso_consumed"
            _raise_link(code, "reintento", **_row_diag(row))
        row = sso_attempts.wait(code_hash)
        if row is not None and row.get("state") == sso_attempts.STATE_LINKED:
            result = row.get("result")
            if isinstance(result, dict):
                return {**result, "replay": True}
        if row is not None and row.get("state") == sso_attempts.STATE_FAILED:
            code = str(row.get("error_code") or "link_error")
            if code == "sso_expired":
                code = "sso_consumed"
            _raise_link(code, "reintento", **_row_diag(row))
        raise _error(409, "sso_en_proceso")

    creds = _user_creds()
    existing = _account_rows(creds, auth.user.id)
    default_region = next(
        (str(item.get("region") or "") for item in existing if item.get("region")),
        "",
    )

    def _saved_region(open_id: str) -> str:
        return creds.find_region_by_open_id("garena", open_id)

    def _uid_region(uid: str) -> str:
        found = creds.find_account_by_uid("garena", uid)
        return str(found.get("region") or "") if found else ""

    try:
        session = garena_link.link_from_callback(
            callback,
            default_region=default_region,
            region_lookup=_saved_region,
            uid_region_lookup=_uid_region,
            redirect_override=redirect or None,
            client_ip=_client_ip(request),
        )
    except garena_link.GarenaLinkConfigError as exc:
        _fail("sso_no_configurado", str(exc))
    except garena_link.LinkFailure as exc:
        logger.warning("SSO link failed stage=%s: %s", exc.code, str(exc)[:200])
        _fail(exc.code, str(exc), **exc.diagnostic)
    except garena_link.GarenaLinkRejected as exc:
        logger.warning("SSO link rejected: %s", str(exc)[:120])
        if "invalid_grant" in str(exc):
            _fail("sso_expired", "invalid_grant")
        _fail(getattr(exc, "code", "link_error"), str(exc))
    except garena_link.GarenaLinkError as exc:
        logger.warning("SSO link error: %s", str(exc)[:120])
        _fail(getattr(exc, "code", "link_error"), str(exc))
    except Exception as exc:
        logger.exception("SSO link unexpected")
        _fail("link_error", str(exc)[:120])
    if not session.uid:
        _fail("eat_failed", "sso_sin_uid")
    try:
        level, region = garena_link.verify_login_session(session)
    except garena_link.GarenaLinkRejected:
        _fail("jwt_invalid", "perfil_no_verificado")
    except garena_link.GarenaLinkError as exc:
        _fail("jwt_invalid", str(exc)[:80])
    if level is not None and level < like_pool.min_level():
        _fail(
            "nivel_bajo",
            "nivel_insuficiente",
            nivel=level,
            minimo=like_pool.min_level(),
        )
    owner = creds.find_account_by_uid("garena", session.uid)
    if owner is not None and owner["user_id"] != str(auth.user.id):
        _fail("cuenta_ya_en_pool", "cuenta_ajena", alias=owner["alias"])
    same_uid = next((item for item in existing if item["uid"] == session.uid), None)
    if (
        same_uid is not None
        and same_uid.get("status", "activo") == "activo"
        and same_uid.get("state", "active") == "active"
        and same_uid.get("nivel") is not None
        and int(same_uid.get("jwt_exp") or 0) - int(time.time()) > 600
    ):
        return _finish(
            {
                "ok": True,
                "vinculado": True,
                "uid": session.uid,
                "region": region or session.region,
                "platform": session.platform,
                "alias": same_uid["alias"],
                "already": True,
            },
            open_id=session.open_id,
            region_used=region or session.region,
        )
    if same_uid is not None and not alias:
        alias = same_uid["alias"]
    if not alias:
        alias = session.uid
    claims = garena_link.jwt_claims(session.jwt)
    # ``alias`` es una etiqueta de esta cuenta, no una identidad global.
    # Si el usuario revincula sobre una etiqueta existente, el UPSERT de
    # ``creds.put`` reemplaza la credencial anterior.
    try:
        creds.put(
            auth.user.id,
            "garena",
            session.to_store(),
            alias=alias,
            uid=session.uid,
            nivel=level,
            region=region or session.region,
            external_uid=str(claims.get("external_uid") or ""),
            lock_region=str(claims.get("lock_region") or region or session.region or ""),
            jwt_exp=int(claims.get("exp") or 0) or None,
        )
    except UserCredsError as exc:
        if str(exc) == "cuenta_ya_en_pool":
            _fail("cuenta_ya_en_pool", "cuenta_ajena", alias=alias)
        raise
    if same_uid is not None and same_uid["alias"] != alias:
        creds.delete(auth.user.id, "garena", alias=same_uid["alias"])
    return _finish(
        {
            "ok": True,
            "vinculado": True,
            "uid": session.uid,
            "region": region or session.region,
            "platform": session.platform,
            "alias": alias,
            "nivel": level,
        },
        open_id=session.open_id,
        region_used=region or session.region,
    )


@router.post("/like/link/dump")
def link_dump(
    body: SsoIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
) -> dict:
    """Construye el MajorLogin exacto y no lo envía; sólo para diagnóstico."""
    _guard_link(request)
    callback = str(body.url or "").strip()
    if len(callback) < 10:
        raise _error(422, "url_invalida")
    try:
        dump = garena_link.dump_from_callback(
            callback, redirect_override=str(body.redirect or "").strip()
        )
    except garena_link.LinkFailure as exc:
        _raise_link(exc.code, str(exc), **exc.diagnostic)
    except garena_link.GarenaLinkRejected as exc:
        if "invalid_grant" in str(exc):
            _raise_link("sso_expired", "invalid_grant")
        _raise_link("sso_rechazado", str(exc))
    except garena_link.GarenaLinkError as exc:
        _raise_link(getattr(exc, "code", "link_error"), str(exc))
    return {"ok": True, **dump}


@router.get("/like/link/diag")
def link_diag(
    code: str = "",
    auth: Auth = Depends(auth_required),
) -> dict:
    """Diagnóstico de un intento SSO, sin tokens ni códigos."""
    identity = garena_link.callback_identity(code)
    if not identity:
        raise _error(404, "intento_no_encontrado")
    sso_attempts.init()
    row = sso_attempts.get(sso_attempts.digest(identity))
    if row is None:
        raise _error(404, "intento_no_encontrado")
    keys = (
        "state",
        "region_used",
        "error_code",
        "eat_ttl",
        "eat_age",
        "scope",
        "platform",
        "main_active_platform",
        "major_status",
        "major_len",
        "major_hex",
        "created_at",
        "updated_at",
    )
    return {"ok": True, **{key: row.get(key) for key in keys}}


@router.post("/like/link/guest")
def link_guest(
    body: GuestIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
) -> dict:
    _guard_link(request)
    alias = _clean_alias(body.alias)
    if body.alias and not alias:
        raise _error(422, "alias_invalido")
    creds = _user_creds()
    reused = _reuse_linked_session(creds, auth, body.uid, alias)
    if reused is not None:
        creds.set_password(auth.user.id, "garena", reused["alias"], body.password)
        return reused
    try:
        session = garena_link.link_guest(body.uid, body.password)
    except garena_link.GarenaLinkConfigError as exc:
        raise _error(503, "sso_no_configurado", reason=str(exc)[:80]) from exc
    except garena_link.GarenaLinkRejected as exc:
        logger.warning("Guest link rejected: %s", str(exc)[:80])
        raise _error(400, "guest_rechazado", reason=str(exc)[:80]) from exc
    except garena_link.GarenaLinkError as exc:
        logger.warning("Guest link error: %s", str(exc)[:80])
        raise _error(400, "guest_invalido", reason=str(exc)[:80]) from exc
    if not session.uid:
        raise _error(502, "guest_sin_uid")
    try:
        level, region = garena_link.verify_session(session)
    except garena_link.GarenaLinkRejected as exc:
        raise _error(400, "jwt_invalid", reason=str(exc)[:80]) from exc
    except garena_link.GarenaLinkError as exc:
        raise _error(502, "jwt_invalid", reason=str(exc)[:80]) from exc
    if level is not None and level < like_pool.min_level():
        raise _error(422, "nivel_bajo", nivel=level, minimo=like_pool.min_level())
    creds = _user_creds()
    owner = creds.find_account_by_uid("garena", session.uid)
    if owner is not None and owner["user_id"] != str(auth.user.id):
        raise _error(409, "cuenta_ya_en_pool", alias=owner["alias"])
    existing = _account_rows(creds, auth.user.id)
    same_uid = next((item for item in existing if item["uid"] == session.uid), None)
    if same_uid is not None and not alias:
        alias = same_uid["alias"]
    if not alias:
        alias = f"invitado-{session.uid}"
    if same_uid is not None and same_uid.get("status", "activo") == "activo" and same_uid["alias"] != alias:
        raise _error(409, "cuenta_ya_vinculada", alias=same_uid["alias"])
    same_alias = next((item for item in existing if item["alias"] == alias), None)
    if same_alias is not None and same_alias["uid"] != session.uid:
        raise _error(409, "alias_ocupado", alias=alias)
    claims = garena_link.jwt_claims(session.jwt)
    try:
        creds.put(
            auth.user.id,
            "garena",
            session.to_store(),
            alias=alias,
            uid=session.uid,
            nivel=level,
            region=region or session.region,
            external_uid=str(claims.get("external_uid") or ""),
            lock_region=str(claims.get("lock_region") or region or session.region or ""),
            jwt_exp=int(claims.get("exp") or 0) or None,
            password=body.password,
        )
    except UserCredsError as exc:
        if str(exc) == "cuenta_ya_en_pool":
            raise _error(409, "cuenta_ya_en_pool", alias=alias) from exc
        raise
    if same_uid is not None and same_uid["alias"] != alias:
        creds.delete(auth.user.id, "garena", alias=same_uid["alias"])
    return {
        "ok": True,
        "vinculado": True,
        "uid": session.uid,
        "region": region or session.region,
        "platform": "guest",
        "alias": alias,
        "nivel": level,
    }


@router.post("/like/link/jwt")
def link_jwt(
    body: JwtIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
) -> dict:
    """Importa un JWT de juego ya emitido, sin tocar MajorLogin.

    Sirve para recuperar una cuenta mientras Garena tenga roto el login, o para
    traer un JWT capturado de otro panel. Se valida contra el perfil antes de
    guardarlo; un JWT vencido o de otra cuenta no entra al pool.
    """
    _guard_link(request)
    raw = str(body.jwt or "").strip()
    if raw.count(".") != 2:
        raise _error(422, "jwt_invalido")
    claims = garena_link.jwt_claims(raw)
    exp = int(claims.get("exp") or 0)
    if exp <= int(time.time()):
        raise _error(400, "jwt_expired")
    uid = str(claims.get("external_uid") or claims.get("uid") or "").strip()
    region = str(claims.get("lock_region") or claims.get("region") or "").upper()
    if not uid or not region:
        raise _error(422, "jwt_incompleto")
    alias = _clean_alias(body.alias)
    if body.alias and not alias:
        raise _error(422, "alias_invalido")
    platform = str(claims.get("platform") or claims.get("platform_type") or "1")
    session = garena_link.GarenaSession(
        access_token="",
        refresh_token="",
        open_id="",
        uid=uid,
        platform=platform,
        jwt=raw,
        server_url="",
        region=region,
        platform_type=platform,
    )
    try:
        level, verified_region = garena_link.verify_session(session)
    except garena_link.GarenaLinkRejected as exc:
        raise _error(400, "jwt_invalid", reason=str(exc)[:80]) from exc
    except garena_link.GarenaLinkError as exc:
        raise _error(502, "jwt_invalid", reason=str(exc)[:80]) from exc
    if level is not None and level < like_pool.min_level():
        raise _error(422, "nivel_bajo", nivel=level, minimo=like_pool.min_level())
    creds = _user_creds()
    owner = creds.find_account_by_uid("garena", uid)
    if owner is not None and owner["user_id"] != str(auth.user.id):
        raise _error(409, "cuenta_ya_en_pool", alias=owner["alias"])
    existing = _account_rows(creds, auth.user.id)
    same_uid = next((item for item in existing if item["uid"] == uid), None)
    if same_uid is not None and not alias:
        alias = same_uid["alias"]
    if not alias:
        alias = f"jwt-{uid}"
    same_alias = next((item for item in existing if item["alias"] == alias), None)
    if same_alias is not None and same_alias["uid"] != uid:
        raise _error(409, "alias_ocupado", alias=alias)
    try:
        creds.put(
            auth.user.id,
            "garena",
            session.to_store(),
            alias=alias,
            uid=uid,
            nivel=level,
            region=verified_region or region,
            external_uid=uid,
            lock_region=verified_region or region,
            jwt_exp=exp,
        )
    except UserCredsError as exc:
        if str(exc) == "cuenta_ya_en_pool":
            raise _error(409, "cuenta_ya_en_pool", alias=alias) from exc
        raise
    if same_uid is not None and same_uid["alias"] != alias:
        creds.delete(auth.user.id, "garena", alias=same_uid["alias"])
    return {
        "ok": True,
        "vinculado": True,
        "uid": uid,
        "region": verified_region or region,
        "platform": platform,
        "alias": alias,
        "nivel": level,
        "exp": exp,
    }


@router.get("/like/pool/status")
def pool_status(
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    creds = _user_creds()
    try:
        stats = like_pool.capacity(creds)
    except Exception as exc:
        raise _error(503, "pool_no_disponible", reason=type(exc).__name__) from exc
    sessions = like_pool.user_sessions(creds, auth.user.id)
    first = sessions[0] if sessions else None
    now = int(time.time())
    accounts = []
    for item in _account_rows(creds, auth.user.id):
        expired = bool(item.get("jwt_exp") and int(item["jwt_exp"]) <= now)
        status = "needs_relink" if expired and item["status"] == "activo" else item["status"]
        accounts.append(
            {
                "alias": item["alias"],
                "uid": item["uid"],
                "nivel": item["nivel"],
                "region": item["region"],
                "status": status,
                "state": "stale" if expired and item["status"] == "activo" else item.get("state", "active"),
                "retry_at": item.get("retry_at"),
                "external_uid": item.get("external_uid", ""),
                "lock_region": item.get("lock_region", ""),
                "jwt_exp": item.get("jwt_exp"),
                "failures": item.get("failures", 0),
                "last_error": "jwt_expired" if expired else item.get("last_error", ""),
            }
        )
    notifications_mod.notify_account_alerts(session, auth.user.id, accounts)
    bound = next((item for item in accounts if item["status"] == "activo"), None)
    active_user = sum(1 for item in accounts if item["status"] == "activo")
    relink_user = sum(1 for item in accounts if item["status"] != "activo")
    return {
        "vinculado": bool(active_user) or like_pool.provider_ready(),
        "uid": first.uid if first else (bound["uid"] if bound else ""),
        "region": first.region if first else (bound["region"] if bound else ""),
        "cuentas_usuario": len(accounts),
        "cuentas_usuario_activas": active_user,
        "cuentas_usuario_relink": relink_user,
        "aliases": [session.alias for session in sessions],
        "accounts": accounts,
        "cost": max(0, int(settings.send_cost_credits)),
        "balance": int(auth.user.credits_balance or 0),
        "provider": like_pool.primary_source(),
        "provider_ready": like_pool.provider_ready(),
        **stats,
    }


@router.delete("/like/pool/accounts/{alias}")
def delete_pool_account(
    alias: str,
    auth: Auth = Depends(csrf_required),
) -> dict:
    creds = _user_creds()
    creds.delete(auth.user.id, "garena", alias=alias)
    return {"ok": True, "alias": alias}


@router.post("/like/pool/provider-code")
def set_provider_code(
    body: ProviderCodeIn,
    auth: Auth = Depends(csrf_required),
) -> dict:
    """Carga el code de LimiteLike que se usará como respaldo de la cola."""
    try:
        provider_code.set_code(body.code)
    except ValueError as exc:
        raise _error(422, "codigo_invalido", reason=str(exc)) from exc
    return {"ok": True, "provider": "limitelike", "provider_ready": True}


@router.post("/like/pool/order")
def pool_order(
    body: PoolOrderIn,
    background: BackgroundTasks,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    creds = _user_creds()
    sessions = like_pool.user_sessions(creds, auth.user.id)
    fallback = like_pool.provider_ready()
    if not sessions and not fallback:
        raise _error(409, "vincula_tu_cuenta")
    available = like_pool.available_for_target(creds, body.uid)
    if available["auto_like"] and not available["disponibles"]:
        raise _error(400, "tu_cuenta_no_puede_likearse", uid=body.uid)
    if available["disponibles"] < 1:
        if fallback:
            available = {**available, "disponibles": 1}
        elif available["par_usado"]:
            raise _error(409, "par_usado_hoy", uid=body.uid)
        else:
            raise _error(
                409,
                "sin_cuentas_disponibles",
                sospechosas=available["sospechosas"],
                cap=available["cap"],
            )
    if sessions and not provider_code.get_code():
        route_ok, route_reason = like_pool.probe_like_route(creds, sessions=sessions)
        if not route_ok:
            raise _error(
                503,
                "garena_like_no_disponible",
                reason=route_reason,
            )
    objetivo = int(available["disponibles"])
    cost = max(0, int(settings.send_cost_credits))
    try:
        charged = credits.charge_pool_order(
            session,
            auth.user,
            cost=cost,
            reference=f"pool:{auth.user.id}:{body.uid}",
        )
    except credits.CreditError as exc:
        raise _error(exc.status_code, exc.code, message=exc.message) from exc
    try:
        order_id = like_pool.enqueue_order(
            auth.user.id,
            body.uid,
            objetivo,
            region=body.region,
            cost_credits=charged,
        )
        stats = like_pool.capacity(creds)
    except like_pool.LikePoolError as exc:
        if charged:
            credits.refund_pool_order(
                auth.user.id, amount=charged, reference=f"pool:{auth.user.id}:{body.uid}"
            )
        raise _error(400, str(exc.code)) from exc
    except Exception as exc:
        if charged:
            credits.refund_pool_order(
                auth.user.id, amount=charged, reference=f"pool:{auth.user.id}:{body.uid}"
            )
        raise _error(503, "pool_no_disponible", reason=type(exc).__name__) from exc
    background.add_task(like_pool.run_pool, creds=creds, on_settle=_settle_pool_order)
    return {
        "ok": True,
        "order_id": order_id,
        "estado": "cola",
        "objetivo": objetivo,
        "target_uid": body.uid,
        "region": str(body.region or "").upper(),
        "disponibles": available["disponibles"],
        "cost": charged,
        "balance": int(auth.user.credits_balance or 0),
        **stats,
    }


@router.get("/like/pool/orders/{order_id}")
def pool_order_status(
    order_id: int,
    auth: Auth = Depends(auth_required),
) -> dict:
    """Estado medido de un pedido del pool, solo para su dueño.

    ``likes_before`` y ``likes_after`` se rellenan cuando el worker mide el
    contador. Antes de eso quedan en ``null`` y la tarjeta no inventa cifras.
    """
    order = like_pool.order_status(order_id, user_id=auth.user.id)
    if order is None:
        raise _error(404, "pedido_no_encontrado")
    now = dt.datetime.now(dt.timezone.utc)
    next_reset = (now + dt.timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    cost = int(order["cost_credits"] or 0)
    objetivo = int(order["objetivo"])
    entregados = int(order["entregados"])
    refund = max(0, int(order.get("refunded_credits") or 0))
    return {
        "ok": True,
        "order_id": int(order["id"]),
        "estado": str(order["estado"]),
        "objetivo": objetivo,
        "entregados": entregados,
        "target_uid": str(order["target_uid"]),
        "region": str(order["region"] or ""),
        "cost": cost,
        "reembolsado": refund,
        "net_cost": max(0, cost - refund),
        "creado": int(order["creado"]),
        "likes_before": order["likes_before"],
        "likes_after": order["likes_after"],
        "remaining_seconds": max(1, int((next_reset - now).total_seconds())),
    }


@router.post("/like")
def public_like(
    body: LikeIn,
    request: Request,
    auth: Auth | None = Depends(optional_user),
) -> dict:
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

    cycle_start = _cycle_start_epoch()
    cycle_day = _cycle_day()
    if _already_seen(body.uid, cycle_start):
        raise _error(409, "duplicado_hoy", uid=body.uid)

    policy = _fallback_policy()
    user_id = int(auth.user.id) if auth is not None else None
    creds: UserCreds | None = None
    linked = False
    if user_id is not None:
        creds = _user_creds()
        state = creds.status(user_id, SURFACE)
        if state not in ("activo", "sin_cuenta"):
            raise _error(409, "relink_requerido", estado=state)
        linked = state == "activo"
        if not linked and policy == "denegar":
            raise _error(503, "sin_cuenta_vinculada")
    elif policy == "denegar":
        raise _error(401, "sin_sesion")
    if not linked and policy == "cola":
        raise _error(503, "cola_no_implementada")

    key = (body.uid, cycle_start)
    with _inflight_lock:
        if key in _inflight:
            raise _error(409, "duplicado_hoy", uid=body.uid)
        _inflight.add(key)

    refresh = ""
    credito = "operador"
    try:
        lock_ctx = (
            creds.lock(user_id, SURFACE)
            if linked and creds is not None and user_id is not None
            else nullcontext()
        )
        try:
            # El token se lee dentro del candado: dos envíos del mismo usuario
            # no pueden usar el refresh anterior después de que el primero rote.
            with lock_ctx:
                account = ""
                if linked and creds is not None and user_id is not None:
                    refresh = creds.get(user_id, SURFACE) or ""
                    if refresh:
                        account = f"user:{user_id}"
                    elif policy == "denegar":
                        raise _error(503, "sin_cuenta_vinculada")
                    elif policy == "cola":
                        raise _error(503, "cola_no_implementada")
                credito = "usuario" if refresh else "operador"
                registry_kwargs: dict[str, object] = {}
                if refresh and creds is not None and user_id is not None:
                    registry_kwargs = {
                        "likesffx_refresh": refresh,
                        "likesffx_account": account,
                        "likesffx_refresh_sink": (
                            lambda new_refresh, uid=user_id: creds.rotate(
                                uid, SURFACE, new_refresh
                            )
                        ),
                    }
                registry = TierRegistry.from_env(**registry_kwargs)
                entry = registry.get(SURFACE)
                if entry is None or entry.adapter is None:
                    missing = list(entry.missing) if entry is not None else ["registro"]
                    raise _error(
                        503,
                        "sin_adaptador",
                        surface=SURFACE,
                        missing=missing,
                        cuenta=credito,
                    )
                result = registry.route(
                    body.uid,
                    region,
                    mode="probing",
                    surface=SURFACE,
                    turnstile=body.turnstile_token,
                    quota_today=cycle_day,
                    dedup_day_fn=_cycle_day,
                )
        except HTTPException:
            raise
        except Exception as exc:  # credencial/DB rota no es un 500 mudo
            logger.warning("Registro wire no construible: %s", type(exc).__name__)
            raise _error(
                503, "config_incompleta", reason=type(exc).__name__, cuenta=credito
            )

        status = str(result.get("status") or "")
        code = str(result.get("error_code") or "")
        if refresh and creds is not None and user_id is not None:
            if status == "ok":
                creds.touch(user_id, SURFACE)
            elif "auth_401" in code:
                state = creds.fail(user_id, SURFACE, code)
                if state == STATUS_RELINK:
                    raise _error(409, "relink_requerido")
            else:
                creds.touch(user_id, SURFACE)

        if status == "ok":
            measured = result.get("measured")
            if not isinstance(measured, int) or measured <= 0:
                raise _error(502, "sin_delta", status=status, cuenta=credito)
            try:
                check_and_increment(
                    _uid_bucket(body.uid),
                    1,
                    window_seconds=DAY_SECONDS,
                    window_start=cycle_start,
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
                "cuenta": credito,
                "operation_id": str(result.get("operation_id") or ""),
            }

        if status == "duplicado":
            raise _error(409, "duplicado_hoy", uid=body.uid)
        if status in {"en_cola", "ventana_cerrada"}:
            raise _error(
                503,
                "ventana_cerrada",
                next_open=result.get("next_open"),
                cuenta=credito,
            )
        if status == "bloqueado_por_puerta":
            raise _error(
                503,
                str(result.get("error_code") or "bloqueado_por_puerta"),
                surface=SURFACE,
                cuenta=credito,
            )
        if status in {"sin_adaptador", "sin_adaptador_disponible"}:
            raise _error(503, "sin_adaptador", surface=SURFACE, cuenta=credito)

        raise _error(
            502, code or status or "error", status=status, cuenta=credito
        )
    finally:
        with _inflight_lock:
            _inflight.discard(key)


__all__ = [
    "router",
    "LikeIn",
    "LinkIn",
    "SsoIn",
    "PoolOrderIn",
    "GuestIn",
    "RefreshIn",
    "GoogleIn",
    "SURFACE",
]
