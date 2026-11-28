"""Owner/operator authentication, permissions and official publication."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app import operators
from app.db import PlatformAudit, SocialPost
from app.main import app
from app.seed import OFFICIAL_EMAIL


def _owner(session, username: str = "owner", password: str = "owner-password-123456"):
    return operators.create_operator(
        session,
        username=username,
        email=f"{username}@griid.online",
        password=password,
        role=operators.ROLE_OWNER,
        display_name="Owner Test",
    )


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def _login(client: TestClient, username: str, password: str) -> dict:
    response = client.post(
        "/api/v2/admin/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_owner_login_returns_role_and_session(session):
    _owner(session)
    with TestClient(app) as client:
        data = _login(client, "owner", "owner-password-123456")
        assert data["role"] == operators.ROLE_OWNER
        assert data["operator_id"] == 1
        current = client.get("/api/v2/admin/session")
        assert current.status_code == 200
        assert current.json()["role"] == operators.ROLE_OWNER


def test_owner_can_manage_operators_and_editor_cannot(session):
    _owner(session)
    with TestClient(app) as client:
        owner = _login(client, "owner", "owner-password-123456")
        created = client.post(
            "/api/v2/admin/operators",
            json={
                "username": "editor",
                "email": "editor@griid.online",
                "password": "editor-password-123456",
                "display_name": "Editor Test",
                "role": operators.ROLE_EDITOR,
            },
            headers=_headers(owner["csrf"]),
        )
        assert created.status_code == 201, created.text
        assert created.json()["operator"]["role"] == operators.ROLE_EDITOR
        listed = client.get("/api/v2/admin/operators")
        assert listed.status_code == 200
        assert {item["username"] for item in listed.json()["items"]} == {"owner", "editor"}

        client.cookies.clear()
        editor = _login(client, "editor", "editor-password-123456")
        forbidden = client.get("/api/v2/admin/operators")
        assert forbidden.status_code == 403
        publish = client.post(
            "/api/v2/admin/official/publish",
            json={"body": "No debería publicarse"},
            headers=_headers(editor["csrf"]),
        )
        assert publish.status_code == 403


def test_official_publish_uses_brand_author_and_operator_audit(session):
    _owner(session)
    before = {row.id for row in session.query(SocialPost).all()}
    with TestClient(app) as client:
        owner = _login(client, "owner", "owner-password-123456")
        published = client.post(
            "/api/v2/admin/official/publish",
            json={"body": "Comunicado de prueba oficial.", "allow_feed_publish": True},
            headers=_headers(owner["csrf"]),
        )
        assert published.status_code == 201, published.text
        post_id = published.json()["post"]["id"]
        post = session.get(SocialPost, post_id)
        assert post is not None
        assert post.user_id == 1
        assert post.is_official is True
        assert post.id not in before
        audit = (
            session.query(PlatformAudit)
            .filter(PlatformAudit.action == "admin.official.publish")
            .order_by(PlatformAudit.id.desc())
            .first()
        )
        assert audit is not None
        assert audit.operator_id == 1
        assert audit.target_id == post_id


def test_owner_can_change_own_password(session):
    _owner(session)
    with TestClient(app) as client:
        owner = _login(client, "owner", "owner-password-123456")
        changed = client.post(
            "/api/v2/admin/password",
            json={
                "current_password": "owner-password-123456",
                "new_password": "owner-new-password-654321",
            },
            headers=_headers(owner["csrf"]),
        )
        assert changed.status_code == 200, changed.text
        client.cookies.clear()
        _login(client, "owner", "owner-new-password-654321")


def test_must_change_password_blocks_panel_until_changed(session):
    operators.create_operator(
        session,
        username="owner-initial",
        email="owner-initial@griid.online",
        password="initial-owner-password-123",
        role=operators.ROLE_OWNER,
        display_name="Owner inicial",
        must_change_password=True,
    )
    with TestClient(app) as client:
        data = _login(client, "owner-initial", "initial-owner-password-123")
        assert data["must_change_password"] is True
        blocked = client.get("/admin", follow_redirects=False)
        assert blocked.status_code == 303
        assert blocked.headers["location"] == "/admin/password?required=1"
        page = client.get("/admin/password")
        assert page.status_code == 200
        assert "Debes cambiar la contraseña inicial" in page.text
        changed = client.post(
            "/admin/password",
            data={
                "csrf_token": data["csrf"],
                "current_password": "initial-owner-password-123",
                "new_password": "new-owner-password-654321",
            },
            follow_redirects=False,
        )
        assert changed.status_code == 303, changed.text
        assert client.get("/admin").status_code == 200


def test_owner_can_log_in_to_legacy_panel(session):
    _owner(session)
    with TestClient(app) as client:
        page = client.get("/admin/login")
        assert page.status_code == 200
        login = client.post(
            "/admin/login",
            data={"username": "owner", "password": "owner-password-123456"},
            follow_redirects=False,
        )
        assert login.status_code == 303, login.text
        assert login.headers["location"] == "/admin"
        panel = client.get("/admin")
        assert panel.status_code == 200
        assert "owner" in panel.text
        operators_page = client.get("/admin/operadores")
        assert operators_page.status_code == 200
        assert "Operadores administrativos" in operators_page.text


def test_owner_can_create_operator_from_panel_form(session):
    _owner(session)
    with TestClient(app) as client:
        owner = _login(client, "owner", "owner-password-123456")
        created = client.post(
            "/admin/operadores",
            data={
                "csrf_token": owner["csrf"],
                "username": "form-editor",
                "email": "form-editor@griid.online",
                "display_name": "Editor desde panel",
                "role": operators.ROLE_EDITOR,
                "password": "form-editor-password-123456",
            },
            follow_redirects=False,
        )
        assert created.status_code == 303, created.text
        assert client.get("/admin/operadores").status_code == 200
        assert session.query(operators.AdminOperator).filter_by(username="form-editor").one()


def _operator(session, username: str, role: str, *, must_change_password: bool = False):
    return operators.create_operator(
        session,
        username=username,
        email=f"{username}@griid.online",
        password=f"{username}-password-123456",
        role=role,
        display_name=f"{role.title()} Test",
        must_change_password=must_change_password,
    )


def test_must_change_password_blocks_sensitive_admin_apis_until_changed(session):
    _operator(
        session,
        "pending-owner",
        operators.ROLE_OWNER,
        must_change_password=True,
    )
    with TestClient(app) as client:
        data = _login(client, "pending-owner", "pending-owner-password-123456")
        assert data["must_change_password"] is True
        session_info = client.get("/api/v2/admin/session")
        assert session_info.status_code == 200
        assert session_info.json()["must_change_password"] is True

        blocked_metrics = client.get("/api/v2/admin/metrics")
        assert blocked_metrics.status_code == 403
        assert blocked_metrics.json()["detail"]["code"] == "cambio_password_requerido"

        blocked_operators = client.get("/api/v2/admin/operators")
        assert blocked_operators.status_code == 403
        assert blocked_operators.json()["detail"]["code"] == "cambio_password_requerido"

        blocked_publish = client.post(
            "/api/v2/admin/official/publish",
            json={"body": "No debe publicarse todavía."},
            headers=_headers(data["csrf"]),
        )
        assert blocked_publish.status_code == 403
        assert blocked_publish.json()["detail"]["code"] == "cambio_password_requerido"

        changed = client.post(
            "/api/v2/admin/password",
            json={
                "current_password": "pending-owner-password-123456",
                "new_password": "pending-owner-new-password-654321",
            },
            headers=_headers(data["csrf"]),
        )
        assert changed.status_code == 200, changed.text

        assert client.get("/api/v2/admin/metrics").status_code == 200
        assert client.get("/api/v2/admin/operators").status_code == 200
        published = client.post(
            "/api/v2/admin/official/publish",
            json={"body": "Publicación permitida después del cambio."},
            headers=_headers(data["csrf"]),
        )
        assert published.status_code == 201, published.text


def test_roles_owner_editor_publisher_viewer_have_expected_write_access(session):
    _operator(session, "role-owner", operators.ROLE_OWNER)
    _operator(session, "role-editor", operators.ROLE_EDITOR)
    _operator(session, "role-publisher", operators.ROLE_PUBLISHER)
    _operator(session, "role-viewer", operators.ROLE_VIEWER)

    with TestClient(app) as client:
        publisher = _login(client, "role-publisher", "role-publisher-password-123456")
        assert client.get("/api/v2/admin/metrics").status_code == 200
        assert client.get("/api/v2/admin/operators").status_code == 403
        published = client.post(
            "/api/v2/admin/official/publish",
            json={"body": "Comunicado de publisher."},
            headers=_headers(publisher["csrf"]),
        )
        assert published.status_code == 201, published.text

        client.cookies.clear()
        viewer = _login(client, "role-viewer", "role-viewer-password-123456")
        assert client.get("/api/v2/admin/metrics").status_code == 200
        assert client.get("/api/v2/admin/operators").status_code == 403
        assert (
            client.post(
                "/api/v2/admin/official/publish",
                json={"body": "Un viewer no publica."},
                headers=_headers(viewer["csrf"]),
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v2/admin/users/1/moderate",
                json={"action": "mute", "hours": 1, "reason": "test"},
                headers=_headers(viewer["csrf"]),
            ).status_code
            == 403
        )

        client.cookies.clear()
        editor = _login(client, "role-editor", "role-editor-password-123456")
        assert (
            client.post(
                "/api/v2/admin/official/publish",
                json={"body": "Un editor no publica como la marca por sí solo."},
                headers=_headers(editor["csrf"]),
            ).status_code
            == 403
        )
