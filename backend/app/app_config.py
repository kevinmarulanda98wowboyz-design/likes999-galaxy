"""Remote product configuration for the GRIID clients.

The web bundle is served from the same origin and the Android app loads that
remote bundle, so copy and layout changes already ship without an APK. This
module covers the smaller, operational layer: texts, feature switches, theme
tokens and announcements that an operator can change while the app is running.

The JSON file lives in the persistent data volume. A missing or malformed file
falls back to the defaults below; a bad write never leaves a half-written file.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from copy import deepcopy
from pathlib import Path
from threading import Lock
from typing import Any

from .config import settings

logger = logging.getLogger(__name__)

MAX_CONFIG_BYTES = 64 * 1024
ALLOWED_KEYS = {"version", "features", "copy", "theme", "announcement", "links", "update"}

DEFAULTS: dict[str, Any] = {
    "version": 1,
    "features": {
        "stories": True,
        "video": True,
        "chat": True,
        "wallet": True,
        "tournaments": True,
        "community_tools": True,
    },
    "copy": {
        "brand.tagline": "TU COMUNIDAD FREE FIRE",
        "nav.inicio": "Inicio",
        "nav.explorar": "Explorar",
        "nav.crear": "Crear",
        "nav.comunidad": "Comunidad",
        "nav.vip": "VIP",
        "home.season": "Temporada 38 • Activa",
    },
    "theme": {},
    "announcement": {
        "enabled": False,
        "message": "",
        "tone": "info",
        "href": "",
    },
    "links": {
        "support": "/soporte",
        "vip": "/planes/vip",
        "download": "https://griid.online/v2/downloads/griid-galaxy.apk",
        "terms": "/derechos",
    },
    "update": {
        "min_version_code": 0,
        "message": "",
    },
}

_LOCK = Lock()


def config_path() -> Path:
    explicit = os.environ.get("LIKES999_APP_CONFIG_PATH", "").strip()
    if explicit:
        return Path(explicit)
    if settings.uploads_dir:
        return Path(settings.uploads_dir).parent / "app-config.json"
    return Path(__file__).resolve().parents[1] / "app-config.json"


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def _validate(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("La configuración debe ser un objeto JSON.")
    unknown = sorted(set(value) - ALLOWED_KEYS)
    if unknown:
        raise ValueError(f"Claves no permitidas: {', '.join(unknown)}.")
    encoded = json.dumps(value, ensure_ascii=False).encode("utf-8")
    if len(encoded) > MAX_CONFIG_BYTES:
        raise ValueError(f"La configuración supera {MAX_CONFIG_BYTES // 1024} KB.")
    for section in ("features", "copy", "theme", "announcement", "links", "update"):
        if section in value and not isinstance(value[section], dict):
            raise ValueError(f"«{section}» debe ser un objeto JSON.")
    for key, token in (value.get("theme") or {}).items():
        if not isinstance(key, str) or not re.fullmatch(r"--[a-z0-9-]+", key):
            raise ValueError(f"Token de tema inválido: {key!r}.")
        if not isinstance(token, str) or len(token) > 120:
            raise ValueError(f"Valor de tema inválido para {key}.")
    for key, text in (value.get("copy") or {}).items():
        if not isinstance(key, str) or not isinstance(text, str) or len(text) > 500:
            raise ValueError(f"Texto inválido para {key!r}.")
    for key, enabled in (value.get("features") or {}).items():
        if not isinstance(key, str) or not isinstance(enabled, bool):
            raise ValueError(f"Bandera inválida para {key!r}.")
    for key, link in (value.get("links") or {}).items():
        if not isinstance(key, str) or not isinstance(link, str) or len(link) > 500:
            raise ValueError(f"Enlace inválido para {key!r}.")
    announcement = value.get("announcement")
    if isinstance(announcement, dict):
        message = announcement.get("message", "")
        if not isinstance(message, str) or len(message) > 280:
            raise ValueError("El anuncio debe ser texto de hasta 280 caracteres.")
        if announcement.get("tone") not in {None, "info", "success", "warning"}:
            raise ValueError("El tono del anuncio debe ser info, success o warning.")
    update = value.get("update")
    if isinstance(update, dict):
        minimum = update.get("min_version_code", 0)
        if not isinstance(minimum, int) or minimum < 0:
            raise ValueError("min_version_code debe ser un entero positivo.")
    return value


def load() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        return deepcopy(DEFAULTS)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        _validate(raw)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("app-config inválida en %s: %s", path, exc)
        return deepcopy(DEFAULTS)
    config = _merge(DEFAULTS, raw)
    try:
        config["updated_at"] = int(path.stat().st_mtime)
    except OSError:
        config["updated_at"] = 0
    return config


def save(payload: dict[str, Any]) -> dict[str, Any]:
    _validate(payload)
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        fd, temporary = tempfile.mkstemp(prefix=".app-config-", suffix=".json", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return load()
