"""Authentication and authorization primitives.

Design notes
------------
* API keys are **never** stored in plaintext. We store
  ``HMAC-SHA256(pepper, secret)``. The pepper lives only in the environment, so
  a database dump alone is not enough to recover or forge keys.
* Verification is constant-time (``hmac.compare_digest``) to avoid timing leaks.
* The admin panel uses HTTP Basic with a PBKDF2 password hash, independent of
  the API-key path, so a leaked API key cannot open the panel and vice versa.
* Failures are deliberately vague ("no autorizado") so an attacker cannot tell
  a missing key from a wrong one, and they never echo the supplied credential.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import secrets

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader, HTTPBasic, HTTPBasicCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import ApiClient, get_session
from .domain import Role, role_at_least

#: Accepted header for API keys.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
#: Admin panel credentials.
basic_auth = HTTPBasic(auto_error=False)

KEY_PREFIX = "k999"

#: Prefijo de las claves mayoristas para revendedores (``sec_...``). Se acepta
#: junto a ``k999`` en :func:`parse_key_prefix`; la diferencia es comercial, no
#: criptografica: ambas se hashean igual y se buscan por prefijo publico.
RESELLER_KEY_PREFIX = "sec"

#: Prefijos aceptados al verificar una clave.
KEY_PREFIXES = (KEY_PREFIX, RESELLER_KEY_PREFIX)

_PBKDF2_ROUNDS = 240_000


# --------------------------------------------------------------------------- #
# Key generation / hashing
# --------------------------------------------------------------------------- #
def _digest(secret: str, pepper: str | None = None) -> str:
    """HMAC-SHA256 of ``secret`` keyed by the configured pepper."""
    key = (pepper if pepper is not None else settings.api_key_pepper).encode("utf-8")
    return hmac.new(key, secret.encode("utf-8"), hashlib.sha256).hexdigest()


def generate_api_key(prefix_name: str = KEY_PREFIX) -> tuple[str, str, str]:
    """Create a new API key.

    Returns ``(full_key, prefix, key_hash)``. ``full_key`` is shown to the
    operator exactly once and is never stored. ``prefix_name`` selects the
    public prefix: ``k999`` for the standard channel, ``sec`` for the reseller
    API. The prefix is a commercial label, not a secret.
    """
    channel = str(prefix_name or KEY_PREFIX).strip().lower()
    if channel not in KEY_PREFIXES:
        raise ValueError(f"prefijo de clave no soportado: {prefix_name!r}")
    prefix = secrets.token_hex(4)
    secret = secrets.token_urlsafe(32)
    full_key = f"{channel}_{prefix}_{secret}"
    return full_key, prefix, hash_api_key(full_key)


def hash_api_key(full_key: str, pepper: str | None = None) -> str:
    """Hash a full API key for storage/lookup."""
    return _digest(full_key, pepper)


def parse_key_prefix(full_key: str) -> str:
    """Extract the public prefix from a key, or ``""`` if malformed."""
    parts = full_key.split("_", 2)
    if len(parts) != 3 or parts[0] not in KEY_PREFIXES:
        return ""
    return parts[1]


def verify_api_key(session: Session, presented: str) -> ApiClient | None:
    """Return the matching active client, or ``None``.

    The lookup uses the key prefix (an index), then a constant-time comparison
    of the digest. Inactive/revoked clients are rejected even if the secret
    matches.
    """
    if not presented:
        return None
    prefix = parse_key_prefix(presented)
    if not prefix:
        return None

    client = session.execute(
        select(ApiClient).where(ApiClient.key_prefix == prefix)
    ).scalar_one_or_none()
    if client is None:
        return None

    expected = client.key_hash
    candidate = hash_api_key(presented)
    if not hmac.compare_digest(expected, candidate):
        return None
    if not client.active or client.revoked_at is not None:
        return None

    client.last_used_at = dt.datetime.now(dt.timezone.utc)
    session.commit()
    return client


# --------------------------------------------------------------------------- #
# Admin password hashing (PBKDF2-SHA256)
# --------------------------------------------------------------------------- #
def hash_password(password: str, *, salt: bytes | None = None, rounds: int = _PBKDF2_ROUNDS) -> str:
    """Return a ``pbkdf2_sha256$rounds$salt$hash`` string."""
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return "pbkdf2_sha256${}${}${}".format(
        rounds,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, stored: str) -> bool:
    """Constant-time check of ``password`` against a stored representation.

    Accepts a PBKDF2 hash or a plaintext value (development convenience only).
    """
    if not stored:
        return False
    if not stored.startswith("pbkdf2_sha256$"):
        return hmac.compare_digest(stored, password)
    try:
        _, rounds_s, salt_b64, hash_b64 = stored.split("$", 3)
        rounds = int(rounds_s)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
    except (ValueError, TypeError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(expected, digest)


# --------------------------------------------------------------------------- #
# FastAPI dependencies
# --------------------------------------------------------------------------- #
def _extract_api_key(request: Request, header_value: str | None) -> str:
    """Accept ``X-API-Key`` or ``Authorization: Bearer <key>``."""
    if header_value:
        return header_value.strip()
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def require_client(
    request: Request,
    header_value: str | None = Depends(api_key_header),
    session: Session = Depends(get_session),
) -> ApiClient:
    """Dependency: any authenticated, active API client."""
    presented = _extract_api_key(request, header_value)
    client = verify_api_key(session, presented)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No autorizado.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return client


def require_role(minimum: Role):
    """Build a dependency requiring at least ``minimum`` role."""

    def _dependency(client: ApiClient = Depends(require_client)) -> ApiClient:
        if not role_at_least(client.role, minimum):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permisos insuficientes.",
            )
        return client

    return _dependency


def require_admin_credentials(
    credentials: HTTPBasicCredentials | None = Depends(basic_auth),
) -> str:
    """Dependency for the HTML admin panel (HTTP Basic, no API keys)."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticacion requerida.",
            headers={"WWW-Authenticate": "Basic"},
        )
    expected_user = settings.admin_username
    stored = settings.admin_password_hash or settings.admin_password

    user_ok = hmac.compare_digest(expected_user, credentials.username)
    pass_ok = verify_password(credentials.password, stored)
    if not (user_ok and pass_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales invalidas.",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


# --------------------------------------------------------------------------- #
# Bootstrap
# --------------------------------------------------------------------------- #
def ensure_bootstrap_admin(session: Session) -> str | None:
    """Create the bootstrap admin client on first boot if configured.

    Returns the plaintext key when a new client was created (caller logs it
    once), else ``None``. Does nothing when clients already exist, so a leaked
    bootstrap secret cannot resurrect an account.
    """
    existing = session.execute(select(ApiClient).limit(1)).scalar_one_or_none()
    if existing is not None:
        return None
    if not settings.bootstrap_api_key:
        return None

    key = settings.bootstrap_api_key
    session.add(
        ApiClient(
            name="bootstrap-admin",
            role=Role.ADMIN.value,
            key_prefix=parse_key_prefix(key) or "bootstrap",
            key_hash=hash_api_key(key),
        )
    )
    session.commit()
    return key


__all__ = [
    "KEY_PREFIX",
    "generate_api_key",
    "hash_api_key",
    "hash_password",
    "parse_key_prefix",
    "require_admin_credentials",
    "require_client",
    "require_role",
    "ensure_bootstrap_admin",
    "verify_api_key",
    "verify_password",
]
