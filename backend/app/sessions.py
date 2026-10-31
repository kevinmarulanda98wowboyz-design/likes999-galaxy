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
import logging
import secrets
import threading
import time

from .config import settings
from . import shared_state

logger = logging.getLogger(__name__)

#: Name of the session cookie.
SESSION_COOKIE = "likes999_session"
#: Form field carrying the CSRF token.
CSRF_FIELD = "csrf_token"

#: Per-process fallback secret. Regenerated on every process start.
_EPHEMERAL_SECRET = secrets.token_bytes(32)

#: Tokens revoked by logout, as ``sha256(token) -> expiry_epoch``.
#:
#: The authoritative record now lives in the shared database (``RevokedSession``,
#: see :mod:`app.shared_state`), so a revocation is visible to every worker and
#: survives a restart. This in-process set is only a *fallback* for the case
#: where that database write fails: it keeps the common single-process case
#: correct even then, but it sees only revocations made in this process. It is
#: never the primary store.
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
    digest = _token_digest(token)
    # Fast path: a revocation made in this process.
    with _REVOKED_LOCK:
        _prune_revoked(now)
        if digest in _REVOKED:
            return None
    # Authoritative path: the shared table, so a logout in another worker (or a
    # previous run) is honoured too. If the database is unreachable we fall back
    # to the in-process set rather than locking everyone out; the caller has
    # already needed the database for anything else it does with the session.
    try:
        if shared_state.is_session_revoked(digest, now=now):
            return None
    except Exception:  # pragma: no cover - defensive
        logger.warning("No se pudo comprobar la revocacion de sesion en la base.")
    return username


def session_expiry(token: str | None) -> int | None:
    """Caducidad (epoch) del token, o ``None`` si no es un token valido.

    Se usa para mostrar *cuando* caduca la sesion actual. No valida el token
    frente a la lista de revocaciones: para eso esta ``verify_session``. Aqui
    solo se lee la fecha que el propio token ya lleva firmada.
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
    try:
        return int(parts[1])
    except ValueError:
        return None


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
    digest = _token_digest(token)
    # Authoritative: the shared table, so the revocation is visible to every
    # worker and survives a restart.
    try:
        shared_state.revoke_session_digest(digest, expiry)
    except Exception:  # pragma: no cover - defensive
        logger.warning(
            "No se pudo persistir la revocacion de sesion; se aplica solo en este "
            "proceso hasta que la base vuelva a estar disponible."
        )
    # Fallback for this process (and the case the write above failed).
    with _REVOKED_LOCK:
        _prune_revoked(now)
        _REVOKED[digest] = float(expiry)


def sign_payload(payload: str, *, ttl_seconds: int) -> str:
    """Firma un payload arbitrario con el mismo secreto que las sesiones.

    Se usa para tokens de un solo uso que no son sesiones (por ejemplo el token
    de un anuncio recompensado). Comparte el secreto y el formato ``payload.firma``
    para que no existan dos esquemas de firma distintos en el proyecto.
    """
    expiry = int(time.time()) + max(1, int(ttl_seconds))
    body = f"{payload}|{expiry}|{secrets.token_hex(8)}"
    return f"{_b64e(body.encode('utf-8'))}.{_sign(body)}"


def verify_payload(token: str | None) -> str | None:
    """Devuelve el payload si la firma es valida y no ha expirado, o ``None``.

    No comprueba revocacion: un token de un solo uso se consume en la base de
    datos (ver ``app.credits``), no en el registro de revocaciones de sesion.
    """
    if not token or "." not in token:
        return None
    encoded, _, signature = token.rpartition(".")
    try:
        body = _b64d(encoded).decode("utf-8")
    except (ValueError, TypeError):
        return None
    if not hmac.compare_digest(signature, _sign(body)):
        return None
    parts = body.split("|")
    if len(parts) != 3:
        return None
    payload, expiry_s, _nonce = parts
    try:
        expiry = int(expiry_s)
    except ValueError:
        return None
    if expiry < int(time.time()):
        return None
    return payload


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


def reset_revocations_for_tests(*, shared: bool = True) -> None:
    """Clear the revoked-token registry. Test-only.

    ``shared=True`` (default) also clears the shared database table; use it only
    once the engine points at a throwaway database. ``shared=False`` clears just
    the in-process set, which is safe at any time.
    """
    with _REVOKED_LOCK:
        _REVOKED.clear()
    if shared:
        shared_state.reset_shared_state_for_tests()
