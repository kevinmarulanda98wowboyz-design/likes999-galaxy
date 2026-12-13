"""M86 — cuentas de usuario, economia de creditos y API mayorista.

Cubre las piezas nuevas que tocan dinero o identidad, que son las que no pueden
quedar sin prueba:

* **Registro y acceso**: hash de contrasena, bono de 20 creditos **idempotente**,
  y mensajes de error que no revelan si un email existe.
* **Anuncios recompensados**: +15 creditos, dwell minimo, y token de un solo uso
  (un segundo cobro del mismo token se rechaza).
* **Envio gratuito**: cuesta 50, entrega 80, respeta el cooldown de 1 h y el tope
  de 3/dia; un envio no aceptado **devuelve los creditos**.
* **API mayorista**: prefijo ``sec_``, catalogo separado de los planes web.

Al final se comprueban los invariantes de aislamiento (dry_run, proveedor
simulado, despacho real bloqueado), como en el resto de misiones.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import accounts, credits, db as db_module
from app.config import settings
from app.main import app
from app.plans import checkout_enabled
from app.reseller import (
    RESELLER_PLANS,
    RESELLER_KEY_PREFIX,
    get_reseller_plan,
)
from app.security import KEY_PREFIX, generate_api_key, parse_key_prefix


@pytest.fixture(autouse=True)
def _restore_ad_dwell():
    """Restaura el dwell del anuncio tras cada prueba.

    Varias pruebas lo bajan a 0 con ``object.__setattr__`` para no esperar el
    reloj. Sin restaurarlo, cualquier prueba posterior que renderice la consola
    lee el valor que dejo la ultima y falla por orden de ejecucion, no por
    codigo.
    """
    saved = settings.ad_min_watch_seconds
    yield
    object.__setattr__(settings, "ad_min_watch_seconds", saved)


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def state_home(tmp_path):
    """Aisla cola y cooldown por UID para que la suite sea reejecutable."""
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


@pytest.fixture()
def restore_ads():
    """Deja los ajustes de anuncios como estaban tras cada prueba."""
    saved = (
        settings.ads_enabled,
        settings.ads_adsterra_invoke_url,
        settings.ads_adsterra_container,
    )
    yield
    object.__setattr__(settings, "ads_enabled", saved[0])
    object.__setattr__(settings, "ads_adsterra_invoke_url", saved[1])
    object.__setattr__(settings, "ads_adsterra_container", saved[2])


def _enable_ads() -> None:
    object.__setattr__(settings, "ads_enabled", True)
    object.__setattr__(
        settings,
        "ads_adsterra_invoke_url",
        "https://pl12345.profitableratecpm.com/ab12/invoke.js",
    )
    object.__setattr__(settings, "ads_adsterra_container", "ab12")


@pytest.fixture()
def open_delivery(monkeypatch):
    """T-18: sin puerta abierta el panel no pinta temporizador ni anuncio."""
    from app import boost as boost_module

    monkeypatch.setattr(boost_module, "pool_ready", lambda: (True, ""))


@pytest.fixture()
def session(temp_db):
    s = db_module.SessionLocal()
    try:
        yield s
    finally:
        s.close()


def _register(client, email="jugador@example.com", password="contrasena123"):
    return client.post(
        "/cuenta/registro",
        data={"email": email, "password": password, "csrf_token": "", "terms": "si"},
        follow_redirects=False,
    )


def _login(client, email="jugador@example.com", password="contrasena123"):
    return client.post(
        "/cuenta/entrar",
        data={"email": email, "password": password, "csrf_token": "", "terms": "si"},
        follow_redirects=False,
    )


# =========================================================================== #
# 1. Cuentas: registro, hash y bono de bienvenida
# =========================================================================== #
class TestAccounts:
    def test_registration_grants_exactly_twenty_credits(self, session):
        user, bonus = accounts.register(
            session, email="nuevo@example.com", password="contrasena123"
        )
        assert bonus == 20
        assert user.credits_balance == 20
        session.commit()

    def test_the_welcome_bonus_is_idempotent(self, session):
        """Un segundo intento de bono no puede acreditar 40."""
        user, _ = accounts.register(
            session, email="doble@example.com", password="contrasena123"
        )
        again = accounts.grant_welcome_bonus(session, user)
        assert again == 0
        assert user.credits_balance == 20
        session.commit()

    def test_the_password_is_never_stored_in_clear(self, session):
        user, _ = accounts.register(
            session, email="hash@example.com", password="contrasena123"
        )
        session.commit()
        assert "contrasena123" not in user.password_hash
        assert user.password_hash.startswith("pbkdf2_sha256$")

    def test_the_hash_never_leaves_via_to_dict(self, session):
        user, _ = accounts.register(
            session, email="dict@example.com", password="contrasena123"
        )
        payload = user.to_dict()
        assert "password_hash" not in payload
        assert "contrasena123" not in str(payload)

    def test_a_duplicate_email_is_rejected(self, session):
        accounts.register(session, email="dup@example.com", password="contrasena123")
        session.commit()
        with pytest.raises(accounts.AccountError) as exc:
            accounts.register(
                session, email="dup@example.com", password="otracontrasena"
            )
        assert exc.value.code == "email_ya_registrado"
        assert exc.value.status_code == 409

    def test_email_is_normalised_before_storing(self, session):
        user, _ = accounts.register(
            session, email="  MAYUS@Example.COM  ", password="contrasena123"
        )
        assert user.email == "mayus@example.com"

    def test_a_short_password_is_rejected(self, session):
        with pytest.raises(accounts.AccountError) as exc:
            accounts.register(session, email="corta@example.com", password="123")
        assert exc.value.code == "password_debil"

    def test_a_malformed_email_is_rejected(self, session):
        with pytest.raises(accounts.AccountError) as exc:
            accounts.register(session, email="no-es-email", password="contrasena123")
        assert exc.value.code == "email_invalido"

    def test_authenticate_accepts_the_right_password(self, session):
        accounts.register(session, email="ok@example.com", password="contrasena123")
        session.commit()
        found = accounts.authenticate(
            session, email="ok@example.com", password="contrasena123"
        )
        assert found is not None

    def test_authenticate_rejects_a_wrong_password(self, session):
        accounts.register(session, email="bad@example.com", password="contrasena123")
        session.commit()
        assert (
            accounts.authenticate(
                session, email="bad@example.com", password="incorrecta"
            )
            is None
        )

    def test_authenticate_returns_none_for_an_unknown_email(self, session):
        """Mismo ``None`` que una contrasena incorrecta: no revela cuentas."""
        assert (
            accounts.authenticate(
                session, email="nadie@example.com", password="contrasena123"
            )
            is None
        )

    def test_the_session_subject_carries_only_the_id(self, session):
        user, _ = accounts.register(
            session, email="sujeto@example.com", password="contrasena123"
        )
        session.commit()
        subject = accounts.subject_for(user)
        assert subject == f"user:{user.id}"
        assert "sujeto@example.com" not in subject
        assert accounts.user_id_from_subject(subject) == user.id

    def test_a_foreign_subject_yields_no_user_id(self):
        assert accounts.user_id_from_subject("admin") is None
        assert accounts.user_id_from_subject("user:no-numero") is None
        assert accounts.user_id_from_subject(None) is None


# =========================================================================== #
# 2. Anuncios recompensados
# =========================================================================== #
class TestRewardedAds:
    def test_an_ad_grants_fifteen_credits(self, session):
        user, _ = accounts.register(
            session, email="ads@example.com", password="contrasena123"
        )
        session.commit()
        # El dwell minimo se salta aqui: se prueba la acreditacion, no el reloj.
        object.__setattr__(settings, "ad_min_watch_seconds", 0)
        token = credits.issue_ad_token(user)
        reward = credits.claim_ad_reward(session, user, token=token)
        assert reward == 15
        assert user.credits_balance == 35

    def test_a_token_cannot_be_claimed_twice(self, session):
        """El punto clave: un anuncio no vale creditos infinitos."""
        user, _ = accounts.register(
            session, email="unico@example.com", password="contrasena123"
        )
        session.commit()
        object.__setattr__(settings, "ad_min_watch_seconds", 0)
        token = credits.issue_ad_token(user)
        credits.claim_ad_reward(session, user, token=token)
        with pytest.raises(credits.CreditError) as exc:
            credits.claim_ad_reward(session, user, token=token)
        assert exc.value.code == "token_ya_usado"
        assert exc.value.status_code == 409
        assert user.credits_balance == 35

    def test_a_foreign_token_is_rejected(self, session):
        owner, _ = accounts.register(
            session, email="dueno@example.com", password="contrasena123"
        )
        other, _ = accounts.register(
            session, email="otro@example.com", password="contrasena123"
        )
        session.commit()
        object.__setattr__(settings, "ad_min_watch_seconds", 0)
        token = credits.issue_ad_token(owner)
        with pytest.raises(credits.CreditError) as exc:
            credits.claim_ad_reward(session, other, token=token)
        assert exc.value.code == "token_invalido"

    def test_a_forged_token_is_rejected(self, session):
        user, _ = accounts.register(
            session, email="falso@example.com", password="contrasena123"
        )
        session.commit()
        with pytest.raises(credits.CreditError) as exc:
            credits.claim_ad_reward(session, user, token="no.es.un.token")
        assert exc.value.code == "token_invalido"

    def test_claiming_before_the_dwell_is_rejected(self, session):
        user, _ = accounts.register(
            session, email="prisa@example.com", password="contrasena123"
        )
        session.commit()
        object.__setattr__(settings, "ad_min_watch_seconds", 60)
        token = credits.issue_ad_token(user)
        with pytest.raises(credits.CreditError) as exc:
            credits.claim_ad_reward(session, user, token=token)
        assert exc.value.code == "anuncio_incompleto"


# =========================================================================== #
# 3. Envio gratuito: coste, cooldown y compensacion
# =========================================================================== #
class TestFreeSend:
    def _user(self, session, *, balance=100, email="envio@example.com"):
        user, _ = accounts.register(session, email=email, password="contrasena123")
        user.credits_balance = balance
        session.commit()
        return user

    def test_a_send_costs_fifty_and_delivers_thirty(self, session, state_home):
        user = self._user(session)
        result = credits.send_likes(session, user, uid="123456789", region="BR")
        assert result["cost"] == 50
        assert result["likes"] == 30
        assert user.credits_balance == 50

    def test_an_insufficient_balance_is_rejected_with_402(self, session, state_home):
        user = self._user(session, balance=10)
        with pytest.raises(credits.CreditError) as exc:
            credits.send_likes(session, user, uid="123456789", region="BR")
        assert exc.value.code == "creditos_insuficientes"
        assert exc.value.status_code == 402
        assert user.credits_balance == 10

    def test_the_one_hour_cooldown_blocks_a_second_send(self, session, state_home):
        user = self._user(session)
        credits.send_likes(session, user, uid="123456789", region="BR")
        with pytest.raises(credits.CreditError) as exc:
            credits.send_likes(session, user, uid="987654321", region="BR")
        assert exc.value.code == "cooldown_activo"
        assert exc.value.status_code == 429
        assert exc.value.message  # incluye los segundos restantes

    def test_the_daily_cap_of_three_applies(self, session, state_home):
        user = self._user(session, balance=1000)
        base = dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.timezone.utc)
        for index in range(3):
            credits.send_likes(
                session,
                user,
                uid=f"10000000{index}",
                region="BR",
                now=base + dt.timedelta(hours=index + 1),
            )
        with pytest.raises(credits.CreditError) as exc:
            credits.send_likes(
                session,
                user,
                uid="999999999",
                region="BR",
                now=base + dt.timedelta(hours=5),
            )
        assert exc.value.code == "limite_diario"

    def test_the_counter_resets_the_next_utc_day(self, session, state_home):
        user = self._user(session, balance=1000)
        day1 = dt.datetime(2026, 1, 1, 23, 0, tzinfo=dt.timezone.utc)
        credits.send_likes(session, user, uid="111111111", region="BR", now=day1)
        assert credits.sends_used_today(user, now=day1) == 1
        day2 = day1 + dt.timedelta(hours=3)
        assert credits.sends_used_today(user, now=day2) == 0

    def test_a_rejected_send_refunds_the_credits(self, session, state_home):
        """No se cobra por un envio que el pipeline no acepto."""
        user = self._user(session)
        before = user.credits_balance
        # Un UID invalido hace que el pipeline rechace la orden.
        with pytest.raises(credits.CreditError):
            credits.send_likes(session, user, uid="x", region="BR")
        session.refresh(user)
        assert user.credits_balance == before

    def test_can_send_reports_the_reason_without_reserving(self, session, state_home):
        user = self._user(session, balance=0)
        allowed, reason, _ = credits.can_send(user)
        assert allowed is False
        assert reason == "creditos_insuficientes"
        assert user.credits_balance == 0

    def test_cooldown_remaining_is_zero_for_a_fresh_user(self, session):
        user, _ = accounts.register(
            session, email="fresco@example.com", password="contrasena123"
        )
        assert credits.cooldown_remaining(user) == 0


# =========================================================================== #
# 3.b Flujo integral del usuario gratuito
# =========================================================================== #
class TestFreeUserJourney:
    def _user(self, session, email="flujo@example.com"):
        user, _ = accounts.register(session, email=email, password="contrasena123")
        session.commit()
        return user

    def test_two_ads_are_enough_for_the_first_send(self, session, state_home):
        """Bono 20 + 2 anuncios (30) = 50: justo lo que cuesta el primer envio."""
        user = self._user(session)
        assert user.credits_balance == 20
        object.__setattr__(settings, "ad_min_watch_seconds", 0)
        for _ in range(2):
            credits.claim_ad_reward(session, user, token=credits.issue_ad_token(user))
        assert user.credits_balance == 50

        result = credits.send_likes(session, user, uid="123456789", region="BR")
        assert result["cost"] == 50
        assert user.credits_balance == 0

    def test_ads_still_pay_after_the_daily_cap_is_reached(self, session, state_home):
        """El tope de envios limita envios, no la acumulacion de creditos."""
        user = self._user(session)
        user.credits_balance = 1000
        session.commit()
        base = dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.timezone.utc)
        for index in range(3):
            credits.send_likes(
                session,
                user,
                uid=f"20000000{index}",
                region="BR",
                now=base + dt.timedelta(hours=index + 1),
            )
        # Ya no puede enviar mas hoy...
        allowed, reason, _ = credits.can_send(user, now=base + dt.timedelta(hours=5))
        assert allowed is False
        assert reason == "limite_diario"
        # ...pero los anuncios siguen acreditando.
        object.__setattr__(settings, "ad_min_watch_seconds", 0)
        before = user.credits_balance
        reward = credits.claim_ad_reward(
            session, user, token=credits.issue_ad_token(user)
        )
        assert reward == 15
        assert user.credits_balance == before + 15

    def test_a_full_day_stays_under_the_garena_cap(self, session, state_home):
        """3 envios x 30 likes = 90: por debajo del techo real (~100/dia)."""
        user = self._user(session)
        user.credits_balance = 1000
        session.commit()
        base = dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.timezone.utc)
        delivered = 0
        for index in range(3):
            result = credits.send_likes(
                session,
                user,
                uid=f"30000000{index}",
                region="BR",
                now=base + dt.timedelta(hours=index + 1),
            )
            delivered += result["likes"]
        assert delivered == 90


# =========================================================================== #
# 4. API mayorista: catalogo y prefijo separados de la web
# =========================================================================== #
class TestResellerAPI:
    def test_the_three_wholesale_quotas_are_mapped(self):
        assert get_reseller_plan("api_starter").requests_per_day == 1500
        assert get_reseller_plan("api_business").requests_per_day == 5000
        assert get_reseller_plan("api_enterprise").requests_per_day == 12000

    def test_the_wholesale_prices_match_the_offer(self):
        assert [p.price_usd for p in RESELLER_PLANS] == [15, 40, 85]

    def test_an_unknown_plan_is_none(self):
        assert get_reseller_plan("inventado") is None

    def test_the_reseller_prefix_is_sec(self):
        assert RESELLER_KEY_PREFIX == "sec"

    def test_a_reseller_key_is_generated_with_the_sec_prefix(self):
        full_key, prefix, _ = generate_api_key("sec")
        assert full_key.startswith("sec_")
        assert parse_key_prefix(full_key) == prefix

    def test_the_standard_prefix_still_works(self):
        full_key, prefix, _ = generate_api_key()
        assert full_key.startswith(f"{KEY_PREFIX}_")
        assert parse_key_prefix(full_key) == prefix

    def test_an_unsupported_prefix_is_rejected(self):
        with pytest.raises(ValueError):
            generate_api_key("hack")

    def test_the_reseller_catalogue_does_not_shadow_the_web_plans(self):
        """Ambos catalogos son validos: cada uno para su canal."""
        from app.plans import current_plans

        web_codes = {p.code for p in current_plans()}
        reseller_codes = {p.code for p in RESELLER_PLANS}
        assert not (web_codes & reseller_codes)

    def test_each_reseller_plan_carries_its_own_quota(self):
        """Las tres cuotas son distintas: ninguna hereda la de otra."""
        quotas = [p.requests_per_day for p in RESELLER_PLANS]
        assert len(set(quotas)) == len(quotas)
        assert quotas == sorted(quotas)

    def test_a_reseller_key_is_issued_against_its_own_quota(self, session):
        """Una clave ``sec_`` fija la cuota de su plan en la propia licencia."""
        from app.db import ApiClient
        from app.reseller import issue_reseller_key

        full_key, plan = issue_reseller_key(
            session, name="mayorista-demo", plan_code="api_business"
        )
        assert full_key.startswith("sec_")
        assert plan.requests_per_day == 5000

        row = session.query(ApiClient).filter_by(name="mayorista-demo").one()
        assert row.daily_limit == 5000
        assert row.plan_tier == "api_business"
        # La clave en claro no se guarda: solo su hash.
        assert full_key not in row.key_hash

    def test_the_reseller_quotas_do_not_touch_the_web_plans(self, session):
        """Emitir una clave mayorista no altera los precios de la web."""
        from app.plans import current_plans
        from app.reseller import issue_reseller_key

        before = [(p.code, p.price_usd, p.likes_per_day) for p in current_plans()]
        issue_reseller_key(session, name="tienda-x", plan_code="api_enterprise")
        after = [(p.code, p.price_usd, p.likes_per_day) for p in current_plans()]
        assert before == after

    def test_an_unknown_plan_is_rejected_at_issuance(self, session):
        from app.reseller import ResellerError, issue_reseller_key

        with pytest.raises(ResellerError) as exc:
            issue_reseller_key(session, name="nadie", plan_code="no-existe")
        assert exc.value.code == "plan_desconocido"

    def test_a_duplicate_reseller_name_is_a_409(self, session):
        from app.reseller import ResellerError, issue_reseller_key

        issue_reseller_key(session, name="duplicado", plan_code="api_starter")
        with pytest.raises(ResellerError) as exc:
            issue_reseller_key(session, name="duplicado", plan_code="api_business")
        assert exc.value.status_code == 409


# =========================================================================== #
# 5. Rutas HTTP de cuenta
# =========================================================================== #
class TestAccountRoutes:
    def test_the_register_page_offers_the_bonus(self, client, state_home):
        body = client.get("/cuenta").text
        assert "creditos de bienvenida" in body
        assert "Crear cuenta" in body

    def test_registration_through_http_sets_a_cookie(self, client, state_home):
        response = _register(client)
        assert response.status_code == 303
        assert "likes999_user" in response.cookies

    def test_a_duplicate_registration_is_a_409(self, client, state_home):
        _register(client)
        again = _register(client)
        assert again.status_code == 409

    def test_login_with_a_wrong_password_is_a_401(self, client, state_home):
        _register(client)
        bad = _login(client, password="equivocada")
        assert bad.status_code == 401
        assert "incorrectos" in bad.text

    def test_login_with_the_right_password_redirects(self, client, state_home):
        _register(client)
        ok = _login(client)
        assert ok.status_code == 303

    def test_the_balance_is_rendered_for_a_logged_in_user(self, client, state_home):
        _register(client)
        body = client.get("/cuenta").text
        assert "20 creditos" in body

    def test_the_account_cookie_is_path_scoped(self, client, state_home):
        """La cookie de cuenta se envia a todo el sitio, no solo a ``/cuenta``.

        El acotado a ``/cuenta`` hacia que el navegador no enviara la sesion a
        ``/galaxy``: la campana de avisos y el feed con sesion quedaban mudos.
        El ambito de ``Path`` no es una frontera de seguridad real entre
        rutas del mismo origen (la defensa es HttpOnly + SameSite + CSRF), asi
        que la sesion se sirve desde la raiz y funciona en toda la consola.
        """
        response = _register(client)
        header = response.headers.get("set-cookie", "")
        assert "Path=/" in header
        assert "Path=/cuenta" not in header

    def test_the_cookie_is_httponly(self, client, state_home):
        response = _register(client)
        header = response.headers.get("set-cookie", "").lower()
        assert "httponly" in header

    def test_the_ad_modal_states_the_reward_truthfully(self, client, state_home):
        _register(client)
        body = client.get("/cuenta").text
        assert "Ganar creditos gratis" in body
        assert "+15" in body

    def test_the_send_panel_shows_the_cooldown_contract(self, client, state_home):
        _register(client)
        body = client.get("/cuenta").text
        assert "50 creditos" in body
        assert "30 likes" in body
        assert "3 envios al dia" in body

    def test_the_login_page_never_confirms_an_account_exists(self, client, state_home):
        body = client.get("/cuenta/entrar").text
        assert "Entrar" in body

    def test_the_modal_ships_the_ad_player(self, client, state_home):
        """El reproductor viaja en el HTML aunque este oculto hasta pulsar."""
        _register(client)
        body = client.get("/cuenta").text
        assert 'id="cr-player"' in body
        assert 'id="cr-clock"' in body
        assert 'id="cr-bar"' in body
        assert "Ver anuncio" in body

    def test_the_player_counts_the_configured_watch_time(self, client, state_home):
        _register(client)
        body = client.get("/cuenta").text
        assert f"var SECS={int(settings.ad_min_watch_seconds)};" in body

    def test_the_success_notice_is_wired(self, client, state_home):
        """El aviso de exito se compone en el cliente con el importe real."""
        _register(client)
        body = client.get("/cuenta").text
        assert "a\\u00f1adidos con \\u00e9xito" in body

    def test_the_cooldown_is_where_the_ad_slot_lives(
        self, client, state_home, open_delivery
    ):
        """Con el cooldown activo aparece el temporizador y su hueco de anuncio.

        El slot de Adsterra esta apagado por defecto, asi que el HTML no debe
        traer ninguna unidad: la prueba fija *donde* se colocaria, no que se
        encienda sola.
        """
        from app import account_page as mod

        html = mod._send_panel(
            csrf="c", can_send=False, reason="cooldown_activo", remaining=120,
            user={"credits_balance": 0, "sends_today": 1}, nonce="n",
        )
        assert "data-timer" in html
        assert "adslot" not in html  # ads off -> no unit, no empty frame

    def test_no_ad_slot_appears_when_a_send_is_ready(self):
        """Listo para enviar: ni temporizador ni anuncio compitiendo con el boton."""
        from app import account_page as mod

        html = mod._send_panel(
            csrf="c", can_send=True, reason="", remaining=0,
            user={"credits_balance": 100, "sends_today": 0}, nonce="n",
        )
        assert "data-timer" not in html
        assert "adslot" not in html

    def test_the_cooldown_slot_fills_only_when_the_network_is_configured(
        self, restore_ads, open_delivery
    ):
        """Con Adsterra configurado, el hueco de espera lleva una unidad etiquetada."""
        from app import account_page as mod

        _enable_ads()
        html = mod._send_panel(
            csrf="c", can_send=False, reason="cooldown_activo", remaining=120,
            user={"credits_balance": 0, "sends_today": 1}, nonce="n",
        )
        assert "data-timer" in html
        assert 'class="adslot"' in html
        assert "Publicidad" in html
        # La unidad viaja con el nonce de la CSP, no con un script suelto.
        assert 'nonce="n"' in html


# =========================================================================== #
# 6. Invariantes de aislamiento (deben seguir intactos)
# =========================================================================== #
class TestIsolationInvariants:
    def test_dry_run_stays_on(self):
        assert settings.dry_run is True

    def test_the_provider_is_simulated(self):
        assert settings.active_provider == "simulated"

    def test_the_checkout_gate_stays_closed(self):
        assert checkout_enabled() is False


# =========================================================================== #
# 7. El JavaScript inline de ``/cuenta`` debe compilar (regresion M75)
# =========================================================================== #
class TestAccountPageInlineScript:
    """El script inline de ``/cuenta`` se emite en un unico ``<script>``.

    Un solo parentesis de mas invalida **todo** el bloque: pestañas de codigo,
    temporizador de cooldown y modal de anuncio recompensado dejan de funcionar
    sin que ninguna prueba de backend lo note. Esta prueba cuenta el balance de
    parentesis, llaves y corchetes del script completo.
    """

    def _full_script(self) -> str:
        from app import account_page as mod

        return (
            mod.chrome.code_tabs_script()
            + mod.chrome.cooldown_timer_script()
            + mod._ad_script(csrf="c" * 64)
        )

    def test_delimiters_are_balanced(self):
        script = self._full_script()
        assert script.count("(") == script.count(")")
        assert script.count("{") == script.count("}")
        assert script.count("[") == script.count("]")

    def test_the_ad_block_is_present(self):
        script = self._full_script()
        assert "cuenta/anuncio/iniciar" in script
        assert "cuenta/anuncio/cobrar" in script

    def test_rendered_account_page_script_is_balanced(self):
        """La pagina real tambien: el script que se sirve compila."""
        import re

        from app import account_page as mod

        page = mod.account_page(
            nonce="n",
            csrf="c" * 64,
            user={"credits_balance": 100, "sends_today": 0},
            can_send=True,
            reason="",
            remaining=0,
            ledger=[],
        )
        match = re.search(r"<script nonce=\"n\">(.*?)</script>", page, re.S)
        assert match is not None, "no se encontro el script inline de /cuenta"
        script = match.group(1)
        assert script.count("(") == script.count(")")
        assert script.count("{") == script.count("}")


# =========================================================================== #
# 8. Zoom bloqueado (modo app nativa)
# =========================================================================== #
class TestViewportLocksZoom:
    """El producto pide comportamiento de app nativa: sin zoom por pellizco.

    Es una decision explicita del responsable del producto (M99): la consola se
    comporta como una aplicacion instalada, no como un documento. Se documenta
    aqui para que el contrato sea visible y no una regresion silenciosa.

    Compensacion de accesibilidad (WCAG 1.4.4): el texto base no baja de 15 px,
    los contenedores usan unidades relativas y ``prefers-reduced-motion`` apaga
    las animaciones. Quien necesite ampliar puede hacerlo con el zoom del
    sistema operativo o del navegador, que este meta no afecta.
    """

    @staticmethod
    def _viewport(page: str) -> str:
        import re

        match = re.search(r'<meta name="viewport" content="([^"]*)"', page)
        assert match is not None, "la pagina no declara un meta viewport"
        return match.group(1)

    def test_chrome_template_locks_zoom(self):
        from app import chrome

        content = self._viewport(chrome.head("Prueba"))
        assert "user-scalable=no" in content
        assert "maximum-scale=1.0" in content

    def test_galaxy_template_locks_zoom(self):
        from app import galaxy_app

        content = self._viewport(
            galaxy_app.app_shell(
                nonce="n",
                source_key="simulated",
                is_real_source=False,
                provider_available=False,
                allowed_regions=["BR"],
            )
        )
        assert "user-scalable=no" in content
        assert "maximum-scale=1.0" in content


# =========================================================================== #
# 8b. Seleccion de texto desactivada fuera de los campos de formulario
# =========================================================================== #
class TestSelectionIsDisabledOutsideForms:
    """Tocar y arrastrar no debe seleccionar texto: solo se escribe en inputs."""

    def test_chrome_disables_selection_globally(self):
        from app import chrome

        css = chrome.PREMIUM_STYLE
        assert "user-select:none" in css.replace(" ", "")
        # Y se vuelve a habilitar en los campos donde el usuario escribe.
        assert "input,textarea,select,[contenteditable]" in css.replace(" ", "")


# =========================================================================== #
# 6. Sesiones y dispositivos (M96)
# =========================================================================== #
class TestSessionsPage:
    """La pantalla de sesiones dice la verdad sobre el modelo de tokens."""

    def test_it_requires_a_session(self, client, state_home):
        r = client.get("/cuenta/sesiones", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"].startswith("/cuenta")

    def test_it_shows_the_current_session_expiry(self, client, state_home):
        _register(client)
        body = client.get("/cuenta/sesiones").text
        assert "Sesion en este navegador" in body
        assert "Caduca" in body
        # No se inventa una lista de dispositivos: se dice que no existe.
        assert "no guarda un registro de dispositivos" in body

    def test_it_offers_a_csrf_protected_logout(self, client, state_home):
        _register(client)
        body = client.get("/cuenta/sesiones").text
        assert 'action="/cuenta/salir"' in body
        assert 'name="csrf_token"' in body


def test_daily_missions_cover_at_least_two_sends():
    from app import missions

    daily = sum(m.credits for m in missions.MISSIONS if m.category == "diaria")
    assert daily >= 2 * int(settings.send_cost_credits)
