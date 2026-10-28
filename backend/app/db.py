"""Persistence layer (SQLAlchemy 2.x).

Deliberately stores no player credentials of any kind. The only identifier kept
is the numeric UID, which is public in-game data. Every state transition is
also appended to ``AuditEvent`` so history cannot be silently rewritten.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Iterator

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    event,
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

logger = logging.getLogger(__name__)

#: Name of the partial unique index that makes ``idempotency_key`` authoritative
#: at the database level. Kept in a constant so the model, the migration and the
#: tests all agree on one spelling.
IDEMPOTENCY_INDEX_NAME = "uq_requests_idempotency_key"

#: How long a blocked writer waits for a lock before SQLite gives up, in ms.
SQLITE_BUSY_TIMEOUT_MS = 5000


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
    #: Caller-supplied idempotency key. Scope is *global* across all requests:
    #: a key identifies one operation, whoever sends it. An empty string means
    #: "no key supplied" and is explicitly excluded from the uniqueness
    #: constraint below, because there can be many keyless requests.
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
        # Uniqueness of the idempotency key lives in the database, not in a
        # process lock, so it holds across connections *and* across workers.
        # The index is partial: rows with an empty key are keyless requests and
        # must not collide with each other. SQLite and PostgreSQL both support
        # partial indexes with this exact predicate.
        Index(
            IDEMPOTENCY_INDEX_NAME,
            "idempotency_key",
            unique=True,
            sqlite_where=text("idempotency_key != ''"),
            postgresql_where=text("idempotency_key != ''"),
        ),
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


class RevokedSession(Base):
    """A session token that logout invalidated (M21).

    Sessions stay stateless and signed; this table is the *shared* record that a
    specific token was closed, so a captured cookie cannot be replayed after the
    victim logs out. It lives in the same database the application already uses,
    so the revocation is visible to every worker and survives a restart, which
    the previous in-process set did not.

    Only the SHA-256 of the token is stored, never the token itself, so a leak of
    this table cannot be replayed as a session. ``expires_at`` mirrors the token's
    own expiry so rows can be pruned once the token would have expired anyway.
    """

    __tablename__ = "revoked_sessions"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[int] = mapped_column(Integer, index=True)
    revoked_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RateLimitCounter(Base):
    """A fixed-window request counter (M21).

    Replaces the in-process sliding window that was reset by every restart and
    multiplied by the number of workers. One row per ``(bucket, window_start)``;
    the window is one hour, aligned to the epoch, so the row set is bounded by
    the number of active buckets per hour and old rows are pruned.

    The bucket string is caller-composed (``admin-read:<client>``,
    ``admin-login:<ip>``, ``public-read:<ip>`` ...). No IP or client name beyond
    that opaque string is stored.
    """

    __tablename__ = "rate_limit_counters"

    bucket: Mapped[str] = mapped_column(String(160), primary_key=True)
    window_start: Mapped[int] = mapped_column(Integer, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


def _build_engine(database_url: str):
    """Create an engine, hardening SQLite against concurrent writers.

    ``busy_timeout`` makes a blocked writer wait for the lock instead of
    failing instantly with "database is locked". See :func:`_harden_sqlite` and
    :func:`begin_immediate` for how the admission path serialises.
    """
    is_sqlite = database_url.startswith("sqlite")
    engine = create_engine(
        database_url,
        echo=False,
        future=True,
        connect_args={"check_same_thread": False} if is_sqlite else {},
    )
    if is_sqlite:
        _harden_sqlite(engine)
    return engine


def _harden_sqlite(engine) -> None:
    """Give SQLite a bounded wait for the write lock.

    We deliberately keep pysqlite's default isolation behaviour: plain
    ``SELECT`` runs in autocommit and holds no lock, while DML starts an
    implicit transaction. That matters because the API-key authentication path
    does a read followed by a small write; forcing every transaction to
    ``BEGIN IMMEDIATE`` would make its read hold the write lock and deadlock
    under concurrency. The admission section opts into ``BEGIN IMMEDIATE``
    explicitly through :func:`begin_immediate`.
    """

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):  # pragma: no cover - driver callback
        cur = dbapi_conn.cursor()
        try:
            cur.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
        finally:
            cur.close()


def begin_immediate(session: Session) -> None:
    """Start an ``IMMEDIATE`` transaction for a read-then-write section.

    SQLite's default transaction is deferred: the write lock is taken at the
    first write, so two transactions can both read "no duplicate yet" and then
    both try to write. ``BEGIN IMMEDIATE`` takes the write lock up front, which
    serialises the section across connections *and* across processes.

    Any transaction already open on the session (for example the read done by
    API-key authentication) is ended first: SQLite has no nested ``BEGIN``, and
    the admission section owns its transaction. With pysqlite's default
    isolation a read-only statement holds no lock, so ending it discards no
    work.

    A no-op on non-SQLite backends, where ``BEGIN IMMEDIATE`` does not exist.
    """
    if session.get_bind().dialect.name != "sqlite":
        return
    if session.in_transaction():
        session.rollback()
    conn = session.connection()
    # Take the write lock now, before the first read of the section, so the
    # read and the insert that follows it are covered by one lock.
    conn.exec_driver_sql("BEGIN IMMEDIATE")


_engine = _build_engine(settings.database_url)

SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(bind=_engine)
    _apply_lightweight_migrations()


def _apply_lightweight_migrations() -> None:
    """Add columns and indexes introduced after a database was first created.

    SQLite has no ``ADD COLUMN IF NOT EXISTS`` and ``CREATE INDEX`` must be
    issued by hand for an existing table, so we introspect and add what is
    missing. This keeps an existing database usable without a full migration
    tool, which would be overkill for a prototype.

    Every step here is idempotent: running ``init_db`` twice is a no-op.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "like_requests" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("like_requests")}
    additions = {"actor": "VARCHAR(64) DEFAULT ''"}
    for column, ddl in additions.items():
        if column not in existing:
            with _engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE like_requests ADD COLUMN {column} {ddl}"))

    _ensure_idempotency_unique_index()


