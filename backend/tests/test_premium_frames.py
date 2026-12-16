"""Marcos premium reservados a cuentas verificadas.

El marco es una eleccion guardada, no una insignia: elegirlo no cambia
``is_verified``. Estas pruebas fijan las dos puertas de escritura (servicio y
API), la lectura publica y el bloqueo del selector legacy.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app import accounts, db as db_module
from app.db import User
from app.main import app
from app.profile_page import (
    FRAMES,
    _frame_picker,
    frame_requires_verification,
    is_selectable_frame,
    visible_frame,
)

PREMIUM = ("v2-premium-royal", "v2-premium-master", "v2-premium-legendary")


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def session(temp_db):
    s = db_module.SessionLocal()
    try:
        yield s
    finally:
        s.close()


def _register(client: TestClient, email: str = "premium@example.com") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": email,
            "password": "clave-segura-123",
            "display_name": "Premium",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def _user(session, email: str = "premium@example.com") -> User:
    session.expire_all()
    user = session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


def _verify(session, email: str = "premium@example.com") -> None:
    user = _user(session, email)
    user.is_verified = True
    session.add(user)
    session.commit()


def test_catalog_has_three_verified_premium_frames():
    by_key = {frame.key: frame for frame in FRAMES}
    for key in PREMIUM:
        assert by_key[key].requires_verified is True
        assert by_key[key].art.endswith(".png")
        assert frame_requires_verification(key) is True
    assert frame_requires_verification("v2-royal") is False


def test_premium_is_selectable_only_with_verification():
    for key in PREMIUM:
        assert is_selectable_frame(key, verified=False) is False
        assert is_selectable_frame(key, verified=True) is True
    assert is_selectable_frame("v2-royal", verified=False) is True
    assert is_selectable_frame("granmaestro", verified=True) is False
    assert is_selectable_frame("", verified=False) is True


def test_visible_frame_hides_premium_when_verification_is_revoked():
    assert visible_frame("v2-premium-royal", True) == "v2-premium-royal"
    assert visible_frame("v2-premium-royal", False) == ""
    assert visible_frame("v2-royal", False) == "v2-royal"


def test_service_rejects_premium_for_unverified_without_persisting(session):
    user, _ = accounts.register(session, email="service@example.com", password="secreto-1234")
    assert accounts.set_frame(session, user, "v2-premium-royal") is False
    assert (user.frame or "") == ""
    assert user.is_verified is False
    assert accounts.set_frame(session, user, "v2-royal") is True
    assert user.frame == "v2-royal"


def test_patch_rejects_premium_for_unverified(client, session):
    account = _register(client)
    response = client.patch(
        "/api/v2/account",
        json={"frame": "v2-premium-royal"},
        headers=_headers(account["csrf"]),
    )
    assert response.status_code == 403, response.text
    assert response.json()["detail"]["code"] == "marco_solo_verificados"
    assert (_user(session).frame or "") == ""


def test_verified_user_can_select_and_public_profile_returns_it(client, session):
    account = _register(client, "verified@example.com")
    _verify(session, "verified@example.com")
    response = client.patch(
        "/api/v2/account",
        json={"frame": "v2-premium-legendary"},
        headers=_headers(account["csrf"]),
    )
    assert response.status_code == 200, response.text
    assert response.json()["user"]["frame"] == "v2-premium-legendary"
    assert response.json()["user"]["is_verified"] is True
    assert _user(session, "verified@example.com").frame == "v2-premium-legendary"
    assert _user(session, "verified@example.com").is_verified is True

    public = client.get(f"/api/v2/profiles/{account['user']['id']}")
    assert public.status_code == 200, public.text
    assert public.json()["profile"]["frame"] == "v2-premium-legendary"


def test_revoked_verification_hides_premium_but_keeps_the_choice(client, session):
    account = _register(client, "revoked@example.com")
    _verify(session, "revoked@example.com")
    selected = client.patch(
        "/api/v2/account",
        json={"frame": "v2-premium-master"},
        headers=_headers(account["csrf"]),
    )
    assert selected.status_code == 200, selected.text

    user = _user(session, "revoked@example.com")
    user.is_verified = False
    session.add(user)
    session.commit()

    public = client.get(f"/api/v2/profiles/{account['user']['id']}")
    assert public.status_code == 200, public.text
    assert public.json()["profile"]["frame"] == ""
    assert _user(session, "revoked@example.com").frame == "v2-premium-master"


def test_reward_frame_is_rejected_even_for_verified_user(client, session):
    account = _register(client, "reward@example.com")
    _verify(session, "reward@example.com")
    response = client.patch(
        "/api/v2/account",
        json={"frame": "granmaestro"},
        headers=_headers(account["csrf"]),
    )
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == "marco_no_elegible"
    assert (_user(session, "reward@example.com").frame or "") == ""


def test_options_mark_premium_locked_for_unverified(client):
    _register(client, "options@example.com")
    options = client.get("/api/v2/account/options")
    assert options.status_code == 200, options.text
    frames = {item["key"]: item for item in options.json()["frames"]}
    for key in PREMIUM:
        assert frames[key]["requires_verified"] is True
        assert frames[key]["selectable"] is False
        assert ".png" in frames[key]["art"]
    assert frames["v2-royal"]["requires_verified"] is False
    assert frames["v2-royal"]["selectable"] is True


def test_legacy_picker_locks_premium_until_verification():
    locked = _frame_picker("", csrf="token", verified=False)
    assert "Solo cuentas verificadas." in locked
    assert 'value="v2-premium-royal"' not in locked
    unlocked = _frame_picker("", csrf="token", verified=True)
    assert 'value="v2-premium-royal"' in unlocked
