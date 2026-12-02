"""Cliente de solo lectura de la API de Uncommon Ear.

Contrato verificado contra el documento OpenAPI oficial (2026-12-01):

* ``GET https://api.uncommonear.com/v1/meta``
* ``GET /v1/search``  (q, kind, genre, mood, use, energy, tone, license,
  commercial, share_alike, limit, cursor, sort, fields)
* ``GET /v1/tracks/{id}``
* ``GET /v1/tracks/{id}/similar``
* Autenticacion: ``Authorization: Bearer <UNCOMMON_EAR_API_KEY>``.

La clave vive en el entorno del backend. Nunca se devuelve, no entra en la
cache y no aparece en mensajes de error. El cliente solo pide metadatos: no
descarga audio, ni copia el catalogo, ni hace peticiones masivas.

Limite de la cuenta gratuita: 20 solicitudes por minuto y 300 por dia. El
servicio cachea y no reintenta en bucle; un 429 se propaga con su
``Retry-After`` para que el cliente espere de verdad.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .errors import (
    MusicNotConfigured,
    MusicNotFound,
    MusicRateLimited,
    MusicUnauthorized,
    MusicUnavailable,
)

DEFAULT_BASE_URL = "https://api.uncommonear.com"
DEFAULT_TIMEOUT_SECONDS = 20.0
CACHE_TTL_SECONDS = 300

USER_AGENT = "GRIID/0.6 (music library; +https://griid.online)"
CACHE_MAX_ENTRIES = 256
MAX_LIMIT = 50


def _env(name: str, fallback: str = "") -> str:
    return os.environ.get(name, "").strip() or fallback


def _api_key() -> str:
    return _env("UNCOMMON_EAR_API_KEY") or _env("LIKES999_UNCOMMON_EAR_API_KEY")


def configured() -> bool:
    return bool(_api_key())


def base_url() -> str:
    return (_env("LIKES999_UNCOMMON_EAR_API_BASE") or DEFAULT_BASE_URL).rstrip("/")


def timeout_seconds() -> float:
    try:
        value = float(_env("LIKES999_MUSIC_TIMEOUT_SECONDS") or DEFAULT_TIMEOUT_SECONDS)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    return min(max(value, 1.0), 30.0)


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


def _retry_after(exc: urllib.error.HTTPError, payload: Any) -> float | None:
    if isinstance(payload, dict):
        value = payload.get("retry_after")
        if isinstance(value, (int, float)) and value >= 0:
            return float(value)
    header = exc.headers.get("Retry-After") if exc.headers else None
    if header:
        try:
            return max(0.0, float(header))
        except ValueError:
            return None
    return None


def get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """GET autenticado. Solo metadatos; nunca descarga audio."""
    key = _api_key()
    if not key:
        raise MusicNotConfigured(
            "La biblioteca musical no esta configurada en este despliegue."
        )
    query = urllib.parse.urlencode(
        {
            name: (",".join(map(str, value)) if isinstance(value, (list, tuple)) else value)
            for name, value in (params or {}).items()
            if value not in (None, "", [])
        }
    )
    url = f"{base_url()}{path}{'?' + query if query else ''}"
    #: Solo https: sin esto, una base mal configurada podria pedir file:// o un
    #: esquema local. La comprobacion es previa a abrir el socket.
    if not url.lower().startswith("https://"):
        raise MusicUnavailable("La base de la API musical debe ser https.")
    cached = _cache_get(url)
    if cached is not None:
        return cached

    request = urllib.request.Request(url, method="GET")
    request.add_header("Authorization", f"Bearer {key}")
    request.add_header("Accept", "application/json")
    #: Cloudflare (Error 1010) bloquea el User-Agent por defecto de urllib.
    #: Sin esta cabecera la API responde 403 aunque la clave sea valida.
    request.add_header("User-Agent", USER_AGENT)
    payload: Any = None
    try:
        raw = "{}"
        for attempt in range(2):
            try:
                with urllib.request.urlopen(  # nosec B310 - esquema https validado arriba
                    request, timeout=timeout_seconds()
                ) as response:
                    raw = response.read().decode("utf-8") or "{}"
                break
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, TimeoutError, OSError):
                #: GET es de solo lectura: un segundo intento tras un corte de
                #: red es seguro. El proveedor ha tardado hasta ~14 s.
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                raise
        payload = json.loads(raw)
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except (ValueError, OSError):
            payload = None
        if exc.code in (401, 403):
            raise MusicUnauthorized("El proveedor rechazo la credencial musical.") from None
        if exc.code == 404:
            raise MusicNotFound("La pista no existe en el catalogo.") from None
        if exc.code == 429:
            raise MusicRateLimited(
                "El proveedor limito las solicitudes. Intenta en unos segundos.",
                retry_after=_retry_after(exc, payload),
                limit=str((payload or {}).get("limit") or "") if isinstance(payload, dict) else "",
            ) from None
        if exc.code == 400:
            detail = ""
            if isinstance(payload, dict):
                detail = str(payload.get("parameter") or payload.get("message") or "")
            raise MusicUnavailable(
                f"El proveedor rechazo la consulta{': ' + detail[:120] if detail else '.'}"
            ) from None
        raise MusicUnavailable(f"El proveedor respondio {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise MusicUnavailable("No se pudo contactar con el proveedor musical.") from None
    except ValueError:
        raise MusicUnavailable("Respuesta inesperada del proveedor musical.") from None

    if not isinstance(payload, dict):
        raise MusicUnavailable("Respuesta inesperada del proveedor musical.")
    if payload.get("error"):
        raise MusicUnavailable(str(payload.get("message") or "Error del proveedor musical."))
    _cache_put(url, payload)
    return payload


def search(
    term: str,
    *,
    limit: int = 20,
    cursor: str | int | None = None,
    genre: str = "",
    mood: str = "",
    energy: str = "",
    tone: str = "",
    use: str = "",
    sort: str = "best",
) -> dict[str, Any]:
    capped = max(1, min(int(limit or 20), MAX_LIMIT))
    params: dict[str, Any] = {
        "kind": "music",
        # Solo musica que la licencia permite usar comercialmente y sin
        # share-alike. El filtro individual se reaplica en ``licenses``.
        "commercial": "true",
        "share_alike": "false",
        "limit": str(capped),
        "sort": sort,
    }
    if term:
        params["q"] = term
    if cursor:
        params["cursor"] = str(cursor)
    for name, value in (("genre", genre), ("mood", mood), ("energy", energy), ("tone", tone), ("use", use)):
        if value:
            params[name] = value
    return get("/v1/search", params)


def track(track_id: str) -> dict[str, Any]:
    return get(f"/v1/tracks/{urllib.parse.quote(str(track_id).strip(), safe='')}")


def similar(track_id: str, *, limit: int = 20, cursor: str | int | None = None) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": str(max(1, min(int(limit or 20), MAX_LIMIT)))}
    if cursor:
        params["cursor"] = str(cursor)
    return get(
        f"/v1/tracks/{urllib.parse.quote(str(track_id).strip(), safe='')}/similar", params
    )


def meta() -> dict[str, Any]:
    return get("/v1/meta")
