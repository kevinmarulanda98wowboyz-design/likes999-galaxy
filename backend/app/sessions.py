"""Signed admin sessions and CSRF tokens, without new dependencies.

Why not HTTP Basic alone
------------------------
The previous panel used HTTP Basic. That works, but it has two real problems
for a browser panel: there is no logout (the browser keeps replaying the
credentials), and every request carries the password again. This module issues a
short-lived, signed session cookie instead.

Design
------
* **Stateless and signed.** A session is ``base64(payload).hmac`` where the
  payload is ``username|expiry_epoch``. Nothing is stored server-side, so there
  is no session table to leak or expire wrongly.
* **Constant-time checks.** Signatures are compared with
  ``hmac.compare_digest``.
* **Ephemeral fallback.** With no configured secret a per-process random secret
  is generated. Sessions then do not survive a restart, which is acceptable in
  development and refused outright in production (see
  ``Settings.validate_for_environment``).
* **CSRF.** A separate token is derived from the session signature, so it is
  bound to that session and needs no storage. State-changing form posts must
  carry it. The cookie itself is ``SameSite=Lax`` as a second layer.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time

from .config import settings

#: Name of the session cookie.
SESSION_COOKIE = "likes999_session"
#: Form field carrying the CSRF token.
CSRF_FIELD = "csrf_token"

#: Per-process fallback secret. Regenerated on every process start.
_EPHEMERAL_SECRET = secrets.token_bytes(32)

#: Tokens revoked by logout, as ``sha256(token) -> expiry_epoch``.
#:
#: The session itself stays stateless (nothing is written to the database), but
#: without this a logged-out token remained valid until it expired, so a stolen
#: cookie survived the victim's logout. This registry closes that window for the
#: life of the process. It is deliberately the same in-process backstop the rate
#: limiter uses, with the same documented limitation: it is not shared across
#: workers and does not survive a restart. Entries are pruned once the token
#: would have expired anyway, so the set stays bounded by the session TTL.
_REVOKED: dict[str, float] = {}
_REVOKED_LOCK = threading.Lock()


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _prune_revoked(now: float) -> None:
    expired = [digest for digest, exp in _REVOKED.items() if exp <= now]
    for digest in expired:
        _REVOKED.pop(digest, None)



def _secret() -> bytes:
    configured = settings.session_secret
    if configured:
        return configured.encode("utf-8")
    return _EPHEMERAL_SECRET


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign(payload: str) -> str:
    return hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def create_session(username: str, *, ttl_seconds: int | None = None) -> str:
    """Return a signed session token for ``username``."""
    ttl = settings.session_ttl_seconds if ttl_seconds is None else ttl_seconds
    expiry = int(time.time()) + max(60, int(ttl))
    # A nonce makes two logins in the same second produce different tokens.
    payload = f"{username}|{expiry}|{secrets.token_hex(8)}"
    return f"{_b64e(payload.encode('utf-8'))}.{_sign(payload)}"


def verify_session(token: str | None) -> str | None:
    """Return the username when ``token`` is a valid, unexpired session.

    Returns ``None`` for anything else: absent, malformed, badly signed,
    expired, or revoked by a prior logout. The caller cannot distinguish those
    cases, which is intentional.
    """
    if not token or "." not in token:
        return None
    encoded, _, signature = token.rpartition(".")
    try:
        payload = _b64d(encoded).decode("utf-8")
    except (ValueError, TypeError):
        return None
    if not hmac.compare_digest(signature, _sign(payload)):
        return None
    parts = payload.split("|")
    if len(parts) != 3:
        return None
    username, expiry_s, _nonce = parts
    try:
        expiry = int(expiry_s)
    except ValueError:
        return None
    now = int(time.time())
    if expiry < now:
        return None
    with _REVOKED_LOCK:
        _prune_revoked(now)
        if _token_digest(token) in _REVOKED:
            return None
    return username


def revoke_session(token: str | None) -> None:
    """Revoke ``token`` so it cannot be replayed after logout.

    The token's own expiry is recorded, so the entry is pruned once the token
    would have expired anyway and the registry does not grow without bound. A
    malformed or already-invalid token is ignored: there is nothing to revoke.
    """
    if not token or "." not in token:
        return
    encoded, _, signature = token.rpartition(".")
    try:
        payload = _b64d(encoded).decode("utf-8")
    except (ValueError, TypeError):
        return
    if not hmac.compare_digest(signature, _sign(payload)):
        return
    parts = payload.split("|")
    if len(parts) != 3:
        return
    try:
        expiry = int(parts[1])
    except ValueError:
        return
    now = int(time.time())
    with _REVOKED_LOCK:
        _prune_revoked(now)
        _REVOKED[_token_digest(token)] = float(expiry)


def csrf_token(session_token: str) -> str:
    """Derive the CSRF token bound to ``session_token``."""
    return hmac.new(
        _secret(), b"csrf:" + session_token.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def verify_csrf(session_token: str, presented: str | None) -> bool:
    """Constant-time check of a CSRF token against its session."""
    if not presented:
        return False
    return hmac.compare_digest(csrf_token(session_token), presented)


def reset_revocations_for_tests() -> None:
    """Clear the revoked-token registry. Test-only helper; not part of the API."""
    with _REVOKED_LOCK:
        _REVOKED.clear()
