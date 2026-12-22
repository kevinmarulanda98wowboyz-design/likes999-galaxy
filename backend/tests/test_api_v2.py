"""Contract tests for the GRIID 2.0 /api/v2 BFF.

These tests exercise the real FastAPI app, real SQLite schema and the real
account/session/CSRF paths. They do not mock services.
"""

from __future__ import annotations

import base64
import datetime as dt

from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.db import Story, User
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str, name: str = "Jugador") -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": email,
            "password": "clave-segura-123",
            "display_name": name,
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["csrf"]
    return data


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def test_register_session_and_feed(client):
    first = _register(client, "uno@example.com", "Uno")
    session = client.get("/api/v2/session").json()
    assert session["authenticated"] is True
    assert session["user"]["display_name"] == "Uno"
    assert session["user"]["credits_balance"] == 20

    created = client.post(
        "/api/v2/posts",
        json={"body": "Mi primera publicacion real", "allow_feed_publish": True},
        headers=_headers(first["csrf"]),
    )
    assert created.status_code == 201, created.text
    post = created.json()["post"]
    assert post["body"] == "Mi primera publicacion real"
    assert post["author"]["display_name"] == "Uno"

    feed = client.get("/api/v2/feed").json()
    assert any(item["id"] == post["id"] for item in feed["items"])


def test_crypto_devices_and_encrypted_direct_messages(client, session):
    from app.db import AppNotification, ChatMessage, CryptoDevice

    first = _register(client, "crypto-one@example.com", "Crypto One")
    second = _register(client, "crypto-two@example.com", "Crypto Two")
    jwk = '{"kty":"EC","crv":"P-256","x":"%s","y":"%s"}' % ("x" * 43, "y" * 43)
    private_attempt = client.post(
        "/api/v2/crypto/devices",
        json={
            "device_id": "device-private1",
            "public_key": '{"kty":"EC","crv":"P-256","x":"%s","y":"%s","d":"secreto"}'
            % ("x" * 43, "y" * 43),
        },
        headers=_headers(second["csrf"]),
    )
    assert private_attempt.status_code == 422
    assert "d" not in client.get(
        f"/api/v2/crypto/devices/{second['user']['id']}"
    ).text
    registered = client.post(
        "/api/v2/crypto/devices",
        json={"device_id": "device-12345678", "public_key": jwk},
        headers=_headers(second["csrf"]),
    )
    assert registered.status_code == 200, registered.text
    devices = client.get(f"/api/v2/crypto/devices/{second['user']['id']}")
    assert devices.status_code == 200, devices.text
    assert devices.json()["items"][0]["device_id"] == "device-12345678"

    created = client.post(
        "/api/v2/conversations",
        json={"user_id": first["user"]["id"]},
        headers=_headers(second["csrf"]),
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["conversation"]["id"]
    cipher = "griid:e2e:v1:" + "a" * 200
    sent = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "", "body_cipher": cipher},
        headers=_headers(second["csrf"]),
    )
    assert sent.status_code == 201, sent.text
    assert sent.json()["message"]["body"] == ""
    assert sent.json()["message"]["body_cipher"] == cipher
    row = (
        session.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.id.desc())
        .first()
    )
    assert row is not None
    assert row.body == ""
    assert row.body_cipher == cipher
    notification = (
        session.query(AppNotification)
        .filter(AppNotification.dedupe_key == f"message:{row.id}")
        .one()
    )
    assert notification.body == "Mensaje cifrado"

    fetched = client.get(f"/api/v2/conversations/{conversation_id}/messages")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["items"][0]["body_cipher"] == cipher

    rejected = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "hola", "body_cipher": cipher},
        headers=_headers(second["csrf"]),
    )
    assert rejected.status_code == 422

    removed = client.delete(
        "/api/v2/crypto/devices/device-12345678",
        headers=_headers(second["csrf"]),
    )
    assert removed.status_code == 200, removed.text
    assert session.query(CryptoDevice).count() == 0


def test_online_directory_lists_only_recent_presence(client, session):
    import datetime as dt

    from app.db import User
    from app.presence import ONLINE_WINDOW, utcnow

    first = _register(client, "online-one@example.com", "Online One")
    second = _register(client, "online-two@example.com", "Online Two")
    second_user = session.get(User, second["user"]["id"])
    assert second_user is not None
    second_user.last_seen_at = utcnow() - ONLINE_WINDOW - dt.timedelta(minutes=1)
    session.commit()

    response = client.get("/api/v2/directory/online")
    assert response.status_code == 200, response.text
    ids = [item["id"] for item in response.json()["items"]]
    assert first["user"]["id"] in ids
    assert second["user"]["id"] not in ids


def test_online_directory_contacts_scope_only_followed_or_chatted(client, session):
    from app.db import Conversation, ConversationParticipant, Follow, User
    from app.presence import utcnow

    followed = _register(client, "online-followed@example.com", "Followed")
    chatted = _register(client, "online-chatted@example.com", "Chatted")
    stranger = _register(client, "online-stranger@example.com", "Stranger")
    viewer = _register(client, "online-viewer@example.com", "Viewer")
    for account in (viewer, followed, chatted, stranger):
        user = session.get(User, account["user"]["id"])
        assert user is not None
        user.last_seen_at = utcnow()
    session.add(Follow(follower_id=viewer["user"]["id"], followee_id=followed["user"]["id"]))
    conversation = Conversation(direct_key="online-contacts-test")
    session.add(conversation)
    session.flush()
    session.add_all([
        ConversationParticipant(conversation_id=conversation.id, user_id=viewer["user"]["id"]),
        ConversationParticipant(conversation_id=conversation.id, user_id=chatted["user"]["id"]),
    ])
    session.commit()

    response = client.get("/api/v2/directory/online?scope=contacts")
    assert response.status_code == 200, response.text
    ids = {item["id"] for item in response.json()["items"]}
    assert followed["user"]["id"] in ids
    assert chatted["user"]["id"] in ids
    assert stranger["user"]["id"] not in ids
    assert viewer["user"]["id"] not in ids

    response = client.get("/api/v2/directory/online?scope=all")
    assert response.status_code == 200, response.text
    ids = {item["id"] for item in response.json()["items"]}
    assert stranger["user"]["id"] in ids


def test_me_following_ids_returns_only_accounts_i_follow(client):
    first = _register(client, "ids-one@example.com", "Ids One")
    second = _register(client, "ids-two@example.com", "Ids Two")
    third = _register(client, "ids-three@example.com", "Ids Three")
    login = client.post(
        "/api/v2/auth/login",
        json={"email": "ids-one@example.com", "password": "clave-segura-123"},
    )
    assert login.status_code == 200, login.text
    csrf = login.json()["csrf"]
    followed = client.post(
        f"/api/v2/profiles/{second['user']['id']}/follow",
        headers=_headers(csrf),
    )
    assert followed.status_code == 200, followed.text
    response = client.get("/api/v2/me/following/ids")
    assert response.status_code == 200, response.text
    ids = response.json()["items"]
    assert second["user"]["id"] in ids
    assert third["user"]["id"] not in ids
    assert first["user"]["id"] not in ids


def test_push_subscription_endpoints_store_and_remove_the_device(client, session, monkeypatch):
    from app import push
    from app.db import PushSubscription

    account = _register(client, "push@example.com", "Push")
    key = client.get("/api/v2/push/public-key")
    assert key.status_code == 200
    assert key.json()["enabled"] is False
    assert key.json()["public_key"] == ""
    assert key.json()["fcm_enabled"] is False
    assert key.json()["fcm_client_enabled"] is False

    monkeypatch.setattr(push.fcm, "enabled", lambda: True)
    key = client.get("/api/v2/push/public-key")
    assert key.json()["fcm_enabled"] is False
    assert key.json()["fcm_client_enabled"] is True

    endpoint = "https://push.example.test/subscription/abc"
    subscribed = client.post(
        "/api/v2/push/subscribe",
        json={"endpoint": endpoint, "p256dh": "clave-publica", "auth": "secreto"},
        headers=_headers(account["csrf"]),
    )
    assert subscribed.status_code == 200, subscribed.text
    row = session.query(PushSubscription).one()
    assert row.user_id == account["user"]["id"]
    assert row.endpoint == endpoint
    assert row.p256dh == "clave-publica"

    removed = client.post(
        "/api/v2/push/unsubscribe",
        json={"endpoint": endpoint},
        headers=_headers(account["csrf"]),
    )
    assert removed.status_code == 200, removed.text
    assert session.query(PushSubscription).count() == 0


