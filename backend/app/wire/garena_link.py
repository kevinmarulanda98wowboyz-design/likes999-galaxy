"""Vinculación Garena: callback -> token -> JWT de juego.

Acepta tres formas de callback:

* ``https://discstore.kiosgamer.co.id/?eat=...&account_id=...``: el relay del
  login universal consume el code y deja un EAT; se canjea por access token.
* ``gop100067://auth/?code=...`` (o el JSON de ``format=json``): canje directo
  del code contra ``100067.connect.garena.com``.
* ``https://auth.garena.com/universal/oauth/facebook#access_token=...&state=...``:
  completa el intercambio de Facebook y usa el ``redirect_uri`` que viaja en
  ``state``.

El code/EAT es de un solo uso. Este módulo no lo registra ni lo persiste. La
sesión resultante se guarda cifrada por ``UserCreds``; aquí solo se devuelve.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import time
import urllib.parse
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
import httpx

from ..guests import garena, login, oauth, register, sso

APP_ID = "100067"
DEFAULT_REDIRECT = "gop100067://auth/"
#: El relay de Garena sí está registrado para el cliente 100067. Reenvía el
#: ``code`` al callback web de pagostore, que lo deja en la barra de
#: direcciones sin abrir Free Fire.
PAGOSTORE_SITE = "https://api-recompensas-br.pagostore.com/oauth/callback_redirect1/"
PAGOSTORE_REDIRECT = (
    "https://api.ff.garena.co.id/auth/auth/callback_n?site=" + PAGOSTORE_SITE
)
#: El callback de discountstore sí canjea el code por un EAT de juego.
DISCOUNTSTORE_SITE = (
    "https://api-discountstore.kiosgamer.gameid.garena.co.id"
    "/oauth/callback_redirect/"
)
FACEBOOK_EXCHANGE_URL = "https://auth.garena.com/oauth/token/facebook/exchange"
TOKEN_URL = "https://100067.connect.garena.com/oauth/token"
SUPPORT_CALLBACK_URL = "https://api-otrss.garena.com/support/callback/"
INSPECT_URL = "https://100067.connect.garena.com/oauth/token/inspect"
#: client_secret público del cliente Free Fire 100067. Se puede sobrescribir
#: con GARENA_CLIENT_SECRET; no es una credencial de usuario.
PUBLIC_CLIENT_SECRET = (
    "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
)
TIMEOUT = 8.0

logger = logging.getLogger("likes999.garena_link")


class GarenaLinkError(RuntimeError):
    code = "sso_invalido"


class GarenaLinkConfigError(GarenaLinkError):
    code = "sso_no_configurado"


class GarenaLinkRejected(GarenaLinkError):
    code = "sso_rechazado"


class LinkFailure(GarenaLinkRejected):
    """Fallo con una etapa concreta y diagnóstico sin secretos."""

    def __init__(self, code: str, message: str = "", **diagnostic):
        super().__init__(message or code)
        self.code = code
        self.diagnostic = diagnostic


@dataclass
class GarenaSession:
    access_token: str
    refresh_token: str
    open_id: str
    uid: str
    platform: str
    jwt: str
    server_url: str
    region: str
    platform_type: str
    open_id_type: str = "1"

    def to_store(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"))

    @classmethod
    def from_store(cls, raw: str) -> "GarenaSession":
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("sesion garena invalida")
        return cls(
            access_token=str(data.get("access_token") or ""),
            refresh_token=str(data.get("refresh_token") or ""),
            open_id=str(data.get("open_id") or ""),
            uid=str(data.get("uid") or ""),
            platform=str(data.get("platform") or ""),
            jwt=str(data.get("jwt") or ""),
            server_url=str(data.get("server_url") or ""),
            region=str(data.get("region") or "").upper(),
            platform_type=str(data.get("platform_type") or data.get("platform") or ""),
            open_id_type=str(data.get("open_id_type") or "1"),
        )


def _secret() -> str:
    return str(os.environ.get("GARENA_CLIENT_SECRET") or PUBLIC_CLIENT_SECRET).strip()


def _post_form(url: str, form: dict[str, str], headers: dict[str, str] | None = None) -> dict:
    try:
        response = httpx.post(
            url,
            data=form,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "likes999-sso/1",
                **(headers or {}),
            },
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise GarenaLinkError("proveedor_no_disponible") from exc
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    if response.status_code != 200:
        code = str(payload.get("error") or payload.get("msg") or "sso_rechazado")
        raise GarenaLinkRejected(code)
    return payload


def _facebook_code(raw: str) -> tuple[str, str]:
    parsed = urllib.parse.urlsplit(raw)
    fragment = urllib.parse.parse_qs(parsed.fragment)
    access_token = str((fragment.get("access_token") or [""])[0]).strip()
    state = str((fragment.get("state") or [""])[0]).strip()
    if not access_token or not state:
        raise GarenaLinkError("facebook_sin_token")
    _, _, encoded = state.partition("-")
    params = urllib.parse.parse_qs(encoded)
    redirect = str((params.get("redirect_uri") or [""])[0]).strip()
    client_id = str((params.get("client_id") or [APP_ID])[0]).strip()
    if not redirect:
        raise GarenaLinkError("facebook_sin_redirect")
    payload = _post_form(
        FACEBOOK_EXCHANGE_URL,
        {
            "redirect_uri": redirect,
            "response_type": "code",
            "facebook_access_token": access_token,
            "client_id": client_id,
            "format": "json",
            "id": str(int(time.time() * 1000)),
        },
        headers={
            "Origin": "https://auth.garena.com",
            "Referer": "https://auth.garena.com/universal/oauth/facebook",
        },
    )
    code = str(payload.get("code") or "").strip()
    if not code:
        raise GarenaLinkRejected(str(payload.get("error") or "facebook_sin_code"))
    return code, redirect


def _redirect_from(raw: str) -> str:
    if raw.startswith("{"):
        return DEFAULT_REDIRECT
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path or '/'}"
    return DEFAULT_REDIRECT


def _exchange_code(code: str, redirect: str) -> dict:
    return _post_form(
        TOKEN_URL,
        {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": APP_ID,
            "app_id": APP_ID,
            "client_secret": _secret(),
            "redirect_uri": redirect,
        },
        headers={"User-Agent": "GarenaMSDK/4.0.19P9(Android 13;en;US;)"},
    )



def _extract_eat(raw: str) -> str:
    """Devuelve el EAT de una URL de discstore o de un token pegado."""
    value = str(raw or "").strip()
    if value.startswith("{"):
        try:
            data = json.loads(value)
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict):
            eat = str(data.get("eat") or "").strip()
            if eat:
                return eat
    match = re.search(r"[?&]eat=([^&#\s]+)", value)
    if match:
        return urllib.parse.unquote(match.group(1)).strip()
    if re.fullmatch(r"[0-9a-fA-F]{128,}", value):
        return value
    return ""


def _support_token(eat: str) -> dict[str, str]:
    """Canjea el EAT por el access token real en el callback de Garena."""
    try:
        response = httpx.get(
            SUPPORT_CALLBACK_URL,
            params={"access_token": eat},
            headers={"User-Agent": "GarenaMSDK/4.0.19P9(Android 13;en;US;)"},
            timeout=TIMEOUT,
            follow_redirects=False,
        )
    except httpx.HTTPError as exc:
        raise LinkFailure("eat_failed", "proveedor_no_disponible") from exc
    if response.status_code not in (301, 302, 303, 307, 308):
        raise LinkFailure(
            "eat_failed", "eat_rechazado", major_status=response.status_code
        )
    location = response.headers.get("location") or ""
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    access = str((query.get("access_token") or [""])[0]).strip()
    account_id = str((query.get("account_id") or [""])[0]).strip()
    region = str((query.get("region") or [""])[0]).strip().upper()
    nickname = str((query.get("nickname") or [""])[0]).strip()
    if not access:
        raise LinkFailure("eat_failed", "eat_sin_token")
    if not account_id:
        raise LinkFailure("eat_failed", "eat_sin_cuenta")
    return {
        "access_token": access,
        "account_id": account_id,
        "region": region,
        "nickname": nickname,
    }


def _inspect_token(access: str) -> dict:
    try:
        response = httpx.get(
            INSPECT_URL,
            params={"token": access},
            headers={"Accept": "application/json"},
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise LinkFailure("eat_failed", "proveedor_no_disponible") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise LinkFailure("eat_failed", "inspect_invalido") from exc
    if response.status_code != 200 or not isinstance(payload, dict):
        raise LinkFailure(
            "eat_failed", "inspect_rechazado", major_status=response.status_code
        )
    return payload


def _device_id(open_id: str) -> str:
    """Identidad estable: un device nuevo por login dispara la protección."""
    return f"Google|{uuid.uuid5(uuid.NAMESPACE_URL, f'likes999:garena:{open_id}')}"


_OB56_CONFIG: dict[str, tuple[float, dict]] = {}


def _ob56_config(region: str) -> dict:
    """Firma y versión vigentes para la región.

    La firma del campo 107 rota y cambia según el host de versión. Usar la
    constante vieja produce HTTP 500 aunque el access token sea válido.
    """
    region = str(region or "US").upper()
    cached = _OB56_CONFIG.get(region)
    if cached and time.time() - cached[0] < 600:
        return cached[1]
    cfg = {
        "sign": login.OB56_SIGNS.get(region, login.OB56_SIGNS["US"]),
        "version": login.OB56_VERSION,
        "version_code": login.OB56_VERSION_CODE,
        "signs": [login.OB56_SIGNS.get(region, login.OB56_SIGNS["US"])],
        "host": login.ob56_host(region),
    }
    try:
        response = httpx.get(
            login.OB56_VERSION_URL,
            params={
                "version": login.OB56_VERSION,
                "lang": "es" if region in ("SAC", "BR") else "en",
                "device": "android",
                "channel": "android",
                "appstore": "googleplay",
                "region": region,
                "app_id": APP_ID,
            },
            headers={"Accept": "application/json"},
            timeout=4.0,
        )
        payload = response.json()
        if isinstance(payload, dict):
            sign = str(payload.get("vercfg_sign") or "").strip()
            version = str(payload.get("remote_version") or "").strip()
            # ver.php devuelve hosts de otros clientes (ppmainecoonghj);
            # MajorLogin de Free Fire vive en loginbp.ggblueshark.com.
            # ver.php devuelve firmas de regiones distintas de forma
            # intermitente; la constante local es la estable.
            logger.warning(
                "SSO vercfg region=%s remote_sign=%s local_sign=%s version=%s",
                region,
                sign or "-",
                cfg["sign"],
                version or "-",
            )
            if version:
                cfg["version"] = version
    except (httpx.HTTPError, ValueError):
        logger.warning("No se pudo leer vercfg para region=%s; usando firma local", region)
    _OB56_CONFIG[region] = (time.time(), cfg)
    return cfg


def _major_login(
    client: garena.GarenaClient,
    *,
    open_id: str,
    access: str,
    platform: str,
    open_id_type: str | None = None,
    region: str = "US",
    ob56_sign: str | None = None,
    ob56_signs: list[str] | None = None,
    ob56_version: str | None = None,
    ob56_version_code: str | None = None,
    ob56_host: str = "",
    client_ip: str = "",
    client_using: str | None = None,
):
    """MajorLogin clásico y, si Garena exige OB56, el payload completo."""
    device_id = _device_id(open_id)
    client_ip = client_ip or login.ob56_client_ip(region)
    classic_error: Exception | None = None
    for release in ("OB56", "OB55", "OB54"):
        for classic_type, classic_platform in ((platform, platform),):
            for marker in (False, True):
                try:
                    return client.major_login(
                        open_id=open_id,
                        login_token=access,
                        access_token=access,
                        open_id_type=classic_type,
                        platform_type=classic_platform,
                        device_id=device_id,
                        client_ip=client_ip,
                        ob56_version=release,
                        classic_marker=marker,
                    )
                except login.LoginTransientError as exc:
                    classic_error = exc
                    detail = str(exc)
                    retryable = (
                        "HTTP 500" in detail
                        or "BR_LOGIN_VERSION_NOT_ALLOW" in detail
                        or ("HTTP 400" in detail and "invalid request body" in detail)
                    )
                    if not retryable:
                        raise
    if classic_error is None:
        raise login.LoginTransientError("MajorLogin clásico sin respuesta")
    logger.warning(
        "MajorLogin clásico falló; reintentando OB56 region=%s sign=%s version=%s",
        region,
        ob56_sign or "local",
        ob56_version or login.OB56_VERSION,
    )
    exc = classic_error
    local_sign = login.OB56_SIGNS.get(region.upper(), login.OB56_SIGNS["US"])
    signs = ob56_signs or ([ob56_sign] if ob56_sign else [local_sign])
    if local_sign not in signs:
        signs.append(local_sign)
    versions = [
        (
            ob56_version or login.OB56_VERSION,
            ob56_version_code or login.OB56_VERSION_CODE,
        ),
        ("1.135.21", "2019121229"),
    ]
    seen: set[tuple[str, str]] = set()
    last = exc
    attempt = 0
    for version, code in versions:
        if (version, code) in seen:
            continue
        seen.add((version, code))
        for sign in signs[:2]:
            for _ in range(1):
                # Un device nuevo por intento: Garena rechaza combinaciones
                # repetidas con 500 y acepta otras del mismo payload.
                device = (
                    device_id if attempt == 0 else f"Google|{uuid.uuid4()}"
                )
                ips = [client_ip] if client_ip else []
                for candidate_ip in ("", login.ob56_client_ip(region, attempt)):
                    if candidate_ip not in ips:
                        ips.append(candidate_ip)
                for ip in ips:
                    try:
                        return client.major_login(
                            open_id=open_id,
                            login_token=access,
                            access_token=access,
                            open_id_type=open_id_type or platform,
                            platform_type=platform,
                            client_using=platform,
                            ob56=True,
                            region=region,
                            ob56_sign=sign,
                            ob56_version=version,
                            ob56_version_code=code,
                            ob56_host=ob56_host or None,
                            device_id=device,
                            client_ip=ip,
                        )
                    except login.LoginTransientError as variant_exc:
                        last = variant_exc
                        if "HTTP 500" not in str(variant_exc):
                            raise
                    finally:
                        attempt += 1
    raise last


def _login_with_token(
    *,
    access: str,
    open_id: str,
    platform: str,
    refresh_token: str = "",
    default_region: str = "",
    region_lookup: Callable[[str], str] | None = None,
    uid_region_lookup: Callable[[str], str] | None = None,
    client_ip: str = "",
) -> GarenaSession:
    """MajorLogin con la región real del token, probando las de Free Fire."""
    inspected: dict = {}
    try:
        inspected = _inspect_token(access)
    except LinkFailure:
        inspected = {}
    open_id = str(inspected.get("open_id") or open_id).strip()
    platform = str(inspected.get("platform") or platform or "1").strip()
    uid_hint = str(inspected.get("uid") or "").strip()
    saved_region = ""
    if region_lookup is not None:
        try:
            saved_region = region_lookup(open_id)
        except Exception:
            saved_region = ""
    if not saved_region and uid_region_lookup is not None and uid_hint:
        try:
            saved_region = uid_region_lookup(uid_hint)
        except Exception:
            saved_region = ""
    region = str(
        inspected.get("region")
        or inspected.get("lock_region")
        or inspected.get("country_code")
        or saved_region
        or default_region
        or "US"
    ).strip().upper() or "US"
    candidates = [region]
    if not saved_region:
        for candidate in ("NA", "SAC", "BR", "US"):
            if candidate not in candidates:
                candidates.append(candidate)
    session = None
    last_error: Exception | None = None
    inspect_type = str(
        inspected.get("login_type") or inspected.get("open_id_type") or ""
    ).strip()
    inspect_platform = str(
        inspected.get("login_platform") or inspected.get("platform") or platform
    ).strip()
    # El servidor cruza 5/23/57/88 con la plataforma del token. Mezclar un
    # open_id_type de invitado con un token de Facebook produce 500.
    pairs: list[tuple[str, str]] = [(platform, platform)]
    if inspect_type and (inspect_type, inspect_platform) not in pairs:
        pairs.append((inspect_type, inspect_platform))
    logger.warning(
        "SSO code link: region=%s saved=%r default=%r candidates=%s "
        "inspect=%s type=%s platform=%s",
        region,
        saved_region,
        default_region,
        ",".join(candidates),
        ",".join(sorted(inspected))[:120],
        inspect_type or "-",
        inspect_platform or "-",
    )
    for candidate in candidates:
        cfg = _ob56_config(candidate)
        for open_id_type, platform_type in pairs:
            logger.warning(
                "SSO code link try: region=%s type=%s platform=%s "
                "sign=%s version=%s",
                candidate,
                open_id_type,
                platform_type,
                cfg["sign"],
                cfg["version"],
            )
            try:
                session = _major_login(
                    garena.GarenaClient(timeout=5.0, retries=0),
                    open_id=open_id,
                    access=access,
                    platform=platform_type,
                    open_id_type=open_id_type,
                    region=candidate,
                    ob56_sign=cfg["sign"],
                    ob56_signs=cfg.get("signs"),
                    ob56_version=cfg["version"],
                    ob56_version_code=cfg.get("version_code"),
                    ob56_host=cfg.get("host", ""),
                    client_ip=client_ip,
                )
                region = candidate
                break
            except login.LoginConfigError:
                raise
            except login.LoginTransientError as exc:
                last_error = exc
                if not _retry_next_region(exc):
                    break
            except login.LoginError as exc:
                last_error = exc
                break
        if session is not None:
            break
    if session is None:
        detail = str(last_error or "login_fallido")
        status = getattr(last_error, "status", None)
        body = getattr(last_error, "body", b"") or b""
        code = (
            "major_login_version"
            if "SignError" in detail or "BR_LOGIN_VERSION_NOT_ALLOW" in detail
            else "major_login_5xx"
            if status == 500 or "HTTP 500" in detail
            else "region_exhausted"
        )
        logger.warning(
            "SSO code link failure code=%s status=%s len=%s hex=%s",
            code,
            status,
            len(body),
            bytes(body).hex()[:400],
        )
        raise LinkFailure(
            code,
            detail[:200],
            region_used=",".join(candidates),
            major_status=status,
            major_len=len(body),
            major_hex=bytes(body).hex(),
        )
    return GarenaSession(
        access_token=access,
        refresh_token=refresh_token,
        open_id=open_id,
        uid=str(session.account_id or uid_hint),
        platform=platform,
        jwt=str(session.token or ""),
        server_url=str(session.server_url or ""),
        region=str(session.lock_region or region).upper(),
        platform_type=platform,
    )


def _retry_next_region(exc: Exception) -> bool:
    """Un 5xx/503 puede ser de la región, no de la cuenta: probar la siguiente."""
    text = str(exc)
    status = getattr(exc, "status", None)
    return status in (500, 502, 503, 504) or any(
        f"HTTP {code}" in text for code in (500, 502, 503, 504)
    )


def _link_eat(
    eat: str,
    default_region: str = "",
    region_lookup: Callable[[str], str] | None = None,
    uid_region_lookup: Callable[[str], str] | None = None,
    client_ip: str = "",
) -> GarenaSession:
    token = _support_token(eat)
    access = token["access_token"]
    inspected = _inspect_token(access)
    logger.warning("SSO inspect keys=%s", ",".join(sorted(inspected))[:200])
    open_id = str(inspected.get("open_id") or "").strip()
    uid_hint = str(inspected.get("uid") or "").strip()
    platform = str(inspected.get("platform") or "3").strip()
    main_platform = str(inspected.get("main_active_platform") or "").strip()
    scope = str(inspected.get("scope") or "")
    try:
        created = int(inspected.get("create_time") or 0)
        expires = int(inspected.get("expiry_time") or 0)
    except (TypeError, ValueError):
        created = expires = 0
    if created > 10_000_000_000:
        created //= 1000
    if expires > 10_000_000_000:
        expires //= 1000
    ttl = expires - created if created and expires else 0
    age = int(time.time()) - created if created else 0
    logger.warning(
        "SSO eat ttl=%ss age=%ss scope=%s login_type=%s platform=%s main=%s",
        ttl,
        age,
        scope[:80],
        inspected.get("login_type"),
        platform,
        main_platform,
    )
    if not open_id:
        raise LinkFailure("eat_failed", "eat_sin_open_id")
    if ttl > 0 and age > ttl - 3:
        raise LinkFailure("eat_expired", "eat_caducado", eat_ttl=ttl, eat_age=age)
    if scope and not any(key in scope for key in ("payment", "send_request")):
        # El scope de perfil también aparece en el flujo de Facebook que sí
        # funciona; se registra, pero no bloquea MajorLogin.
        logger.warning("SSO scope solo perfil: %s", scope[:120])
    if main_platform and main_platform != platform:
        # La cuenta puede tener Google como plataforma principal y entrar por
        # Facebook; el UID sigue siendo el mismo. No bloqueamos: MajorLogin
        # decide con el par (open_id_type, platform) del token.
        logger.warning(
            "SSO plataforma principal distinta platform=%s main=%s",
            platform,
            main_platform,
        )
    saved_region = ""
    if region_lookup is not None:
        try:
            saved_region = region_lookup(open_id)
        except Exception:
            saved_region = ""
    if not saved_region and uid_region_lookup is not None and uid_hint:
        try:
            saved_region = uid_region_lookup(uid_hint)
        except Exception:
            saved_region = ""
    region = str(
        inspected.get("region")
        or inspected.get("lock_region")
        or inspected.get("country_code")
        or saved_region
        or default_region
        or token.get("region")
        or "US"
    ).strip().upper() or "US"
    candidates = [region]
    if not saved_region:
        # ``default_region`` puede ser de otra cuenta del mismo usuario; no
        # sirve para identificar la región de este open_id.
        for candidate in ("NA", "SAC", "BR", "US"):
            if candidate not in candidates:
                candidates.append(candidate)
    logger.warning(
        "SSO link: region=%s saved=%r default=%r candidates=%s",
        region,
        saved_region,
        default_region,
        ",".join(candidates),
    )
    session = None
    last_error: Exception | None = None
    for candidate in candidates:
        cfg = _ob56_config(candidate)
        logger.warning(
            "SSO link try: region=%s sign=%s version=%s",
            candidate,
            cfg["sign"],
            cfg["version"],
        )
        try:
            session = _major_login(
                garena.GarenaClient(timeout=5.0, retries=0),
                open_id=open_id,
                access=access,
                platform=platform,
                region=candidate,
                ob56_sign=cfg["sign"],
                ob56_signs=cfg.get("signs"),
                ob56_version=cfg["version"],
                ob56_version_code=cfg.get("version_code"),
                ob56_host=cfg.get("host", ""),
                client_ip=client_ip,
            )
            region = candidate
            break
        except login.LoginConfigError:
            raise
        except login.LoginTransientError as exc:
            last_error = exc
            if not _retry_next_region(exc):
                break
        except login.LoginError as exc:
            last_error = exc
            break
    if session is None:
        detail = str(last_error or "login_fallido")
        status = getattr(last_error, "status", None)
        body = getattr(last_error, "body", b"") or b""
        if "SignError" in detail or "BR_LOGIN_VERSION_NOT_ALLOW" in detail:
            code = "major_login_version"
        elif status == 500 or "HTTP 500" in detail:
            code = "major_login_5xx"
        else:
            code = "region_exhausted"
        logger.warning(
            "SSO link failure code=%s status=%s len=%s hex=%s",
            code,
            status,
            len(body),
            bytes(body).hex()[:400],
        )
        raise LinkFailure(
            code,
            detail[:200],
            region_used=",".join(candidates),
            major_status=status,
            major_len=len(body),
            major_hex=bytes(body).hex(),
        )
    return GarenaSession(
        access_token=access,
        refresh_token="",
        open_id=open_id,
        uid=str(session.account_id or token["account_id"]),
        platform=platform,
        jwt=str(session.token or ""),
        server_url=str(session.server_url or ""),
        region=str(session.lock_region or region).upper(),
        platform_type=platform,
    )


def _eat_from_code(code: str) -> str:
    """Pide a discountstore el EAT de juego para un code de pagostore."""
    try:
        response = httpx.get(
            DISCOUNTSTORE_SITE,
            params={"code": code, "app_id": APP_ID},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=TIMEOUT,
            follow_redirects=False,
        )
    except httpx.HTTPError:
        return ""
    eat = _extract_eat(response.headers.get("location") or "")
    if not eat and response.status_code == 200:
        eat = _extract_eat(response.text)
    logger.warning(
        "SSO discountstore status=%s eat=%s len=%s",
        response.status_code,
        bool(eat),
        len(response.content),
    )
    return eat


def _exchange_code_with_fallbacks(code: str, redirect: str) -> dict:
    """Prueba el redirect derivado y, si Garena lo ató a otro, los del relay."""
    candidates = [redirect]
    for candidate in (PAGOSTORE_REDIRECT, PAGOSTORE_SITE):
        if candidate not in candidates:
            candidates.append(candidate)
    tokens: dict = {}
    for candidate in candidates:
        tokens = _exchange_code(code, candidate)
        error = str(tokens.get("error") or "").strip()
        if not error:
            return tokens
        logger.warning(
            "SSO code exchange redirect=%s error=%s", candidate, error[:80]
        )
        if error != "invalid_grant":
            break
    return tokens


def callback_identity(raw: str) -> str:
    """Identidad estable del callback para deduplicar sin guardar el código."""
    value = str(raw or "").strip()
    if not value:
        return ""
    eat = _extract_eat(value)
    if eat:
        return f"eat:{eat}"
    parsed = urllib.parse.urlsplit(value)
    if parsed.hostname == "auth.garena.com" and "/oauth/facebook" in parsed.path:
        return f"facebook:{value}"
    try:
        return f"code:{sso.extract_code(value)}"
    except ValueError:
        return ""


def link_from_callback(
    raw: str,
    default_region: str = "",
    region_lookup: Callable[[str], str] | None = None,
    uid_region_lookup: Callable[[str], str] | None = None,
    redirect_override: str | None = None,
    client_ip: str = "",
) -> GarenaSession:
    """Canjea el callback pegado por el usuario y devuelve la sesión de juego."""
    value = str(raw or "").strip()
    if not value:
        raise LinkFailure("sso_missing", "callback_vacio")
    eat = _extract_eat(value)
    if eat:
        return _link_eat(
            eat,
            default_region=default_region,
            region_lookup=region_lookup,
            uid_region_lookup=uid_region_lookup,
            client_ip=client_ip,
        )
    parsed = urllib.parse.urlsplit(value)
    if parsed.hostname == "auth.garena.com" and "/oauth/facebook" in parsed.path:
        code, redirect = _facebook_code(value)
    else:
        try:
            code = sso.extract_code(value)
        except ValueError as exc:
            raise LinkFailure("sso_missing", "code_ausente") from exc
        if not value.startswith("gop100067://") and not value.startswith("{"):
            eat = _eat_from_code(code)
            if eat:
                return _link_eat(
                    eat,
                    default_region=default_region,
                    region_lookup=region_lookup,
                    uid_region_lookup=uid_region_lookup,
                    client_ip=client_ip,
                )
        # El login universal usa un redirect fijo; el code pegado no conserva
        # la query original, así que el canje repite el redirect configurado.
        is_url_callback = parsed.scheme in ("http", "https") and bool(parsed.netloc)
        if redirect_override and not is_url_callback:
            # Sólo el JSON o un code suelto necesitan el redirect guardado.
            redirect = redirect_override
        elif value.startswith("gop100067://"):
            redirect = _redirect_from(value)
        elif value.startswith("{"):
            # ``format=json`` no conserva la query original; el code pertenece
            # al redirect del cliente de juego.
            redirect = DEFAULT_REDIRECT
        elif os.environ.get("GARENA_SSO_REDIRECT"):
            redirect = sso.redirect_uri()
        elif parsed.hostname == "api-recompensas-br.pagostore.com":
            redirect = PAGOSTORE_REDIRECT
        elif is_url_callback:
            redirect = _redirect_from(value)
        else:
            # Un code suelto no conserva de qué callback vino; el flujo web
            # actual es el relay a pagostore.
            redirect = PAGOSTORE_REDIRECT
    tokens = _exchange_code_with_fallbacks(code, redirect)
    error = str(tokens.get("error") or "").strip()
    if error == "invalid_grant":
        raise LinkFailure("sso_expired", "invalid_grant")
    if error:
        raise LinkFailure("sso_missing", error[:80])
    access = str(tokens.get("access_token") or "").strip()
    open_id = str(tokens.get("open_id") or "").strip()
    if not access or not open_id:
        raise LinkFailure("eat_failed", "token_incompleto")
    return _login_with_token(
        access=access,
        open_id=open_id,
        platform=str(tokens.get("platform") or "1").strip(),
        refresh_token=str(tokens.get("refresh_token") or ""),
        default_region=default_region,
        region_lookup=region_lookup,
        uid_region_lookup=uid_region_lookup,
        client_ip=client_ip,
    )


LIMITELIKE_SITE = "https://limitelikefree.win"


def verify_limitelike(raw: str) -> dict | None:
    """Valida el code con el motor que sí entrega y devuelve UID/nivel/región."""
    value = str(raw or "").strip()
    try:
        code = sso.extract_code(value)
    except ValueError:
        return None
    if not code:
        return None
    try:
        response = httpx.post(
            f"{LIMITELIKE_SITE}/api/verificar",
            json={"code": code, "ref": "", "device": "api"},
            headers={
                "Content-Type": "application/json",
                "X-Requested-With": "LimiteLike",
            },
            timeout=25.0,
        )
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    if response.status_code != 200 or not isinstance(payload, dict):
        return None
    if not payload.get("ok") or not payload.get("elegible"):
        return None
    if not str(payload.get("uid") or "").strip():
        return None
    return payload


def profile_meta(session: GarenaSession) -> tuple[int | None, str]:
    """Lee nivel y región del propio perfil. Si falla, no bloquea el vínculo."""
    if not session.uid or not session.jwt or not session.region:
        return None, session.region
    client = garena.GarenaClient()
    if session.server_url:
        client.base_url = session.server_url
    try:
        response = client.read_profile(
            session.uid, session.region, access_token=session.jwt
        )
    except Exception:
        return None, session.region
    level = register.decode_level(response.raw)
    region = register.decode_region(response.raw)
    if region:
        session.region = region
    return level, session.region


def jwt_claims(jwt: str) -> dict:
    """Payload del JWS sin validar la firma."""
    try:
        payload = str(jwt or "").split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload))
        return data if isinstance(data, dict) else {}
    except (IndexError, ValueError, TypeError, json.JSONDecodeError):
        return {}


def jwt_expires_at(jwt: str) -> int:
    """``exp`` del JWS sin validar la firma; 0 si no se puede leer."""
    try:
        return int(jwt_claims(jwt).get("exp") or 0)
    except (TypeError, ValueError):
        return 0


def session_is_fresh(session: GarenaSession, margin: int = 600) -> bool:
    """No re-loguear mientras el JWT tenga margen de vida."""
    if not session.jwt:
        return False
    expires = jwt_expires_at(session.jwt)
    return not expires or expires - int(time.time()) > int(margin)


def refresh_access_token(session: GarenaSession) -> str:
    """Canjea el refresh_token por un access_token nuevo, sin tocar MajorLogin."""
    token = str(session.refresh_token or "").strip()
    if not token:
        return ""
    try:
        payload = _post_form(
            TOKEN_URL,
            {
                "grant_type": "refresh_token",
                "refresh_token": token,
                "client_id": APP_ID,
                "app_id": APP_ID,
                "client_secret": _secret(),
            },
            headers={"User-Agent": "GarenaMSDK/4.0.19P9(Android 13;en;US;)"},
        )
    except GarenaLinkError:
        return ""
    rotated = str(payload.get("refresh_token") or "").strip()
    if rotated:
        session.refresh_token = rotated
    return str(payload.get("access_token") or "").strip()


def verify_session(session: GarenaSession) -> tuple[int | None, str]:
    """Comprueba el JWT contra el perfil antes de darlo por vinculado."""
    if not session.uid or not session.jwt or not session.region:
        raise GarenaLinkRejected("jwt_invalid")
    client = garena.GarenaClient(timeout=5.0, retries=0)
    if session.server_url:
        client.base_url = session.server_url
    try:
        response = client.read_profile(
            session.uid, session.region, access_token=session.jwt
        )
    except Exception as exc:
        raise GarenaLinkRejected("jwt_invalid") from exc
    if response.status_code != 200:
        raise GarenaLinkRejected("jwt_invalid")
    region = register.decode_region(response.raw)
    if region:
        session.region = str(region).upper()
    return register.decode_level(response.raw), session.region


def link_guest(uid: str, password: str) -> GarenaSession:
    """Vincula un invitado con uid+password (sin Facebook/Google)."""
    value = str(uid or "").strip()
    secret = str(password or "")
    if not value.isdigit() or not secret:
        raise GarenaLinkError("guest_credenciales_invalidas")
    try:
        token = oauth.grant_token(uid=value, password=secret)
    except oauth.OAuthConfigError as exc:
        raise GarenaLinkConfigError(str(exc)) from exc
    except oauth.OAuthError as exc:
        raise GarenaLinkRejected(str(exc)) from exc
    try:
        session = _major_login(
            garena.GarenaClient(),
            open_id=token.open_id,
            access=token.access_token,
            platform="1",
            region="US",
        )
    except login.LoginConfigError as exc:
        raise GarenaLinkConfigError(str(exc)) from exc
    except login.LoginError as exc:
        raise GarenaLinkRejected(str(exc)) from exc
    linked = GarenaSession(
        access_token=token.access_token,
        refresh_token=token.refresh_token,
        open_id=token.open_id,
        uid=str(session.account_id or value),
        platform="1",
        jwt=str(session.token or ""),
        server_url=str(session.server_url or ""),
        region=str(session.lock_region or "").upper(),
        platform_type="1",
    )
    verify_session(linked)
    return linked


def refresh_session(session: GarenaSession) -> GarenaSession:
    """Renueva el access token, rehace MajorLogin y valida el JWT."""
    if session.refresh_token:
        renewed = refresh_access_token(session)
        if renewed:
            session.access_token = renewed
    if not session.access_token:
        raise GarenaLinkRejected("access_token_ausente")
    try:
        fresh = _major_login(
            garena.GarenaClient(),
            open_id=session.open_id,
            access=session.access_token,
            platform=session.platform_type or session.platform or "1",
            region=session.region or "US",
        )
    except login.LoginConfigError as exc:
        raise GarenaLinkConfigError(str(exc)) from exc
    except login.LoginError as exc:
        raise GarenaLinkRejected(str(exc)) from exc
    session.jwt = str(fresh.token or "")
    session.server_url = str(fresh.server_url or session.server_url)
    session.region = str(fresh.lock_region or session.region).upper()
    session.uid = str(fresh.account_id or session.uid)
    verify_session(session)
    return session


__all__ = [
    "APP_ID",
    "GarenaLinkConfigError",
    "GarenaLinkError",
    "GarenaLinkRejected",
    "GarenaSession",
    "link_from_callback",
    "link_guest",
    "profile_meta",
    "refresh_access_token",
    "session_is_fresh",
    "jwt_claims",
    "jwt_expires_at",
    "verify_session",
    "refresh_session",
]
