"""M2 — motor de campanas: participaciones, verificacion y dinero real.

Lo que estas pruebas fijan:

* ``ff_likes`` se declara bloqueada y el motor la rechaza: no hay simulacion.
* el presupuesto se aparta en escrow al publicar y se paga desde ahi;
* solo una actividad que consta **en la base** verifica y paga;
* doble participacion, evidencia duplicada y doble verificacion no pagan dos veces;
* el reembolso devuelve lo no gastado;
* aislamiento: nadie ve participantes ni evidencias ajenas;
* los saldos cuadran con ``CreditLedger`` (no hay economia paralela).
"""

from __future__ import annotations

import datetime as dt

import pytest
from starlette.testclient import TestClient

from app import promo_engine as engine
from app import promo_ledger as ledger
from app.db import (
    CreditLedger,
    Follow,
    PostComment,
    PromoCampaign,
    PromoEvent,
    PromoParticipation,
    SocialPost,
    User,
)
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _user(session, email: str, *, balance: int = 200) -> User:
    user = User(email=email, password_hash="", display_name=email.split("@")[0], credits_balance=balance)
    session.add(user)
    session.commit()
    session.add(
        CreditLedger(user_id=user.id, reason="welcome_bonus", amount=balance, balance_after=balance)
    )
    session.commit()
    session.refresh(user)
    return user


def _post(session, author: User, body: str = "Publicacion de la campana") -> SocialPost:
    post = SocialPost(user_id=author.id, body=body, allow_feed_publish=True)
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def _campaign(session, owner, *, activity="seguir_cuenta", budget=100, reward=30, cupo=0, post_id=None, key=""):
    return engine.create_campaign(
        session,
        owner,
        activity_key=activity,
        title="Campana de prueba real",
        budget_credits=budget,
        reward_credits=reward,
        max_participants=cupo,
        target_post_id=post_id,
        idempotency_key=key,
    )


def _published(session, owner, **kwargs):
    data = _campaign(session, owner, **kwargs)
    engine.publish(session, owner, data["id"])
    return session.get(PromoCampaign, data["id"])


def _join(session, user, campaign):
    return engine.join(session, user, campaign.id)["participation"]


# --------------------------------------------------------------------------- #
# Catalogo y creacion
# --------------------------------------------------------------------------- #
def test_ff_likes_is_declared_blocked_and_never_created(session):
    from app.promo_activities import catalog

    entry = next(item for item in catalog() if item["key"] == "ff_likes")
    assert entry["available"] is False
    assert entry["blocked_reasons"]

    owner = _user(session, "owner-ff@example.com")
    with pytest.raises(engine.ActivityError) as exc:
        engine.create_campaign(
            session,
            owner,
            activity_key="ff_likes",
            title="Likes de Free Fire",
            budget_credits=100,
            reward_credits=50,
        )
    assert exc.value.code == "actividad_no_disponible"
    assert exc.value.status_code == 409
    assert session.query(PromoCampaign).count() == 0


def test_campaign_requires_an_owned_target_post(session):
    owner = _user(session, "owner-target@example.com")
    other = _user(session, "other-target@example.com")
    foreign_post = _post(session, other)

    with pytest.raises(engine.PromoError) as exc:
        _campaign(session, owner, activity="comentar_post", post_id=foreign_post.id)
    assert exc.value.code == "objetivo_ajeno"

    with pytest.raises(engine.PromoError):
        _campaign(session, owner, activity="comentar_post", post_id=None)


def test_budget_must_cover_one_reward(session):
    owner = _user(session, "owner-budget@example.com")
    with pytest.raises(engine.PromoError) as exc:
        _campaign(session, owner, budget=10, reward=30)
    assert exc.value.code == "presupuesto_insuficiente"


# --------------------------------------------------------------------------- #
# Escrow
# --------------------------------------------------------------------------- #
def test_publish_reserves_budget_once(session):
    owner = _user(session, "owner-publish@example.com", balance=200)
    campaign = _published(session, owner, budget=100)

    session.refresh(owner)
    assert campaign.status == "active"
    assert campaign.reserved_credits == 100
    assert owner.credits_balance == 100
    assert ledger.reconcile(session, owner)["consistent"] is True

    engine.publish(session, owner, campaign.id)  # idempotente
    session.refresh(owner)
    assert owner.credits_balance == 100
    assert session.query(PromoCampaign).get(campaign.id).reserved_credits == 100


def test_publish_without_balance_is_rejected(session):
    owner = _user(session, "owner-poor@example.com", balance=10)
    data = _campaign(session, owner, budget=100)
    with pytest.raises(ledger.PromoError) as exc:
        engine.publish(session, owner, data["id"])
    assert exc.value.code == "creditos_insuficientes"
    assert session.get(PromoCampaign, data["id"]).status == "draft"


