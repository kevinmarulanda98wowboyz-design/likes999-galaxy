"""Shared, persistent state for session revocation and rate limiting (M21).

Why this exists
---------------
Mission 20 left two backstops in process memory: the set of revoked session
tokens and the sliding-window rate-limit counters. Both were honest about their
limit -- they were reset by every restart and multiplied by the number of
workers, so a logged-out cookie could be replayed by a sibling worker and a
brute-force client got ``limit`` attempts per worker.

This module moves both to the database the application already uses. That gives
one shared, persistent view: a revocation or a spent budget is visible to every
worker and survives a restart, with no new service (no Redis) and no new
dependency.

Design
------
* **Atomic.** The rate-limit counter is a single ``INSERT ... ON CONFLICT DO
  UPDATE ... RETURNING`` statement, so two workers racing on the same bucket
  cannot both read "under the limit" and both write. The syntax is accepted
  unchanged by SQLite (>= 3.24) and PostgreSQL, so no dialect branch is needed.
* **Bounded.** Revocations are pruned once the token would have expired anyway;
  counters are pruned once their window has passed. Pruning is throttled so it
  runs at most once per :data:`PRUNE_INTERVAL_SECONDS` per process.
* **No secrets stored.** A revocation is keyed by ``sha256(token)``; a counter is
  keyed by an opaque bucket string. Neither the token nor anything more than the
  caller's bucket string is persisted.

Callers keep a process-local fallback for the case where the database write
fails. That is a genuine weakening and is documented where it is used: the
fallback only ever sees revocations and hits made in *this* process.
"""

from __future__ import annotations

import logging
import threading
import time

from sqlalchemy import text

from . import db as db_module

logger = logging.getLogger(__name__)

#: Length of one rate-limit window, in seconds. Aligned to the epoch so every
#: process agrees on the same window boundaries without coordination.
WINDOW_SECONDS = 3600

#: Longest window any caller uses. Rows must survive at least this long, not
#: just one default window, or daily counters would be pruned after an hour.
MAX_WINDOW_SECONDS = 86_400

#: Minimum seconds between two pruning sweeps in one process.
PRUNE_INTERVAL_SECONDS = 300

_prune_lock = threading.Lock()
_last_prune = 0.0


def _maybe_prune(now: float) -> None:
    """Delete expired rows, at most once per :data:`PRUNE_INTERVAL_SECONDS`.

    Throttled with a process-local timestamp. Redundant sweeps across processes
    are harmless (the deletes are idempotent), so this needs no shared lock.
    """
    global _last_prune
    with _prune_lock:
        if now - _last_prune < PRUNE_INTERVAL_SECONDS:
            return
        _last_prune = now
    try:
        with db_module.SessionLocal() as session:
            session.execute(
                text("DELETE FROM revoked_sessions WHERE expires_at <= :now"),
                {"now": int(now)},
            )
            session.execute(
                text(
                    "DELETE FROM rate_limit_counters WHERE window_start < :cutoff"
                ),
                {"cutoff": int(now) - MAX_WINDOW_SECONDS},
            )
            session.commit()
    except Exception:  # pragma: no cover - defensive; a failed sweep is harmless
        logger.warning("No se pudo podar el estado compartido; se reintentara.")


def reset_shared_state_for_tests() -> None:
    """Clear both tables. Test-only helper; not part of the API.

    Best-effort: a test that never created the tables (no ``init_db``) simply
    has nothing to clear, which is not an error, so the failure is logged and
    swallowed rather than raised.
    """
    global _last_prune
    with _prune_lock:
        _last_prune = 0.0
    try:
        with db_module.SessionLocal() as session:
            session.execute(text("DELETE FROM revoked_sessions"))
            session.execute(text("DELETE FROM rate_limit_counters"))
            session.commit()
    except Exception as exc:
        logger.debug("Estado compartido no limpiado (tablas ausentes?): %s", exc)


