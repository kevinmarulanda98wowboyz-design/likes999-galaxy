"""M59 — account alias registry.

Maps a short, human alias to a UID and a region so the operator never has to
retype a UID, and never has to store anything secret. This module holds **only**
``alias -> {uid, region, label}``. It has no field for a password, a token, a
cookie or a session file, and it refuses keys that look like one — the project
forbids storing credentials of any kind.

The file is JSON on disk (a directory the operator controls), so it is easy to
read, diff and back up without a database.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

#: Field names that are refused outright: an alias record must never carry a
#: secret, and this guard turns an accidental attempt into a hard error.
_FORBIDDEN_KEY_RE = re.compile(
    r"(pass|pwd|secret|token|cookie|session|credential|api[_-]?key|auth)", re.IGNORECASE
)

_ALIAS_RE = re.compile(r"^[a-zA-Z0-9_-]{1,32}$")


class AccountRegistryError(Exception):
    """Raised for an invalid alias record or a forbidden field."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Account:
    """One alias entry. Deliberately has no secret field."""

    alias: str
    uid: str
    region: str = ""
    label: str = ""

    def to_dict(self) -> dict:
        return {"alias": self.alias, "uid": self.uid, "region": self.region, "label": self.label}


class AccountRegistry:
    """A JSON-backed ``alias -> account`` map with no secret storage."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._accounts: dict[str, Account] = {}
        if self.path.exists():
            self._load()

    # ------------------------------------------------------------------ #
    # Storage
    # ------------------------------------------------------------------ #
    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8") or "{}")
        except (ValueError, OSError):
            raw = {}
        entries = raw.get("accounts", {}) if isinstance(raw, dict) else {}
        for alias, payload in entries.items():
            try:
                self._accounts[str(alias)] = self._make(alias, payload)
            except AccountRegistryError:
                continue

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        body = {"accounts": {a: acc.to_dict() for a, acc in sorted(self._accounts.items())}}
        self.path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _make(alias: object, payload: object) -> Account:
        name = str(alias or "").strip()
        if not _ALIAS_RE.match(name):
            raise AccountRegistryError(
                "alias_invalido",
                "El alias debe tener 1-32 caracteres: letras, numeros, guion o guion bajo.",
            )
        if not isinstance(payload, dict):
            raise AccountRegistryError("registro_invalido", "El registro del alias debe ser un objeto.")
        for key in payload:
            if _FORBIDDEN_KEY_RE.search(str(key)):
                raise AccountRegistryError(
                    "campo_prohibido",
                    f"El campo '{key}' parece una credencial; este registro no guarda secretos.",
                )
        uid = str(payload.get("uid") or "").strip()
        if not uid.isdigit() or not (5 <= len(uid) <= 20):
            raise AccountRegistryError(
                "uid_invalido", "El UID debe ser numerico (5-20 digitos)."
            )
        region = str(payload.get("region") or "").strip().upper()[:8]
        label = str(payload.get("label") or "").strip()[:64]
        return Account(alias=name, uid=uid, region=region, label=label)

    # ------------------------------------------------------------------ #
    # API
    # ------------------------------------------------------------------ #
    def add(self, alias: str, *, uid: str, region: str = "", label: str = "") -> Account:
        account = self._make(alias, {"uid": uid, "region": region, "label": label})
        self._accounts[account.alias] = account
        self._save()
        return account

    def remove(self, alias: str) -> bool:
        existed = self._accounts.pop(str(alias), None) is not None
        if existed:
            self._save()
        return existed

    def get(self, alias: str) -> Account | None:
        return self._accounts.get(str(alias))

    def list(self) -> list[Account]:
        return [self._accounts[a] for a in sorted(self._accounts)]

    def find_by_uid(self, uid: str) -> list[Account]:
        return [a for a in self.list() if a.uid == str(uid)]


__all__ = ["Account", "AccountRegistry", "AccountRegistryError"]