# --------------------------------------------------------------------------- #
# Participaciones
# --------------------------------------------------------------------------- #
def test_owner_cannot_join_own_campaign_and_duplicates_are_rejected(session):
    owner = _user(session, "owner-join@example.com")
    worker = _user(session, "worker-join@example.com", balance=0)
    campaign = _published(session, owner)

    with pytest.raises(engine.PromoError) as exc:
        engine.join(session, owner, campaign.id)
    assert exc.value.code == "campana_propia"

    first = _join(session, worker, campaign)
    assert first["status"] == "assigned"

    with pytest.raises(engine.PromoError) as exc:
        engine.join(session, worker, campaign.id)
    assert exc.value.code == "ya_participas"
    assert session.query(PromoParticipation).count() == 1


def test_join_respects_the_participant_cap(session):
    owner = _user(session, "owner-cap@example.com")
    one = _user(session, "one-cap@example.com", balance=0)
    two = _user(session, "two-cap@example.com", balance=0)
    campaign = _published(session, owner, cupo=1)

    _join(session, one, campaign)
    with pytest.raises(engine.PromoError) as exc:
        engine.join(session, two, campaign.id)
    assert exc.value.code == "cupo_completo"


def test_daily_limit_blocks_new_participations(session, monkeypatch):
    monkeypatch.setattr(engine, "DAILY_PARTICIPATION_LIMIT", 2)
    owner = _user(session, "owner-limit@example.com", balance=1000)
    worker = _user(session, "worker-limit@example.com", balance=0)

    ids = [_published(session, owner).id for _ in range(3)]
    for campaign_id in ids[:2]:
        engine.join(session, worker, campaign_id)
    with pytest.raises(engine.PromoError) as exc:
        engine.join(session, worker, ids[2])
    assert exc.value.code == "limite_diario"
    assert exc.value.status_code == 429


def test_inactive_campaign_rejects_new_participants(session):
    owner = _user(session, "owner-paused@example.com")
    worker = _user(session, "worker-paused@example.com", balance=0)
    campaign = _published(session, owner)
    engine.set_status(session, owner, campaign.id, status="paused")

    with pytest.raises(engine.PromoError) as exc:
        engine.join(session, worker, campaign.id)
    assert exc.value.code == "campana_no_activa"


# --------------------------------------------------------------------------- #
# Evidencia
# --------------------------------------------------------------------------- #
def test_submit_filters_content_and_rejects_duplicate_evidence(session):
    owner = _user(session, "owner-evidence@example.com")
    first = _user(session, "first-evidence@example.com", balance=0)
    second = _user(session, "second-evidence@example.com", balance=0)
    campaign = _published(session, owner)

    one = _join(session, first, campaign)
    two = _join(session, second, campaign)

    with pytest.raises(engine.PromoError) as exc:
        engine.submit(session, first, one["id"], evidence_text="corto")
    assert exc.value.code == "evidencia_corta"

    with pytest.raises(engine.PromoError) as exc:
        engine.submit(session, first, one["id"], evidence_text="gana dinero gratis en bitly ahora mismo")
    assert exc.value.code == "contenido_bloqueado"

    done = engine.submit(
        session, first, one["id"], evidence_text="Segui la cuenta y deje constancia", evidence_ref="perfil"
    )["participation"]
    assert done["status"] == "completed"

    with pytest.raises(engine.PromoError) as exc:
        engine.submit(session, second, two["id"], evidence_text="Segui la cuenta y deje constancia")
    assert exc.value.code == "evidencia_duplicada"

    with pytest.raises(engine.PromoError) as exc:
        engine.submit(session, first, one["id"], evidence_text="Otra evidencia distinta valida")
    assert exc.value.code == "estado_invalido"


def test_submit_is_isolated_per_user(session):
    owner = _user(session, "owner-iso@example.com")
    first = _user(session, "first-iso@example.com", balance=0)
    second = _user(session, "second-iso@example.com", balance=0)
    campaign = _published(session, owner)
    one = _join(session, first, campaign)
    _join(session, second, campaign)

    with pytest.raises(engine.PromoError) as exc:
        engine.submit(session, second, one["id"], evidence_text="Intento ajeno de evidencia")
    assert exc.value.code == "participacion_no_encontrada"