def test_push_device_token_is_saved_reassigned_and_removed(client, session):
    from app.db import PushDevice

    first = _register(client, "device-one@example.com", "Device One")
    token = "fcm-" + "x" * 120
    saved = client.post(
        "/api/v2/push/device",
        json={"token": token, "platform": "android", "app_version": "1.0.26"},
        headers=_headers(first["csrf"]),
    )
    assert saved.status_code == 200, saved.text
    row = session.query(PushDevice).one()
    assert row.user_id == first["user"]["id"]
    assert row.platform == "android"
    assert row.app_version == "1.0.26"

    second = _register(client, "device-two@example.com", "Device Two")
    moved = client.post(
        "/api/v2/push/device",
        json={"token": token, "platform": "android", "app_version": "1.0.26"},
        headers=_headers(second["csrf"]),
    )
    assert moved.status_code == 200, moved.text
    session.expire_all()
    assert session.query(PushDevice).count() == 1
    assert session.query(PushDevice).one().user_id == second["user"]["id"]

    removed = client.post(
        "/api/v2/push/device/remove",
        json={"token": token},
        headers=_headers(second["csrf"]),
    )
    assert removed.status_code == 200, removed.text
    assert session.query(PushDevice).count() == 0


def test_push_subscription_rejects_a_non_https_endpoint(client):
    account = _register(client, "push-bad@example.com", "Push Bad")
    response = client.post(
        "/api/v2/push/subscribe",
        json={"endpoint": "http://insecure.test/x", "p256dh": "x", "auth": "y"},
        headers=_headers(account["csrf"]),
    )
    assert response.status_code == 422


def test_push_is_queued_only_after_the_transaction_commits(session, monkeypatch):
    from sqlalchemy import select

    from app import accounts, push

    user, _ = accounts.register(
        session, email="push-commit@example.com", password="clave-segura-123"
    )
    session.commit()
    calls = []
    monkeypatch.setattr(push, "enabled", lambda: True)
    monkeypatch.setattr(
        push,
        "notify_user",
        lambda session, user_id, **kwargs: calls.append((user_id, kwargs)),
    )
    session.execute(select(1))
    push.queue_notification(
        session,
        user.id,
        kind="seguidor",
        title="Nuevo seguidor",
        body="Te sigue.",
        link="/v2/u/1",
        tag="follow:1:2",
    )
    assert calls == []
    session.commit()
    assert len(calls) == 1
    assert calls[0][0] == user.id
    assert calls[0][1]["kind"] == "seguidor"
    assert calls[0][1]["tag"] == "follow:1:2"


def test_push_queue_flushes_with_a_fresh_session_after_commit(session, monkeypatch):
    from sqlalchemy import select

    from app import accounts, push
    from app.db import PushSubscription

    user, _ = accounts.register(
        session, email="push-flush@example.com", password="clave-segura-123"
    )
    subscription = PushSubscription(
        user_id=user.id,
        endpoint="https://push.example.test/flush",
        p256dh="clave-publica",
        auth="secreto",
    )
    session.add(subscription)
    session.commit()

    delivered = []
    monkeypatch.setattr(push, "enabled", lambda: True)
    monkeypatch.setattr(
        push,
        "_deliver",
        lambda subscription_id, info, payload: delivered.append(
            (subscription_id, info, payload)
        ),
    )
    monkeypatch.setattr(
        push,
        "_executor",
        type("InlineExecutor", (), {"submit": lambda self, fn, *a, **k: fn(*a, **k)})(),
    )

    session.execute(select(1))
    push.queue_notification(
        session,
        user.id,
        kind="seguidor",
        title="Nuevo seguidor",
        body="Te sigue.",
        link="/v2/u/1",
        tag="follow:flush",
    )
    session.commit()

    assert len(delivered) == 1
    assert delivered[0][0] == subscription.id
    assert delivered[0][1]["endpoint"] == "https://push.example.test/flush"
    assert delivered[0][2]["tag"] == "follow:flush"


def test_vapid_private_key_is_normalized_for_pywebpush():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from app import push

    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    encoded = base64.b64encode(pem).decode("ascii")
    previous = settings.vapid_private_key
    object.__setattr__(settings, "vapid_private_key", encoded)
    try:
        normalized = push._vapid_private_key()
    finally:
        object.__setattr__(settings, "vapid_private_key", previous)

    der = base64.urlsafe_b64decode(normalized + "=" * (-len(normalized) % 4))
    loaded = serialization.load_der_private_key(der, password=None)
    assert loaded.private_numbers() == key.private_numbers()


def test_story_chat_and_notifications(client):
    first = _register(client, "story@example.com", "Story")
    second = _register(client, "chat@example.com", "Chat")
    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "story@example.com", "password": "clave-segura-123"},
    ).json()

    story = client.post(
        "/api/v2/stories",
        json={"body": "Historia de prueba"},
        headers=_headers(first["csrf"]),
    )
    assert story.status_code == 201, story.text
    stories = client.get("/api/v2/stories").json()["items"]
    assert any(item["body"] == "Historia de prueba" for item in stories)

    conv = client.post(
        "/api/v2/conversations",
        json={"user_id": second["user"]["id"]},
        headers=_headers(first["csrf"]),
    )
    assert conv.status_code == 201, conv.text
    conversation_id = conv.json()["conversation"]["id"]
    sent = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Hola desde el chat"},
        headers=_headers(first["csrf"]),
    )
    assert sent.status_code == 201, sent.text

    # The second account sees the unread message and a central notification.
    client.cookies.clear()
    client.post(
        "/api/v2/auth/login",
        json={"email": "chat@example.com", "password": "clave-segura-123"},
    )
    notices = client.get("/api/v2/notifications").json()["items"]
    assert any(item["kind"] == "mensaje" for item in notices)


def test_conversation_preferences_pin_archive_mute_and_delete(client):
    first = _register(client, "prefs-first@example.com", "Prefs Uno")
    second = _register(client, "prefs-second@example.com", "Prefs Dos")

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "prefs-first@example.com", "password": "clave-segura-123"},
    ).json()
    conversation_id = client.post(
        "/api/v2/conversations",
        json={"user_id": second["user"]["id"]},
        headers=_headers(first["csrf"]),
    ).json()["conversation"]["id"]

    pinned = client.patch(
        f"/api/v2/conversations/{conversation_id}/preferences",
        json={"pinned": True},
        headers=_headers(first["csrf"]),
    )
    assert pinned.status_code == 200, pinned.text
    assert pinned.json()["conversation"]["pinned"] is True

    archived = client.patch(
        f"/api/v2/conversations/{conversation_id}/preferences",
        json={"archived": True, "pinned": False},
        headers=_headers(first["csrf"]),
    )
    assert archived.status_code == 200, archived.text
    card = next(
        item
        for item in client.get("/api/v2/conversations").json()["items"]
        if item["id"] == conversation_id
    )
    assert card["archived"] is True

    muted = client.patch(
        f"/api/v2/conversations/{conversation_id}/preferences",
        json={"muted": True, "archived": False},
        headers=_headers(first["csrf"]),
    )
    assert muted.status_code == 200, muted.text
    assert muted.json()["conversation"]["muted"] is True

    client.cookies.clear()
    second = client.post(
        "/api/v2/auth/login",
        json={"email": "prefs-second@example.com", "password": "clave-segura-123"},
    ).json()
    sent = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Mensaje con el chat silenciado"},
        headers=_headers(second["csrf"]),
    )
    assert sent.status_code == 201, sent.text

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "prefs-first@example.com", "password": "clave-segura-123"},
    ).json()
    notices = client.get("/api/v2/notifications").json()["items"]
    assert not any(
        item["kind"] == "mensaje" and str(conversation_id) in item.get("link", "")
        for item in notices
    )

    deleted = client.patch(
        f"/api/v2/conversations/{conversation_id}/preferences",
        json={"deleted": True, "muted": False},
        headers=_headers(first["csrf"]),
    )
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["conversation"]["hidden"] is True
    assert conversation_id not in {
        item["id"] for item in client.get("/api/v2/conversations").json()["items"]
    }

    client.cookies.clear()
    second = client.post(
        "/api/v2/auth/login",
        json={"email": "prefs-second@example.com", "password": "clave-segura-123"},
    ).json()
    reopened = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Este mensaje reabre el chat"},
        headers=_headers(second["csrf"]),
    )
    assert reopened.status_code == 201, reopened.text

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "prefs-first@example.com", "password": "clave-segura-123"},
    ).json()
    assert conversation_id in {
        item["id"] for item in client.get("/api/v2/conversations").json()["items"]
    }


def test_chat_accepts_emoji_messages(client):
    first = _register(client, "emoji-first@example.com", "Emoji Uno")
    second = _register(client, "emoji-second@example.com", "Emoji Dos")

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "emoji-first@example.com", "password": "clave-segura-123"},
    ).json()
    conversation_id = client.post(
        "/api/v2/conversations",
        json={"user_id": second["user"]["id"]},
        headers=_headers(first["csrf"]),
    ).json()["conversation"]["id"]

    body = "Buenas 🔥🎮👑"
    sent = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": body},
        headers=_headers(first["csrf"]),
    )
    assert sent.status_code == 201, sent.text
    assert sent.json()["message"]["body"] == body
    thread = client.get(f"/api/v2/conversations/{conversation_id}/messages").json()
    assert thread["items"][0]["body"] == body


