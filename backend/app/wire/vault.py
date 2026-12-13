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
        data.setdefault("session_cookies", {})
        data.setdefault("api_keys", {})
        data.setdefault("auth_secrets", {})
        for section in (
            "refresh_tokens",
            "device_ids",
            "session_cookies",
            "api_keys",
            "auth_secrets",
        ):
            if not isinstance(data.get(section), dict):
                data[section] = {}
        return data

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        # ADR-0011: la cookie es una credencial viva; el archivo nace a 0600.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(self._data, ensure_ascii=False, indent=2))
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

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

    # --- ADR-0011: credenciales del operador ------------------------------
    @staticmethod
    def _parse_moment(value: object) -> dt.datetime | None:
        if value is None or value == "":
            return None
        if isinstance(value, dt.datetime):
            moment = value
        elif isinstance(value, (int, float)):
            moment = dt.datetime.fromtimestamp(float(value), dt.timezone.utc)
        else:
            text = str(value).strip()
            if not text:
                return None
            try:
                moment = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                try:
                    moment = dt.datetime.fromtimestamp(float(text), dt.timezone.utc)
                except (ValueError, OverflowError, OSError):
                    return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=dt.timezone.utc)
        return moment.astimezone(dt.timezone.utc)

    def _cookie_record(self, name: str) -> dict[str, Any] | None:
        record = self._data["session_cookies"].get(str(name or "").strip())
        return record if isinstance(record, dict) else None

    @staticmethod
    def _cookie_expired(record: dict[str, Any], now: dt.datetime) -> bool:
        expires = WireVault._parse_moment(record.get("expires_at"))
        return expires is not None and expires <= now

    def put_session_cookie(
        self,
        name: str,
        cookie: str,
        *,
        expires_at: object | None = None,
        ttl: int | None = None,
        now: dt.datetime | None = None,
    ) -> dict:
        """Guarda una cookie de sesión del operador, cifrada.

        ``expires_at`` acepta ``datetime``, ISO-8601 o epoch. Si se pasa
        ``ttl`` y no ``expires_at``, la caducidad se calcula desde ``now``.
        """
        name = str(name or "").strip()
        value = str(cookie or "").strip()
        if not name or not value:
            raise ValueError("name y cookie son obligatorios")
        moment = (now or self._clock()).astimezone(dt.timezone.utc)
        if expires_at not in (None, ""):
            expires = self._parse_moment(expires_at)
            if expires is None:
                raise ValueError("expires_at invalido")
        elif ttl is not None:
            expires = moment + dt.timedelta(seconds=max(1, int(ttl)))
        else:
            expires = None
        record = {
            "value": self._enc(value),
            "created_at": moment.isoformat(),
            "expires_at": expires.isoformat() if expires else "",
            "status": "activo",
        }
        with self._lock:
            self._data["session_cookies"][name] = record
            self._save()
        return {
            "name": name,
            "expires_at": record["expires_at"],
            "status": record["status"],
        }

    def get_session_cookie(
        self,
        name: str,
        *,
        now: dt.datetime | None = None,
        include_expired: bool = False,
    ) -> str | None:
        moment = (now or self._clock()).astimezone(dt.timezone.utc)
        with self._lock:
            record = self._cookie_record(name)
            if record is None:
                return None
            status = str(record.get("status") or "activo")
            if not include_expired and (
                status != "activo" or self._cookie_expired(record, moment)
            ):
                return None
            value = str(record.get("value") or "")
        try:
            return self._dec(value) if value else None
        except VaultError:
            return None

    def session_cookie_status(self, name: str, *, now: dt.datetime | None = None) -> str:
        """``activo``, ``needs_relink`` o ``sin_cookie``."""
        moment = (now or self._clock()).astimezone(dt.timezone.utc)
        with self._lock:
            record = self._cookie_record(name)
            if record is None:
                return "sin_cookie"
            if str(record.get("status") or "activo") != "activo":
                return "needs_relink"
            if self._cookie_expired(record, moment):
                return "needs_relink"
            return "activo"

    def mark_session_cookie_relink(self, name: str) -> None:
        name = str(name or "").strip()
        with self._lock:
            record = self._cookie_record(name)
            if record is not None:
                record["status"] = "needs_relink"
                self._save()

    def delete_session_cookie(self, name: str) -> bool:
        name = str(name or "").strip()
        with self._lock:
            removed = self._data["session_cookies"].pop(name, None) is not None
            if removed:
                self._save()
        return removed

    def put_api_key(self, name: str, key: str) -> None:
        name = str(name or "").strip()
        value = str(key or "").strip()
        if not name or not value:
            raise ValueError("name y key son obligatorios")
        with self._lock:
            self._data["api_keys"][name] = self._enc(value)
            self._save()

    def get_api_key(self, name: str) -> str:
        with self._lock:
            value = self._data["api_keys"].get(str(name or "").strip(), "")
        return self._dec(value) if value else ""

    def delete_api_key(self, name: str) -> bool:
        name = str(name or "").strip()
        with self._lock:
            removed = self._data["api_keys"].pop(name, None) is not None
            if removed:
                self._save()
        return removed

    def put_auth_secret(self, auth: str, name: str, value: str) -> None:
        auth = str(auth or "").strip().lower()
        name = str(name or "").strip()
        value = str(value or "").strip()
        if not auth or not name or not value:
            raise ValueError("auth, name y value son obligatorios")
        with self._lock:
            self._data["auth_secrets"].setdefault(auth, {})[name] = self._enc(value)
            self._save()

    def get_auth_secret(self, auth: str, name: str) -> str:
        auth = str(auth or "").strip().lower()
        name = str(name or "").strip()
        with self._lock:
            value = (
                self._data["auth_secrets"].get(auth, {}).get(name, "")
                if isinstance(self._data["auth_secrets"].get(auth), dict)
                else ""
            )
        return self._dec(value) if value else ""

    def valid(self, auth: str, surface: str) -> bool:
        """Implementa el protocolo ``AuthVault`` de ``gate.py``."""
        kind = str(auth or "none").strip().lower()
        if kind in ("", "none"):
            return True
        if kind == "session_cookie":
            return self.session_cookie_status(surface) == "activo"
        if kind == "api_key":
            return bool(self.get_api_key(surface))
        if self.get_auth_secret(kind, surface):
            return True
        return bool(self.get_refresh_token(surface))

    def expired(self, auth: str, surface: str) -> bool:
        kind = str(auth or "none").strip().lower()
        if kind != "session_cookie":
            return False
        with self._lock:
            record = self._cookie_record(surface)
        if record is None:
            return False
        return str(record.get("status") or "activo") != "activo" or self._cookie_expired(
            record, self._clock().astimezone(dt.timezone.utc)
        )

    def needs_relink(self, auth: str, surface: str) -> bool:
        kind = str(auth or "none").strip().lower()
        if kind == "session_cookie":
            return self.session_cookie_status(surface) == "needs_relink"
        return False

    # Alias cortos para la captura de panel.
    put_cookie = put_session_cookie
    get_cookie = get_session_cookie
    cookie_status = session_cookie_status


__all__ = [
    "DEFAULT_TTL",
    "KEY_ENV",
    "PATH_ENV",
    "VaultError",
    "VaultKeyMissing",
    "WireVault",
]
