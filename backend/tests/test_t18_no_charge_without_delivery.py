"""T-18 — sin entrega posible no se cobra.

La regla es de dinero, no de estetica: si la puerta del pool esta cerrada
(endpoints pendientes, cero reclamables o canario rojo), ninguna de las dos
superficies de «Potenciar cuenta» puede cobrar creditos ni crear una solicitud.
El saldo y el historial son la prueba: se comparan antes y despues.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import accounts, boost, credits, db as db_module
from app.config import settings
from app.db import LikeRequest
from app.main import app


@pytest.fixture(autouse=True)
def _restore_policy():
    keys = ("send_cost_credits", "send_likes", "send_cooldown_seconds", "max_sends_per_day")
    snapshot = {key: getattr(settings, key) for key in keys}
    yield
    for key, value in snapshot.items():
        object.__setattr__(settings, key, value)


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def state_home(tmp_path):
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


@pytest.fixture()
def session(temp_db):
    s = db_module.SessionLocal()
    try:
        yield s
    finally:
        s.close()


def _closed(monkeypatch, reason: str = "endpoint_pendiente:like,refresh"):
    monkeypatch.setattr(boost, "pool_ready", lambda: (False, reason))


def _open(monkeypatch):
    monkeypatch.setattr(boost, "pool_ready", lambda: (True, ""))


def _api_user(client: TestClient, session, *, balance: int = 200) -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": "t18@example.com", "password": "clave-segura-123", "display_name": "J"},
    )
    assert response.status_code == 201, response.text
    auth = response.json()
    user = session.get(db_module.User, auth["user"]["id"])
    user.credits_balance = balance
    session.commit()
    return auth


def _requests_for(session, user_id: int) -> int:
    return len(
        session.query(LikeRequest).filter(LikeRequest.actor == f"user:{int(user_id)}").all()
    )


# =========================================================================== #
# 1. API de la app (/api/v2/likes/boost)
# =========================================================================== #
class TestBoostEndpoint:
    def test_without_delivery_it_answers_409_and_charges_nothing(
        self, client, session, state_home, monkeypatch
    ):
        _closed(monkeypatch)
        auth = _api_user(client, session, balance=200)
        before = client.get("/api/v2/likes/boost").json()

        response = client.post(
            "/api/v2/likes/boost",
            json={"uid": "123456789", "idempotency_key": "t18-cerrado"},
            headers={"X-CSRF-Token": auth["csrf"]},
        )
        assert response.status_code == 409, response.text
        detail = response.json()["detail"]
        assert detail["code"] == "entrega_no_disponible"
        assert "No se ha cobrado" in detail["message"]

        after = client.get("/api/v2/likes/boost").json()
        assert after["balance"] == before["balance"] == 200
        assert after["history"] == []
        assert after["sends_today"] == before["sends_today"] == 0
        assert _requests_for(session, auth["user"]["id"]) == 0

    def test_with_a_ready_pool_it_charges_once(
        self, client, session, state_home, monkeypatch
    ):
        _open(monkeypatch)
        auth = _api_user(client, session, balance=200)
        cost = int(settings.send_cost_credits)

        response = client.post(
            "/api/v2/likes/boost",
            json={"uid": "123456789", "idempotency_key": "t18-abierto"},
            headers={"X-CSRF-Token": auth["csrf"]},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["state"]["balance"] == 200 - cost
        assert payload["result"]["confirmed"] is False
        assert _requests_for(session, auth["user"]["id"]) == 1

    def test_the_state_reports_why_delivery_is_closed(
        self, client, session, state_home, monkeypatch
    ):
        _closed(monkeypatch)
        _api_user(client, session)
        provider = client.get("/api/v2/likes/boost").json()["provider"]
        assert provider["real_delivery"] is False


# =========================================================================== #
# 2. Consola HTML (/cuenta/envio)
# =========================================================================== #
def _html_user(client: TestClient, session, *, balance: int = 200) -> tuple[int, str]:
    client.post(
        "/cuenta/registro",
        data={"email": "t18html@example.com", "password": "contrasena123", "terms": "si"},
        follow_redirects=False,
    )
    page = client.get("/cuenta").text
    match = re.search(r'name="csrf_token" value="([^"]+)"', page)
    assert match, "la pagina no expone el token CSRF del formulario"
    user = session.query(db_module.User).filter(db_module.User.email == "t18html@example.com").one()
    user.credits_balance = balance
    session.commit()
    return int(user.id), match.group(1)


def _post_envio(client: TestClient, csrf: str):
    return client.post(
        "/cuenta/envio",
        data={
            "uid": "123456789",
            "csrf_token": csrf,
            "idempotency_key": "t18-html",
        },
        follow_redirects=False,
    )


class TestHtmlConsole:
    def test_without_delivery_it_answers_409_and_keeps_the_balance(
        self, client, session, state_home, monkeypatch
    ):
        _closed(monkeypatch, "canario_rojo")
        user_id, csrf = _html_user(client, session, balance=200)

        response = _post_envio(client, csrf)
        assert response.status_code == 409
        assert "Entrega no disponible" in response.text
        assert "canario" in response.text

        session.expire_all()
        assert int(session.get(db_module.User, user_id).credits_balance) == 200
        assert _requests_for(session, user_id) == 0

    def test_with_a_ready_pool_it_charges(self, client, session, state_home, monkeypatch):
        _open(monkeypatch)
        user_id, csrf = _html_user(client, session, balance=200)

        response = _post_envio(client, csrf)
        assert response.status_code == 200
        session.expire_all()
        assert int(session.get(db_module.User, user_id).credits_balance) == 200 - int(
            settings.send_cost_credits
        )


# =========================================================================== #
# 3. El panel: boton deshabilitado con motivo
# =========================================================================== #
class TestPanel:
    def test_the_button_is_disabled_and_says_why(self, monkeypatch):
        from app import account_page

        _closed(monkeypatch, "sin_guests")
        html = account_page._send_panel(
            csrf="t",
            can_send=True,
            reason="",
            remaining=0,
            user={"game_uid": "1", "credits_balance": 100, "sends_today": 0},
        )
        assert "Entrega no disponible" in html
        assert "cuentas disponibles" in html
        assert 'type="submit">Enviar' not in html

    def test_the_button_returns_when_delivery_is_open(self, monkeypatch):
        from app import account_page

        _open(monkeypatch)
        html = account_page._send_panel(
            csrf="t",
            can_send=True,
            reason="",
            remaining=0,
            user={"game_uid": "1", "credits_balance": 100, "sends_today": 0},
        )
        assert 'type="submit">Enviar' in html
        assert "Entrega real medida" in html


# =========================================================================== #
# 4. Textos de motivo
# =========================================================================== #
class TestReasonText:
    def test_every_known_reason_has_plain_words(self):
        assert "endpoints" in boost.delivery_reason_text("endpoint_pendiente:like")
        assert "pool" in boost.delivery_reason_text("sin_pool:RuntimeError")
        assert boost.delivery_reason_text("canario_rojo")
        assert boost.delivery_reason_text("algo_nuevo")

    def test_a_replay_of_a_prior_request_still_returns_its_outcome(
        self, client, session, state_home, monkeypatch
    ):
        """Cerrar la puerta despues no puede perder una respuesta ya cobrada."""
        _open(monkeypatch)
        auth = _api_user(client, session, balance=200)
        body = {"uid": "123456789", "idempotency_key": "t18-replay"}
        first = client.post(
            "/api/v2/likes/boost", json=body, headers={"X-CSRF-Token": auth["csrf"]}
        )
        assert first.status_code == 200

        _closed(monkeypatch)
        again = client.post(
            "/api/v2/likes/boost", json=body, headers={"X-CSRF-Token": auth["csrf"]}
        )
        assert again.status_code == 200
        assert again.json()["result"]["replayed"] is True
        assert _requests_for(session, auth["user"]["id"]) == 1
