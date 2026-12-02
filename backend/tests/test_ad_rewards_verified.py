"""Contrato de anuncios recompensados verificados por proveedor.

Estas pruebas no activan anuncios reales ni tocan producción. Fijan la regla
central: sin una firma de proveedor válida, fresca y de un solo uso, Wallet 2.0
no acredita monedas. Un temporizador o un evento JavaScript del navegador no
pueden sustituir esa firma.
"""

from __future__ import annotations

import dataclasses
import datetime as dt

import pytest
from sqlalchemy import func, select

from app import accounts, ad_rewards
from app.config import settings
from app.db import AdClaim, CreditLedger

SECRET = "test-ad-provider-secret-not-real"


@pytest.fixture()
def user(session):
    account, _ = accounts.register(
        session,
        email="verified-ad@example.com",
        password="contrasena123",
    )
    session.commit()
    return account


@pytest.fixture(autouse=True)
def _restore_reward_settings():
    saved = (settings.ad_reward_credits, settings.ad_max_per_day)
    yield
    object.__setattr__(settings, "ad_reward_credits", saved[0])
    object.__setattr__(settings, "ad_max_per_day", saved[1])


def _event(user, **overrides):
    completed = overrides.pop("completed_at", dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=2))
    event = ad_rewards.AdCompletionEvent(
        provider="adsterra",
        event_id="evt_0123456789abcdef",
        user_id=int(user.id),
        unit_id="unit-ab12",
        completed_at=completed,
        signature="",
    )
    event = dataclasses.replace(event, **overrides)
    return dataclasses.replace(event, signature=ad_rewards.expected_signature(event, SECRET))


def _claim(session, user, event, **kwargs):
    return ad_rewards.claim_verified_ad_reward(
        session,
        user,
        event,
        secret=SECRET,
        **kwargs,
    )


def test_a_valid_signed_event_credits_once_and_records_the_ledger(session, user):
    event = _event(user)
    assert _claim(session, user, event) == 15
    assert user.credits_balance == 35
    assert session.scalar(select(func.count()).select_from(AdClaim)) == 1
    entry = session.scalar(select(CreditLedger).order_by(CreditLedger.id.desc()))
    assert entry.reason == "ad_reward"
    assert entry.amount == 15
    assert entry.reference.startswith("adsterra:evt_")


def test_an_invalid_signature_never_credits(session, user):
    event = dataclasses.replace(_event(user), signature="0" * 64)
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, event)
    assert exc.value.code == "firma_invalida"
    assert user.credits_balance == 20
    assert session.scalar(select(func.count()).select_from(AdClaim)) == 0


def test_tampering_with_a_signed_event_is_rejected(session, user):
    event = _event(user)
    tampered = dataclasses.replace(event, event_id="evt_tampered000000")
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, tampered)
    assert exc.value.code == "firma_invalida"
    assert user.credits_balance == 20


def test_a_duplicate_event_never_credits_twice(session, user):
    event = _event(user)
    _claim(session, user, event)
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, event)
    assert exc.value.code == "evento_ya_usado"
    assert exc.value.status_code == 409
    assert user.credits_balance == 35
    assert session.scalar(select(func.count()).select_from(AdClaim)) == 1


def test_an_event_for_another_user_is_rejected(session, user):
    other, _ = accounts.register(
        session,
        email="verified-ad-other@example.com",
        password="contrasena123",
    )
    session.commit()
    event = _event(other)
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, event)
    assert exc.value.code == "usuario_no_coincide"
    assert user.credits_balance == 20
    assert other.credits_balance == 20


def test_an_expired_event_is_rejected(session, user):
    event = _event(
        user,
        completed_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10),
    )
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, event)
    assert exc.value.code == "evento_caducado"
    assert user.credits_balance == 20


def test_a_future_event_is_rejected(session, user):
    event = _event(
        user,
        completed_at=dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=2),
    )
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, event)
    assert exc.value.code == "evento_futuro"
    assert user.credits_balance == 20


def test_a_malformed_event_id_is_rejected(session, user):
    event = _event(user, event_id="bad id")
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, event)
    assert exc.value.code == "evento_invalido"


def test_an_unknown_provider_is_rejected(session, user):
    event = _event(user, provider="otro")
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, event)
    assert exc.value.code == "proveedor_no_soportado"


def test_without_a_verification_secret_nothing_is_credited(session, user):
    event = _event(user)
    with pytest.raises(ad_rewards.AdEventError) as exc:
        ad_rewards.claim_verified_ad_reward(session, user, event, secret="")
    assert exc.value.code == "verificacion_no_configurada"
    assert user.credits_balance == 20


def test_the_daily_cap_is_enforced_inside_the_claim(session, user):
    object.__setattr__(settings, "ad_max_per_day", 1)
    _claim(session, user, _event(user, event_id="evt_cap_first000"))
    with pytest.raises(ad_rewards.AdEventError) as exc:
        _claim(session, user, _event(user, event_id="evt_cap_second00"))
    assert exc.value.code == "limite_anuncios"
    assert exc.value.status_code == 429
    assert user.credits_balance == 35
    assert session.scalar(select(func.count()).select_from(AdClaim)) == 1


def test_the_module_has_no_network_imports():
    import inspect

    source = inspect.getsource(ad_rewards)
    for forbidden in ("requests.", "httpx", "urllib.request", "socket."):
        assert forbidden not in source, forbidden
