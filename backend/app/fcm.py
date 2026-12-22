"""Entrega FCM HTTP v1 para la APK Android.

La notificación central se guarda siempre en ``app_notifications``. Este módulo
solo intenta entregarla a los tokens FCM registrados por la APK. Si no hay
cuenta de servicio configurada, queda apagado y la app conserva sus avisos
locales; nunca se simula una entrega.

No se usa ``firebase-admin``: la cuenta de servicio se firma con
``cryptography`` y el token OAuth se intercambia con ``httpx``, ambos ya
presentes en el backend.
"""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from .config import settings

logger = logging.getLogger(__name__)

_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
_DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"
_CHANNEL_ACTIVITY = "griid_activity_v2"
_CHANNEL_CHAT = "griid_chat_v2"
_token_lock = threading.Lock()
_token_cache: dict[str, Any] = {"value": "", "expires_at": 0.0}
_account_cache: dict[str, Any] = {"raw": "", "value": None}


def _decode_account(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if not text:
        return None
    if text.startswith("{"):
        return json.loads(text)
    path = Path(text).expanduser()
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        # Un JSON/base64 largo no es una ruta; en algunos sistemas Path.is_file()
        # lanza ENAMETOOLONG antes de llegar al decodificador.
        pass
    try:
        decoded = base64.b64decode(text, validate=True).decode("utf-8")
        return json.loads(decoded)
    except Exception:
        return None


def service_account() -> dict[str, Any] | None:
    """Devuelve la cuenta de servicio o ``None`` si no está configurada."""
    raw = settings.fcm_service_account.strip()
    if not raw:
        return None
    if _account_cache["raw"] == raw:
        return _account_cache["value"]
    try:
        value = _decode_account(raw)
        if not value or not value.get("client_email") or not value.get("private_key"):
            value = None
    except Exception:
        logger.warning("La cuenta de servicio FCM no es JSON valido")
        value = None
    _account_cache.update(raw=raw, value=value)
    return value


def enabled() -> bool:
    return service_account() is not None


def project_id() -> str:
    account = service_account() or {}
    return settings.fcm_project_id or str(account.get("project_id") or "")


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _signed_assertion(account: dict[str, Any]) -> str:
    token_uri = str(account.get("token_uri") or _DEFAULT_TOKEN_URI)
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {
        "iss": str(account["client_email"]),
        "scope": _SCOPE,
        "aud": token_uri,
        "iat": now,
        "exp": now + 3600,
    }
    signing_input = ".".join(
        _b64(json.dumps(part, separators=(",", ":")).encode("utf-8"))
        for part in (header, claims)
    )
    key = serialization.load_pem_private_key(
        str(account["private_key"]).encode("utf-8"), password=None
    )
    signature = key.sign(
        signing_input.encode("ascii"), padding.PKCS1v15(), hashes.SHA256()
    )
    return f"{signing_input}.{_b64(signature)}"


def _access_token(force: bool = False) -> str:
    with _token_lock:
        if not force and _token_cache["value"] and time.time() < _token_cache["expires_at"] - 60:
            return str(_token_cache["value"])
        account = service_account()
        if not account:
            raise RuntimeError("FCM sin cuenta de servicio")
        token_uri = str(account.get("token_uri") or _DEFAULT_TOKEN_URI)
        response = httpx.post(
            token_uri,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": _signed_assertion(account),
            },
            timeout=settings.fcm_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        token = str(payload.get("access_token") or "")
        if not token:
            raise RuntimeError("FCM no devolvio access_token")
        expires_in = float(payload.get("expires_in") or 3600)
        _token_cache.update(value=token, expires_at=time.time() + expires_in)
        return token


def _message(token: str, payload: dict[str, Any]) -> dict[str, Any]:
    data = {
        "link": str(payload.get("link") or "")[:255],
        "kind": str(payload.get("kind") or "")[:32],
        "tag": str(payload.get("tag") or "")[:120],
    }
    chat = str(payload.get("kind") or "") == "mensaje"
    return {
        "token": token,
        "notification": {
            "title": str(payload.get("title") or "GRIID")[:120],
            "body": str(payload.get("body") or "")[:280],
        },
        "data": data,
        "android": {
            "priority": "HIGH",
            "notification": {
                "channel_id": _CHANNEL_CHAT if chat else _CHANNEL_ACTIVITY,
                "default_vibrate_timings": True,
                "notification_priority": "PRIORITY_HIGH",
            },
        },
    }


def _post(message: dict[str, Any], token: str) -> httpx.Response:
    project = project_id()
    if not project:
        raise RuntimeError("FCM sin project_id")
    return httpx.post(
        f"https://fcm.googleapis.com/v1/projects/{project}/messages:send",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json={"message": message},
        timeout=settings.fcm_timeout_seconds,
    )


def send(token: str, payload: dict[str, Any]) -> tuple[bool, bool]:
    """Envía un mensaje a un token.

    Devuelve ``(entregado, token_invalido)``. Un token inválido debe borrarse
    de la base para no reintentar en cada notificación.
    """
    if not enabled() or not token:
        return False, False
    try:
        access = _access_token()
        response = _post(_message(token, payload), access)
        if response.status_code == 401:
            access = _access_token(force=True)
            response = _post(_message(token, payload), access)
        if response.status_code == 200:
            return True, False
        body = response.text.lower()
        invalid = response.status_code in (400, 404) and (
            "unregistered" in body
            or "invalid registration" in body
            or "not a valid fcm registration token" in body
        )
        logger.warning("FCM rechazo %s: %s", response.status_code, body[:180])
        return False, invalid
    except Exception as exc:  # pragma: no cover - depende de Google
        logger.warning("FCM fallido: %s", type(exc).__name__)
        return False, False


__all__ = ["enabled", "project_id", "send", "service_account"]