def test_chat_voice_note_upload_send_and_preview(client):
    first = _register(client, "voice-first@example.com", "Voz Uno")
    second = _register(client, "voice-second@example.com", "Voz Dos")

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "voice-first@example.com", "password": "clave-segura-123"},
    ).json()
    conversation_id = client.post(
        "/api/v2/conversations",
        json={"user_id": second["user"]["id"]},
        headers=_headers(first["csrf"]),
    ).json()["conversation"]["id"]

    audio = b"OggS" + b"\x00" * 64
    uploaded = client.post(
        "/api/v2/uploads/audio",
        files={"file": ("nota.ogg", audio, "audio/ogg")},
        data={"duration_ms": "2400"},
        headers=_headers(first["csrf"]),
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["url"]
    assert url.startswith("/static/uploads/")
    assert uploaded.json()["duration_ms"] == 2400

    sent = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "", "audio_url": url, "audio_duration_ms": 2400},
        headers=_headers(first["csrf"]),
    )
    assert sent.status_code == 201, sent.text
    message = sent.json()["message"]
    assert message["body"] == ""
    assert message["audio_url"] == url
    assert message["audio_duration_ms"] == 2400

    thread = client.get(f"/api/v2/conversations/{conversation_id}/messages").json()
    assert thread["items"][0]["audio_url"] == url
    assert thread["items"][0]["audio_duration_ms"] == 2400

    cards = client.get("/api/v2/conversations").json()["items"]
    card = next(item for item in cards if item["id"] == conversation_id)
    assert card["last_message"]["audio_url"] == url
    assert card["last_message"]["body"] == ""

    empty = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": ""},
        headers=_headers(first["csrf"]),
    )
    assert empty.status_code == 422
    assert empty.json()["detail"]["code"] == "vacio"

    invalid = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "", "audio_url": "/static/uploads/no-existe.ogg"},
        headers=_headers(first["csrf"]),
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "audio_invalido"

    rejected = client.post(
        "/api/v2/uploads/audio",
        files={"file": ("nota.txt", b"no soy audio", "audio/ogg")},
        headers=_headers(first["csrf"]),
    )
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["code"] == "formato_no_soportado"


def test_space_chat_accepts_voice_note(client):
    owner = _register(client, "voice-space@example.com", "Voz Clan")
    space = client.post(
        "/api/v2/spaces",
        json={
            "kind": "group",
            "name": "Voz del grupo",
            "description": "Notas de voz.",
            "visibility": "public",
            "join_mode": "open",
        },
        headers=_headers(owner["csrf"]),
    )
    assert space.status_code == 201, space.text
    space_id = space.json()["space"]["id"]

    audio = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
    uploaded = client.post(
        "/api/v2/uploads/audio",
        files={"file": ("nota.webm", audio, "audio/webm")},
        data={"duration_ms": "1500"},
        headers=_headers(owner["csrf"]),
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["url"]

    sent = client.post(
        f"/api/v2/spaces/{space_id}/messages",
        json={"body": "", "audio_url": url, "audio_duration_ms": 1500},
        headers=_headers(owner["csrf"]),
    )
    assert sent.status_code == 201, sent.text
    assert sent.json()["message"]["audio_url"] == url
    assert sent.json()["message"]["audio_duration_ms"] == 1500

    thread = client.get(f"/api/v2/spaces/{space_id}/messages").json()
    assert thread["items"][0]["audio_url"] == url


def test_chat_image_upload_send_and_preview(client):
    first = _register(client, "image-first@example.com", "Foto Uno")
    second = _register(client, "image-second@example.com", "Foto Dos")

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "image-first@example.com", "password": "clave-segura-123"},
    ).json()
    conversation_id = client.post(
        "/api/v2/conversations",
        json={"user_id": second["user"]["id"]},
        headers=_headers(first["csrf"]),
    ).json()["conversation"]["id"]

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nXQAAAAASUVORK5CYII="
    )
    uploaded = client.post(
        "/api/v2/uploads/image",
        files={"file": ("foto.png", png, "image/png")},
        headers=_headers(first["csrf"]),
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["url"]
    assert url.startswith("/static/uploads/")

    sent = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "", "image_url": url, "image_width": 1, "image_height": 1},
        headers=_headers(first["csrf"]),
    )
    assert sent.status_code == 201, sent.text
    message = sent.json()["message"]
    assert message["body"] == ""
    assert message["image_url"] == url
    assert message["image_width"] == 1
    assert message["image_height"] == 1

    thread = client.get(f"/api/v2/conversations/{conversation_id}/messages").json()
    assert thread["items"][0]["image_url"] == url
    assert thread["items"][0]["image_width"] == 1

    cards = client.get("/api/v2/conversations").json()["items"]
    card = next(item for item in cards if item["id"] == conversation_id)
    assert card["last_message"]["image_url"] == url
    assert card["last_message"]["body"] == ""

    reply = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Mira esta foto", "reply_to_id": message["id"]},
        headers=_headers(first["csrf"]),
    )
    assert reply.status_code == 201, reply.text
    quoted = reply.json()["message"]["reply_to"]
    assert quoted["image_url"] == url
    assert quoted["body"] == ""

    empty = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": ""},
        headers=_headers(first["csrf"]),
    )
    assert empty.status_code == 422
    assert empty.json()["detail"]["code"] == "vacio"

    invalid = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "", "image_url": "/static/uploads/no-existe.png"},
        headers=_headers(first["csrf"]),
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "imagen_invalida"


def test_space_chat_accepts_image(client):
    owner = _register(client, "image-space@example.com", "Foto Clan")
    space = client.post(
        "/api/v2/spaces",
        json={
            "kind": "group",
            "name": "Fotos del grupo",
            "description": "Fotos.",
            "visibility": "public",
            "join_mode": "open",
        },
        headers=_headers(owner["csrf"]),
    )
    assert space.status_code == 201, space.text
    space_id = space.json()["space"]["id"]

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nXQAAAAASUVORK5CYII="
    )
    uploaded = client.post(
        "/api/v2/uploads/image",
        files={"file": ("grupo.png", png, "image/png")},
        headers=_headers(owner["csrf"]),
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["url"]

    sent = client.post(
        f"/api/v2/spaces/{space_id}/messages",
        json={"body": "", "image_url": url, "image_width": 1, "image_height": 1},
        headers=_headers(owner["csrf"]),
    )
    assert sent.status_code == 201, sent.text
    assert sent.json()["message"]["image_url"] == url
    assert sent.json()["message"]["image_width"] == 1

    thread = client.get(f"/api/v2/spaces/{space_id}/messages").json()
    assert thread["items"][0]["image_url"] == url


def test_chat_message_can_reply_to_another(client):
    first = _register(client, "reply-first@example.com", "Reply Uno")
    second = _register(client, "reply-second@example.com", "Reply Dos")

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "reply-first@example.com", "password": "clave-segura-123"},
    ).json()
    conversation_id = client.post(
        "/api/v2/conversations",
        json={"user_id": second["user"]["id"]},
        headers=_headers(first["csrf"]),
    ).json()["conversation"]["id"]

    original = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Mensaje original"},
        headers=_headers(first["csrf"]),
    )
    assert original.status_code == 201, original.text
    original_id = original.json()["message"]["id"]

    reply = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Respuesta citada", "reply_to_id": original_id},
        headers=_headers(first["csrf"]),
    )
    assert reply.status_code == 201, reply.text
    quoted = reply.json()["message"]["reply_to"]
    assert quoted["id"] == original_id
    assert quoted["body"] == "Mensaje original"
    assert quoted["sender_id"] == first["user"]["id"]
    assert quoted["sender"]["display_name"] == "Reply Uno"

    thread = client.get(f"/api/v2/conversations/{conversation_id}/messages").json()
    item = next(message for message in thread["items"] if message["id"] == reply.json()["message"]["id"])
    assert item["reply_to"]["id"] == original_id

    invalid = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Cita rota", "reply_to_id": 999999},
        headers=_headers(first["csrf"]),
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "respuesta_invalida"

    third = _register(client, "reply-third@example.com", "Reply Tres")
    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "reply-first@example.com", "password": "clave-segura-123"},
    ).json()
    other_conversation = client.post(
        "/api/v2/conversations",
        json={"user_id": third["user"]["id"]},
        headers=_headers(first["csrf"]),
    ).json()["conversation"]["id"]
    foreign = client.post(
        f"/api/v2/conversations/{other_conversation}/messages",
        json={"body": "Mensaje de otro chat"},
        headers=_headers(first["csrf"]),
    ).json()["message"]["id"]
    cross = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Cita ajena", "reply_to_id": foreign},
        headers=_headers(first["csrf"]),
    )
    assert cross.status_code == 422
    assert cross.json()["detail"]["code"] == "respuesta_invalida"