# --------------------------------------------------------------------------- #
# Verificacion y pago
# --------------------------------------------------------------------------- #
def test_verify_requires_real_activity_and_pays_from_escrow(session):
    owner = _user(session, "owner-verify@example.com", balance=200)
    worker = _user(session, "worker-verify@example.com", balance=0)
    campaign = _published(session, owner, budget=100, reward=30)
    participation = _join(session, worker, campaign)
    engine.submit(session, worker, participation["id"], evidence_text="Ya sigo la cuenta del creador")

    with pytest.raises(engine.PromoError) as exc:
        engine.verify_participation(session, owner, participation["id"])
    assert exc.value.code == "actividad_no_cumplida"
    session.refresh(worker)
    assert worker.credits_balance == 0

    session.add(Follow(follower_id=worker.id, followee_id=owner.id))
    session.commit()

    paid = engine.verify_participation(session, owner, participation["id"])
    assert paid["paid_credits"] == 30
    session.refresh(worker)
    session.refresh(owner)
    assert worker.credits_balance == 30
    assert owner.credits_balance == 100  # 200 - 100 de escrow
    assert ledger.reconcile(session, worker)["consistent"] is True
    assert ledger.reconcile(session, owner)["consistent"] is True

    campaign = session.get(PromoCampaign, campaign.id)
    assert campaign.spent_credits == 30
    assert campaign.reserved_credits == 70
    assert engine.metrics(session, campaign)["verified"] == 1


def test_verification_cannot_be_repeated_and_pays_once(session):
    owner = _user(session, "owner-twice@example.com", balance=200)
    worker = _user(session, "worker-twice@example.com", balance=0)
    campaign = _published(session, owner)
    participation = _join(session, worker, campaign)
    engine.submit(session, worker, participation["id"], evidence_text="Comentario dejado en la publicacion")
    session.add(Follow(follower_id=worker.id, followee_id=owner.id))
    session.commit()
    engine.verify_participation(session, owner, participation["id"])

    with pytest.raises(engine.PromoError) as exc:
        engine.verify_participation(session, owner, participation["id"])
    assert exc.value.code == "estado_invalido"
    session.refresh(worker)
    assert worker.credits_balance == 30
    assert session.query(PromoEvent).filter_by(kind="verified").count() == 1


def test_only_the_owner_can_verify(session):
    owner = _user(session, "owner-perm@example.com", balance=200)
    stranger = _user(session, "stranger-perm@example.com", balance=0)
    worker = _user(session, "worker-perm@example.com", balance=0)
    campaign = _published(session, owner)
    participation = _join(session, worker, campaign)
    engine.submit(session, worker, participation["id"], evidence_text="Evidencia para verificar")

    with pytest.raises(engine.PromoError) as exc:
        engine.verify_participation(session, stranger, participation["id"])
    assert exc.value.code == "campana_no_encontrada"
    assert exc.value.status_code == 404


def test_reject_pays_nothing(session):
    owner = _user(session, "owner-reject@example.com", balance=200)
    worker = _user(session, "worker-reject@example.com", balance=0)
    campaign = _published(session, owner)
    participation = _join(session, worker, campaign)
    engine.submit(session, worker, participation["id"], evidence_text="Evidencia que sera rechazada")

    data = engine.reject(session, owner, participation["id"], reason="abuso")
    assert data["participation"]["status"] == "rejected"
    session.refresh(worker)
    assert worker.credits_balance == 0
    assert session.get(PromoCampaign, campaign.id).spent_credits == 0


def test_cancel_refunds_only_the_unspent_escrow(session):
    owner = _user(session, "owner-cancel@example.com", balance=200)
    worker = _user(session, "worker-cancel@example.com", balance=0)
    campaign = _published(session, owner, budget=100, reward=30)
    participation = _join(session, worker, campaign)
    engine.submit(session, worker, participation["id"], evidence_text="Evidencia para el pago parcial")
    session.add(Follow(follower_id=worker.id, followee_id=owner.id))
    session.commit()
    engine.verify_participation(session, owner, participation["id"])

    data = engine.cancel(session, owner, campaign.id)
    assert data["status"] == "cancelled"
    session.refresh(owner)
    assert owner.credits_balance == 170  # 200 - 100 + 70
    assert data["spent_credits"] == 30
    assert data["refunded_credits"] == 70
    assert ledger.reconcile(session, owner)["consistent"] is True


