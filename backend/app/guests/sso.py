"""Garena SSO authorization-code helper.

The code is single-use and lives only in memory. This module never logs it and
never persists it. Endpoints are configurable; the defaults are the public SSO
hosts, not a promise that the flow is verified for every app.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Sequence

DEFAULT_APP_ID = "100067"
#: Garena exige ``platform`` en el login universal. Sin él responde
#: "invalid platform"; el flujo de Free Fire usa la plataforma 4 con todas las
#: opciones visibles. El relay de Garena devuelve el code a nuestro callback.
DEFAULT_AUTH_URL = "https://auth.garena.com/universal/oauth"
DEFAULT_TOKEN_URL = "https://100067.connect.garena.com/oauth/token"
DEFAULT_PLATFORM = "4"
#: Scopes del login universal de Free Fire. Sin ``payment``/``send_request``
#: Garena emite un token solo de perfil (``get_user_info``/``get_friends``) y
#: ``MajorLogin`` lo rechaza con 500. El valor es configurable para no atar el
#: flujo a una lista que Garena pueda cambiar.
DEFAULT_SCOPE = (
    "get_friends_info get_user_info get_friends payment send_request"
)
#: El relay de Garena solo acepta ``site`` de su lista blanca. Este callback
#: de Garena deja el code en la barra de direcciones para copiarlo.
DEFAULT_REDIRECT = (
    "https://api.ff.garena.co.id/auth/auth/callback_n"
    "?site=https://api-discountstore.kiosgamer.gameid.garena.co.id"
    "/oauth/callback_redirect/"
)
#: Rutas observadas en builds de Garena; se prueban en orden hasta que una
#: devuelva ``access_token``. No se promete que sigan vigentes.
AUTH_CANDIDATES = (
    DEFAULT_AUTH_URL,
    "https://sso.garena.com/api/oauth/authorize",
)
TOKEN_CANDIDATES = (
    DEFAULT_TOKEN_URL,
    "https://account.garena.com/api/oauth/token",
)
DEFAULT_NIVEL_MINIMO = 50

Transport = Callable[[str, bytes, dict[str, str]], tuple[int, bytes]]


class SsoError(Exception):
    """Base error for the SSO helper."""


class SsoConfigError(SsoError):
    """Missing or invalid environment configuration."""


class SsoExchangeError(SsoError):
    """The authorization code could not be exchanged."""


def _required(name: str) -> str:
    value = str(os.environ.get(name, "")).strip()
    if not value:
        raise SsoConfigError(f"falta {name}")
    return value


def _app_id(value: str | None) -> str:
    return str(value or os.environ.get("GARENA_SSO_APP_ID") or DEFAULT_APP_ID).strip()


def _redirect(value: str | None = None) -> str:
    configured = str(os.environ.get("GARENA_SSO_REDIRECT") or "").strip()
    if value:
        return str(value).strip()
    if configured:
        return configured
    return DEFAULT_REDIRECT


def redirect_uri(value: str | None = None) -> str:
    """Return the exact ``redirect_uri`` used in both auth and token exchange."""
    return _redirect(value)


def _urllib_transport(
    url: str, data: bytes, headers: dict[str, str], timeout: float = 20.0
) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("sso transport exige https")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
            return int(response.status), response.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), (exc.read() if exc.fp else b"")


def auth_url(
    state: str,
    *,
    app_id: str | None = None,
    redirect_uri: str | None = None,
    base_url: str | None = None,
    json_mode: bool = False,
) -> str:
    """Build the Garena authorization URL.

    ``state`` se acepta por compatibilidad, pero este flujo no lo envía: el
    login universal de Garena responde "unknown error" cuando lo recibe.
    ``json_mode`` añade ``format=json`` solo para clientes que lo necesiten.
    """
    app = _app_id(app_id)
    redirect = _redirect(redirect_uri)
    base = str(base_url or os.environ.get("GARENA_SSO_AUTH_URL") or DEFAULT_AUTH_URL).strip()
    params = {
        "platform": str(os.environ.get("GARENA_SSO_PLATFORM") or DEFAULT_PLATFORM),
        "all_platforms": "1",
        "client_id": app,
        "redirect_uri": redirect,
        "response_type": "code",
        "locale": "en-SG",
        "scope": str(os.environ.get("GARENA_SSO_SCOPE") or DEFAULT_SCOPE).strip(),
        # Garena ignora ``format=json`` en la entrada, pero ``display=touch``
        # evita que el layout de escritorio esconda el paso de copiar la URL.
        "display": "touch",
    }
    if json_mode:
        params["format"] = "json"
    # Garena separa los scopes con ``+``; con ``%20`` los ignora y emite un
    # token de perfil, que MajorLogin rechaza con 500.
    query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote_plus)
    return f"{base}{'&' if '?' in base else '?'}{query}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def choose_redirect(
    candidates: Sequence[tuple[str, str]], *, timeout: float = 3.0
) -> tuple[str, str]:
    """Devuelve el primer ``(redirect_uri, kind)`` que Garena no rechaza.

    El sondeo es de solo lectura y no consume ningún code. Si Garena responde
    con un error de redirect, se prueba el siguiente candidato.
    """
    opener = urllib.request.build_opener(_NoRedirect)
    for uri, kind in candidates:
        url = auth_url("", redirect_uri=uri, json_mode=(kind == "app"))
        request = urllib.request.Request(
            url, headers={"User-Agent": "GarenaMSDK/4.0.19P9(Android 13;en;US;)"}
        )
        try:
            with opener.open(request, timeout=timeout) as response:
                status = int(getattr(response, "status", 0) or 0)
                body = response.read(4096).decode("utf-8", "replace").lower()
        except urllib.error.HTTPError as exc:
            status = int(exc.code)
            body = (exc.read(4096) if exc.fp else b"").decode(
                "utf-8", "replace"
            ).lower()
        except (OSError, ValueError):
            continue
        if status in (301, 302, 303, 307, 308):
            return uri, kind
        if "invalid_redirect" not in body and "invalid redirect" not in body:
            return uri, kind
    return candidates[-1]


def extract_code(pegado: str) -> str:
    """Extract ``code`` from a URL, fragment, raw query or JSON body.

    Acepta ``?code=``, ``#code=``, ``code=`` y el JSON de ``format=json``. El
    code se devuelve decodificado y nunca se registra.
    """
    raw = str(pegado or "").strip()
    if not raw:
        raise ValueError("la URL no trae code=")

    if raw.startswith("{"):
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict):
            code = str(data.get("code") or "").strip()
            if code:
                return urllib.parse.unquote(code)

    parsed = urllib.parse.urlsplit(raw)
    parts = [parsed.query, parsed.fragment]
    if "?" not in raw and "#" not in raw:
        parts.append(raw)
    for part in parts:
        if not part:
            continue
        code = (urllib.parse.parse_qs(part).get("code") or [""])[0].strip()
        if code:
            return code

    match = re.search(r"[?&#]code=([^&#\s]+)", raw)
    if match:
        code = urllib.parse.unquote(match.group(1)).strip()
        if code:
            return code
    if re.fullmatch(r"[A-Za-z0-9._~-]{8,}", raw):
        return raw
    raise ValueError("la URL no trae code=")


def exchange(
    code: str,
    *,
    app_id: str | None = None,
    redirect_uri: str | None = None,
    client_secret: str | None = None,
    token_url: str | None = None,
    token_urls: Sequence[str] | None = None,
    transport: Transport = _urllib_transport,
) -> dict:
    """Exchange a one-use code. The caller must discard the code afterwards.

    Prueba ``token_url`` si se pasa; si no, ``GARENA_SSO_TOKEN_URL``; si no,
    ``token_urls`` o las rutas candidatas. Solo acepta una respuesta con
    ``access_token``. No incluye cuerpos ni el code en los errores.
    """
    value = str(code or "").strip()
    if not value:
        raise SsoExchangeError("code vacio")
    app = _app_id(app_id)
    redirect = _redirect(redirect_uri)
    secret = str(client_secret or _required("GARENA_CLIENT_SECRET")).strip()

    env_url = os.environ.get("GARENA_SSO_TOKEN_URL", "").strip()
    if token_url:
        candidates = (str(token_url).strip(),)
    elif env_url:
        candidates = (env_url,)
    elif token_urls:
        candidates = tuple(str(u).strip() for u in token_urls if str(u).strip())
    else:
        candidates = TOKEN_CANDIDATES

    form = urllib.parse.urlencode(
        {
            "app_id": app,
            "code": value,
            "client_secret": secret,
            "redirect_uri": redirect,
        }
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "User-Agent": "likes999-sso/1",
    }
    last_status: int | None = None
    for url in candidates:
        try:
            status, body = transport(url, form, headers)
        except Exception:
            last_status = None
            continue
        last_status = int(status)
        if not 200 <= last_status < 300:
            continue
        try:
            data = json.loads(body)
        except (TypeError, ValueError):
            continue
        if isinstance(data, dict) and str(data.get("access_token") or "").strip():
            # Solo nombres de campos: permite diagnosticar si el SSO trae
            # uid/open_id sin exponer tokens ni valores.
            data["_keys"] = sorted(data.keys())
            return data
    suffix = f" (ultimo HTTP {last_status})" if last_status is not None else ""
    raise SsoExchangeError(f"exchange fallo en {len(candidates)} rutas{suffix}")


def minimo_nivel() -> int:
    raw = str(os.environ.get("LIKES_NIVEL_MINIMO", DEFAULT_NIVEL_MINIMO)).strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return DEFAULT_NIVEL_MINIMO


def admisible(nivel: int, *, minimo: int | None = None) -> bool:
    """Level gate used by the caller. 50 is a policy default, not a proof."""
    try:
        value = int(nivel)
    except (TypeError, ValueError):
        return False
    return value >= (minimo if minimo is not None else minimo_nivel())


__all__ = [
    "AUTH_CANDIDATES",
    "TOKEN_CANDIDATES",
    "DEFAULT_APP_ID",
    "DEFAULT_REDIRECT",
    "redirect_uri",
    "DEFAULT_AUTH_URL",
    "DEFAULT_TOKEN_URL",
    "DEFAULT_NIVEL_MINIMO",
    "SsoError",
    "SsoConfigError",
    "SsoExchangeError",
    "admisible",
    "auth_url",
    "exchange",
    "extract_code",
    "minimo_nivel",
]
