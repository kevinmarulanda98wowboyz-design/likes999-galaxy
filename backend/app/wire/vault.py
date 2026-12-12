"""Vault JSON cifrado para tokens de la capa wire.

Guarda valores con Fernet (AES-128-CBC + HMAC). No es una base de datos de
invitados y no toca ``guests.db``. La clave vive en
``LIKES999_WIRE_VAULT_KEY`` (urlsafe base64 de 32 bytes).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

KEY_ENV = "LIKES999_WIRE_VAULT_KEY"
PATH_ENV = "LIKES999_WIRE_VAULT"
DEFAULT_TTL = 300


class VaultKeyMissing(RuntimeError):
    code = "vault_sin_clave"


class VaultError(RuntimeError):
    pass


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class WireVault:
    def __init__(
        self,
        path: str | Path | None = None,
        *,
        key: str | bytes | None = None,
        clock=None,
    ) -> None:
        raw_key = key if key is not None else os.environ.get(KEY_ENV, "")
        if not raw_key:
            raise VaultKeyMissing("vault_sin_clave")
        if isinstance(raw_key, str):
            raw_key = raw_key.encode("utf-8")
        try:
            self._fernet = Fernet(raw_key)
        except (ValueError, TypeError) as exc:
            raise VaultKeyMissing("vault_clave_invalida") from exc
        self.path = Path(path or os.environ.get(PATH_ENV, str(Path(tempfile.gettempdir()) / "wire_vault" / "vault.json")))
        self._clock = clock or _utcnow
        self._lock = threading.RLock()
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("turnstile", [])
        data.setdefault("refresh_tokens", {})
        data.setdefault("device_ids", {})
        return data

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def _enc(self, value: str) -> str:
        return self._fernet.encrypt(str(value).encode("utf-8")).decode("ascii")

    def _dec(self, value: str) -> str:
        try:
            return self._fernet.decrypt(str(value).encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError) as exc:
            raise VaultError("vault_token_ilegible") from exc

    def put_turnstile(
        self, sitekey: str, token: str, *, ttl: int = DEFAULT_TTL, now: dt.datetime | None = None
    ) -> dict:
        sitekey = str(sitekey or "").strip()
        token = str(token or "").strip()
        if not sitekey or not token:
            raise ValueError("sitekey y token son obligatorios")
        moment = (now or self._clock()).astimezone(dt.timezone.utc)
        item = {
            "id": uuid.uuid4().hex,
            "sitekey": sitekey,
            "value": self._enc(token),
            "created_at": moment.isoformat(),
            "expires_at": (moment + dt.timedelta(seconds=max(1, int(ttl)))).isoformat(),
            "used": False,
        }
        with self._lock:
            self._data["turnstile"].append(item)
            self._save()
        return {"id": item["id"], "sitekey": sitekey, "expires_at": item["expires_at"]}

    def pop_turnstile(self, sitekey: str, *, now: dt.datetime | None = None) -> str | None:
        sitekey = str(sitekey or "").strip()
        moment = (now or self._clock()).astimezone(dt.timezone.utc)
        with self._lock:
            for item in self._data["turnstile"]:
                if item.get("sitekey") != sitekey or item.get("used"):
                    continue
                try:
                    expires = dt.datetime.fromisoformat(str(item.get("expires_at", "")))
                except ValueError:
                    expires = moment
                if expires.tzinfo is None:
                    expires = expires.replace(tzinfo=dt.timezone.utc)
                if expires <= moment:
                    item["used"] = True
                    continue
                item["used"] = True
                self._save()
                return self._dec(str(item.get("value", "")))
            self._save()
        return None

    def queue_size(self, sitekey: str, *, now: dt.datetime | None = None) -> int:
        sitekey = str(sitekey or "").strip()
        moment = (now or self._clock()).astimezone(dt.timezone.utc)
        count = 0
        with self._lock:
            for item in self._data["turnstile"]:
                if item.get("sitekey") != sitekey or item.get("used"):
                    continue
                try:
                    expires = dt.datetime.fromisoformat(str(item.get("expires_at", "")))
                except ValueError:
                    continue
                if expires.tzinfo is None:
                    expires = expires.replace(tzinfo=dt.timezone.utc)
                if expires > moment:
                    count += 1
        return count

    def put_refresh_token(self, name: str, token: str) -> None:
        name = str(name or "").strip()
        if not name or not str(token or "").strip():
            raise ValueError("name y token son obligatorios")
        with self._lock:
            self._data["refresh_tokens"][name] = self._enc(str(token))
            self._save()

    def get_refresh_token(self, name: str) -> str:
        with self._lock:
            value = self._data["refresh_tokens"].get(str(name or "").strip(), "")
        return self._dec(value) if value else ""

    def put_device_id(self, name: str, device_id: str) -> None:
        name = str(name or "").strip()
        if not name or not str(device_id or "").strip():
            raise ValueError("name y device_id son obligatorios")
        with self._lock:
            self._data["device_ids"][name] = self._enc(str(device_id))
            self._save()

    def get_device_id(self, name: str) -> str:
        with self._lock:
            value = self._data["device_ids"].get(str(name or "").strip(), "")
        return self._dec(value) if value else ""


__all__ = [
    "DEFAULT_TTL",
    "KEY_ENV",
    "PATH_ENV",
    "VaultError",
    "VaultKeyMissing",
    "WireVault",
]
