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
import time

from .config import settings

#: Name of the session cookie.
SESSION_COOKIE = "likes999_session"
#: Form field carrying the CSRF token.
CSRF_FIELD = "csrf_token"

#: Per-process fallback secret. Regenerated on every process start.
_EPHEMERAL_SECRET = secrets.token_bytes(32)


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

    Returns ``None`` for anything else: absent, malformed, badly signed or
    expired. The caller cannot distinguish those cases, which is intentional.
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
    if expiry < int(time.time()):
        return None
    return username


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
