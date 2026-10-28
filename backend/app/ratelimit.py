"""Rate limiting for administrative reads and public access (M21).

Why this exists
---------------
The participant registry can be listed by any authenticated client, including
``viewer``. Authentication alone does not stop a low-privilege key from walking
the whole table a page at a time, which is enumeration. This module adds a
per-client cap on administrative reads as a second line of defence, and the same
mechanism caps public reads/writes and admin login attempts per source IP.

Storage
-------
The counter is a fixed one-hour window persisted in the application's own
database (``RateLimitCounter``, see :mod:`app.shared_state`). Every worker shares
one view, the budget survives a restart, and the increment is a single atomic
``INSERT ... ON CONFLICT DO UPDATE ... RETURNING`` so two workers cannot both
read "under the limit". Expired windows are pruned.

If the database write fails, this falls back to a per-process sliding window so
the endpoint keeps working rather than failing open. That fallback is a real
weakening -- it is per process and lost on restart -- and is only reached when
the database itself is unavailable, at which point most of the app is degraded
anyway.
"""

from __future__ import annotations

import collections
import datetime as dt
import logging
import threading

from .config import settings
from . import shared_state

logger = logging.getLogger(__name__)

#: Fallback only: client name -> request timestamps within the current window.
_HITS: dict[str, collections.deque[dt.datetime]] = {}
_LOCK = threading.Lock()

WINDOW = dt.timedelta(hours=1)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _fallback_check(bucket: str, limit: int) -> tuple[bool, int]:
    """Per-process sliding-window fallback used only when the DB is unavailable."""
    now = _utcnow()
    with _LOCK:
        window = _HITS.setdefault(bucket, collections.deque())
        cutoff = now - WINDOW
        while window and window[0] < cutoff:
            window.popleft()
        if len(window) >= limit:
            retry_after = int((window[0] + WINDOW - now).total_seconds()) + 1
            return False, max(1, retry_after)
        window.append(now)
        return True, 0


def check_bucket(bucket: str, limit: int) -> tuple[bool, int]:
    """Record one hit in ``bucket`` and report whether it is allowed.

    ``bucket`` is an opaque string the caller composes (e.g. ``admin:<client>``
    or ``public-read:<ip>``). Separate prefixes give separate budgets.
    Returns ``(allowed, retry_after_seconds)``; ``retry_after_seconds`` is 0 when
    the call is allowed.
    """
    if limit <= 0:
        return True, 0
    try:
        return shared_state.check_and_increment(bucket, limit)
    except Exception:  # pragma: no cover - defensive; DB unavailable
        logger.warning(
            "Limitador persistente no disponible; se usa el respaldo por proceso."
        )
        return _fallback_check(bucket, limit)


def check_admin_read(client_name: str, *, limit: int | None = None) -> tuple[bool, int]:
    """Record one administrative read and report whether it is allowed.

    Returns ``(allowed, retry_after_seconds)``. ``retry_after_seconds`` is 0
    when the call is allowed.
    """
    cap = settings.admin_reads_per_hour if limit is None else limit
    return check_bucket(f"admin-read:{client_name}", cap)


def check_public_read(ip: str, *, limit: int | None = None) -> tuple[bool, int]:
    """Rate-limit an unauthenticated read (profile lookup, status check)."""
    cap = settings.public_reads_per_hour if limit is None else limit
    return check_bucket(f"public-read:{ip or 'sin-ip'}", cap)


def check_public_write(ip: str, *, limit: int | None = None) -> tuple[bool, int]:
    """Rate-limit an unauthenticated write (submission, consent, withdrawal)."""
    cap = settings.public_writes_per_hour if limit is None else limit
    return check_bucket(f"public-write:{ip or 'sin-ip'}", cap)


def check_login_attempt(ip: str, *, limit: int | None = None) -> tuple[bool, int]:
    """Rate-limit admin login attempts, per source IP.

    A login endpoint with no cap lets an attacker try passwords as fast as the
    network allows. This is the same in-memory backstop as the other limits: it
    slows brute force down, it does not make the password itself stronger.
    """
    cap = settings.admin_login_attempts_per_hour if limit is None else limit
    return check_bucket(f"admin-login:{ip or 'sin-ip'}", cap)


def reset_rate_limits_for_tests(*, shared: bool = True) -> None:
    """Clear counters. Test-only.

    ``shared=True`` (default) also clears the shared database table; use it only
    once the engine points at a throwaway database. ``shared=False`` clears just
    the in-process fallback, which is safe to call at any time.
    """
    with _LOCK:
        _HITS.clear()
    if shared:
        shared_state.reset_shared_state_for_tests()
