"""Etapas del enlace SSO: el error dice dónde se rompió."""

from __future__ import annotations

import time

import pytest

from app.wire import garena_link


def _inspect(**overrides):
    now = int(time.time())
    data = {
        "open_id": "oid-1",
        "uid": "123",
        "platform": "3",
        "main_active_platform": "3",
        "scope": "game",
        "create_time": now,
        "expiry_time": now + 300,
    }
    data.update(overrides)
    return data


def _patch(monkeypatch, inspected):
    monkeypatch.setattr(
        garena_link,
        "_support_token",
        lambda eat: {"access_token": "access", "account_id": "123", "region": "US"},
    )
    monkeypatch.setattr(garena_link, "_inspect_token", lambda access: inspected)


def test_eat_expired_is_not_a_generic_rejection(monkeypatch):
    now = int(time.time())
    _patch(
        monkeypatch,
        _inspect(create_time=now - 300, expiry_time=now - 1),
    )
    with pytest.raises(garena_link.LinkFailure) as exc:
        garena_link._link_eat("eat")
    assert exc.value.code == "eat_expired"
    assert exc.value.diagnostic["eat_ttl"] > 0


def test_platform_mismatch_is_reported_before_major_login(monkeypatch):
    _patch(monkeypatch, _inspect(main_active_platform="1"))
    with pytest.raises(garena_link.LinkFailure) as exc:
        garena_link._link_eat("eat")
    assert exc.value.code == "platform_mismatch"
    assert exc.value.diagnostic["main_active_platform"] == "1"


def test_callback_identity_never_contains_the_callback(monkeypatch):
    identity = garena_link.callback_identity(
        "https://x/?eat=" + "a" * 64
    )
    assert identity.startswith("eat:")
    assert "http" not in identity