# --------------------------------------------------------------------------- #
# Lectura, aislamiento y metricas
# --------------------------------------------------------------------------- #
def test_detail_hides_participants_from_strangers(session):
    owner = _user(session, "owner-detail@example.com", balance=200)
    worker = _user(session, "worker-detail@example.com", balance=0)
    stranger = _user(session, "stranger-detail@example.com", balance=0)
    campaign = _published(session, owner)
    participation = _join(session, worker, campaign)
    engine.submit(session, worker, participation["id"], evidence_text="Evidencia privada del trabajador")

    owner_view = engine.detail(session, owner, campaign.id)
    assert owner_view["is_owner"] is True
    assert owner_view["participants"][0]["evidence_text"].startswith("Evidencia privada")

    stranger_view = engine.detail(session, stranger, campaign.id)
    assert stranger_view["is_owner"] is False
    assert "participants" not in stranger_view
    assert stranger_view["my_participation"] is None


def test_draft_campaign_is_invisible_to_others(session):
    owner = _user(session, "owner-draft@example.com")
    stranger = _user(session, "stranger-draft@example.com", balance=0)
    data = _campaign(session, owner)

    with pytest.raises(engine.PromoError) as exc:
        engine.detail(session, stranger, data["id"])
    assert exc.value.status_code == 404
    assert engine.public_list(session) == []


def test_public_list_and_metrics_reflect_real_rows(session):
    owner = _user(session, "owner-metrics@example.com", balance=200)
    worker = _user(session, "worker-metrics@example.com", balance=0)
    campaign = _published(session, owner)
    participation = _join(session, worker, campaign)

    listing = engine.public_list(session)
    assert len(listing) == 1
    assert listing[0]["metrics"]["participants"] == 1
    assert listing[0]["metrics"]["assigned"] == 1

    engine.submit(session, worker, participation["id"], evidence_text="Evidencia real de la actividad")
    metrics = engine.metrics(session, session.get(PromoCampaign, campaign.id))
    assert metrics["completed"] == 1
    assert metrics["verified"] == 0
    assert metrics["paid_credits"] == 0


def test_admin_overview_aggregates_without_fake_numbers(session):
    owner = _user(session, "owner-admin@example.com", balance=200)
    _published(session, owner, budget=100, reward=30)
    overview = engine.admin_overview(session)
    assert overview["totals"]["total_campaigns"] == 1
    assert overview["totals"]["active"] == 1
    assert overview["totals"]["reserved_credits"] == 100
    assert overview["totals"]["verified"] == 0


# --------------------------------------------------------------------------- #
# API HTTP
# --------------------------------------------------------------------------- #
def _register(client: TestClient, email: str, name: str = "Jugador") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def _fund(session, email: str, amount: int) -> User:
    user = session.query(User).filter_by(email=email).one()
    user.credits_balance = int(user.credits_balance or 0) + amount
    session.add(
        CreditLedger(
            user_id=user.id,
            reason="ad_reward",
            amount=amount,
            balance_after=int(user.credits_balance),
        )
    )
    session.commit()
    return user