# --------------------------------------------------------------------------- #
# Session revocation
# --------------------------------------------------------------------------- #
def is_session_revoked(digest: str, *, now: int | None = None) -> bool:
    """True when ``digest`` (a token's SHA-256) was revoked and is unexpired."""
    moment = int(time.time()) if now is None else now
    with db_module.SessionLocal() as session:
        row = session.execute(
            text(
                "SELECT 1 FROM revoked_sessions "
                "WHERE digest = :digest AND expires_at > :now"
            ),
            {"digest": digest, "now": moment},
        ).first()
    return row is not None


def revoke_session_digest(digest: str, expires_at: int) -> None:
    """Record ``digest`` as revoked until ``expires_at`` (epoch seconds)."""
    with db_module.SessionLocal() as session:
        session.execute(
            text(
                "INSERT INTO revoked_sessions (digest, expires_at, revoked_at) "
                "VALUES (:digest, :expires_at, :revoked_at) "
                "ON CONFLICT (digest) DO NOTHING"
            ),
            {
                "digest": digest,
                "expires_at": int(expires_at),
                "revoked_at": time.strftime(
                    "%Y-%m-%d %H:%M:%S", time.gmtime()
                ),
            },
        )
        session.commit()
    _maybe_prune(time.time())


# --------------------------------------------------------------------------- #
# Rate limiting
# --------------------------------------------------------------------------- #
def check_and_increment(
    bucket: str,
    limit: int,
    *,
    window_seconds: int = WINDOW_SECONDS,
    now: int | None = None,
    window_start: int | None = None,
) -> tuple[bool, int]:
    """Atomically count one hit in ``bucket`` and report whether it is allowed.

    Returns ``(allowed, retry_after_seconds)``; ``retry_after_seconds`` is 0 when
    allowed. The counter is incremented even when the call is refused, so the
    budget cannot be "reset" by hammering the endpoint.

    ``now`` (Unix seconds) is injectable so tests can advance the clock
    deterministically instead of sleeping. Production always uses the wall clock.
    ``window_start`` overrides the epoch-aligned boundary for callers whose day
    does not start at UTC midnight (for example, likesffx resets at 13:00 BRT).

    Raises whatever the database raises: the caller owns the fallback policy.
    """
    if limit <= 0:
        return True, 0

    moment = int(time.time()) if now is None else int(now)
    if window_start is None:
        window_start = (moment // window_seconds) * window_seconds
    else:
        window_start = int(window_start)
    with db_module.SessionLocal() as session:
        count = session.execute(
            text(
                "INSERT INTO rate_limit_counters (bucket, window_start, count) "
                "VALUES (:bucket, :window_start, 1) "
                "ON CONFLICT (bucket, window_start) "
                "DO UPDATE SET count = count + 1 "
                "RETURNING count"
            ),
            {"bucket": bucket, "window_start": window_start},
        ).scalar_one()
        session.commit()

    # Prune against the *same* instant the counter was written at, so an
    # injected clock (tests) and the wall clock (production) stay consistent and
    # a sweep can never delete rows that belong to the window just written.
    _maybe_prune(moment)

    if count <= limit:
        return True, 0
    retry = window_start + window_seconds - moment
    return False, max(1, retry)


def peek(
    bucket: str,
    *,
    window_seconds: int = WINDOW_SECONDS,
    now: int | None = None,
    window_start: int | None = None,
) -> int:
    """Lectura del contador de la ventana actual, **sin incrementarlo**.

    Existe para informar de la cuota restante (T-49). Un fallo de base no debe
    tumbar la pantalla: se propaga al llamador, que decide (la cadena de
    despacho trata "sin lectura" como "cuota desconocida", nunca como "hay
    cuota"). ``window_start`` permite ventanas que no empiezan a medianoche UTC.
    """
    moment = int(time.time()) if now is None else int(now)
    if window_start is None:
        window_start = (moment // window_seconds) * window_seconds
    else:
        window_start = int(window_start)
    with db_module.SessionLocal() as session:
        value = session.execute(
            text(
                "SELECT count FROM rate_limit_counters"
                " WHERE bucket = :bucket AND window_start = :window_start"
            ),
            {"bucket": bucket, "window_start": window_start},
        ).scalar()
    return int(value or 0)