def test_space_message_notifies_members_and_counts_unread(client):
    owner = _register(client, "notify-owner@example.com", "Notify Owner")
    group = client.post(
        "/api/v2/spaces",
        json={
            "kind": "group",
            "name": "Avisos del grupo",
            "visibility": "public",
            "join_mode": "open",
        },
        headers=_headers(owner["csrf"]),
    )
    assert group.status_code == 201, group.text
    group_id = group.json()["space"]["id"]

    member = _register(client, "notify-member@example.com", "Notify Member")
    joined = client.post(
        f"/api/v2/spaces/{group_id}/join", headers=_headers(member["csrf"])
    )
    assert joined.status_code == 200, joined.text

    member = _login(client, "notify-member@example.com")
    before = client.get("/api/v2/session").json()["unread_messages"]

    owner = _login(client, "notify-owner@example.com")
    sent = client.post(
        f"/api/v2/spaces/{group_id}/messages",
        json={"body": "Mensaje para todo el grupo"},
        headers=_headers(owner["csrf"]),
    )
    assert sent.status_code == 201, sent.text

    member = _login(client, "notify-member@example.com")
    after = client.get("/api/v2/session").json()["unread_messages"]
    assert after == before + 1
    notices = client.get("/api/v2/notifications").json()["items"]
    notice = next(
        item for item in notices
        if item["kind"] == "mensaje" and item["body"] == "Mensaje para todo el grupo"
    )
    assert notice["title"] == "Notify Owner"
    assert notice["link"] == f"/v2/grupos/{group_id}/chat"

    read = client.get(f"/api/v2/spaces/{group_id}/messages")
    assert read.status_code == 200, read.text
    assert client.get("/api/v2/session").json()["unread_messages"] == before


def test_space_message_can_reply_to_another(client):
    owner = _register(client, "reply-space@example.com", "Reply Clan")
    space = client.post(
        "/api/v2/spaces",
        json={
            "kind": "group",
            "name": "Citas del grupo",
            "description": "Respuestas.",
            "visibility": "public",
            "join_mode": "open",
        },
        headers=_headers(owner["csrf"]),
    )
    assert space.status_code == 201, space.text
    space_id = space.json()["space"]["id"]

    original = client.post(
        f"/api/v2/spaces/{space_id}/messages",
        json={"body": "Mensaje del grupo"},
        headers=_headers(owner["csrf"]),
    )
    assert original.status_code == 201, original.text
    original_id = original.json()["message"]["id"]

    reply = client.post(
        f"/api/v2/spaces/{space_id}/messages",
        json={"body": "Respuesta del grupo", "reply_to_id": original_id},
        headers=_headers(owner["csrf"]),
    )
    assert reply.status_code == 201, reply.text
    quoted = reply.json()["message"]["reply_to"]
    assert quoted["id"] == original_id
    assert quoted["body"] == "Mensaje del grupo"
    assert quoted["sender"]["display_name"] == "Reply Clan"

    thread = client.get(f"/api/v2/spaces/{space_id}/messages").json()
    item = next(message for message in thread["items"] if message["id"] == reply.json()["message"]["id"])
    assert item["reply_to"]["id"] == original_id

    invalid = client.post(
        f"/api/v2/spaces/{space_id}/messages",
        json={"body": "Cita rota", "reply_to_id": 999999},
        headers=_headers(owner["csrf"]),
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "respuesta_invalida"


def test_chat_search_read_state_and_access_control(client):
    first = _register(client, "chat-reader@example.com", "Reader")
    second = _register(client, "chat-peer@example.com", "Peer")
    third = _register(client, "chat-outsider@example.com", "Outsider")

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "chat-reader@example.com", "password": "clave-segura-123"},
    ).json()
    conv = client.post(
        "/api/v2/conversations",
        json={"user_id": second["user"]["id"]},
        headers=_headers(first["csrf"]),
    )
    assert conv.status_code == 201, conv.text
    conversation_id = conv.json()["conversation"]["id"]
    sent = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Mensaje persistente"},
        headers=_headers(first["csrf"]),
    )
    assert sent.status_code == 201, sent.text
    assert sent.json()["message"]["read"] is False

    client.cookies.clear()
    peer = client.post(
        "/api/v2/auth/login",
        json={"email": "chat-peer@example.com", "password": "clave-segura-123"},
    ).json()
    thread = client.get(f"/api/v2/conversations/{conversation_id}/messages").json()
    assert thread["items"][0]["mine"] is False
    assert thread["items"][0]["read"] is False
    read = client.post(f"/api/v2/conversations/{conversation_id}/read", headers=_headers(peer["csrf"]))
    assert read.status_code == 200, read.text

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "chat-reader@example.com", "password": "clave-segura-123"},
    ).json()
    thread = client.get(f"/api/v2/conversations/{conversation_id}/messages").json()
    assert thread["items"][0]["mine"] is True
    assert thread["items"][0]["read"] is True
    assert len(client.get("/api/v2/conversations?q=Peer").json()["items"]) == 1
    assert client.get("/api/v2/conversations?q=zzz").json()["items"] == []

    client.cookies.clear()
    client.post(
        "/api/v2/auth/login",
        json={"email": "chat-outsider@example.com", "password": "clave-segura-123"},
    )
    denied = client.get(f"/api/v2/conversations/{conversation_id}/messages")
    assert denied.status_code == 404
    outsider_items = client.get("/api/v2/conversations").json()["items"]
    assert all(item["other"]["display_name"] != "Peer" for item in outsider_items)
    assert all(item["other"]["display_name"] != "Reader" for item in outsider_items)


def test_chat_receipts_sent_delivered_and_read(client, session):
    first = _register(client, "receipts-first@example.com", "First")
    second = _register(client, "receipts-second@example.com", "Second")
    peer_id = int(second["user"]["id"])

    peer = session.get(User, peer_id)
    peer.last_seen_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10)
    session.commit()

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "receipts-first@example.com", "password": "clave-segura-123"},
    ).json()
    conversation_id = client.post(
        "/api/v2/conversations",
        json={"user_id": peer_id},
        headers=_headers(first["csrf"]),
    ).json()["conversation"]["id"]

    sent = client.post(
        f"/api/v2/conversations/{conversation_id}/messages",
        json={"body": "Primer chulito"},
        headers=_headers(first["csrf"]),
    ).json()["message"]
    assert sent["delivered"] is False
    assert sent["read"] is False

    mine = client.get(
        f"/api/v2/conversations/{conversation_id}/messages"
    ).json()["items"][0]
    assert mine["delivered"] is False
    assert mine["read"] is False

    client.cookies.clear()
    peer = client.post(
        "/api/v2/auth/login",
        json={"email": "receipts-second@example.com", "password": "clave-segura-123"},
    ).json()
    peer_thread = client.get(f"/api/v2/conversations/{conversation_id}/messages").json()
    assert peer_thread["items"][0]["mine"] is False

    # El GET del receptor ya dejo constancia de la entrega; se prueba con la
    # cuenta desconectada para no depender de la presencia efimera.
    peer_row = session.get(User, peer_id)
    peer_row.last_seen_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10)
    session.commit()

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "receipts-first@example.com", "password": "clave-segura-123"},
    ).json()
    mine = client.get(
        f"/api/v2/conversations/{conversation_id}/messages"
    ).json()["items"][0]
    assert mine["delivered"] is True
    assert mine["read"] is False

    client.cookies.clear()
    peer = client.post(
        "/api/v2/auth/login",
        json={"email": "receipts-second@example.com", "password": "clave-segura-123"},
    ).json()
    assert client.post(
        f"/api/v2/conversations/{conversation_id}/read",
        headers=_headers(peer["csrf"]),
    ).status_code == 200

    client.cookies.clear()
    first = client.post(
        "/api/v2/auth/login",
        json={"email": "receipts-first@example.com", "password": "clave-segura-123"},
    ).json()
    mine = client.get(
        f"/api/v2/conversations/{conversation_id}/messages"
    ).json()["items"][0]
    assert mine["delivered"] is True
    assert mine["read"] is True


def test_new_account_receives_official_welcome_once(client):
    _register(client, "welcome@example.com", "Nueva")

    conversations = client.get("/api/v2/conversations").json()["items"]
    official = next(
        item for item in conversations
        if item["other"]["display_name"] == "GRIID Oficial"
    )
    assert official["unread"] == 2

    thread = client.get(
        f"/api/v2/conversations/{official['id']}/messages"
    ).json()
    assert len(thread["items"]) == 2
    assert all(item["mine"] is False for item in thread["items"])
    assert "Bienvenido a GRIID" in thread["items"][0]["body"]
    assert "Tu cuenta ya está lista" in thread["items"][1]["body"]

    notices = client.get("/api/v2/notifications").json()["items"]
    welcome = [item for item in notices if item["kind"] == "bienvenida"]
    assert len(welcome) == 2
    assert {item["title"] for item in welcome} == {
        "Bienvenido a GRIID",
        "Completa tu perfil",
    }

    # Un segundo inicio de sesion no vuelve a sembrar el contenido inicial.
    client.cookies.clear()
    login = client.post(
        "/api/v2/auth/login",
        json={"email": "welcome@example.com", "password": "clave-segura-123"},
    )
    assert login.status_code == 200, login.text

    conversations = client.get("/api/v2/conversations").json()["items"]
    official_items = [
        item for item in conversations
        if item["other"]["display_name"] == "GRIID Oficial"
    ]
    assert len(official_items) == 1
    thread = client.get(
        f"/api/v2/conversations/{official_items[0]['id']}/messages"
    ).json()
    assert len(thread["items"]) == 2
    notices = client.get("/api/v2/notifications").json()["items"]
    assert len([item for item in notices if item["kind"] == "bienvenida"]) == 2


