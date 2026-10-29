"""Persistence and orchestration for the LIKE VERIFICATION ENGINE.

This module connects the pure logic in :mod:`app.verification` to the database.
It exists so the rules about *what counts as evidence* are enforced where the
data is written, not only where it is read:

* A ``provider_dispatch`` reading is stored, but the comparison will never let
  it confirm anything.
* Duplicate readings (same uid, source, value, within a short window) are
  rejected rather than stored twice.
* The latest reading for a (uid, source) pair can be fetched to act as the
  "before" of a later comparison.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import CounterObservation
from .verification import (
    INDEPENDENT_SOURCES,
    LikeVerificationEngine,
    Observation,
    ObservationSource,
    ObservationValidity,
    VerificationPolicy,
    VerificationResult,
)

#: Two readings from the same source, uid and value inside this window are
#: treated as the same observation arriving twice.
DUPLICATE_WINDOW_SECONDS = 30

#: Cap on how many rows a single history query may return.
MAX_HISTORY = 200


class VerificationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _as_utc(value: dt.datetime | None) -> dt.datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value


def _row_to_observation(row: CounterObservation) -> Observation:
    try:
        source = ObservationSource(row.source)
    except ValueError:
        # An unknown source is never independent; map it to the non-independent
        # bucket rather than crashing on stored data.
        source = ObservationSource.PROVIDER_DISPATCH
    try:
        validity = ObservationValidity(row.validity)
    except ValueError:
        validity = ObservationValidity.INCONSISTENTE
    return Observation(
        uid=row.uid,
        region=row.region,
        likes=row.likes,
        source=source,
        source_detail=row.source_detail,
        observed_at=_as_utc(row.observed_at) or _utcnow(),
        request_id=row.request_id,
        partial=validity is ObservationValidity.PARCIAL,
        validity=validity,
        notes=tuple(filter(None, (row.notes or "").split("|"))),
    )


def record_observation(
    session: Session,
    *,
    uid: str,
    region: str,
    likes: int,
    source: str,
    source_detail: str = "",
    request_id: int | None = None,
    observed_at: dt.datetime | None = None,
    partial: bool = False,
    engine: LikeVerificationEngine | None = None,
) -> CounterObservation:
    """Store one counter reading, after assessing its validity.

    Raises :class:`VerificationError` for a malformed value or an exact
    duplicate arriving within the duplicate window.
    """
    if not isinstance(likes, int) or isinstance(likes, bool):
        raise VerificationError("contador_invalido", "El contador debe ser un entero.")
    if likes < 0:
        raise VerificationError("contador_invalido", "El contador no puede ser negativo.")
    if not source:
        raise VerificationError(
            "fuente_requerida",
            "Toda observacion debe indicar su fuente; no se guardan valores sin procedencia.",
        )
    try:
        ObservationSource(source)
    except ValueError:
        raise VerificationError(
            "fuente_desconocida",
            f"Fuente de observacion no reconocida: {source}.",
        )

    when = observed_at or _utcnow()
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)

    # Duplicate suppression: same uid+source+value within a short window.
    window_start = when - dt.timedelta(seconds=DUPLICATE_WINDOW_SECONDS)
    duplicate = session.execute(
        select(CounterObservation).where(
            CounterObservation.uid == uid,
            CounterObservation.source == source,
            CounterObservation.likes == likes,
            CounterObservation.observed_at >= window_start,
            CounterObservation.observed_at <= when,
        )
    ).scalars().first()
    if duplicate is not None:
        raise VerificationError(
            "observacion_duplicada",
            "Ya existe una observacion identica reciente para este UID y fuente.",
        )

    eng = engine or LikeVerificationEngine()
    assessed = eng.assess(
        Observation(
            uid=uid,
            region=region,
            likes=likes,
            source=ObservationSource(source),
            source_detail=source_detail,
            observed_at=when,
            request_id=request_id,
            partial=partial,
        ),
        now=when,
    )

    row = CounterObservation(
        uid=uid,
        region=region,
        likes=likes,
        source=source,
        source_detail=str(source_detail or "")[:128],
        request_id=request_id,
        validity=assessed.validity.value,
        notes="|".join(assessed.notes)[:2000],
        observed_at=when,
    )
    session.add(row)
    session.commit()
    return row


def latest_for_source(
    session: Session, *, uid: str, source: str
) -> CounterObservation | None:
    return (
        session.execute(
            select(CounterObservation)
            .where(CounterObservation.uid == uid, CounterObservation.source == source)
            .order_by(CounterObservation.observed_at.desc(), CounterObservation.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )


def history(
    session: Session, *, uid: str, limit: int = 50
) -> list[CounterObservation]:
    limit = max(1, min(MAX_HISTORY, int(limit)))
    return list(
        session.execute(
            select(CounterObservation)
            .where(CounterObservation.uid == uid)
            .order_by(CounterObservation.observed_at.desc(), CounterObservation.id.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )


def evaluate_request(
    session: Session,
    *,
    uid: str,
    before_id: int | None,
    after_id: int | None,
    engine: LikeVerificationEngine | None = None,
) -> VerificationResult:
    """Compare two stored observations by id and return an honest verdict."""
    before = session.get(CounterObservation, before_id) if before_id else None
    after = session.get(CounterObservation, after_id) if after_id else None
    if before_id and before is None:
        raise VerificationError("observacion_no_encontrada", f"No existe la observacion {before_id}.")
    if after_id and after is None:
        raise VerificationError("observacion_no_encontrada", f"No existe la observacion {after_id}.")
    if before is not None and before.uid != uid:
        raise VerificationError("uid_incoherente", "La observacion previa no es de ese UID.")
    if after is not None and after.uid != uid:
        raise VerificationError("uid_incoherente", "La observacion posterior no es de ese UID.")

    eng = engine or LikeVerificationEngine()
    return eng.compare(
        _row_to_observation(before) if before else None,
        _row_to_observation(after) if after else None,
    )


def record_from_profile(
    session: Session,
    *,
    fetch,
    uid: str,
    region: str = "",
    returns_real_data: bool = True,
    engine: LikeVerificationEngine | None = None,
) -> CounterObservation:
    """Persist a counter observation derived from a read-only profile fetch.

    This is the legitimate, automatic half of the like mechanism: turning an
    independent profile read into a stored reading. It refuses to store a
    reading that could not confirm a delivery (no counter, sample source,
    incomplete fetch), so the database never gains a value that would later be
    mistaken for evidence.
    """
    from .counter_source import observe_counter

    candidate = observe_counter(
        fetch, uid=uid, region=region, returns_real_data=returns_real_data
    )
    if not candidate.eligible_for_confirmation:
        raise VerificationError("lectura_no_elegible", candidate.reason)
    return record_observation(
        session,
        uid=candidate.uid,
        region=candidate.region,
        likes=int(candidate.likes),
        source=candidate.source,
        source_detail=candidate.source_detail,
        observed_at=candidate.observed_at,
        partial=candidate.partial,
        engine=engine,
    )


def describe_engine(engine: LikeVerificationEngine | None = None) -> dict:
    eng = engine or LikeVerificationEngine()
    return {
        "policy": {
            "max_baseline_age_seconds": eng.policy.max_baseline_age_seconds,
            "max_after_age_seconds": eng.policy.max_after_age_seconds,
            "max_plausible_jump": eng.policy.max_plausible_jump,
        },
        "independent_sources": sorted(s.value for s in INDEPENDENT_SOURCES),
        "duplicate_window_seconds": DUPLICATE_WINDOW_SECONDS,
        "note": (
            "Una lectura cuyo origen sea el propio proveedor que envio nunca "
            "confirma una entrega; como maximo produce 'inconcluso'."
        ),
    }


__all__ = [
    "DUPLICATE_WINDOW_SECONDS",
    "MAX_HISTORY",
    "VerificationError",
    "describe_engine",
    "evaluate_request",
    "history",
    "latest_for_source",
    "record_from_profile",
    "record_observation",
]
