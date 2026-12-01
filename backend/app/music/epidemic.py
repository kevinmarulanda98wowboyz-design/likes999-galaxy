"""Cliente de solo lectura para la Partner API de Epidemic Sound.

La credencial vive en el entorno del backend y **nunca** se devuelve ni se
registra: estas funciones no incluyen la clave en mensajes de error, en la cache
ni en los diccionarios normalizados.

Contrato verificado contra la API real (2026-12-01):

* ``GET https://api.epidemicsound.com/v0/tracks/search?term=&limit=``
* ``GET https://api.epidemicsound.com/v0/genres``
* Autenticacion: ``Authorization: Bearer <API key>`` (``x-api-key`` responde 401).

La credencial de prototipo devuelve ``isPreviewOnly: true`` y **no** expone una
URL de audio: la API no ofrece reproduccion para ese nivel de acceso. El cliente
lo refleja en ``preview_available`` en lugar de fabricar un reproductor.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_BASE_URL = "https://api.epidemicsound.com"
DEFAULT_TIMEOUT_SECONDS = 6.0
CACHE_TTL_SECONDS = 300.0
CACHE_MAX_ENTRIES = 128


class MusicError(RuntimeError):
    """Error de la integracion musical."""


class MusicNotConfigured(MusicError):
    """No hay credencial configurada: la integracion falla en cerrado."""


class MusicUnauthorized(MusicError):
    """La credencial no autoriza la peticion."""


class MusicRateLimited(MusicError):
    """El proveedor pidio bajar el ritmo."""


class MusicUnavailable(MusicError):
    """El proveedor no respondio o devolvio algo inesperado."""


def _api_key() -> str:
    for name in ("EPIDEMIC_SOUND_API_KEY", "LIKES999_EPIDEMIC_SOUND_API_KEY"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def configured() -> bool:
    return bool(_api_key())


def base_url() -> str:
    raw = os.environ.get("LIKES999_EPIDEMIC_API_BASE", "").strip() or DEFAULT_BASE_URL
    return raw.rstrip("/")


_cache: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str) -> Any | None:
    hit = _cache.get(key)
    if hit is None:
        return None
    stored_at, value = hit
    if time.monotonic() - stored_at > CACHE_TTL_SECONDS:
        _cache.pop(key, None)
        return None
    return value


def _cache_put(key: str, value: Any) -> None:
    if len(_cache) >= CACHE_MAX_ENTRIES:
        oldest = min(_cache, key=lambda item: _cache[item][0])
        _cache.pop(oldest, None)
    _cache[key] = (time.monotonic(), value)


def clear_cache() -> None:
    _cache.clear()


def get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """GET autenticado contra la API. Solo metadatos: nunca descarga audio."""
    key = _api_key()
    if not key:
        raise MusicNotConfigured(
            "La biblioteca musical no esta configurada en este despliegue."
        )
    query = urllib.parse.urlencode(
        {k: v for k, v in (params or {}).items() if v not in (None, "")}
    )
    url = f"{base_url()}{path}{'?' + query if query else ''}"
    cached = _cache_get(url)
    if cached is not None:
        return cached

    request = urllib.request.Request(url, method="GET")
    request.add_header("Authorization", f"Bearer {key}")
    request.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise MusicUnauthorized("El proveedor rechazo la credencial musical.") from None
        if exc.code == 429:
            raise MusicRateLimited(
                "El proveedor limito las solicitudes. Intenta en unos segundos."
            ) from None
        raise MusicUnavailable(f"El proveedor respondio {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise MusicUnavailable("No se pudo contactar con el proveedor musical.") from None

    if not isinstance(payload, dict):
        raise MusicUnavailable("Respuesta inesperada del proveedor musical.")
    _cache_put(url, payload)
    return payload
