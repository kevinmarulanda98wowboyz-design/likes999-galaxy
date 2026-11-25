"""Human administrative operators for GRIID.

The public brand account (``oficial@griid.online``) is intentionally not an
operator and still has no password. An operator is a separate, auditable human
identity. This module owns that identity, its role and the one-time bootstrap
path used to create the first owner.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Iterable

from sqlalchemy import func, inspect, or_, select, text
from sqlalchemy.orm import Session

from .db import AdminOperator, PlatformAudit
from .security import hash_password, verify_password

ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ROLE_EDITOR = "editor"
ROLE_PUBLISHER = "publisher"
ROLE_VIEWER = "viewer"

ROLES = frozenset({ROLE_OWNER, ROLE_ADMIN, ROLE_EDITOR, ROLE_PUBLISHER, ROLE_VIEWER})
WRITE_ROLES = frozenset({ROLE_OWNER, ROLE_ADMIN, ROLE_EDITOR, ROLE_PUBLISHER})
PUBLISH_ROLES = frozenset({ROLE_OWNER, ROLE_ADMIN, ROLE_PUBLISHER})

SUBJECT_PREFIX = "operator:"
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,63}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 16


class OperatorError(Exception):
    """A rejected operator operation with a stable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _clean_username(value: object) -> str:
    username = str(value or "").strip()
    if not _USERNAME_RE.match(username):
        raise OperatorError(
            "username_invalido",
            "El usuario debe tener entre 3 y 64 caracteres y usar letras, números, punto, guion o guion bajo.",
        )
    return username


def _clean_email(value: object) -> str:
    email = str(value or "").strip().lower()
    if not email:
        return ""
    if len(email) > 255 or not _EMAIL_RE.match(email):
        raise OperatorError("email_invalido", "El identificador de acceso no es válido.")
    return email


def _clean_role(value: object) -> str:
    role = str(value or "").strip().lower()
    if role not in ROLES:
        raise OperatorError("rol_invalido", "El rol indicado no existe.")
    return role


def _require_password(value: object) -> str:
    password = str(value or "")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise OperatorError(
            "password_debil",
            f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.",
        )
    return password


def ensure_schema(engine) -> None:
    """Create the additive operator schema on an existing database.

    The project's normal path is Alembic. This helper exists for the already
    deployed database that predates the operator migration and has no Alembic
    stamp; it never recreates or deletes an existing table.
    """
    AdminOperator.__table__.create(bind=engine, checkfirst=True)
    inspector = inspect(engine)
    if "platform_audit" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("platform_audit")}
    if "operator_id" in columns:
        return
    with engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE platform_audit ADD COLUMN operator_id INTEGER")
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_platform_audit_operator_id "
                "ON platform_audit (operator_id)"
            )
        )


def subject_for(operator: AdminOperator) -> str:
    return f"{SUBJECT_PREFIX}{int(operator.id)}"


def get_by_subject(session: Session, subject: str | None) -> AdminOperator | None:
    if not subject or not subject.startswith(SUBJECT_PREFIX):
        return None
    raw_id = subject[len(SUBJECT_PREFIX) :]
    if not raw_id.isdigit():
        return None
    operator = session.get(AdminOperator, int(raw_id))
    return operator if operator is not None and operator.active else None


def find_by_login(session: Session, login: str) -> AdminOperator | None:
    clean = str(login or "").strip()
    if not clean:
        return None
    return session.execute(
        select(AdminOperator).where(
            or_(AdminOperator.username == clean, AdminOperator.email == clean.lower())
        )
    ).scalar_one_or_none()


def authenticate(session: Session, login: str, password: str) -> AdminOperator | None:
    operator = find_by_login(session, login)
    if operator is None or not operator.active:
        return None
    if not verify_password(str(password or ""), operator.password_hash or ""):
        return None
    operator.last_login_at = _utcnow()
    session.commit()
    return operator


