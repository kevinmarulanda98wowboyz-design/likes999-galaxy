"""M63 — tests de webhooks B2B: firmas, SSRF, reintentos e idempotencia.

Todo offline: el transporte es inyectable y nunca se abre red. Los tests fijan
las tres reglas duras del modulo:

* apagado por defecto (no hay egreso);
* ninguna URL se usa sin pasar la validacion SSRF;
* un 2xx no confirma likes (el payload lo declara explicitamente).
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.webhooks import (
    DELIVERY_BLOCKED,
    DELIVERY_DELIVERED,
    DELIVERY_FAILED,
    DELIVERY_SKIPPED,
    EVENTS,
    ORDER_COMPLETED,
    SIGNATURE_HEADER,
    TIMESTAMP_HEADER,
    RecordingTransport,
    WebhookDispatcher,
    WebhookError,
    WebhookStore,
    build_payload,
    sign_payload,
    validate_webhook_url,
    verify_signature,
)

PUBLIC = "https://93.184.216.34/hook"
PUBLIC_HOST = "https://example.com/hook"


def public_resolver(_host: str) -> list[str]:
    return ["93.184.216.34"]


def private_resolver(_host: str) -> list[str]:
    return ["10.0.0.7"]


# --------------------------------------------------------------------------- #
# SSRF
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/hook",
        "http://127.0.0.1/hook",
        "http://[::1]/hook",
        "http://10.1.2.3/hook",
        "http://192.168.0.5/hook",
        "http://172.16.0.1/hook",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://0.0.0.0/hook",
        "file:///etc/passwd",
        "ftp://example.com/hook",
        "https://user:pass@example.com/hook",
        "",
        "   ",
        "not-a-url",
    ],
)
def test_ssrf_rejects_dangerous_urls(url):
    ok, reason = validate_webhook_url(url, resolver=public_resolver)
    assert ok is False
    assert reason


def test_ssrf_accepts_public_ip_literal():
    ok, reason = validate_webhook_url(PUBLIC, resolver=public_resolver)
    assert ok is True and reason == ""


def test_ssrf_accepts_public_hostname():
    ok, _ = validate_webhook_url(PUBLIC_HOST, resolver=public_resolver)
    assert ok is True


def test_ssrf_blocks_hostname_that_resolves_private():
    ok, reason = validate_webhook_url(PUBLIC_HOST, resolver=private_resolver)
    assert ok is False
    assert "prohibida" in reason


def test_ssrf_blocks_unresolvable_host():
    def broken(_host: str) -> list[str]:
        raise OSError("dns caido")

    ok, reason = validate_webhook_url("https://nope.invalid/hook", resolver=broken)
    assert ok is False
    assert "resolver" in reason


# --------------------------------------------------------------------------- #
# Firmas
# --------------------------------------------------------------------------- #


def test_signature_round_trip():
    body = b'{"event":"order.completed"}'
    ts = 1_700_000_000
    sig = sign_payload("s3cr3t", ts, body)
    assert sig.startswith("sha256=")
    ok, reason = verify_signature("s3cr3t", ts, body, sig, now=ts)
    assert ok is True and reason == ""


def test_signature_rejects_wrong_secret():
    body = b"{}"
    ts = 1_700_000_000
    sig = sign_payload("s3cr3t", ts, body)
    ok, _ = verify_signature("otro", ts, body, sig, now=ts)
    assert ok is False


def test_signature_rejects_tampered_body():
    ts = 1_700_000_000
    sig = sign_payload("s3cr3t", ts, b'{"a":1}')
    ok, _ = verify_signature("s3cr3t", ts, b'{"a":2}', sig, now=ts)
    assert ok is False


def test_signature_rejects_expired_timestamp():
    body = b"{}"
    ts = 1_700_000_000
    sig = sign_payload("s3cr3t", ts, body)
    ok, reason = verify_signature("s3cr3t", ts, body, sig, now=ts + 10_000)
    assert ok is False
    assert "anti-replay" in reason


def test_sign_requires_secret():
    with pytest.raises(WebhookError):
        sign_payload("", 1, b"{}")


# --------------------------------------------------------------------------- #
# Payload
# --------------------------------------------------------------------------- #


def test_payload_is_explicit_about_confirmation():
    payload = build_payload(
        ORDER_COMPLETED,
        order_id="test_2026_001",
        status="simulated_success",
        confirmed=False,
    )
    assert payload["confirmed"] is False
    assert payload["event"] == ORDER_COMPLETED
    assert payload["order_id"] == "test_2026_001"


def test_payload_rejects_unknown_event():
    with pytest.raises(WebhookError):
        build_payload("order.nope", order_id="x", status="s", confirmed=False)


def test_every_named_event_is_buildable():
    for event in EVENTS:
        assert build_payload(event, order_id="x", status="s", confirmed=False)["event"] == event


# --------------------------------------------------------------------------- #
# Almacen
# --------------------------------------------------------------------------- #


def test_store_rejects_bad_url(tmp_path):
    store = WebhookStore(tmp_path / "wh.db")
    with pytest.raises(WebhookError):
        store.create_subscription(
            client_id="c1", url="http://127.0.0.1/hook", secret="s", resolver=public_resolver
        )


def test_store_rejects_unknown_events(tmp_path):
    store = WebhookStore(tmp_path / "wh.db")
    with pytest.raises(WebhookError):
        store.create_subscription(
            client_id="c1", url=PUBLIC_HOST, secret="s",
            events=["order.nope"], resolver=public_resolver,
        )


def test_subscription_never_exposes_its_secret(tmp_path):
    store = WebhookStore(tmp_path / "wh.db")
    sub = store.create_subscription(
        client_id="c1", url=PUBLIC_HOST, secret="super-secreto",
        events=[ORDER_COMPLETED], resolver=public_resolver,
    )
    assert "super-secreto" not in str(sub.to_dict())
    assert "secret" not in sub.to_dict()


# --------------------------------------------------------------------------- #
# Despachador
# --------------------------------------------------------------------------- #


def _store_with_sub(tmp_path, events=(ORDER_COMPLETED,)):
    store = WebhookStore(tmp_path / "wh.db")
    sub = store.create_subscription(
        client_id="c1", url=PUBLIC_HOST, secret="s3cr3t",
        events=list(events), resolver=public_resolver,
    )
    return store, sub


def test_disabled_dispatcher_never_opens_network(tmp_path):
    store, _ = _store_with_sub(tmp_path)
    transport = RecordingTransport()
    dispatcher = WebhookDispatcher(store, enabled=False, transport=transport, resolver=public_resolver)
    payload = build_payload(ORDER_COMPLETED, order_id="o1", status="simulated_success", confirmed=False)
    outcome = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1")
    assert transport.calls == []
    assert outcome.skipped == 1
    assert outcome.delivered == 0
    assert outcome.deliveries[0].status == DELIVERY_SKIPPED


def test_enabled_dispatcher_delivers_and_signs(tmp_path):
    store, sub = _store_with_sub(tmp_path)
    transport = RecordingTransport(status=200)
    dispatcher = WebhookDispatcher(store, enabled=True, transport=transport, resolver=public_resolver)
    payload = build_payload(ORDER_COMPLETED, order_id="o1", status="confirmed", confirmed=True)
    outcome = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1")

    assert outcome.delivered == 1
    assert len(transport.calls) == 1
    url, body, headers = transport.calls[0]
    assert url == PUBLIC_HOST
    # La firma enviada debe verificar con el secreto de la suscripcion.
    ts = int(headers[TIMESTAMP_HEADER])
    ok, _ = verify_signature(sub.secret, ts, body, headers[SIGNATURE_HEADER], now=ts)
    assert ok is True


def test_delivery_is_idempotent_per_event_id(tmp_path):
    store, _ = _store_with_sub(tmp_path)
    transport = RecordingTransport(status=200)
    dispatcher = WebhookDispatcher(store, enabled=True, transport=transport, resolver=public_resolver)
    payload = build_payload(ORDER_COMPLETED, order_id="o1", status="confirmed", confirmed=True)

    first = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1", event_id="evt-1")
    second = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1", event_id="evt-1")

    assert first.delivered == 1
    assert second.delivered == 0
    assert len(transport.calls) == 1  # no se reenvia


def test_transient_failure_is_retried_then_delivered(tmp_path):
    store, _ = _store_with_sub(tmp_path)
    transport = RecordingTransport(status=200, fail_times=2)
    dispatcher = WebhookDispatcher(
        store, enabled=True, transport=transport, resolver=public_resolver,
        max_attempts=3, sleeper=lambda _s: None,
    )
    payload = build_payload(ORDER_COMPLETED, order_id="o1", status="confirmed", confirmed=True)
    outcome = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1")
    assert outcome.delivered == 1
    assert outcome.deliveries[0].attempts == 3


def test_persistent_failure_is_recorded_as_failed(tmp_path):
    store, _ = _store_with_sub(tmp_path)
    transport = RecordingTransport(status=200, fail_times=99)
    dispatcher = WebhookDispatcher(
        store, enabled=True, transport=transport, resolver=public_resolver,
        max_attempts=3, sleeper=lambda _s: None,
    )
    payload = build_payload(ORDER_COMPLETED, order_id="o1", status="confirmed", confirmed=True)
    outcome = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1")
    assert outcome.failed == 1
    assert outcome.deliveries[0].status == DELIVERY_FAILED


def test_client_error_does_not_retry(tmp_path):
    store, _ = _store_with_sub(tmp_path)
    transport = RecordingTransport(status=404)
    dispatcher = WebhookDispatcher(
        store, enabled=True, transport=transport, resolver=public_resolver,
        max_attempts=3, sleeper=lambda _s: None,
    )
    payload = build_payload(ORDER_COMPLETED, order_id="o1", status="confirmed", confirmed=True)
    outcome = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1")
    assert outcome.failed == 1
    assert outcome.deliveries[0].attempts == 1  # 404 no se reintenta
    assert len(transport.calls) == 1


def test_rate_limit_is_retried(tmp_path):
    store, _ = _store_with_sub(tmp_path)
    transport = RecordingTransport(status=429)
    dispatcher = WebhookDispatcher(
        store, enabled=True, transport=transport, resolver=public_resolver,
        max_attempts=2, sleeper=lambda _s: None,
    )
    payload = build_payload(ORDER_COMPLETED, order_id="o1", status="confirmed", confirmed=True)
    outcome = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1")
    assert outcome.failed == 1
    assert len(transport.calls) == 2  # 429 si se reintenta


def test_dispatcher_blocks_ssrf_at_send_time(tmp_path):
    # La suscripcion se creo con un resolutor publico; en el envio el DNS
    # responde privado (DNS rebinding). Debe bloquearse, no enviarse.
    store, _ = _store_with_sub(tmp_path)
    transport = RecordingTransport(status=200)
    dispatcher = WebhookDispatcher(store, enabled=True, transport=transport, resolver=private_resolver)
    payload = build_payload(ORDER_COMPLETED, order_id="o1", status="confirmed", confirmed=True)
    outcome = dispatcher.deliver(ORDER_COMPLETED, payload, client_id="c1")
    assert outcome.blocked == 1
    assert transport.calls == []
    assert outcome.deliveries[0].status == DELIVERY_BLOCKED


def test_dispatcher_ignores_events_the_subscription_did_not_choose(tmp_path):
    store, _ = _store_with_sub(tmp_path, events=(ORDER_COMPLETED,))
    transport = RecordingTransport(status=200)
    dispatcher = WebhookDispatcher(store, enabled=True, transport=transport, resolver=public_resolver)
    payload = build_payload("order.queued", order_id="o1", status="queued", confirmed=False)
    outcome = dispatcher.deliver("order.queued", payload, client_id="c1")
    assert outcome.delivered == 0
    assert transport.calls == []


def test_dispatcher_rejects_unknown_event(tmp_path):
    store, _ = _store_with_sub(tmp_path)
    dispatcher = WebhookDispatcher(store, transport=RecordingTransport(), resolver=public_resolver)
    with pytest.raises(WebhookError):
        dispatcher.deliver("order.nope", {}, client_id="c1")


def test_backoff_is_bounded_and_positive(tmp_path):
    store, _ = _store_with_sub(tmp_path)
    dispatcher = WebhookDispatcher(store, base_backoff=0.5, transport=RecordingTransport(), resolver=public_resolver)
    for attempt in range(1, 12):
        value = dispatcher._backoff(attempt)
        assert 0 < value <= 30.0


# --------------------------------------------------------------------------- #
# Rutas HTTP (integracion con la app real)
# --------------------------------------------------------------------------- #


@pytest.fixture()
def api(temp_db, session, api_keys, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import webhook_routes
    from app.main import app

    keys = api_keys()
    # Almacen propio por prueba, sin tocar el del proceso.
    monkeypatch.setattr(webhook_routes, "_STORE", WebhookStore(tmp_path / "wh.db"))
    client = TestClient(app)
    client.headers.update({"X-API-Key": keys["operator"]})
    return client, keys


def test_route_requires_authentication(temp_db, session, api_keys, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import webhook_routes
    from app.main import app

    monkeypatch.setattr(webhook_routes, "_STORE", WebhookStore(tmp_path / "wh.db"))
    anon = TestClient(app)
    assert anon.get("/api/webhooks/events").status_code == 401
    assert anon.get("/api/webhooks/subscriptions").status_code == 401


def test_route_lists_events(api):
    client, _ = api
    r = client.get("/api/webhooks/events")
    assert r.status_code == 200
    assert ORDER_COMPLETED in r.json()


def test_route_rejects_ssrf_url(api):
    client, _ = api
    r = client.post("/api/webhooks/subscriptions", json={"url": "http://127.0.0.1/hook"})
    assert r.status_code == 400


def test_route_create_returns_secret_once(api):
    client, _ = api
    r = client.post("/api/webhooks/subscriptions", json={"url": PUBLIC, "events": [ORDER_COMPLETED]})
    assert r.status_code == 201
    body = r.json()
    assert body["secret"]
    # El listado posterior no vuelve a mostrar el secreto.
    listing = client.get("/api/webhooks/subscriptions").json()
    assert listing[0]["url"] == PUBLIC
    assert "secret" not in listing[0]


def test_route_viewer_cannot_create_subscription(temp_db, session, api_keys, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import webhook_routes
    from app.main import app

    monkeypatch.setattr(webhook_routes, "_STORE", WebhookStore(tmp_path / "wh.db"))
    keys = api_keys()
    viewer = TestClient(app)
    viewer.headers.update({"X-API-Key": keys["viewer"]})
    r = viewer.post("/api/webhooks/subscriptions", json={"url": PUBLIC})
    assert r.status_code == 403


def test_route_test_event_is_disabled_by_default(api):
    client, _ = api
    client.post("/api/webhooks/subscriptions", json={"url": PUBLIC, "events": [ORDER_COMPLETED]})
    r = client.post("/api/webhooks/test", json={"event": ORDER_COMPLETED})
    assert r.status_code == 200
    body = r.json()
    assert body["enabled"] is False
    assert body["skipped"] == 1
    assert body["delivered"] == 0


def test_route_rejects_unknown_test_event(api):
    client, _ = api
    r = client.post("/api/webhooks/test", json={"event": "order.nope"})
    assert r.status_code == 400


def test_route_deactivate_is_scoped_to_the_client(api):
    client, _ = api
    created = client.post("/api/webhooks/subscriptions", json={"url": PUBLIC}).json()
    other = client.delete("/api/webhooks/subscriptions/deadbeef")
    assert other.status_code == 404
    ok = client.delete(f"/api/webhooks/subscriptions/{created['id']}")
    assert ok.status_code == 200
    assert ok.json()["active"] is False

