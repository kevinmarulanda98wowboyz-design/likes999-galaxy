"""In-process rate limiting for administrative reads.

Why this exists
---------------
The participant registry can be listed by any authenticated client, including
``viewer``. Authentication alone does not stop a low-privilege key from walking
the whole table a page at a time, which is enumeration. This module adds a
per-client cap on administrative reads as a second line of defence.

Scope and honesty
-----------------
The counter lives in process memory. It is a backstop, not a distributed
guarantee: behind several workers each holds its own count, so the effective
limit is ``admin_reads_per_hour`` per worker, not globally. Moving this to a
shared store (Redis) is the documented next step. It is deliberately simple:
one sliding window per client, no persistence, no external calls.
"""

from __future__ import annotations

import collections
import datetime as dt
import threading

from .config import settings

#: client name -> list of request timestamps within the current window.
_HITS: dict[str, collections.deque[dt.datetime]] = {}
_LOCK = threading.Lock()

WINDOW = dt.timedelta(hours=1)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def check_bucket(bucket: str, limit: int) -> tuple[bool, int]:
    """Record one hit in ``bucket`` and report whether it is allowed.

    ``bucket`` is an opaque string the caller composes (e.g. ``admin:<client>``
    or ``public-read:<ip>``). Separate prefixes give separate budgets.
    Returns ``(allowed, retry_after_seconds)``; ``retry_after_seconds`` is 0 when
    the call is allowed.
    """
    if limit <= 0:
        return True, 0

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


def reset_rate_limits_for_tests() -> None:
    """Clear all counters. Test-only helper; not part of the API."""
    with _LOCK:
        _HITS.clear()