def create_operator(
    session: Session,
    *,
    username: object,
    email: object,
    password: object,
    role: object = ROLE_OWNER,
    display_name: object = "",
    created_by_operator_id: int | None = None,
    must_change_password: bool = False,
    commit: bool = True,
) -> AdminOperator:
    clean_username = _clean_username(username)
    clean_email = _clean_email(email)
    clean_role = _clean_role(role)
    clean_password = _require_password(password)
    if session.execute(
        select(AdminOperator).where(AdminOperator.username == clean_username)
    ).scalar_one_or_none() is not None:
        raise OperatorError("usuario_existe", "Ese nombre de usuario ya existe.")
    if clean_email and session.execute(
        select(AdminOperator).where(func.lower(AdminOperator.email) == clean_email)
    ).scalar_one_or_none() is not None:
        raise OperatorError("email_existe", "Ese identificador ya está asociado a otra cuenta.")

    operator = AdminOperator(
        username=clean_username,
        email=clean_email,
        display_name=str(display_name or clean_username).strip()[:120],
        password_hash=hash_password(clean_password),
        role=clean_role,
        active=True,
        must_change_password=bool(must_change_password),
        created_at=_utcnow(),
        password_changed_at=_utcnow(),
        created_by_operator_id=created_by_operator_id,
    )
    session.add(operator)
    if commit:
        session.commit()
        session.refresh(operator)
    else:
        session.flush()
    return operator


def list_operators(session: Session) -> list[AdminOperator]:
    return list(
        session.execute(
            select(AdminOperator).order_by(AdminOperator.id.asc())
        ).scalars()
    )


def active_owner_count(session: Session) -> int:
    return int(
        session.execute(
            select(func.count())
            .select_from(AdminOperator)
            .where(
                AdminOperator.role == ROLE_OWNER,
                AdminOperator.active.is_(True),
            )
        ).scalar_one()
    )


def update_operator(
    session: Session,
    *,
    operator: AdminOperator,
    role: str | None = None,
    active: bool | None = None,
    display_name: str | None = None,
    commit: bool = True,
) -> AdminOperator:
    next_role = operator.role if role is None else _clean_role(role)
    next_active = bool(operator.active) if active is None else bool(active)
    if operator.role == ROLE_OWNER and (next_role != ROLE_OWNER or not next_active):
        if active_owner_count(session) <= 1:
            raise OperatorError(
                "ultimo_owner",
                "No se puede desactivar o degradar al último owner activo.",
            )
    operator.role = next_role
    operator.active = next_active
    if display_name is not None:
        operator.display_name = str(display_name).strip()[:120]
    if commit:
        session.commit()
    else:
        session.flush()
    return operator


def change_password(
    session: Session,
    *,
    operator: AdminOperator,
    new_password: object,
    commit: bool = True,
) -> None:
    operator.password_hash = hash_password(_require_password(new_password))
    operator.password_changed_at = _utcnow()
    operator.must_change_password = False
    if commit:
        session.commit()
    else:
        session.flush()


def record_operator_action(
    session: Session,
    *,
    operator: AdminOperator,
    action: str,
    target_type: str = "",
    target_id: int | None = None,
    detail: str = "",
    commit: bool = True,
) -> PlatformAudit:
    row = PlatformAudit(
        actor_id=None,
        operator_id=int(operator.id),
        action=action[:48],
        target_type=target_type[:24],
        target_id=target_id,
        detail=detail[:500],
        created_at=_utcnow(),
    )
    session.add(row)
    if commit:
        session.commit()
    else:
        session.flush()
    return row


__all__ = [
    "AdminOperator",
    "MIN_PASSWORD_LENGTH",
    "OperatorError",
    "PUBLISH_ROLES",
    "ROLE_ADMIN",
    "ROLE_EDITOR",
    "ROLE_OWNER",
    "ROLE_PUBLISHER",
    "ROLE_VIEWER",
    "ROLES",
    "SUBJECT_PREFIX",
    "WRITE_ROLES",
    "active_owner_count",
    "authenticate",
    "change_password",
    "create_operator",
    "ensure_schema",
    "find_by_login",
    "get_by_subject",
    "list_operators",
    "record_operator_action",
    "subject_for",
    "update_operator",
]