def test_existing_account_does_not_get_retroactive_welcome(client, session):
    from app import accounts

    user, _ = accounts.register(
        session, email="old@example.com", password="clave-segura-123"
    )
    session.commit()
    assert user.id is not None

    login = client.post(
        "/api/v2/auth/login",
        json={"email": "old@example.com", "password": "clave-segura-123"},
    )
    assert login.status_code == 200, login.text
    assert client.get("/api/v2/conversations").json()["items"] == []
    notices = client.get("/api/v2/notifications").json()["items"]
    assert [item for item in notices if item["kind"] == "bienvenida"] == []


def test_rewards_are_idempotent_and_balance_safe(client):
    first = _register(client, "reward@example.com", "Reward")
    admin = client.post(
        "/api/v2/admin/login",
        json={"username": "admin", "password": "test-admin-password"},
    )
    assert admin.status_code == 200, admin.text
    admin_csrf = admin.json()["csrf"]
    item = client.post(
        "/api/v2/admin/rewards",
        json={
            "key": "test-badge",
            "name": "Insignia de prueba",
            "description": "Solo para el test",
            "cost_credits": 5,
            "kind": "badge",
            "stock": 10,
            "active": True,
        },
        headers=_headers(admin_csrf),
    )
    assert item.status_code == 201, item.text
    item_id = item.json()["item"]["id"]

    # Back to the player account.
    client.cookies.clear()
    login = client.post(
        "/api/v2/auth/login",
        json={"email": "reward@example.com", "password": "clave-segura-123"},
    )
    csrf = login.json()["csrf"]
    redeemed = client.post(
        f"/api/v2/rewards/{item_id}/redeem",
        json={"idempotency_key": "reward-test-key-0001"},
        headers=_headers(csrf),
    )
    assert redeemed.status_code == 200, redeemed.text
    assert redeemed.json()["balance"] == 15

    duplicate = client.post(
        f"/api/v2/rewards/{item_id}/redeem",
        json={"idempotency_key": "reward-test-key-0001"},
        headers=_headers(csrf),
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["already_processed"] is True
    wallet = client.get("/api/v2/wallet").json()
    assert wallet["balance"] == 15


def test_wallet_and_history_require_authentication(client):
    client.cookies.clear()
    assert client.get("/api/v2/wallet").status_code == 401
    assert client.get("/api/v2/history").status_code == 401


def test_wallet_exposes_real_policy_totals_and_ads(client):
    first = _register(client, "wallet-policy@example.com", "Wallet")
    wallet = client.get("/api/v2/wallet").json()
    assert wallet["balance"] == 20
    assert wallet["earned_total"] == 20
    assert wallet["spent_total"] == 0
    assert wallet["ledger_count"] == 1
    assert wallet["policy"]["ad_reward_credits"] == 15
    assert wallet["policy"]["send_cost_credits"] == 50
    assert wallet["ads"]["max_per_day"] == 10
    assert wallet["ads"]["remaining_today"] == 10
    assert wallet["ads"]["mode"] == "simulated"
    assert wallet["ads"]["provider_configured"] is False

    claimed = client.post(
        "/api/v2/missions/d_explorador/claim",
        headers=_headers(first["csrf"]),
    )
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["credits"] == 5
    updated = client.get("/api/v2/wallet").json()
    assert updated["balance"] == 25
    assert updated["earned_total"] == 25
    assert updated["ledger_count"] == 2
    assert updated["ledger"][0]["reason"] == "mission_reward"
    history = client.get("/api/v2/history").json()
    reference = history["ledger"][0]["reference"]
    assert reference.startswith("UID ")
    assert "d_explorador" not in reference
    wallet_reference = updated["ledger"][0]["reference"]
    assert wallet_reference.startswith("UID ")
    assert "d_explorador" not in wallet_reference


def test_rewarded_ad_contract_is_one_use_and_updates_wallet(client):
    first = _register(client, "wallet-ad@example.com", "Ad")
    old_watch = settings.ad_min_watch_seconds
    object.__setattr__(settings, "ad_min_watch_seconds", 0)
    try:
        started = client.post(
            "/cuenta/anuncio/iniciar",
            json={"csrf_token": first["csrf"]},
        )
        assert started.status_code == 200, started.text
        token = started.json()["token"]
        claimed = client.post(
            "/cuenta/anuncio/cobrar",
            json={"csrf_token": first["csrf"], "token": token},
        )
        assert claimed.status_code == 200, claimed.text
        assert claimed.json()["credits"] == 15
        assert claimed.json()["balance"] == 35
        repeated = client.post(
            "/cuenta/anuncio/cobrar",
            json={"csrf_token": first["csrf"], "token": token},
        )
        assert repeated.status_code == 409
        assert repeated.json()["message"] == "Este anuncio ya se cobro."
    finally:
        object.__setattr__(settings, "ad_min_watch_seconds", old_watch)

    wallet = client.get("/api/v2/wallet").json()
    assert wallet["balance"] == 35
    assert wallet["earned_total"] == 35
    assert wallet["ads"]["claimed_today"] == 1
    assert wallet["ads"]["remaining_today"] == 9


def test_rewards_reject_insufficient_balance_and_sold_out(client):
    _register(client, "wallet-redeem@example.com", "Redeem")
    admin = client.post(
        "/api/v2/admin/login",
        json={"username": "admin", "password": "test-admin-password"},
    )
    assert admin.status_code == 200, admin.text
    admin_csrf = admin.json()["csrf"]
    expensive = client.post(
        "/api/v2/admin/rewards",
        json={
            "key": "wallet-expensive",
            "name": "Caro",
            "description": "No alcanza",
            "cost_credits": 100,
            "kind": "badge",
            "stock": 1,
            "active": True,
        },
        headers=_headers(admin_csrf),
    )
    sold_out = client.post(
        "/api/v2/admin/rewards",
        json={
            "key": "wallet-sold-out",
            "name": "Agotado",
            "description": "Sin stock",
            "cost_credits": 1,
            "kind": "badge",
            "stock": 0,
            "active": True,
        },
        headers=_headers(admin_csrf),
    )
    assert expensive.status_code == 201, expensive.text
    assert sold_out.status_code == 201, sold_out.text

    client.cookies.clear()
    login = client.post(
        "/api/v2/auth/login",
        json={"email": "wallet-redeem@example.com", "password": "clave-segura-123"},
    )
    csrf = login.json()["csrf"]
    no_money = client.post(
        f"/api/v2/rewards/{expensive.json()['item']['id']}/redeem",
        json={"idempotency_key": "wallet-no-money-0001"},
        headers=_headers(csrf),
    )
    assert no_money.status_code == 409
    assert no_money.json()["detail"]["code"] == "saldo_insuficiente"
    no_stock = client.post(
        f"/api/v2/rewards/{sold_out.json()['item']['id']}/redeem",
        json={"idempotency_key": "wallet-no-stock-0001"},
        headers=_headers(csrf),
    )
    assert no_stock.status_code == 409
    assert no_stock.json()["detail"]["code"] == "agotado"


def test_tournament_and_support_lifecycle(client):
    first = _register(client, "torneo@example.com", "Torneo")
    admin = client.post(
        "/api/v2/admin/login",
        json={"username": "admin", "password": "test-admin-password"},
    )
    admin_csrf = admin.json()["csrf"]
    created = client.post(
        "/api/v2/admin/tournaments",
        json={
            "slug": "copa-test",
            "name": "Copa Test",
            "description": "Torneo de prueba",
            "mode": "squad",
            "max_participants": 8,
            "status": "open",
        },
        headers=_headers(admin_csrf),
    )
    assert created.status_code == 201, created.text
    tournament_id = created.json()["tournament"]["id"]

    client.cookies.clear()
    login = client.post(
        "/api/v2/auth/login",
        json={"email": "torneo@example.com", "password": "clave-segura-123"},
    )
    csrf = login.json()["csrf"]
    registered = client.post(
        f"/api/v2/tournaments/{tournament_id}/register",
        json={"team_name": "Equipo Test"},
        headers=_headers(csrf),
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["tournament"]["registered"] is True

    ticket = client.post(
        "/api/v2/support/tickets",
        json={
            "subject": "No puedo entrar",
            "category": "cuenta",
            "priority": "normal",
            "body": "Necesito ayuda con mi cuenta.",
        },
        headers=_headers(csrf),
    )
    assert ticket.status_code == 201, ticket.text
    ticket_id = ticket.json()["ticket"]["id"]

    # Admin replies and the user can read the staff answer.
    client.cookies.clear()
    admin = client.post(
        "/api/v2/admin/login",
        json={"username": "admin", "password": "test-admin-password"},
    )
    admin_csrf = admin.json()["csrf"]
    reply = client.post(
        f"/api/v2/admin/tickets/{ticket_id}/reply",
        json={"body": "Estamos revisando tu caso."},
        headers=_headers(admin_csrf),
    )
    assert reply.status_code == 201, reply.text

    client.cookies.clear()
    client.post(
        "/api/v2/auth/login",
        json={"email": "torneo@example.com", "password": "clave-segura-123"},
    )
    detail = client.get(f"/api/v2/support/tickets/{ticket_id}")
    assert detail.status_code == 200
    assert any(message["is_staff"] for message in detail.json()["ticket"]["messages"])


def test_csrf_is_required(client):
    first = _register(client, "csrf@example.com", "CSRF")
    response = client.post(
        "/api/v2/posts",
        json={"body": "Sin token"},
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "csrf"


def test_account_settings_round_trip(client):
    account = _register(client, "ajustes@example.com", "Ajustes")
    options = client.get("/api/v2/account/options")
    assert options.status_code == 200, options.text
    catalog = options.json()
    assert catalog["avatars"] and catalog["frames"] and catalog["covers"]
    assert catalog["countries"] and catalog["play_styles"] and catalog["main_modes"]

    updated = client.patch(
        "/api/v2/account",
        json={
            "display_name": "Ajustes Nuevo",
            "bio": "Jugador competitivo de Free Fire.",
            "country": catalog["countries"][0]["key"],
            "play_style": catalog["play_styles"][0]["key"],
            "main_mode": catalog["main_modes"][0]["key"],
            "squad": "Equipo Alpha",
            "game_uid": "123456789",
            "avatar": catalog["avatars"][0]["key"],
            "frame": catalog["frames"][0]["key"],
            "cover": catalog["covers"][0]["key"],
            "is_private": True,
        },
        headers=_headers(account["csrf"]),
    )
    assert updated.status_code == 200, updated.text
    user = updated.json()["user"]
    assert user["display_name"] == "Ajustes Nuevo"
    assert user["squad"] == "Equipo Alpha"
    assert user["avatar"] == catalog["avatars"][0]["key"]

    changed = client.post(
        "/api/v2/account/password",
        json={"current_password": "clave-segura-123", "new_password": "clave-nueva-456"},
        headers=_headers(account["csrf"]),
    )
    assert changed.status_code == 200, changed.text
    client.cookies.clear()
    relogin = client.post(
        "/api/v2/auth/login",
        json={"email": "ajustes@example.com", "password": "clave-nueva-456"},
    )
    assert relogin.status_code == 200, relogin.text


def _login(client: TestClient, email: str) -> dict:
    client.cookies.clear()
    response = client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "clave-segura-123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_groups_and_clans_persistence_permissions_and_chat(client):
    owner = _register(client, "space-owner@example.com", "Owner")
    group = client.post(
        "/api/v2/spaces",
        json={
            "kind": "group",
            "name": "Configs y Sensi FF",
            "description": "Espacio social para compartir configuraciones.",
            "category": "configuraciones",
            "visibility": "public",
            "join_mode": "open",
        },
        headers=_headers(owner["csrf"]),
    )
    assert group.status_code == 201, group.text
    group_id = group.json()["space"]["id"]
    assert group.json()["space"]["my_role"] == "owner"

    missing_tag = client.post(
        "/api/v2/spaces",
        json={"kind": "clan", "name": "Clan sin tag"},
        headers=_headers(owner["csrf"]),
    )
    assert missing_tag.status_code == 422

    clan = client.post(
        "/api/v2/spaces",
        json={
            "kind": "clan",
            "name": "Los Reyes de Pochinok",
            "tag": "LRP",
            "description": "Escuadra competitiva de Bermuda.",
            "visibility": "private",
            "join_mode": "request",
            "region": "LATAM Sur",
            "min_kd": 3.5,
        },
        headers=_headers(owner["csrf"]),
    )
    assert clan.status_code == 201, clan.text
    clan_id = clan.json()["space"]["id"]
    assert clan.json()["space"]["my_role"] == "leader"

    listed = client.get("/api/v2/spaces?kind=clan").json()["items"]
    assert [item["id"] for item in listed] == [clan_id]
    assert listed[0]["member_count"] == 1

    member = _register(client, "space-member@example.com", "Member")
    joined = client.post(f"/api/v2/spaces/{group_id}/join", headers=_headers(member["csrf"]))
    assert joined.status_code == 200, joined.text
    assert joined.json()["status"] == "active"

    posted = client.post(
        f"/api/v2/spaces/{group_id}/posts",
        json={"body": "Mi configuración de 4 dedos."},
        headers=_headers(member["csrf"]),
    )
    assert posted.status_code == 201, posted.text
    posts = client.get(f"/api/v2/spaces/{group_id}/posts").json()["items"]
    assert posts[0]["body"] == "Mi configuración de 4 dedos."
    assert posts[0]["author"]["display_name"] == "Member"

    outsider = _register(client, "space-outsider@example.com", "Outsider")
    private = client.get(f"/api/v2/spaces/{clan_id}")
    assert private.status_code == 403

    request = client.post(f"/api/v2/spaces/{clan_id}/join", headers=_headers(outsider["csrf"]))
    assert request.status_code == 200, request.text
    assert request.json()["status"] == "pending"

    _login(client, "space-owner@example.com")
    pending = client.get(f"/api/v2/spaces/{clan_id}/applications")
    assert pending.status_code == 200, pending.text
    application_id = pending.json()["items"][0]["id"]
    resolved = client.post(
        f"/api/v2/spaces/{clan_id}/applications/{application_id}/resolve",
        json={"status": "accepted"},
        headers=_headers(_login(client, "space-owner@example.com")["csrf"]),
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["space"]["member_count"] == 2

    outsider = _login(client, "space-outsider@example.com")
    detail = client.get(f"/api/v2/spaces/{clan_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["space"]["my_role"] == "member"

    sent = client.post(
        f"/api/v2/spaces/{clan_id}/messages",
        json={"body": "Sala 4491-0822 confirmada."},
        headers=_headers(outsider["csrf"]),
    )
    assert sent.status_code == 201, sent.text
    thread = client.get(f"/api/v2/spaces/{clan_id}/messages")
    assert thread.status_code == 200, thread.text
    assert thread.json()["items"][0]["body"] == "Sala 4491-0822 confirmada."

    forbidden = client.patch(
        f"/api/v2/spaces/{clan_id}",
        json={"name": "Nombre no autorizado"},
        headers=_headers(outsider["csrf"]),
    )
    assert forbidden.status_code == 403

    # A non-member cannot read the private clan chat.
    client.cookies.clear()
    anonymous = client.get(f"/api/v2/spaces/{clan_id}/messages")
    assert anonymous.status_code == 401


def test_space_invite_link_joins_private_space_and_can_be_rotated(client):
    owner = _register(client, "invite-owner@example.com", "Invite Owner")
    clan = client.post(
        "/api/v2/spaces",
        json={
            "kind": "clan",
            "name": "Invitación Portadora",
            "tag": "INV",
            "visibility": "private",
            "join_mode": "invite",
        },
        headers=_headers(owner["csrf"]),
    )
    assert clan.status_code == 201, clan.text
    clan_id = clan.json()["space"]["id"]

    outsider = _register(client, "invite-outsider@example.com", "Invite Outsider")
    denied = client.post(
        f"/api/v2/spaces/{clan_id}/invite", headers=_headers(outsider["csrf"])
    )
    assert denied.status_code == 403

    owner = _login(client, "invite-owner@example.com")
    first = client.post(
        f"/api/v2/spaces/{clan_id}/invite", headers=_headers(owner["csrf"])
    )
    assert first.status_code == 200, first.text
    code = first.json()["invite_code"]
    assert len(code) == 24

    client.cookies.clear()
    visible = client.get(f"/api/v2/spaces/{clan_id}?invite={code}")
    assert visible.status_code == 200, visible.text
    assert visible.json()["space"]["invite_valid"] is True
    assert client.get(f"/api/v2/spaces/{clan_id}").status_code == 403

    rotated = client.post(
        f"/api/v2/spaces/{clan_id}/invite?rotate=true",
        headers=_headers(_login(client, "invite-owner@example.com")["csrf"]),
    )
    assert rotated.status_code == 200, rotated.text
    new_code = rotated.json()["invite_code"]
    assert new_code != code

    client.cookies.clear()
    assert client.get(f"/api/v2/spaces/{clan_id}?invite={code}").status_code == 403
    assert client.get(f"/api/v2/spaces/{clan_id}?invite={new_code}").status_code == 200

    outsider = _login(client, "invite-outsider@example.com")
    joined = client.post(
        f"/api/v2/spaces/{clan_id}/join",
        json={"invite_code": new_code},
        headers=_headers(outsider["csrf"]),
    )
    assert joined.status_code == 200, joined.text
    assert joined.json()["status"] == "active"
    assert joined.json()["space"]["my_role"] == "recruit"

    stranger = _register(client, "invite-stranger@example.com", "Invite Stranger")
    rejected = client.post(
        f"/api/v2/spaces/{clan_id}/join",
        json={"invite_code": "no-es-un-codigo"},
        headers=_headers(stranger["csrf"]),
    )
    assert rejected.status_code == 403


def test_profile_avatar_upload_is_persisted_and_validated(client):
    import base64

    account = _register(client, "avatar@example.com", "Avatar")
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )
    uploaded = client.post(
        "/api/v2/uploads/image",
        files={"file": ("avatar.png", png, "image/png")},
        headers=_headers(account["csrf"]),
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["url"]
    assert url.startswith("/static/uploads/")

    saved = client.patch(
        "/api/v2/account",
        json={"avatar_url": url},
        headers=_headers(account["csrf"]),
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["user"]["avatar"] == url

    _login(client, "avatar@example.com")
    session = client.get("/api/v2/session").json()
    assert session["user"]["avatar"] == url

    rejected = client.patch(
        "/api/v2/account",
        json={"avatar_url": "/static/uploads/../etc/passwd"},
        headers=_headers(_login(client, "avatar@example.com")["csrf"]),
    )
    assert rejected.status_code == 422


def test_space_create_accepts_uploaded_banner_and_emblem(client):
    import base64

    owner = _register(client, "space-assets@example.com", "Assets Owner")
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )
    uploaded = client.post(
        "/api/v2/uploads/image",
        files={"file": ("space.png", png, "image/png")},
        headers=_headers(owner["csrf"]),
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["url"]

    created = client.post(
        "/api/v2/spaces",
        json={"kind": "group", "name": "Grupo con portada", "emblem": url, "banner": url},
        headers=_headers(owner["csrf"]),
    )
    assert created.status_code == 201, created.text
    assert created.json()["space"]["emblem"] == url
    assert created.json()["space"]["banner"] == url

    rejected = client.post(
        "/api/v2/spaces",
        json={"kind": "group", "name": "Grupo inválido", "banner": "/static/uploads/../etc/passwd"},
        headers=_headers(owner["csrf"]),
    )
    assert rejected.status_code == 422


def test_clan_tag_is_unique_and_owner_can_delete_space(client):
    owner = _register(client, "space-delete@example.com", "Delete Owner")
    clan = client.post(
        "/api/v2/spaces",
        json={"kind": "clan", "name": "Clan Original", "tag": "TAG1"},
        headers=_headers(owner["csrf"]),
    )
    assert clan.status_code == 201, clan.text
    duplicate = client.post(
        "/api/v2/spaces",
        json={"kind": "clan", "name": "Clan Duplicado", "tag": "TAG1"},
        headers=_headers(owner["csrf"]),
    )
    assert duplicate.status_code == 409

    group = client.post(
        "/api/v2/spaces",
        json={"kind": "group", "name": "Grupo Temporal"},
        headers=_headers(owner["csrf"]),
    )
    assert group.status_code == 201, group.text
    group_id = group.json()["space"]["id"]

    outsider = _register(client, "space-delete-outsider@example.com", "Outsider")
    denied = client.delete(f"/api/v2/spaces/{group_id}", headers=_headers(outsider["csrf"]))
    assert denied.status_code == 403

    owner = _login(client, "space-delete@example.com")
    deleted = client.delete(f"/api/v2/spaces/{group_id}", headers=_headers(owner["csrf"]))
    assert deleted.status_code == 200, deleted.text
    assert client.get(f"/api/v2/spaces/{group_id}").status_code == 404


def test_private_stories_are_only_visible_to_owner_and_followers(client):
    author = _register(client, "private-story@example.com", "Privado")
    _register(client, "private-viewer@example.com", "Visitante")
    author_id = author["user"]["id"]

    client.cookies.clear()
    author = client.post(
        "/api/v2/auth/login",
        json={"email": "private-story@example.com", "password": "clave-segura-123"},
    ).json()
    private = client.patch(
        "/api/v2/account",
        json={"is_private": True},
        headers=_headers(author["csrf"]),
    )
    assert private.status_code == 200, private.text

    story = client.post(
        "/api/v2/stories",
        json={"body": "Historia solo para seguidores"},
        headers=_headers(author["csrf"]),
    )
    assert story.status_code == 201, story.text
    story_id = story.json()["story"]["id"]

    own_view = client.post(
        f"/api/v2/stories/{story_id}/view",
        headers=_headers(author["csrf"]),
    )
    assert own_view.status_code == 200, own_view.text

    own = client.get("/api/v2/stories").json()["items"]
    assert any(item["body"] == "Historia solo para seguidores" for item in own)
    own_profile = client.get(f"/api/v2/profiles/{author_id}").json()
    assert own_profile["restricted"] is False
    assert any(item["body"] == "Historia solo para seguidores" for item in own_profile["stories"])

    client.cookies.clear()
    guest = client.get("/api/v2/stories").json()["items"]
    assert all(item["body"] != "Historia solo para seguidores" for item in guest)
    guest_profile = client.get(f"/api/v2/profiles/{author_id}").json()
    assert guest_profile["restricted"] is True
    assert guest_profile["stories"] == []

    viewer = client.post(
        "/api/v2/auth/login",
        json={"email": "private-viewer@example.com", "password": "clave-segura-123"},
    ).json()
    outsider = client.get("/api/v2/stories").json()["items"]
    assert all(item["body"] != "Historia solo para seguidores" for item in outsider)
    outsider_profile = client.get(f"/api/v2/profiles/{author_id}").json()
    assert outsider_profile["restricted"] is True
    assert outsider_profile["stories"] == []
    outsider_view = client.post(
        f"/api/v2/stories/{story_id}/view",
        headers=_headers(viewer["csrf"]),
    )
    assert outsider_view.status_code == 404, outsider_view.text
    outsider_delete = client.delete(
        f"/api/v2/stories/{story_id}",
        headers=_headers(viewer["csrf"]),
    )
    assert outsider_delete.status_code == 404, outsider_delete.text

    followed = client.post(
        f"/api/v2/profiles/{author_id}/follow",
        headers=_headers(viewer["csrf"]),
    )
    assert followed.status_code == 200, followed.text
    follower = client.get("/api/v2/stories").json()["items"]
    assert any(item["body"] == "Historia solo para seguidores" for item in follower)
    follower_profile = client.get(f"/api/v2/profiles/{author_id}").json()
    assert follower_profile["restricted"] is False
    assert any(item["body"] == "Historia solo para seguidores" for item in follower_profile["stories"])
    follower_view = client.post(
        f"/api/v2/stories/{story_id}/view",
        headers=_headers(viewer["csrf"]),
    )
    assert follower_view.status_code == 200, follower_view.text
    follower_delete = client.delete(
        f"/api/v2/stories/{story_id}",
        headers=_headers(viewer["csrf"]),
    )
    assert follower_delete.status_code == 403, follower_delete.text


def test_expired_stories_leave_feed_but_owner_keeps_archive(client, session):
    author = _register(client, "expired-story@example.com", "Expirado")
    story = client.post(
        "/api/v2/stories",
        json={"body": "Historia que expira"},
        headers=_headers(author["csrf"]),
    )
    assert story.status_code == 201, story.text
    story_id = story.json()["story"]["id"]

    row = session.get(Story, story_id)
    assert row is not None
    row.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
    session.commit()

    active = client.get("/api/v2/stories").json()["items"]
    assert all(item["id"] != story_id for item in active)
    archive = client.get("/api/v2/stories/archive")
    assert archive.status_code == 200, archive.text
    assert any(item["id"] == story_id and item["expired"] for item in archive.json()["items"])
    viewed = client.post(
        f"/api/v2/stories/{story_id}/view",
        headers=_headers(author["csrf"]),
    )
    assert viewed.status_code == 200, viewed.text

    client.cookies.clear()
    outsider = client.post(f"/api/v2/stories/{story_id}/view")
    assert outsider.status_code in (401, 403, 404), outsider.text


def test_public_profile_stories_are_visible_to_guests_and_other_users(client):
    author = _register(client, "public-story@example.com", "Publico")
    story = client.post(
        "/api/v2/stories",
        json={"body": "Historia publica"},
        headers=_headers(author["csrf"]),
    )
    assert story.status_code == 201, story.text
    story_id = story.json()["story"]["id"]

    client.cookies.clear()
    guest_profile = client.get(f"/api/v2/profiles/{author['user']['id']}").json()
    assert guest_profile["restricted"] is False
    assert any(item["id"] == story_id for item in guest_profile["stories"])
    assert any(item["id"] == story_id for item in client.get("/api/v2/stories").json()["items"])

    viewer = _register(client, "public-viewer@example.com", "Lector")
    viewer_profile = client.get(f"/api/v2/profiles/{author['user']['id']}").json()
    assert viewer_profile["restricted"] is False
    assert any(item["id"] == story_id for item in viewer_profile["stories"])
    viewed = client.post(
        f"/api/v2/stories/{story_id}/view",
        headers=_headers(viewer["csrf"]),
    )
    assert viewed.status_code == 200, viewed.text


def test_directory_sort_search_pagination_and_privacy(client, session):
    first = _register(client, "directorio-uno@example.com", "ZetaDir Uno")
    second = _register(client, "directorio-dos@example.com", "ZetaDir Dos")
    third = _register(client, "directorio-tres@example.com", "ZetaDir Tres")
    hidden = _register(client, "directorio-privado@example.com", "ZetaDir Privado")
    hidden_user = session.get(User, hidden["user"]["id"])
    hidden_user.is_private = True
    session.commit()

    oldest = client.get("/api/v2/directory?q=ZetaDir&sort=oldest&limit=2&offset=0").json()
    assert oldest["total"] == 3
    assert [item["id"] for item in oldest["items"]] == [first["user"]["id"], second["user"]["id"]]

    rest = client.get("/api/v2/directory?q=ZetaDir&sort=oldest&limit=2&offset=2").json()
    assert [item["id"] for item in rest["items"]] == [third["user"]["id"]]

    newest = client.get("/api/v2/directory?q=ZetaDir&sort=newest&limit=3").json()
    assert [item["id"] for item in newest["items"]] == [
        third["user"]["id"],
        second["user"]["id"],
        first["user"]["id"],
    ]

    search = client.get("/api/v2/directory?q=ZetaDir%20Tres&sort=oldest").json()
    assert [item["id"] for item in search["items"]] == [third["user"]["id"]]

    random_order = client.get("/api/v2/directory?q=ZetaDir&sort=random&seed=42&limit=2").json()
    random_rest = client.get("/api/v2/directory?q=ZetaDir&sort=random&seed=42&limit=2&offset=2").json()
    assert random_order["seed"] == 42
    random_ids = [item["id"] for item in random_order["items"] + random_rest["items"]]
    assert len(random_ids) == 3
    assert set(random_ids) == {first["user"]["id"], second["user"]["id"], third["user"]["id"]}
    assert client.get("/api/v2/directory?sort=invalid").status_code == 422


def test_story_highlights_keep_expired_story_in_profile_and_viewer(client, session):
    author = _register(client, "highlight-author@example.com", "Destacada")
    story = client.post(
        "/api/v2/stories",
        json={"body": "Jugada para destacar"},
        headers=_headers(author["csrf"]),
    )
    assert story.status_code == 201, story.text
    story_id = story.json()["story"]["id"]
    row = session.get(Story, story_id)
    row.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)
    session.commit()

    created = client.post(
        "/api/v2/stories/highlights",
        json={"title": "Mejores jugadas", "story_ids": [story_id]},
        headers=_headers(author["csrf"]),
    )
    assert created.status_code == 201, created.text
    highlight = created.json()["highlight"]
    assert highlight["title"] == "Mejores jugadas"
    assert highlight["stories"][0]["expired"] is True

    public = client.get(f"/api/v2/stories/highlights?user_id={author['user']['id']}")
    assert public.status_code == 200, public.text
    assert public.json()["items"][0]["stories"][0]["id"] == story_id

    profile = client.get(f"/api/v2/profiles/{author['user']['id']}").json()
    assert profile["highlights"][0]["stories"][0]["id"] == story_id

    viewer = _register(client, "highlight-viewer@example.com", "Lector")
    viewed = client.post(
        f"/api/v2/stories/{story_id}/view",
        headers=_headers(viewer["csrf"]),
    )
    assert viewed.status_code == 200, viewed.text

    foreign = client.post(
        "/api/v2/stories/highlights",
        json={"title": "Ajena", "story_ids": [story_id]},
        headers=_headers(viewer["csrf"]),
    )
    assert foreign.status_code == 422, foreign.text


def test_story_viewers_show_follow_relation_only_to_author(client):
    author = _register(client, "viewers-author@example.com", "Autora")
    story = client.post(
        "/api/v2/stories",
        json={"body": "Historia con vistas"},
        headers=_headers(author["csrf"]),
    )
    assert story.status_code == 201, story.text
    story_id = story.json()["story"]["id"]

    viewer = _register(client, "viewers-viewer@example.com", "Visitante")
    seen = client.post(
        f"/api/v2/stories/{story_id}/view",
        headers=_headers(viewer["csrf"]),
    )
    assert seen.status_code == 200, seen.text

    author = client.post(
        "/api/v2/auth/login",
        json={"email": "viewers-author@example.com", "password": "clave-segura-123"},
    ).json()
    viewers = client.get(
        f"/api/v2/stories/{story_id}/viewers",
        headers=_headers(author["csrf"]),
    )
    assert viewers.status_code == 200, viewers.text
    item = next(entry for entry in viewers.json()["items"] if entry["user"]["id"] == viewer["user"]["id"])
    assert item["follows_you"] is False

    viewer = client.post(
        "/api/v2/auth/login",
        json={"email": "viewers-viewer@example.com", "password": "clave-segura-123"},
    ).json()
    followed = client.post(
        f"/api/v2/profiles/{author['user']['id']}/follow",
        headers=_headers(viewer["csrf"]),
    )
    assert followed.status_code == 200, followed.text

    author = client.post(
        "/api/v2/auth/login",
        json={"email": "viewers-author@example.com", "password": "clave-segura-123"},
    ).json()
    viewers = client.get(
        f"/api/v2/stories/{story_id}/viewers",
        headers=_headers(author["csrf"]),
    )
    item = next(entry for entry in viewers.json()["items"] if entry["user"]["id"] == viewer["user"]["id"])
    assert item["follows_you"] is True

    viewer = client.post(
        "/api/v2/auth/login",
        json={"email": "viewers-viewer@example.com", "password": "clave-segura-123"},
    ).json()
    denied = client.get(
        f"/api/v2/stories/{story_id}/viewers",
        headers=_headers(viewer["csrf"]),
    )
    assert denied.status_code == 403, denied.text


def test_app_config_is_public_and_operator_can_change_it(client, monkeypatch, tmp_path):
    monkeypatch.setenv("LIKES999_APP_CONFIG_PATH", str(tmp_path / "app-config.json"))

    public = client.get("/api/v2/app-config")
    assert public.status_code == 200, public.text
    assert public.headers["cache-control"].startswith("public")
    config = public.json()
    assert config["copy"]["brand.tagline"] == "TU COMUNIDAD FREE FIRE"

    admin = client.post(
        "/api/v2/admin/login",
        json={"username": "admin", "password": "test-admin-password"},
    )
    assert admin.status_code == 200, admin.text
    csrf = admin.json()["csrf"]

    config.pop("updated_at", None)
    config["copy"]["brand.tagline"] = "TU COMUNIDAD GRIID"
    config["announcement"] = {"enabled": True, "message": "Temporada nueva", "tone": "success", "href": ""}
    saved = client.put("/api/v2/admin/app-config", json=config, headers=_headers(csrf))
    assert saved.status_code == 200, saved.text
    assert saved.json()["config"]["copy"]["brand.tagline"] == "TU COMUNIDAD GRIID"

    assert client.get("/api/v2/app-config").json()["copy"]["brand.tagline"] == "TU COMUNIDAD GRIID"

    forged = dict(config, unexpected=True)
    refused = client.put("/api/v2/admin/app-config", json=forged, headers=_headers(csrf))
    assert refused.status_code == 422


def test_command_post_lifecycle(client):
    author = _register(client, "commands@example.com", "Command Author")
    payload = {
        "title": "Activar modo velocidad",
        "summary": "Ajuste de prueba para el lector.",
        "category": "setedit",
        "format": "key_value",
        "risk": "advanced",
        "requirements": ["setedit"],
        "tested_on": "Redmi Note 12",
        "entries": [{"label": "Modo velocidad", "text": "speed_mode_enable = 1"}],
    }
    created = client.post(
        "/api/v2/commands", json=payload, headers=_headers(author["csrf"])
    )
    assert created.status_code == 201, created.text
    post = created.json()["post"]
    assert post["kind"] == "command"
    assert post["body"] == "Activar modo velocidad"
    assert post["command"]["category"] == "setedit"
    assert post["command"]["entries"][0]["text"] == "speed_mode_enable = 1"

    feed = client.get("/api/v2/feed").json()
    assert any(item["id"] == post["id"] and item["kind"] == "command" for item in feed["items"])

    profile = client.get(f"/api/v2/profiles/{author['user']['id']}").json()
    assert all(item["id"] != post["id"] for item in profile["posts"])
    assert any(item["id"] == post["id"] for item in profile["commands"])

    filtered = client.get("/api/v2/commands?category=setedit").json()
    assert any(item["id"] == post["id"] for item in filtered["items"])
    empty = client.get("/api/v2/commands?category=brevent").json()
    assert all(item["id"] != post["id"] for item in empty["items"])

    copied = client.post(f"/api/v2/commands/{post['id']}/copy")
    assert copied.status_code == 200, copied.text
    assert copied.json()["copy_count"] == 1


def test_command_rejects_destructive_text(client):
    author = _register(client, "commands-danger@example.com", "Command Danger")
    response = client.post(
        "/api/v2/commands",
        json={
            "title": "No permitido",
            "category": "adb",
            "entries": [{"label": "Borrar", "text": "rm -rf /sdcard"}],
        },
        headers=_headers(author["csrf"]),
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "comando_peligroso"
