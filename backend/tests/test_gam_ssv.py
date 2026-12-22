"""Google Ad Manager rewarded-web SSV: ECDSA, freshness and single credit."""

from __future__ import annotations

import base64
import datetime as dt
from urllib.parse import quote

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import func, select

from app import accounts, credits, gam_ssv
from app.config import settings
from app.db import AdClaim, CreditLedger

TX = "0123456789abcdef0123456789abcdef"


@pytest.fixture()
def user(session):
    account, _ = accounts.register(
        session,
        email="gam-ssv@example.com",
        password="contrasena123",
    )
    session.commit()
    return account


@pytest.fixture(autouse=True)
def _restore_settings():
    saved = (
        settings.ad_min_watch_seconds,
        settings.ad_reward_credits,
        settings.ad_max_per_day,
    )
    object.__setattr__(settings, "ad_min_watch_seconds", 0)
    yield
    object.__setattr__(settings, "ad_min_watch_seconds", saved[0])
    object.__setattr__(settings, "ad_reward_credits", saved[1])
    object.__setattr__(settings, "ad_max_per_day", saved[2])


@pytest.fixture()
def keypair():
    private = ec.generate_private_key(ec.SECP256R1())
    public = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private, public


def _query(user, token, *, now_ms=None, transaction_id=TX, custom_data=None):
    moment = now_ms if now_ms is not None else int(
        dt.datetime.now(dt.timezone.utc).timestamp() * 1000
    )
    data = custom_data if custom_data is not None else token
    return (
        "ad_network=5450213213286189855"
        "&ad_unit=/1234567/rewarded"
        f"&custom_data={quote(data, safe='')}"
        "&reward_amount=1"
        "&reward_item=reward"
        f"&timestamp={moment}"
        f"&transaction_id={transaction_id}"
        f"&user_id={int(user.id)}"
    )


def _signed(content, private):
    signature = private.sign(content.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    encoded = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    return f"{content}&signature={encoded}&key_id=1234567890"


def test_a_valid_callback_credits_once(session, user, keypair):
    private, public = keypair
    token = credits.issue_ad_token(user)
    now_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    reward = gam_ssv.parse_and_verify(
        _signed(_query(user, token, now_ms=now_ms), private),
        public,
        now_ms=now_ms,
    )
    assert reward.transaction_id == TX
    assert gam_ssv.claim_gam_ssv_reward(session, user, reward, token=token) == 15
    assert user.credits_balance == 35
    assert session.scalar(select(func.count()).select_from(AdClaim)) == 1
    entry = session.scalar(select(CreditLedger).order_by(CreditLedger.id.desc()))
    assert entry.reason == "ad_reward"
    assert entry.amount == 15
    assert entry.reference == f"gam_ssv:{TX}"


def test_a_pem_with_escaped_newlines_is_accepted(session, user, keypair):
    private, public = keypair
    token = credits.issue_ad_token(user)
    now_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    reward = gam_ssv.parse_and_verify(
        _signed(_query(user, token, now_ms=now_ms), private),
        public.decode("utf-8").replace("\n", "\\n"),
        now_ms=now_ms,
    )
    assert reward.transaction_id == TX


def test_a_duplicate_transaction_never_credits_twice(session, user, keypair):
    private, public = keypair
    token = credits.issue_ad_token(user)
    now_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    reward = gam_ssv.parse_and_verify(
        _signed(_query(user, token, now_ms=now_ms), private), public, now_ms=now_ms
    )
    gam_ssv.claim_gam_ssv_reward(session, user, reward, token=token)
    with pytest.raises(gam_ssv.SsvError) as exc:
        gam_ssv.claim_gam_ssv_reward(session, user, reward, token=token)
    assert exc.value.code == "ssv_duplicado"
    assert user.credits_balance == 35


def test_a_tampered_callback_is_rejected(keypair):
    private, public = keypair
    content = _query(type("U", (), {"id": 7})(), "token")
    signed = _signed(content, private).replace("reward_amount=1", "reward_amount=2")
    with pytest.raises(gam_ssv.SsvError) as exc:
        gam_ssv.parse_and_verify(signed, public)
    assert exc.value.code == "ssv_firma_invalida"


def test_an_expired_callback_is_rejected(keypair):
    private, public = keypair
    old = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000) - 600_000
    signed = _signed(_query(type("U", (), {"id": 7})(), "token", now_ms=old), private)
    with pytest.raises(gam_ssv.SsvError) as exc:
        gam_ssv.parse_and_verify(signed, public, max_age_seconds=300)
    assert exc.value.code == "ssv_caducado"


def test_a_callback_without_custom_data_is_not_credited(session, user, keypair):
    private, public = keypair
    token = credits.issue_ad_token(user)
    content = _query(user, token)
    content = content.replace(f"&custom_data={quote(token, safe='')}", "")
    reward = gam_ssv.parse_and_verify(_signed(content, private), public)
    with pytest.raises(gam_ssv.SsvError) as exc:
        gam_ssv.claim_gam_ssv_reward(session, user, reward, token=token)
    assert exc.value.code == "ssv_usuario_no_identificado"


def test_a_foreign_session_token_is_rejected(session, user, keypair):
    private, public = keypair
    token = credits.issue_ad_token(user)
    reward = gam_ssv.parse_and_verify(
        _signed(_query(user, "otra-sesion"), private), public
    )
    with pytest.raises(gam_ssv.SsvError) as exc:
        gam_ssv.claim_gam_ssv_reward(session, user, reward, token=token)
    assert exc.value.code == "ssv_sesion_invalida"


def test_a_callback_without_a_signature_is_rejected(keypair):
    _, public = keypair
    with pytest.raises(gam_ssv.SsvError) as exc:
        gam_ssv.parse_and_verify(_query(type("U", (), {"id": 7})(), "token"), public)
    assert exc.value.code == "ssv_firma_ausente"


def test_an_invalid_transaction_id_is_rejected(keypair):
    private, public = keypair
    signed = _signed(
        _query(type("U", (), {"id": 7})(), "token", transaction_id="xyz"), private
    )
    with pytest.raises(gam_ssv.SsvError) as exc:
        gam_ssv.parse_and_verify(signed, public)
    assert exc.value.code == "ssv_transaccion_invalida"
