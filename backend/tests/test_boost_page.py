"""«Potenciar cuenta» (``/api/v2/likes/boost``) con economía real.

La página es nueva; la economía no. Estas pruebas comprueban que la superficie
lee las fuentes canónicas (saldo, política, límites, cooldown, historial), que
cobra una sola vez, que respeta los topes y que **nunca** presenta un envío
simulado como entrega confirmada.

No se toca ningún proveedor externo: el entorno de la suite es ``dry_run`` con
el proveedor ``simulated``.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import accounts, boost, credits, db as db_module, providers
from app.config import settings
from app.db import AppNotification, CreditLedger, LikeRequest
from app.main import app


@pytest.fixture(autouse=True)
def _restore_send_policy():
    """La suite compartida no restaura estos campos; esta prueba sí.

    ``send_cooldown_seconds`` y ``max_sends_per_day`` no están en la lista del
    ``conftest`` porque casi ninguna prueba los cambia. Cambiarlos sin
    restaurarlos haría fallar a otra prueba de otro archivo.
    """
    keys = ("send_cost_credits", "send_likes", "send_cooldown_seconds", "max_sends_per_day")
    snapshot = {key: getattr(settings, key) for key in keys}
    yield
    for key, value in snapshot.items():
        object.__setattr__(settings, key, value)


@pytest.fixture(autouse=True)
def _delivery_open(monkeypatch):
    """T-18: cobrar exige entrega. Estas pruebas ejercitan el cobro, así que
    abren la puerta del pool; las que prueban la puerta cerrada la cierran
    dentro del propio test (su monkeypatch gana al de este fixture)."""
    monkeypatch.setattr(boost, "pool_ready", lambda: (True, ""))


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def state_home(tmp_path):
    """Aísla cola y cooldown por UID para que la suite sea reejecutable."""
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


@pytest.fixture()
def session(temp_db):
    s = db_module.SessionLocal()
    try:
        yield s
    finally:
        s.close()


def _register(client: TestClient, email: str = "boost@example.com") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": email,
            "password": "clave-segura-123",
            "display_name": "Jugador",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _user(session, *, balance: int = 200, email: str = "cuenta@example.com", uid: str = ""):
    user, _ = accounts.register(session, email=email, password="contrasena123")
    user.credits_balance = balance
    user.game_uid = uid
    session.commit()
    return user


def _send(client: TestClient, auth: dict, **body) -> "object":
    return client.post(
        "/api/v2/likes/boost",
        json={"uid": "123456789", **body},
        headers={"X-CSRF-Token": auth["csrf"]},
    )


# =========================================================================== #
# 1. Estado: fuentes canónicas
# =========================================================================== #
class TestBoostState:
    def test_requires_a_session(self, client):
        assert client.get("/api/v2/likes/boost").status_code == 401

    def test_reports_balance_uid_and_server_policy(self, client, session):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 137
        user.game_uid = "123456789"
        session.commit()

        payload = client.get("/api/v2/likes/boost").json()
        assert payload["balance"] == 137
        assert payload["uid"] == "123456789"
        assert payload["policy"] == {
            "cost": int(settings.send_cost_credits),
            "likes": int(settings.send_likes),
            "cooldown_seconds": int(settings.send_cooldown_seconds),
            "max_per_day": int(settings.max_sends_per_day),
            "currency": "creditos GRIID",
        }
        assert payload["provider"]["dry_run"] is True
        assert payload["provider"]["real_delivery"] is False
        assert payload["history"] == []

    def test_region_is_detected_or_left_empty_never_guessed(self, session):
        # El catálogo offline conoce este UID; uno inválido no produce región.
        assert boost.detected_region("x") == ""
        assert boost.detected_region("") == ""

    def test_cooldown_and_daily_counters_come_from_credits(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 500
        session.commit()
        assert _send(client, auth).status_code == 200

        payload = client.get("/api/v2/likes/boost").json()
        assert payload["sends_today"] == 1
        assert payload["cooldown_remaining"] > 0
        assert payload["can_send"] is False
        assert payload["reason"] == "cooldown_activo"

    def test_a_simulated_send_leaves_a_real_notification(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        session.commit()

        assert _send(client, auth).status_code == 200
        session.expire_all()
        note = (
            session.query(AppNotification)
            .filter(AppNotification.user_id == user.id, AppNotification.kind == "likes")
            .one()
        )
        assert "simulado" in note.title.lower()
        assert note.link == "/v2/perfil/potenciador"

    def test_a_failed_delivery_leaves_a_failure_notification(
        self, client, session, state_home, monkeypatch
    ):
        monkeypatch.setattr(boost, "pool_ready", lambda: (False, "sin_capacidad"))
        auth = _register(client, "boost-fail@example.com")
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        session.commit()

        response = _send(client, auth)
        assert response.status_code == 409
        session.expire_all()
        note = (
            session.query(AppNotification)
            .filter(AppNotification.user_id == user.id, AppNotification.kind == "likes")
            .one()
        )
        assert "no completado" in note.title.lower()
        assert "No se ha cobrado" in note.body

    def test_insufficient_balance_is_reported_without_reserving(self, client, session):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 10
        session.commit()

        payload = client.get("/api/v2/likes/boost").json()
        assert payload["can_send"] is False
        assert payload["reason"] == "creditos_insuficientes"
        assert payload["balance"] == 10


# =========================================================================== #
# 2. Envío: cobro, idempotencia y límites
# =========================================================================== #
class TestBoostSend:
    def test_requires_csrf(self, client, session):
        auth = _register(client)
        response = client.post(
            "/api/v2/likes/boost", json={"uid": "123456789"}
        )
        assert response.status_code == 403

    def test_a_valid_send_charges_once_and_stays_honest(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        session.commit()

        response = _send(client, auth)
        assert response.status_code == 200, response.text
        body = response.json()
        result = body["result"]

        assert result["cost"] == int(settings.send_cost_credits)
        assert result["likes"] == int(settings.send_likes)
        assert result["simulated"] is True
        assert result["confirmed"] is False
        assert result["delivered_likes"] == 0
        assert body["state"]["balance"] == 200 - int(settings.send_cost_credits)

        session.expire_all()
        assert session.query(LikeRequest).count() == 1
        charges = [
            row
            for row in session.query(CreditLedger).all()
            if row.reason == "free_send"
        ]
        assert len(charges) == 1
        assert int(charges[0].amount) == -int(settings.send_cost_credits)

    def test_the_same_key_is_not_charged_twice(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        session.commit()

        first = _send(client, auth, idempotency_key="clave-unica-1")
        second = _send(client, auth, idempotency_key="clave-unica-1")
        assert first.status_code == 200, first.text
        assert second.status_code == 200, second.text
        assert second.json()["result"]["replayed"] is True
        session.expire_all()
        assert session.query(LikeRequest).count() == 1
        assert session.get(db_module.User, auth["user"]["id"]).credits_balance == 150

    def test_insufficient_balance_returns_402_and_charges_nothing(self, client, session):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 10
        session.commit()

        response = _send(client, auth)
        assert response.status_code == 402
        assert response.json()["detail"]["code"] == "creditos_insuficientes"
        session.expire_all()
        assert session.get(db_module.User, auth["user"]["id"]).credits_balance == 10
        assert session.query(LikeRequest).count() == 0

    def test_the_hourly_cooldown_blocks_a_second_send(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 500
        session.commit()

        assert _send(client, auth).status_code == 200
        second = _send(client, auth, uid="987654321")
        assert second.status_code == 429
        assert second.json()["detail"]["code"] == "cooldown_activo"
        session.expire_all()
        assert session.query(LikeRequest).count() == 1

    def test_the_daily_cap_is_enforced_on_the_server(self, client, session, state_home):
        object.__setattr__(settings, "send_cooldown_seconds", 0)
        object.__setattr__(settings, "max_sends_per_day", 1)
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 500
        session.commit()

        assert _send(client, auth).status_code == 200
        second = _send(client, auth, uid="987654321")
        assert second.status_code == 429
        assert second.json()["detail"]["code"] == "limite_diario"
        session.expire_all()
        assert session.query(LikeRequest).count() == 1

    def test_a_rejected_request_is_refunded(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        session.commit()

        response = _send(client, auth, uid="no-es-un-uid")
        assert response.status_code in {400, 422, 429}, response.text
        session.expire_all()
        assert session.get(db_module.User, auth["user"]["id"]).credits_balance == 200
        assert not [r for r in session.query(CreditLedger).all() if r.reason == "free_send"]

    def test_without_uid_and_without_stored_uid_it_is_rejected(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        user.game_uid = ""
        session.commit()

        response = _send(client, auth, uid="")
        assert response.status_code in {400, 422, 429}, response.text
        session.expire_all()
        assert session.get(db_module.User, auth["user"]["id"]).credits_balance == 200
        assert not [r for r in session.query(CreditLedger).all() if r.reason == "free_send"]

    def test_the_stored_uid_is_used_when_the_body_omits_it(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        user.game_uid = "123456789"
        session.commit()

        response = _send(client, auth, uid="")
        assert response.status_code == 200, response.text
        assert response.json()["result"]["uid"] == "123456789"


# =========================================================================== #
# 3. Aislamiento y honestidad del proveedor
# =========================================================================== #
class TestIsolationAndHonesty:
    def test_history_never_shows_another_users_request(self, client, session, state_home):
        first = _register(client, "uno@example.com")
        first_user = session.get(db_module.User, first["user"]["id"])
        first_user.credits_balance = 200
        session.commit()
        assert _send(client, first).status_code == 200

        second = _register(client, "dos@example.com")
        payload = client.get("/api/v2/likes/boost").json()
        assert payload["history"] == []
        assert payload["sends_today"] == 0
        assert second["user"]["id"] != first["user"]["id"]

    def test_history_masks_the_uid(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        session.commit()
        _send(client, auth, uid="123456789")

        row = client.get("/api/v2/likes/boost").json()["history"][0]
        assert row["uid"] != "123456789"
        assert row["uid"].endswith("6789")
        assert row["simulated"] is True
        assert row["status"] == "no_disponible"

    def test_a_simulated_provider_never_claims_a_delivery(self, client, session, state_home):
        auth = _register(client)
        user = session.get(db_module.User, auth["user"]["id"])
        user.credits_balance = 200
        session.commit()

        payload = _send(client, auth).json()
        assert payload["result"]["simulated"] is True
        assert payload["result"]["confirmed"] is False
        assert payload["result"]["delivered_likes"] == 0
        assert payload["state"]["provider"]["real_delivery"] is False

    def test_a_configured_name_is_not_authorization(self, monkeypatch):
        # Un nombre en la configuracion no autoriza nada: sin un adaptador que
        # ``dispatch_allowed`` acepte, el estado sigue sin entrega real.
        monkeypatch.setattr(boost, "pool_ready", lambda: (False, "sin_pool"))
        object.__setattr__(settings, "dry_run", False)
        object.__setattr__(settings, "active_provider", "acme-likes")
        state = boost.provider_state()
        assert state["real_delivery"] is False
        assert state["dry_run"] is False
        assert "autorizado" in state["note"]

    def test_an_authorized_adapter_alone_does_not_flip_the_flag(
        self, monkeypatch, state_home
    ):
        """T-03: ``authorized=True`` del adaptador no es condicion de nada."""
        from app import supply

        supply.reset_supply_store_for_tests()
        monkeypatch.setattr(boost, "pool_ready", lambda: (False, "sin_pool"))
        object.__setattr__(settings, "dry_run", False)
        object.__setattr__(settings, "active_provider", "probe-authorized")

        class _Probe:
            key = "probe-authorized"
            performs_real_side_effects = True
            authorized = True
            authorization_reference = "test:contrato"
            requires_player_password = False

        monkeypatch.setitem(providers._REGISTRY, _Probe.key, _Probe())
        try:
            state = boost.provider_state()
            assert state["real_delivery"] is False
            assert "No hay proveedor autorizado" in state["note"]
        finally:
            supply.reset_supply_store_for_tests()
            (state_home / "supply.db").unlink(missing_ok=True)

    def test_a_registered_contract_flips_the_flag(self, monkeypatch, state_home):
        """El contrato registrado (``contracted``) es lo que abre la puerta."""
        from app import provider_authorization, supply

        supply.reset_supply_store_for_tests()
        monkeypatch.setattr(boost, "pool_ready", lambda: (False, "sin_pool"))
        object.__setattr__(settings, "dry_run", False)
        object.__setattr__(settings, "active_provider", "probe-authorized")

        class _Probe:
            key = "probe-authorized"
            performs_real_side_effects = True
            authorized = True
            authorization_reference = "test:contrato"
            requires_player_password = False

        monkeypatch.setitem(providers._REGISTRY, _Probe.key, _Probe())
        try:
            provider_authorization.register(
                "probe-authorized",
                authorization="contracted",
                contract_ref="CTR-TEST",
                evidence_ref="EVD-TEST",
            )
            state = boost.provider_state()
            assert state["real_delivery"] is True
            assert "confirmada" in state["note"]
        finally:
            supply.reset_supply_store_for_tests()
            (state_home / "supply.db").unlink(missing_ok=True)

    def test_simulated_provider_with_dry_run_off_is_still_not_real(self, monkeypatch):
        monkeypatch.setattr(boost, "pool_ready", lambda: (False, "sin_pool"))
        object.__setattr__(settings, "dry_run", False)
        object.__setattr__(settings, "active_provider", "simulated")
        assert boost.provider_state()["real_delivery"] is False


# =========================================================================== #
# 4. Sin regresiones en las superficies recién desplegadas
# =========================================================================== #
class TestNoRegression:
    def test_wallet_and_history_still_answer(self, client):
        _register(client)
        assert client.get("/api/v2/wallet").status_code == 200
        assert client.get("/api/v2/history").status_code == 200

    def test_rewarded_ad_availability_is_unchanged(self, client):
        _register(client)
        response = client.get("/api/v2/ads/rewarded/availability")
        assert response.status_code in {200, 503}

    def test_the_html_send_endpoint_is_still_post_only(self, client):
        assert client.get("/cuenta/envio").status_code in {405, 404}

    def test_the_boost_page_does_not_touch_the_dispatch_gate(self):
        assert settings.dry_run is True
        assert settings.active_provider == "simulated"


# =========================================================================== #
# 5. La pantalla «Potenciar cuenta»: datos reales y estados honestos
# =========================================================================== #
class TestPotenciarCuentaSurface:
    def test_the_pool_gate_is_the_delivery_gate_in_measurement_mode(self, monkeypatch):
        object.__setattr__(settings, "dry_run", False)
        monkeypatch.setattr(boost, "pool_ready", lambda: (True, ""))
        state = boost.provider_state()
        assert state["real_delivery"] is True
        assert "medida" in state["note"]

    def test_dry_run_still_wins_over_a_ready_pool(self, monkeypatch):
        object.__setattr__(settings, "dry_run", True)
        monkeypatch.setattr(boost, "pool_ready", lambda: (True, ""))
        assert boost.provider_state()["real_delivery"] is False

    def test_the_html_card_preloads_the_saved_uid_and_shows_the_balance(self):
        from app import account_page

        html = account_page._send_panel(
            csrf="tok",
            can_send=True,
            reason="",
            remaining=0,
            user={"game_uid": "123456789", "credits_balance": 137, "sends_today": 1},
        )
        assert 'value="123456789"' in html
        assert "137" in html
        assert "Envios hoy: <b>1/3</b>" in html

    def test_the_html_card_says_delivery_is_closed_without_a_pool(self, monkeypatch):
        from app import account_page

        monkeypatch.setattr(boost, "pool_ready", lambda: (False, "sin_pool"))
        html = account_page._send_panel(
            csrf="tok",
            can_send=True,
            reason="",
            remaining=0,
            user={"game_uid": "", "credits_balance": 0, "sends_today": 0},
        )
        assert "Entrega no disponible" in html
        assert "no se entrega" not in html

    def test_the_receipt_reports_returned_credits(self):
        from app import account_page

        html = account_page._receipt(
            {
                "uid": "123456789",
                "region": "BR",
                "likes": 8,
                "cost": 50,
                "credits_balance": 69,
                "cooldown_seconds": 0,
                "sends_today": 1,
                "max_sends_per_day": 3,
                "status": "confirmado",
                "confirmed": True,
                "delivered_likes": 5,
                "refund": {"refunded": True, "amount": 19},
            }
        )
        assert "Creditos devueltos" in html
        assert "+19" in html

    def test_a_refunded_receipt_never_reads_as_delivered(self):
        from app import account_page

        html = account_page._receipt(
            {
                "uid": "123456789",
                "likes": 80,
                "cost": 50,
                "credits_balance": 200,
                "cooldown_seconds": 0,
                "sends_today": 1,
                "max_sends_per_day": 3,
                "status": "reembolsado",
                "confirmed": False,
                "refund": {"refunded": True, "amount": 50},
            }
        )
        assert "Reembolsado" in html
        assert "Entrega verificada" not in html
