"""M62B — Internal API keys for *our own* backend.

This is the ``internal_backend`` kind from :mod:`app.providers.key_provenance`:
a key LIKES 999 issues so that a caller (the Android app, the future WhatsApp
bot) can identify itself. It grants **nothing** over Free Fire. Keeping it in a
separate module makes that boundary mechanical: nothing here ever touches a
provider or a game server.

Design rules:

* The plaintext key is returned **once**, at creation. Only its SHA-256 hash is
  stored, so a leaked store does not leak usable keys.
* A key carries a scope, an optional expiry and an optional quota. Verification
  is a pure function of the stored record and the presented key.
* Comparison is constant-time, so verification does not leak how much of a key
  matched.

No secrets are hard-coded and nothing is written to disk by this module; callers
persist the hashes wherever they persist the rest of their data.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone

#: Prefix makes a leaked key recognisable in logs so it can be revoked.
KEY_PREFIX = "lk999"

#: Scopes this backend knows. ``read`` cannot dispatch; ``dispatch`` still obeys
#: the global dry-run switch, which lives outside this module.
SCOPES = ("read", "dispatch", "admin")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse(value: str) -> datetime | None:
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def hash_key(plaintext: str) -> str:
    """SHA-256 of the plaintext key, hex. The only form ever stored."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


@dataclass
class ApiKey:
    """One issued key. ``key_hash`` is what persists; the plaintext is gone."""

    key_id: str
    key_hash: str
    scope: str = "read"
    label: str = ""
    created_at: str = ""
    expires_at: str = ""
    quota: int | None = None
    used: int = 0
    revoked: bool = False

    def to_dict(self) -> dict:
        return {
            "key_id": self.key_id,
            "key_hash": self.key_hash,
            "scope": self.scope,
            "label": self.label,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "quota": self.quota,
            "used": self.used,
            "revoked": self.revoked,
        }


@dataclass
class IssuedKey:
    """The one-time result of issuing a key: the plaintext plus its record."""

    plaintext: str
    record: ApiKey

    def to_dict(self) -> dict:
        # ``plaintext`` is deliberately included here and *only* here.
        return {"plaintext": self.plaintext, "record": self.record.to_dict()}


@dataclass
class VerificationResult:
    ok: bool
    reason: str = ""
    record: ApiKey | None = None

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "reason": self.reason,
            "key_id": self.record.key_id if self.record else "",
        }


class ApiKeyStore:
    """In-memory store of issued keys, addressed by hash."""

    def __init__(self) -> None:
        self._by_hash: dict[str, ApiKey] = {}
        self._by_id: dict[str, ApiKey] = {}

    def issue(
        self,
        *,
        scope: str = "read",
        label: str = "",
        expires_at: str = "",
        quota: int | None = None,
        key_id: str | None = None,
    ) -> IssuedKey:
        if scope not in SCOPES:
            raise ValueError(f"scope_invalido:{scope}")
        if quota is not None and quota < 0:
            raise ValueError("cuota_negativa")
        plaintext = f"{KEY_PREFIX}_{secrets.token_urlsafe(32)}"
        record = ApiKey(
            key_id=key_id or secrets.token_hex(8),
            key_hash=hash_key(plaintext),
            scope=scope,
            label=label,
            created_at=_utcnow().isoformat(),
            expires_at=expires_at,
            quota=quota,
        )
        self._by_hash[record.key_hash] = record
        self._by_id[record.key_id] = record
        return IssuedKey(plaintext=plaintext, record=record)

    def verify(self, plaintext: str, *, scope: str | None = None) -> VerificationResult:
        """Check a presented key. Constant-time on the hash comparison."""
        if not plaintext:
            return VerificationResult(ok=False, reason="clave_ausente")
        presented = hash_key(plaintext)
        matched: ApiKey | None = None
        for stored_hash, record in self._by_hash.items():
            if hmac.compare_digest(stored_hash, presented):
                matched = record
                break
        if matched is None:
            return VerificationResult(ok=False, reason="clave_desconocida")
        if matched.revoked:
            return VerificationResult(ok=False, reason="clave_revocada", record=matched)
        expiry = _parse(matched.expires_at)
        if expiry is not None and _utcnow() > expiry:
            return VerificationResult(ok=False, reason="clave_caducada", record=matched)
        if matched.quota is not None and matched.used >= matched.quota:
            return VerificationResult(ok=False, reason="cuota_agotada", record=matched)
        if scope is not None and matched.scope != scope:
            return VerificationResult(ok=False, reason="scope_insuficiente", record=matched)
        matched.used += 1
        return VerificationResult(ok=True, reason="ok", record=matched)

    def revoke(self, key_id: str) -> bool:
        record = self._by_id.get(key_id)
        if record is None:
            return False
        record.revoked = True
        return True

    def get(self, key_id: str) -> ApiKey | None:
        return self._by_id.get(key_id)


__all__ = [
    "KEY_PREFIX",
    "SCOPES",
    "ApiKey",
    "ApiKeyStore",
    "IssuedKey",
    "VerificationResult",
    "hash_key",
]