def _ensure_idempotency_unique_index() -> None:
    """Create the partial unique index on ``idempotency_key`` if missing.

    Refuses to proceed when the existing data would violate it: duplicates are
    reported (as counts and salted hashes, never as raw keys) and the caller is
    told to resolve them. No rows are ever deleted or rewritten here.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if IDEMPOTENCY_INDEX_NAME in {ix["name"] for ix in inspector.get_indexes("like_requests")}:
        return  # already present; re-running is a no-op

    duplicates = _find_duplicate_idempotency_keys()
    if duplicates:
        preview = ", ".join(
            f"{digest} (x{count})" for digest, count in duplicates[:10]
        )
        raise RuntimeError(
            "No se puede crear el indice unico de idempotencia: existen "
            f"{len(duplicates)} clave(s) duplicada(s) en like_requests. "
            "Resuelve los duplicados manualmente; la migracion no borra datos. "
            f"Claves (huella SHA-256, no el valor): {preview}"
        )

    with _engine.begin() as conn:
        conn.execute(
            text(
                f"CREATE UNIQUE INDEX IF NOT EXISTS {IDEMPOTENCY_INDEX_NAME} "
                "ON like_requests (idempotency_key) "
                "WHERE idempotency_key != ''"
            )
        )
    logger.info("Creado indice unico parcial %s", IDEMPOTENCY_INDEX_NAME)


def _find_duplicate_idempotency_keys() -> list[tuple[str, int]]:
    """Return ``(sha256_prefix, count)`` for each duplicated non-empty key.

    The raw key is never returned, so a conflict report cannot leak whatever a
    caller chose to send as an idempotency key.
    """
    import hashlib

    with _engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT idempotency_key, COUNT(*) AS n FROM like_requests "
                "WHERE idempotency_key != '' "
                "GROUP BY idempotency_key HAVING COUNT(*) > 1"
            )
        ).all()
    out: list[tuple[str, int]] = []
    for key, count in rows:
        digest = hashlib.sha256(str(key).encode("utf-8")).hexdigest()[:12]
        out.append((digest, int(count)))
    return out


def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def reset_engine(database_url: str) -> None:
    """Rebind the engine. Used by tests to point at a throwaway database."""
    global _engine, SessionLocal
    _engine = _build_engine(database_url)
    SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
