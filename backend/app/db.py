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
            "is_confirmed": self.is_confirmed,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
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
