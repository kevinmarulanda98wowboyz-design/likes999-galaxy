"""OAuth guest de Garena: alta y canje de token (GOP)."""

from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

CLIENT_ID = "100067"
USER_AGENT = "GarenaMSDK/4.0.19P9(A063 ;Android 13;en;IN;)"
REGISTER_JSON_URL = "https://100067.connect.garena.com/api/v2/oauth/guest:register"
REGISTER_FORM_URL = "https://ffmconnect.live.gop.garenanow.com/oauth/guest/register"
GRANT_URL = "https://ffmconnect.live.gop.garenanow.com/oauth/guest/token/grant"
GRANT_FALLBACK_URL = "https://auth.garena.com/oauth/guest/token/grant"
PASSWORD_CHARSET = "0123456789abcdefghijklmnopqrstuvwxyz!@#$%^&*()"
#: Sin secreto embebido: se exige ``GARENA_CLIENT_SECRET`` en el entorno.
DEFAULT_CLIENT_SECRET = ""

Transport = Callable[[str, bytes, dict[str, str]], tuple[int, bytes]]


class OAuthError(Exception):
    """Fallo del flujo OAuth de invitado."""


class OAuthConfigError(OAuthError):
    """Falta configuracion (client_secret)."""


@dataclass
class GuestToken:
    uid: str
    open_id: str
    access_token: str
    refresh_token: str = ""


def make_password() -> str:
    raw = "".join(secrets.choice(PASSWORD_CHARSET) for _ in range(64))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()


def sign(payload: str, client_secret: str) -> str:
    return hmac.new(
        client_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def urllib_transport(
    url: str, data: bytes, headers: dict[str, str], timeout: float = 25.0
) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("oauth transport exige https")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
            body = response.read()
            if "gzip" in response.headers.get("Content-Encoding", ""):
                body = gzip.decompress(body)
            return int(response.status), body
    except urllib.error.HTTPError as exc:
        return int(exc.code), (exc.read() if exc.fp else b"")


def _uid_from(body: bytes) -> str:
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return ""
    return str((data.get("data") or {}).get("uid") or data.get("uid") or "").strip()


def _secret(value: str | None) -> str:
    if value is not None:
        secret = value.strip()
        if not secret:
            raise OAuthConfigError("falta client_secret")
    else:
        secret = (
            os.environ.get("GARENA_CLIENT_SECRET") or DEFAULT_CLIENT_SECRET
        ).strip()
    if len(secret) != 64:
        raise OAuthConfigError(
            f"GARENA_CLIENT_SECRET debe tener 64 chars, tiene {len(secret)}"
        )
    return secret


def register_guest(
    *,
    client_secret: str | None = None,
    client_id: str = CLIENT_ID,
    password: str | None = None,
    transport: Transport = urllib_transport,
    user_agent: str = USER_AGENT,
) -> tuple[str, str]:
    """Alta de invitado OAuth. Devuelve ``(uid, password)``."""
    client_secret = _secret(client_secret)
    password = password or make_password()
    payload = json.dumps(
        {"app_id": int(client_id), "client_type": 2, "password": password, "source": 2},
        separators=(",", ":"),
    )
    status, body = transport(
        REGISTER_JSON_URL,
        payload.encode("utf-8"),
        {
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
            "User-Agent": user_agent,
            "Authorization": f"Signature {sign(payload, client_secret)}",
        },
    )
    uid = _uid_from(body)
    if status != 200 or not uid:
        form = urllib.parse.urlencode(
            {
                "password": password,
                "client_type": "2",
                "source": "2",
                "app_id": client_id,
            }
        )
        status, body = transport(
            REGISTER_FORM_URL,
            form.encode("utf-8"),
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
                "User-Agent": user_agent,
                "Authorization": f"Signature {sign(form, client_secret)}",
            },
        )
        uid = _uid_from(body)
    if status != 200 or not uid:
        raise OAuthError(f"guest:register HTTP {status}: {body[:120]!r}")
    return uid, password


def grant_token(
    *,
    uid: str,
    password: str,
    client_secret: str | None = None,
    client_id: str = CLIENT_ID,
    transport: Transport = urllib_transport,
    user_agent: str = USER_AGENT,
) -> GuestToken:
    """Canjea ``uid``/``password`` por un access_token GOP."""
    client_secret = _secret(client_secret)
    form = urllib.parse.urlencode(
        {
            "uid": str(uid),
            "password": password,
            "response_type": "token",
            "client_type": "2",
            "client_secret": client_secret,
            "client_id": client_id,
        }
    )
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": user_agent,
    }
    status = 0
    body = b""
    data: dict = {}
    for url in (GRANT_URL, GRANT_FALLBACK_URL):
        status, body = transport(url, form.encode("utf-8"), headers)
        try:
            data = json.loads(body)
        except (ValueError, TypeError):
            data = {}
        access_token = str(data.get("access_token") or "")
        open_id = str(data.get("open_id") or "")
        if status == 200 and access_token and open_id:
            break
    if status != 200 or not access_token or not open_id:
        detail = data.get("error") or data.get("msg") or body[:80]
        raise OAuthError(f"token:grant HTTP {status}: {detail}")
    return GuestToken(
        uid=str(uid),
        open_id=open_id,
        access_token=access_token,
        refresh_token=str(data.get("refresh_token") or ""),
    )
