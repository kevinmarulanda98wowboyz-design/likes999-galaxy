"""Privacy: erasure on withdrawal and the retention policy.

Two responsibilities live here, and they are deliberately in one place so the
"what we delete and when" rule has a single home:

1. **Erasure** (:func:`erase_submission`). When a participant withdraws consent,
   every personal field tied to their submission is cleared immediately, across
   *all* tables that hold it -- not just the portal row. It is idempotent:
   running it twice leaves the same, fully-erased state.

2. **Retention** (:func:`purge_expired_data`). Each category of stored record has
   a window; past it the record is removed. Every purge is idempotent and covers
   the related tables, so no personal data survives outside the policy.

What is *not* kept: no password, no session token, no plaintext tracking token,
no IP after withdrawal. What is kept, with a documented purpose, is the minimum
needed for reliability metrics: an anonymous request row (no UID, no IP) and the
audit trail of state changes, both bounded by their retention window.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .config import settings
from .db import CounterObservation, LikeRequest, PublicSubmission

logger = logging.getLogger(__name__)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


@dataclass
class PurgeReport:
    """How many rows each retention rule removed in one run."""

    public_submissions: int = 0
    like_requests: int = 0
    counter_observations: int = 0
    #: True when the run only *counted* what would be removed. The counts are
    #: then the candidates, and nothing was deleted or committed.
    dry_run: bool = False

    def to_dict(self) -> dict:
        return {
            "dry_run": self.dry_run,
            "public_submissions": self.public_submissions,
            "like_requests": self.like_requests,
            "counter_observations": self.counter_observations,
            "retention_days": {
                "public_submissions": settings.public_retention_days,
                "like_requests": settings.request_retention_days,
                "counter_observations": settings.observation_retention_days,
            },
        }


# --------------------------------------------------------------------------- #
# Erasure on withdrawal
# --------------------------------------------------------------------------- #
def _erase_request(session: Session, request_id: int | None) -> None:
    """Blank the personal fields of one internal request row.

    The row itself is kept, anonymous, so aggregate reliability metrics still
    work; ``uid`` and ``client_ip`` are the identifiers, so they are cleared, and
    so is any free text (an error body or provider excerpt) that could echo them.
    """
    if not request_id:
        return
    req = session.get(LikeRequest, request_id)
    if req is None:
        return
    _blank_request_fields(req)


def _blank_request_fields(req: LikeRequest) -> None:
    req.uid = ""
    req.client_ip = ""
    # The declared region is listed as personal data in the withdrawal promise
    # (``/privacidad`` and the consent text), so it is cleared with the UID. The
    # row keeps ``status`` so aggregate status/latency metrics still work, but no
    # longer matches a region filter or a same-uid+region dedup lookup.
    req.region = ""
    req.response_excerpt = ""
    req.error_message = ""
    req.idempotency_key = ""
    # The results of the operation belong to the participant too: the promise
    # says the counts are erased from every table. A withdrawn participant's
    # confirmed likes therefore drop out of ``confirmed_likes_total``.
    req.likes_before = None
    req.likes_after = None
    req.likes_added = None


def erase_submission(session: Session, row: PublicSubmission) -> None:
    """Erase every personal field tied to ``row``, transactionally and idempotently.

    Covers the portal row, the internal request it produced, *and* any other
    internal request row the same participant created for the same UID from the
    same client IP (for example a rejected duplicate attempt), plus any counter
    observation linked to those requests. Every field the withdrawal promise
    lists — UID, declared region, IP and the operation results — is cleared. The
    caller owns the commit, so the whole erasure lands as one transaction or not
    at all.
    """
    uid = row.uid
    client_ip = row.client_ip

    # 1. The portal row: blank every identifying and result field.
    row.uid = ""
    row.declared_region = ""
    row.consent_given = False
    row.consent_at = None
    row.consent_reference = ""
    row.likes_before = None
    row.likes_after = None
    row.likes_added = None
    row.error_message = ""
    # The client IP is personal data under GDPR/LGPD and is not needed once
    # consent is gone (rate limiting is keyed in process memory, not by row).
    row.client_ip = ""
    row.state = "deleted"
    row.updated_at = _utcnow()

    # 2. The internal request this submission produced (holds uid + client_ip).
    _erase_request(session, row.request_id)

    # 3. Every other request row the same participant created for the same UID
    #    from the same IP (rejected duplicates included), so no row of theirs is
    #    left holding the UID or the IP. Matching both fields keeps the erasure
    #    scoped to this participant and cannot touch another person's row.
    if uid and client_ip:
        others = list(
            session.execute(
                select(LikeRequest).where(
                    LikeRequest.uid == uid,
                    LikeRequest.client_ip == client_ip,
                )
            ).scalars().all()
        )
        other_ids = [r.id for r in others]
        for req in others:
            _blank_request_fields(req)
    else:
        other_ids = []

    # 4. Counter readings linked to any of those requests also carry the UID.
    linked_ids = [i for i in (other_ids + [row.request_id]) if i]
    if linked_ids:
        session.execute(
            update(CounterObservation)
            .where(CounterObservation.request_id.in_(linked_ids))
            .values(uid="", region="")
        )
    # A reading stored for this UID but not linked to a request is still the
    # participant's, so it is blanked by UID too.
    if uid:
        session.execute(
            update(CounterObservation)
            .where(CounterObservation.uid == uid)
            .values(uid="", region="")
        )

    # The token hash is kept on purpose: it is a one-way hash of a secret only
    # the participant holds, is not personal data on its own, and lets a repeated
    # withdrawal find the row again and stay idempotent.
    session.flush()


# --------------------------------------------------------------------------- #
# Retention
# --------------------------------------------------------------------------- #
def purge_public_submissions(
    session: Session,
    *,
    retention_days: int | None = None,
    now: dt.datetime | None = None,
    dry_run: bool = False,
) -> int:
    """Delete portal submissions past their retention window.

    Two categories, one window:

    * ``deleted`` rows, aged from the withdrawal (``updated_at``), so the residual
      audit row survives ``public_retention_days`` after the withdrawal;
    * ``active`` rows, aged from creation (``created_at``), so a submission that
      was never withdrawn does not live forever.

    ``retention_days=0`` disables purging. Idempotent: a second run finds nothing.
    With ``dry_run=True`` the matching rows are counted but not deleted and the
    transaction is rolled back, so a preview has no side effect.
    """
    days = settings.public_retention_days if retention_days is None else retention_days
    if days <= 0:
        return 0
    cutoff = (now or _utcnow()) - dt.timedelta(days=days)
    ids = list(
        session.execute(
            select(PublicSubmission.id).where(
                PublicSubmission.state == "deleted",
                PublicSubmission.updated_at < cutoff,
            )
        ).scalars().all()
    )
    ids += list(
        session.execute(
            select(PublicSubmission.id).where(
                PublicSubmission.state != "deleted",
                PublicSubmission.created_at < cutoff,
            )
        ).scalars().all()
    )
    if not ids:
        return 0
    if dry_run:
        # Nothing is written; roll back so the read-only preview leaves no trace.
        session.rollback()
        return len(ids)
    session.execute(delete(PublicSubmission).where(PublicSubmission.id.in_(ids)))
    session.commit()
    return len(ids)


def purge_like_requests(
    session: Session,
    *,
    retention_days: int | None = None,
    now: dt.datetime | None = None,
    dry_run: bool = False,
) -> int:
    """Delete internal request rows past their window, with their children.

    A request row holds a UID and the client IP, so it is deleted outright once
    past ``request_retention_days``. Before deleting, its dependent rows are
    handled so nothing is orphaned and no other record is destroyed early:

    * ``audit_events`` are deleted with the request (they only describe it);
    * ``public_submissions`` referencing it keep the row but lose the link
      (they have their own retention);
    * ``counter_observations`` referencing it keep the reading but lose the link.

    Idempotent. ``retention_days=0`` disables purging. ``dry_run=True`` counts
    the candidates and rolls back without touching anything.
    """
    days = settings.request_retention_days if retention_days is None else retention_days
    if days <= 0:
        return 0
    cutoff = (now or _utcnow()) - dt.timedelta(days=days)
    ids = list(
        session.execute(
            select(LikeRequest.id).where(LikeRequest.created_at < cutoff)
        ).scalars().all()
    )
    if not ids:
        return 0
    if dry_run:
        session.rollback()
        return len(ids)
    from .db import AuditEvent

    session.execute(delete(AuditEvent).where(AuditEvent.request_id.in_(ids)))
    session.execute(
        update(PublicSubmission)
        .where(PublicSubmission.request_id.in_(ids))
        .values(request_id=None)
    )
    session.execute(
        update(CounterObservation)
        .where(CounterObservation.request_id.in_(ids))
        .values(request_id=None)
    )
    session.execute(delete(LikeRequest).where(LikeRequest.id.in_(ids)))
    session.commit()
    return len(ids)


def purge_counter_observations(
    session: Session,
    *,
    retention_days: int | None = None,
    now: dt.datetime | None = None,
    dry_run: bool = False,
) -> int:
    """Delete stored counter readings past their window.

    A reading carries a UID, so it is bounded independently of any request.
    Idempotent. ``retention_days=0`` disables purging. ``dry_run=True`` counts
    the candidates and rolls back without touching anything.
    """
    days = (
        settings.observation_retention_days if retention_days is None else retention_days
    )
    if days <= 0:
        return 0
    cutoff = (now or _utcnow()) - dt.timedelta(days=days)
    ids = list(
        session.execute(
            select(CounterObservation.id).where(CounterObservation.observed_at < cutoff)
        ).scalars().all()
    )
    if not ids:
        return 0
    if dry_run:
        session.rollback()
        return len(ids)
    session.execute(delete(CounterObservation).where(CounterObservation.id.in_(ids)))
    session.commit()
    return len(ids)


def purge_expired_data(
    session: Session, *, now: dt.datetime | None = None, dry_run: bool = False
) -> PurgeReport:
    """Apply every retention rule once and report what was removed.

    Order matters: requests are purged after submissions so a submission that is
    still inside its own window is not left pointing at a request that has just
    disappeared. Any failure is logged with the category and re-raised so the
    caller (and the operator) sees that a purge did not complete, instead of a
    silent partial run.

    ``dry_run=True`` counts what each rule *would* remove and deletes nothing; the
    report's ``dry_run`` flag is set so a consumer can never mistake a preview for
    a real purge.
    """
    report = PurgeReport(dry_run=dry_run)
    for label, fn in (
        ("public_submissions", purge_public_submissions),
        ("like_requests", purge_like_requests),
        ("counter_observations", purge_counter_observations),
    ):
        try:
            count = fn(session, now=now, dry_run=dry_run)
        except Exception:
            session.rollback()
            logger.exception("Fallo al purgar %s; no se completo la retencion.", label)
            raise
        setattr(report, label, count)
    return report


def controller_configured() -> bool:
    """True only when the operator has filled in the data-controller identity.

    Used to gate the privacy page's honesty and to block public-beta approval:
    we must never invent a legal identity.
    """
    return bool(settings.privacy_controller_name and settings.privacy_controller_contact)


__all__ = [
    "PurgeReport",
    "controller_configured",
    "erase_submission",
    "purge_counter_observations",
    "purge_expired_data",
    "purge_like_requests",
    "purge_public_submissions",
]
