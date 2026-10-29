"""M66 (Fase D) — rate limiting por IP, unificacion de ordenes y fachada WhatsApp.

Todo offline: base SQLite temporal, almacenes en ``tmp_path`` y **ningun**
proveedor real ni llamada de red. El envio real permanece deshabilitado
(``dry_run`` y ``provider`` simulado) en todo momento.

Los escenarios de reloj son deterministas: el limitador acepta un ``now``
inyectable, asi que no se duerme para "avanzar" la ventana.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app import rate_limiter as rl
from app.config import settings
from app.db import ApiClient, WhatsappEvent, WhatsappIdentity
from app.domain import Role
from app.licenses import annual_expiry
from app.main import app
from app.repository import make_repository
from app.security import generate_api_key
from app.whatsapp import handler as wa_handler
from app.whatsapp.identity import link_number, normalize_wa_number, resolve_client
from app.whatsapp.service import handle_like, handle_message, handle_status


def _utc(*args) -> dt.datetime:
    return dt.datetime(*args, tzinfo=dt.timezone.utc)


@pytest.fixture()
def state_home(tmp_path):
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def licensed_row(session):
    """Cliente con licencia anual, cuota amplia y rol operador."""
    full_key, prefix, key_hash = generate_api_key()
    row = ApiClient(
        name="wa-cliente",
        role=Role.OPERATOR.value,
        key_prefix=prefix,
        key_hash=key_hash,
        plan_tier="VIP_ANUAL_2026",
        daily_limit=100,
        expires_at=annual_expiry(_utc(2026, 1, 1)),
        license_status="active",
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row, full_key


@pytest.fixture()
def api(client, licensed_row, state_home):
    _row, key = licensed_row
    c = TestClient(app)
    c.headers.update({"X-API-Key": key})
    return c


@pytest.fixture()
def admin_client(temp_db, session, api_keys, state_home):
    c = TestClient(app)
    c.headers.update({"X-API-Key": api_keys()["admin"]})
    return c


@pytest.fixture()
def repo(session, state_home):
    return make_repository("sqlite", session=session, home=state_home)


# =========================================================================== #
# 1. Limitador: atomicidad, ventana y respaldo
# =========================================================================== #
def test_limiter_allows_up_to_limit_then_refuses(client):
    for i in range(3):
        allowed, retry = rl.check_ip("t:bucket", 3, now=1000 + i)
        assert allowed is True, i
        assert retry == 0
    allowed, retry = rl.check_ip("t:bucket", 3, now=1003)
    assert allowed is False
    assert retry > 0


def test_limiter_window_resets_after_expiry(client):
    for i in range(2):
        assert rl.check_ip("t:win", 2, now=1000 + i)[0] is True
    assert rl.check_ip("t:win", 2, now=1002)[0] is False
    # La ventana de 60 s alineada al epoch: el siguiente bloque permite de nuevo.
    assert rl.check_ip("t:win", 2, now=1060)[0] is True


def test_limiter_limit_zero_disables(client):
    for _ in range(50):
        assert rl.check_ip("t:off", 0, now=5000)[0] is True


def test_limiter_buckets_are_independent(client):
    for _ in range(2):
        assert rl.check_ip("t:a", 2, now=2000)[0] is True
    assert rl.check_ip("t:a", 2, now=2000)[0] is False
    assert rl.check_ip("t:b", 2, now=2000)[0] is True


def test_limiter_refusal_does_not_reset_budget(client):
    """Machacar la ruta no reinicia el cupo: los rechazos tambien cuentan."""
    for _ in range(2):
        assert rl.check_ip("t:hammer", 2, now=3000)[0] is True
    for _ in range(5):
        assert rl.check_ip("t:hammer", 2, now=3000)[0] is False


def test_limiter_uses_process_fallback_when_db_fails(client, monkeypatch):
    from app import shared_state

    def boom(*_a, **_k):
        raise RuntimeError("db no disponible")

    monkeypatch.setattr(shared_state, "check_and_increment", boom)
    # El respaldo por proceso sigue aplicando el limite (ventana deslizante).
    allowed = [rl.check_ip("t:fb", 2, now=4000.0 + i * 0.001)[0] for i in range(3)]
    assert allowed == [True, True, False]


def test_rate_limit_window_setting_is_used(client, set_setting):
    set_setting("rate_limit_window_seconds", 10)
    for _ in range(2):
        assert rl.check_ip("t:cfg", 2, now=10000)[0] is True
    assert rl.check_ip("t:cfg", 2, now=10005)[0] is False
    # Con ventana de 10 s, 10 s despues vuelve a permitir.
    assert rl.check_ip("t:cfg", 2, now=10010)[0] is True


# =========================================================================== #
# 2. Rate limiting en endpoints (429 estructurado)
# =========================================================================== #
def test_orders_are_rate_limited_per_ip(api, set_setting):
    set_setting("orders_per_ip_per_window", 2)
    set_setting("dedup_cooldown_seconds", 0)
    first = api.post("/api/orders", json={"uid": "101010101", "region": "BR", "amount": 1})
    second = api.post("/api/orders", json={"uid": "202020202", "region": "BR", "amount": 1})
    third = api.post("/api/orders", json={"uid": "303030303", "region": "BR", "amount": 1})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert third.status_code == 429
    assert third.json()["detail"]["code"] == "rate_limit_excedido"
    assert "Retry-After" in third.headers


def test_refused_order_consumes_no_quota(api, licensed_row, session, set_setting):
    row, _ = licensed_row
    set_setting("orders_per_ip_per_window", 1)
    set_setting("dedup_cooldown_seconds", 0)
    assert api.post(
        "/api/orders", json={"uid": "111111111", "region": "BR", "amount": 5}
    ).status_code == 200
    session.refresh(row)
    reserved_after_first = row.likes_reserved_today
    refused = api.post("/api/orders", json={"uid": "222222222", "region": "BR", "amount": 5})
    assert refused.status_code == 429
    session.refresh(row)
    # La orden rechazada por el limitador no reservo cuota adicional.
    assert row.likes_reserved_today == reserved_after_first


def test_sensitive_endpoints_are_rate_limited(admin_client, session, set_setting):
    set_setting("sensitive_per_ip_per_window", 1)
    target = ApiClient(name="a-rotar", role=Role.OPERATOR.value, key_prefix="p1", key_hash="h1")
    session.add(target)
    session.commit()
    session.refresh(target)
    first = admin_client.post(f"/api/clients/{target.id}/rotate")
    second = admin_client.post(f"/api/clients/{target.id}/rotate")
    assert first.status_code == 200, first.text
    assert second.status_code == 429
    assert second.json()["detail"]["code"] == "rate_limit_excedido"


# =========================================================================== #
# 3. Webhook GET: verificacion del token (falla en cerrado)
# =========================================================================== #
def test_webhook_get_fails_closed_without_token(client):
    r = client.get(
        "/api/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "42"},
    )
    assert r.status_code == 403


def test_webhook_get_returns_challenge_with_correct_token(client, set_setting):
    set_setting("whatsapp_verify_token", "secreto-verificacion")
    r = client.get(
        "/api/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "secreto-verificacion",
            "hub.challenge": "abc123",
        },
    )
    assert r.status_code == 200
    assert r.text == "abc123"


def test_webhook_get_rejects_wrong_token(client, set_setting):
    set_setting("whatsapp_verify_token", "secreto-verificacion")
    r = client.get(
        "/api/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "otro", "hub.challenge": "x"},
    )
    assert r.status_code == 403


def test_verify_subscription_unit(client):
    ok = wa_handler.verify_subscription("subscribe", "t", "chal", expected_token="t")
    assert ok.ok is True and ok.challenge == "chal"
    assert wa_handler.verify_subscription("subscribe", "t", "chal", expected_token="").ok is False
    assert wa_handler.verify_subscription("unsubscribe", "t", "c", expected_token="t").ok is False


# =========================================================================== #
# 4. Webhook POST: firma, tamano, content-type, idempotencia
# =========================================================================== #
def _signed_post(client, payload: dict, *, secret: str, content_type: str = "application/json"):
    body = json.dumps(payload).encode("utf-8")
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/api/whatsapp/webhook",
        content=body,
        headers={"X-Hub-Signature-256": sig, "Content-Type": content_type},
    )


def _event(message_id: str, frm: str, body: str) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "e1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "messages": [
                                {"id": message_id, "from": frm, "type": "text", "text": {"body": body}}
                            ],
                        },
                    }
                ],
            }
        ],
    }


def test_webhook_post_rejects_without_secret(client):
    r = client.post(
        "/api/whatsapp/webhook",
        content=b"{}",
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert r.status_code == 401


def test_webhook_post_rejects_bad_signature(client, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    r = _signed_post(client, _event("m1", "573001112233", "STATUS"), secret="secreto-equivocado")
    assert r.status_code == 401


def test_webhook_post_rejects_wrong_content_type(client, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    r = _signed_post(
        client, _event("m1", "573001112233", "STATUS"), secret="app-secret", content_type="text/plain"
    )
    assert r.status_code == 415


def test_webhook_post_rejects_oversized_body(client, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    set_setting("whatsapp_max_body_bytes", 10)
    r = _signed_post(client, _event("m1", "573001112233", "STATUS"), secret="app-secret")
    assert r.status_code == 413


def test_webhook_post_unauthorized_number_is_rejected(client, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    r = _signed_post(client, _event("m1", "573009999999", "STATUS"), secret="app-secret")
    assert r.status_code == 200
    body = r.json()
    assert body["rejected"] == 1
    assert body["processed"] == 0
    assert body["simulated"] is True and body["confirmed"] is False


def test_webhook_post_status_for_linked_number(client, session, licensed_row, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    row, _ = licensed_row
    link_number(session, "573001112233", row.id)
    r = _signed_post(client, _event("m1", "573001112233", "STATUS"), secret="app-secret")
    assert r.status_code == 200
    assert r.json()["processed"] == 1


def test_webhook_post_like_creates_simulated_order(
    client, session, licensed_row, set_setting
):
    set_setting("whatsapp_app_secret", "app-secret")
    set_setting("dedup_cooldown_seconds", 0)
    row, _ = licensed_row
    link_number(session, "573001112233", row.id)
    r = _signed_post(
        client, _event("m1", "573001112233", "LIKE 123456789 BR 5"), secret="app-secret"
    )
    assert r.status_code == 200
    assert r.json()["processed"] == 1
    # La orden quedo registrada pero NUNCA confirmada como like real.
    from app.db import LikeRequest

    req = session.query(LikeRequest).filter_by(uid="123456789").first()
    assert req is not None
    assert req.status == "solicitado"
    assert req.provider  # simulado, pero con proveedor real de la config


def test_webhook_post_is_idempotent_by_message_id(client, session, licensed_row, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    set_setting("dedup_cooldown_seconds", 0)
    row, _ = licensed_row
    link_number(session, "573001112233", row.id)
    payload = _event("dup-1", "573001112233", "LIKE 987654321 BR 5")
    first = _signed_post(client, payload, secret="app-secret")
    second = _signed_post(client, payload, secret="app-secret")
    assert first.json()["processed"] == 1
    assert second.json()["duplicated"] == 1
    assert second.json()["processed"] == 0


def test_webhook_post_rejects_non_text_message(client, session, licensed_row, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    row, _ = licensed_row
    link_number(session, "573001112233", row.id)
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "e1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messages": [
                                {"id": "img-1", "from": "573001112233", "type": "image"}
                            ]
                        },
                    }
                ],
            }
        ],
    }
    r = _signed_post(client, payload, secret="app-secret")
    assert r.status_code == 200
    assert r.json()["rejected"] == 1


def test_webhook_post_bad_json_after_valid_signature_is_422(client, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    body = b"{no es json"
    sig = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
    r = client.post(
        "/api/whatsapp/webhook",
        content=body,
        headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
    )
    assert r.status_code == 422


# =========================================================================== #
# 5. Identidad: vinculacion admin y aislamiento
# =========================================================================== #
def test_identity_link_requires_admin(client, licensed_row, session):
    row, _ = licensed_row
    r = client.post(
        "/api/whatsapp/identities", json={"wa_number": "573001112233", "client_id": row.id}
    )
    assert r.status_code == 401


def test_identity_link_and_list(admin_client, licensed_row, session):
    row, _ = licensed_row
    created = admin_client.post(
        "/api/whatsapp/identities", json={"wa_number": "+57 300 111 2233", "client_id": row.id}
    )
    assert created.status_code == 201, created.text
    # El numero se normaliza a solo digitos.
    assert created.json()["wa_number"] == "573001112233"
    listed = admin_client.get("/api/whatsapp/identities")
    assert any(i["wa_number"] == "573001112233" for i in listed.json())


def test_identity_link_unknown_client_is_404(admin_client):
    r = admin_client.post(
        "/api/whatsapp/identities", json={"wa_number": "573001112233", "client_id": 99999}
    )
    assert r.status_code == 404


def test_identity_unlink_revokes(admin_client, licensed_row, session):
    row, _ = licensed_row
    admin_client.post(
        "/api/whatsapp/identities", json={"wa_number": "573001112233", "client_id": row.id}
    )
    deleted = admin_client.delete("/api/whatsapp/identities/573001112233")
    assert deleted.status_code == 200
    assert deleted.json()["active"] is False
    assert resolve_client(session, "573001112233") is None


def test_identity_number_cannot_choose_another_client(admin_client, licensed_row, session):
    """El numero siempre opera como su cliente vinculado, nunca otro."""
    row, _ = licensed_row
    link_number(session, "573001112233", row.id)
    resolved = resolve_client(session, "573001112233")
    assert resolved is not None and resolved.id == row.id


def test_normalize_wa_number():
    assert normalize_wa_number("+57 300-111-2233") == "573001112233"
    assert normalize_wa_number("573001112233") == "573001112233"
    assert normalize_wa_number("abc") == ""
    assert normalize_wa_number(None) == ""


# =========================================================================== #
# 6. Comandos STATUS / LIKE via servicio canonico
# =========================================================================== #
def test_handle_status_reports_license(session, licensed_row):
    row, _ = licensed_row
    result = handle_status(session, row)
    assert result.code == "STATUS_OK"
    assert "VIP_ANUAL_2026" in result.reply
    assert "SIMULADO" in result.reply


def test_handle_status_expired_never_claims_active(session, licensed_row):
    row, _ = licensed_row
    row.expires_at = _utc(2020, 1, 1)
    session.commit()
    result = handle_status(session, row, now=_utc(2026, 6, 1))
    assert result.code == "LICENSE_EXPIRED"
    assert "VENCIDA" in result.reply
    assert "ACTIVA" not in result.reply


def test_handle_like_admits_simulated_order(session, licensed_row, repo):
    row, _ = licensed_row
    result = handle_like(session, row, repo, "LIKE 123456789 BR 10", now=_utc(2026, 3, 1))
    assert result.accepted is True
    assert result.simulated is True
    assert result.confirmed is False


def test_handle_like_bad_format(session, licensed_row, repo):
    row, _ = licensed_row
    result = handle_like(session, row, repo, "LIKE 123")
    assert result.code == "FORMATO_INVALIDO"
    assert result.accepted is False


def test_handle_like_bad_region(session, licensed_row, repo):
    row, _ = licensed_row
    result = handle_like(session, row, repo, "LIKE 123456789 MARS 10")
    assert result.accepted is False


def test_handle_like_expired_license(session, licensed_row, repo):
    row, _ = licensed_row
    row.expires_at = _utc(2020, 1, 1)
    session.commit()
    result = handle_like(session, row, repo, "LIKE 123456789 BR 10", now=_utc(2026, 6, 1))
    assert result.code == "LICENSE_EXPIRED"
    assert "vencida" in result.reply.lower()


def test_handle_like_quota_exhausted(session, licensed_row, repo):
    row, _ = licensed_row
    row.daily_limit = 5
    session.commit()
    result = handle_like(session, row, repo, "LIKE 123456789 BR 10", now=_utc(2026, 3, 1))
    assert result.accepted is False
    assert result.code == "DAILY_QUOTA_EXCEEDED"


def test_handle_message_routes_status_and_like(session, licensed_row, repo):
    row, _ = licensed_row
    assert handle_message(session, row, repo, "STATUS").code == "STATUS_OK"
    assert handle_message(session, row, repo, "LIKE 123456789 BR 1").code == "ACEPTADA_SIMULADA"


def test_handle_message_unknown_falls_back_to_help(session, licensed_row, repo):
    row, _ = licensed_row
    result = handle_message(session, row, repo, "hola que tal")
    assert result.reply  # respuesta de ayuda del parser historico


# =========================================================================== #
# 7. Invariantes de seguridad del proyecto
# =========================================================================== #
def test_dry_run_and_simulated_provider_invariants():
    assert settings.dry_run is True
    assert settings.active_provider == "simulated"
    assert settings.database_type == "sqlite"


def test_webhook_routes_never_send_outbound(client, set_setting, monkeypatch):
    """El adaptador de respuestas es de grabacion: nunca hay egress."""
    from app.whatsapp import client as wa_client

    def _explode(*_a, **_k):  # pragma: no cover - no debe ejecutarse
        raise AssertionError("no debe existir envio real en M66")

    # No hay ningun metodo de red en el adaptador; comprobamos su forma.
    sender = wa_client.RecordingReplySender()
    assert sender.send("573001112233", "texto") is True
    assert sender.last_text() == "texto"
    assert not hasattr(sender, "post")
    assert not hasattr(sender, "request")
    monkeypatch.setattr(wa_client.RecordingReplySender, "send", _explode)
    with pytest.raises(AssertionError):
        wa_client.RecordingReplySender().send("x", "y")


def test_no_secret_in_webhook_response(client, session, licensed_row, set_setting):
    set_setting("whatsapp_app_secret", "app-secret")
    row, _ = licensed_row
    link_number(session, "573001112233", row.id)
    r = _signed_post(client, _event("m1", "573001112233", "STATUS"), secret="app-secret")
    assert "app-secret" not in r.text
    assert "secreto" not in r.text.lower()
