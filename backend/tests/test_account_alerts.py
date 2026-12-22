"""Avisos de cuentas Garena: token próximo a caducar o revinculación."""

from __future__ import annotations

from sqlalchemy import select

from app import notifications
from app.db import AppNotification, User


def _user(session, email: str = "cuenta@example.com") -> User:
    user = User(email=email, display_name="Cuenta")
    session.add(user)
    session.commit()
    return user


def test_expiring_and_relink_accounts_create_notifications(session):
    user = _user(session)
    now = 1_800_000_000
    accounts = [
        {"alias": "cuenta-1", "status": "activo", "state": "active", "jwt_exp": now + 600},
        {"alias": "cuenta-2", "status": "needs_relink", "state": "needs_relink", "jwt_exp": 0},
        {"alias": "cuenta-3", "status": "activo", "state": "active", "jwt_exp": now + 7200},
    ]

    assert notifications.notify_account_alerts(session, user.id, accounts, now=now) == 2

    rows = session.execute(
        select(AppNotification)
        .where(AppNotification.user_id == user.id)
        .order_by(AppNotification.id)
    ).scalars().all()
    assert [row.kind for row in rows] == ["cuenta", "cuenta"]
    assert [row.title for row in rows] == [
        "El token de cuenta-1 caduca pronto",
        "Revincular cuenta-2",
    ]
    assert all(row.link == "/perfil/potenciador" for row in rows)

    # La misma cuenta y el mismo vencimiento no generan otra alerta.
    assert notifications.notify_account_alerts(session, user.id, accounts, now=now) == 0


def test_a_renewed_account_can_warn_again_with_a_new_expiry(session):
    user = _user(session)
    now = 1_800_000_000
    account = {"alias": "cuenta-1", "status": "activo", "state": "active", "jwt_exp": now + 600}

    assert notifications.notify_account_alerts(session, user.id, [account], now=now) == 1
    account["jwt_exp"] = now + 1800
    assert notifications.notify_account_alerts(session, user.id, [account], now=now) == 1


def test_quarantined_account_warns_before_it_is_unlinked(session):
    user = _user(session)
    now = 1_800_000_000
    account = {
        "alias": "cuenta-1",
        "status": "activo",
        "state": "quarantine",
        "jwt_exp": now + 7200,
    }

    assert notifications.notify_account_alerts(session, user.id, [account], now=now) == 1
    row = session.execute(
        select(AppNotification).where(AppNotification.user_id == user.id)
    ).scalar_one()
    assert row.title == "La cuenta cuenta-1 necesita atención"


def test_an_account_outside_the_window_is_silent(session):
    user = _user(session)
    now = 1_800_000_000
    account = {"alias": "cuenta-1", "status": "activo", "state": "active", "jwt_exp": now + 7200}

    assert notifications.notify_account_alerts(session, user.id, [account], now=now) == 0
