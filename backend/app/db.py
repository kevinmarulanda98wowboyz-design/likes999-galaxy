"""Persistence layer (SQLAlchemy 2.x).

Deliberately stores no player credentials of any kind. The only identifier kept
is the numeric UID, which is public in-game data. Every state transition is
also appended to ``AuditEvent`` so history cannot be silently rewritten.
"""

from __future__ import annotations

import datetime as dt
from typing import Iterator

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from .config import settings


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    pass


class LikeRequest(Base):
    __tablename__ = "like_requests"

    id: Mapped[int] = mapped_column(primary_key=True)

    uid: Mapped[str] = mapped_column(String(32), index=True)
    region: Mapped[str] = mapped_column(String(8), index=True)

    status: Mapped[str] = mapped_column(String(24), index=True)
    provider: Mapped[str] = mapped_column(String(64))
    provider_version: Mapped[str] = mapped_column(String(32), default="")
    source: Mapped[str] = mapped_column(String(24), default="api_client")

    requested_amount: Mapped[int] = mapped_column(Integer, default=0)
    likes_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes_added: Mapped[int | None] = mapped_column(Integer, nullable=True)

    provider_outcome: Mapped[str] = mapped_column(String(24), default="")
    verification_outcome: Mapped[str] = mapped_column(String(24), default="")
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    error_code: Mapped[str] = mapped_column(String(64), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")

    #: Raw provider payload with secrets redacted before storage.
    response_excerpt: Mapped[str] = mapped_column(Text, default="")

    client_ip: Mapped[str] = mapped_column(String(64), default="")
    idempotency_key: Mapped[str] = mapped_column(String(64), default="", index=True)

    #: Name of the authenticated API client that created this request. Lets us
    #: attribute traffic without storing the client's key.
    actor: Mapped[str] = mapped_column(String(64), default="")

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    events: Mapped[list["AuditEvent"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="AuditEvent.id"
    )

    __table_args__ = (
        Index("ix_requests_uid_region_created", "uid", "region", "created_at"),
    )

    @property
    def is_confirmed(self) -> bool:
        """True only when verified evidence exists. Never inferred from outcome."""
        return (
            self.status == "confirmado"
            and self.likes_before is not None
            and self.likes_after is not None
            and self.likes_after > self.likes_before
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "uid": self.uid,
            "region": self.region,
            "status": self.status,
            "provider": self.provider,
            "provider_version": self.provider_version,
            "source": self.source,
            "requested_amount": self.requested_amount,
            "likes_before": self.likes_before,
            "likes_after": self.likes_after,
            "likes_added": self.likes_added,
            "provider_outcome": self.provider_outcome,
            "verification_outcome": self.verification_outcome,
            "http_status": self.http_status,
            "latency_ms": self.latency_ms,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "response_excerpt": self.response_excerpt,
            "actor": self.actor,
            "is_confirmed": self.is_confirmed,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ApiClient(Base):
    """An authenticated API consumer.

    Only the HMAC digest of the key is stored (``key_hash``); the plaintext
    secret is shown exactly once at creation time and never persisted.
    """

    __tablename__ = "api_clients"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(16), default="operator")

    #: Public, non-secret identifier embedded in the key prefix (``k999_<prefix>``).
    key_prefix: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    #: HMAC-SHA256(pepper, secret) hex digest. Never the secret itself.
    key_hash: Mapped[str] = mapped_column(String(64), index=True)

    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_used_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def to_dict(self) -> dict:
        """Serialize without ever exposing ``key_hash`` or any secret."""
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "key_prefix": self.key_prefix,
            "active": self.active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
        }


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("like_requests.id"), index=True)

    from_status: Mapped[str] = mapped_column(String(24), default="")
    to_status: Mapped[str] = mapped_column(String(24))
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    request: Mapped[LikeRequest] = relationship(back_populates="events")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "request_id": self.request_id,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "detail": self.detail,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Follower(Base):
    """A voluntarily registered participant (FOLLOWER LAB).

    Privacy posture: the only identifier stored is the public in-game UID. No
    password, cookie, session token or personal data is ever requested or kept.
    ``declared_region`` is what the person told us; ``verified_region`` is what
    an authorized read-only source confirmed. They are separate columns on
    purpose so the two are never confused.

    Consent is recorded with a timestamp and can be withdrawn, which clears
    every identifying field and moves the row to ``deleted`` state (see
    ``app/followers.py``). The row itself is kept so the withdrawal stays
    auditable.
    """

    __tablename__ = "followers"

    id: Mapped[int] = mapped_column(primary_key=True)

    uid: Mapped[str] = mapped_column(String(32), index=True)
    #: What the participant said. Uppercase, from our allowlist.
    declared_region: Mapped[str] = mapped_column(String(8), default="", index=True)
    #: What an authorized source confirmed. Empty until confirmed; never guessed.
    verified_region: Mapped[str] = mapped_column(String(8), default="")

    nickname: Mapped[str] = mapped_column(String(64), default="")

    #: UID validation state: pendiente | validado | invalido | no_encontrado.
    validation_state: Mapped[str] = mapped_column(String(24), default="pendiente")
    validation_detail: Mapped[str] = mapped_column(String(200), default="")

    #: active | paused | deleted. Withdrawal sets ``deleted`` and clears consent.
    state: Mapped[str] = mapped_column(String(16), default="active", index=True)

    __table_args__ = (
        Index("ix_followers_uid_region", "uid", "declared_region"),
        # Enforce one active record per (uid, region) at the database level.
        # Application-level dedup alone loses a race: two concurrent requests
        # both read "not present" and both insert. The index excludes deleted
        # rows, whose uid is blanked, so they never collide with each other.
        Index(
            "uq_followers_active_uid_region",
            "uid",
            "declared_region",
            unique=True,
            sqlite_where=text("state != 'deleted'"),
            postgresql_where=text("state != 'deleted'"),
        ),
    )

    #: Consent is explicit and timestamped; there is no default "true".
    consent_given: Mapped[bool] = mapped_column(default=False)
    consent_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consent_reference: Mapped[str] = mapped_column(String(64), default="")

    #: Last counter value *observed* (never declared by a provider) and where.
    last_likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_likes_source: Mapped[str] = mapped_column(String(64), default="")
    last_observed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "uid": self.uid,
            "declared_region": self.declared_region,
            "verified_region": self.verified_region,
            "nickname": self.nickname,
            "validation_state": self.validation_state,
            "validation_detail": self.validation_detail,
            "state": self.state,
            "consent_given": self.consent_given,
            "consent_at": self.consent_at.isoformat() if self.consent_at else None,
            "last_likes": self.last_likes,
            "last_likes_source": self.last_likes_source,
            "last_observed_at": (
                self.last_observed_at.isoformat() if self.last_observed_at else None
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class FollowerEvent(Base):
    """Append-only history of relevant changes to a follower record."""

    __tablename__ = "follower_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    follower_id: Mapped[int] = mapped_column(ForeignKey("followers.id"), index=True)

    kind: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "follower_id": self.follower_id,
            "kind": self.kind,
            "detail": self.detail,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CounterObservation(Base):
    """A stored counter reading (LIKE VERIFICATION ENGINE).

    Deliberately keeps the *source* of every value. A reading produced by the
    same provider that dispatched likes is stored as ``provider_dispatch`` and
    can never be used to confirm anything.
    """

    __tablename__ = "counter_observations"

    id: Mapped[int] = mapped_column(primary_key=True)

    uid: Mapped[str] = mapped_column(String(32), index=True)
    region: Mapped[str] = mapped_column(String(8), default="")

    likes: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(32), index=True)
    source_detail: Mapped[str] = mapped_column(String(128), default="")

    #: Link to the request this observation helps evaluate, when applicable.
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("like_requests.id"), nullable=True, index=True
    )

    validity: Mapped[str] = mapped_column(String(16), default="valida")
    notes: Mapped[str] = mapped_column(Text, default="")

    #: Set when this row has already been used as a baseline, to prevent a
    #: single reading from being counted twice in different comparisons.
    used_as_baseline_for: Mapped[int | None] = mapped_column(Integer, nullable=True)

    observed_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        Index("ix_observations_uid_source_observed", "uid", "source", "observed_at"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "uid": self.uid,
            "region": self.region,
            "likes": self.likes,
            "source": self.source,
            "source_detail": self.source_detail,
            "request_id": self.request_id,
            "validity": self.validity,
            "notes": self.notes,
            "observed_at": self.observed_at.isoformat() if self.observed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class PublicSubmission(Base):
    """A like request created by an unauthenticated participant (PUBLIC PORTAL).

    A visitor has no account, so the request is addressed by an opaque tracking
    token instead of an id. Only the *hash* of that token is stored: the token
    itself is shown once, at creation. A leaked database therefore cannot be
    used to enumerate or read anyone's submissions.

    Consent is explicit and timestamped, exactly as in the Follower Lab, and can
    be withdrawn, which blanks the UID and moves the row to ``deleted``.
    """

    __tablename__ = "public_submissions"

    id: Mapped[int] = mapped_column(primary_key=True)

    #: SHA-256 of the tracking token. Indexed for lookup; never reversible.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    #: Public in-game UID. Blanked on withdrawal.
    uid: Mapped[str] = mapped_column(String(32), index=True)
    declared_region: Mapped[str] = mapped_column(String(8), default="")

    #: Lifecycle status, using the public vocabulary (recibida, en_cola, ...).
    status: Mapped[str] = mapped_column(String(24), default="recibida", index=True)

    requested_amount: Mapped[int] = mapped_column(Integer, default=0)
    provider: Mapped[str] = mapped_column(String(64), default="")
    provider_outcome: Mapped[str] = mapped_column(String(24), default="")
    verification_outcome: Mapped[str] = mapped_column(String(24), default="")
    likes_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes_added: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")

    #: Link to the internal request this submission produced, when applicable.
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("like_requests.id"), nullable=True, index=True
    )

    consent_given: Mapped[bool] = mapped_column(default=False)
    consent_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consent_reference: Mapped[str] = mapped_column(String(64), default="")

    #: active | deleted. Withdrawal sets ``deleted`` and clears the UID.
    state: Mapped[str] = mapped_column(String(16), default="active", index=True)

    client_ip: Mapped[str] = mapped_column(String(64), default="")

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "uid": self.uid,
            "declared_region": self.declared_region,
            "status": self.status,
            "requested_amount": self.requested_amount,
            "provider": self.provider,
            "provider_outcome": self.provider_outcome,
            "verification_outcome": self.verification_outcome,
            "likes_before": self.likes_before,
            "likes_after": self.likes_after,
            "likes_added": self.likes_added,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "request_id": self.request_id,
            "consent_given": self.consent_given,
            "consent_at": self.consent_at.isoformat() if self.consent_at else None,
            "state": self.state,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


_engine = create_engine(
    settings.database_url,
    echo=False,
    future=True,
    connect_args={"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {},
)

SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(bind=_engine)
    _apply_lightweight_migrations()


def _apply_lightweight_migrations() -> None:
    """Add columns introduced after a database was first created.

    SQLite has no ``ADD COLUMN IF NOT EXISTS``; we introspect and add what is
    missing. This keeps an existing phase-1 database usable without a full
    migration tool, which would be overkill for a prototype.
    """
    from sqlalchemy import inspect, text

    inspector = inspect(_engine)
    if "like_requests" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("like_requests")}
    additions = {"actor": "VARCHAR(64) DEFAULT ''"}
    for column, ddl in additions.items():
        if column not in existing:
            with _engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE like_requests ADD COLUMN {column} {ddl}"))


def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def reset_engine(database_url: str) -> None:
    """Rebind the engine. Used by tests to point at a throwaway database."""
    global _engine, SessionLocal
    _engine = create_engine(
        database_url,
        echo=False,
        future=True,
        connect_args={"check_same_thread": False}
        if database_url.startswith("sqlite")
        else {},
    )
    SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