def _login(client: TestClient, email: str) -> dict:
    client.cookies.clear()
    response = client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "clave-segura-123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_api_end_to_end_pays_only_after_real_verification(client, session):
    owner = _register(client, "api-owner@example.com", "Owner")
    _fund(session, "api-owner@example.com", 200)

    post = client.post(
        "/api/v2/posts",
        json={"body": "Publicacion para la campana de comentarios", "allow_feed_publish": True},
        headers=_headers(owner["csrf"]),
    )
    assert post.status_code == 201, post.text
    post_id = post.json()["post"]["id"]

    created = client.post(
        "/api/v2/promo/campaigns",
        json={
            "activity": "comentar_post",
            "title": "Comenta y gana creditos",
            "budget_credits": 100,
            "reward_credits": 25,
            "target_post_id": post_id,
            "idempotency_key": "api-campaign-1",
        },
        headers=_headers(owner["csrf"]),
    )
    assert created.status_code == 201, created.text
    campaign = created.json()
    assert campaign["status"] == "draft"
    assert campaign["activity"] == "comentar_post"

    missing_csrf = client.post(f"/api/v2/promo/campaigns/{campaign['id']}/publish")
    assert missing_csrf.status_code == 403

    published = client.post(
        f"/api/v2/promo/campaigns/{campaign['id']}/publish",
        headers=_headers(owner["csrf"]),
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "active"
    assert published.json()["reserved_credits"] == 100

    listing = client.get("/api/v2/promo/campaigns").json()["items"]
    assert [item["id"] for item in listing] == [campaign["id"]]

    worker = _register(client, "api-worker@example.com", "Worker")
    joined = client.post(
        f"/api/v2/promo/campaigns/{campaign['id']}/join",
        json={"idempotency_key": "join-1"},
        headers=_headers(worker["csrf"]),
    )
    assert joined.status_code == 200, joined.text
    participation_id = joined.json()["participation"]["id"]

    duplicate = client.post(
        f"/api/v2/promo/campaigns/{campaign['id']}/join",
        json={"idempotency_key": "join-2"},
        headers=_headers(worker["csrf"]),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "ya_participas"

    submitted = client.post(
        f"/api/v2/promo/participations/{participation_id}/submit",
        json={"evidence_text": "Comente en la publicacion del creador"},
        headers=_headers(worker["csrf"]),
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["participation"]["status"] == "completed"

    owner = _login(client, "api-owner@example.com")
    early = client.post(
        f"/api/v2/promo/participations/{participation_id}/verify",
        headers=_headers(owner["csrf"]),
    )
    assert early.status_code == 409
    assert early.json()["detail"]["code"] == "actividad_no_cumplida"

    worker = _login(client, "api-worker@example.com")
    comment = client.post(
        f"/api/v2/posts/{post_id}/comments",
        json={"body": "Buen aporte, gracias por compartir"},
        headers=_headers(worker["csrf"]),
    )
    assert comment.status_code == 201, comment.text

    owner = _login(client, "api-owner@example.com")
    verified = client.post(
        f"/api/v2/promo/participations/{participation_id}/verify",
        headers=_headers(owner["csrf"]),
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["paid_credits"] == 25

    worker = _login(client, "api-worker@example.com")
    wallet = client.get("/api/v2/wallet").json()
    assert wallet["balance"] == 20 + 25
    assert any(row["reason"] == "promo_reward" for row in wallet["ledger"])

    detail = client.get(f"/api/v2/promo/campaigns/{campaign['id']}").json()
    assert detail["metrics"]["verified"] == 1
    assert detail["metrics"]["paid_credits"] == 25
    assert detail["spent_credits"] == 25
    # Todo el presupuesto se aparto en escrow al publicar: lo no gastado sigue
    # reservado (75), asi que no queda presupuesto "libre".
    assert detail["reserved_credits"] == 75
    assert detail["available_credits"] == 0


def test_api_ff_likes_is_refused_with_a_reason(client):
    owner = _register(client, "api-ff@example.com", "FF")
    _fund_by_register = owner  # noqa: F841  (solo para claridad del flujo)
    response = client.post(
        "/api/v2/promo/campaigns",
        json={
            "activity": "ff_likes",
            "title": "Likes de Free Fire",
            "budget_credits": 100,
            "reward_credits": 50,
        },
        headers=_headers(owner["csrf"]),
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "actividad_no_disponible"

    catalog = client.get("/api/v2/promo/activities").json()["items"]
    ff = next(item for item in catalog if item["key"] == "ff_likes")
    assert ff["available"] is False
    assert len(ff["blocked_reasons"]) >= 3


def test_api_admin_overview_requires_operator_session(client):
    anonymous = client.get("/api/v2/promo/admin/campaigns")
    assert anonymous.status_code == 401

    login = client.post(
        "/api/v2/admin/login", json={"username": "admin", "password": "test-admin-password"}
    )
    assert login.status_code == 200, login.text
    admin_csrf = login.json()["csrf"]
    allowed = client.get(
        "/api/v2/promo/admin/campaigns", headers={"X-CSRF-Token": admin_csrf}
    )
    assert allowed.status_code == 200
    assert "totals" in allowed.json()


def test_api_dashboard_is_private_to_the_account(client):
    _register(client, "api-dash@example.com", "Dash")
    dashboard = client.get("/api/v2/promo/me")
    assert dashboard.status_code == 200
    assert dashboard.json()["campaigns"] == []
    assert dashboard.json()["daily_limit"] >= 1
    assert any(item["key"] == "ff_likes" for item in dashboard.json()["activities"])

    client.cookies.clear()
    assert client.get("/api/v2/promo/me").status_code == 401


def test_m2_does_not_touch_m1_accounting(session):
    """La suma de movimientos sigue explicando el saldo despues de un pago M2."""
    owner = _user(session, "owner-audit@example.com", balance=300)
    worker = _user(session, "worker-audit@example.com", balance=0)
    campaign = _published(session, owner, budget=120, reward=40)
    participation = _join(session, worker, campaign)
    engine.submit(session, worker, participation["id"], evidence_text="Evidencia auditada del trabajo")
    session.add(Follow(follower_id=worker.id, followee_id=owner.id))
    session.commit()
    engine.verify_participation(session, owner, participation["id"])

    for user in (owner, worker):
        assert ledger.reconcile(session, user)["consistent"] is True

    settlements = session.query(ledger.PromoSettlement).all()
    assert {row.kind for row in settlements} == {"reserve", "settle"}
    assert sum(row.amount for row in settlements if row.kind == "reserve") == 120
    assert sum(row.amount for row in settlements if row.kind == "settle") == 40
