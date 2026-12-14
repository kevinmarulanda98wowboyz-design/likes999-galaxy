"""Contratos de las herramientas subidas por la comunidad.

Cubren el flujo real de FastAPI + SQLite + disco temporal: subida, listado,
descarga con contador, edicion, valoracion, reportes, cuotas y rechazo de
ejecutables. No usan mocks de la capa de persistencia.
"""

from __future__ import annotations

import io
import zipfile

from fastapi.testclient import TestClient
import pytest

from app import uploads
from app.config import settings
from app.db import CommunityTool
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
    return response.json()


def _headers(csrf: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf}


def _login(client: TestClient, email: str) -> dict:
    client.cookies.clear()
    response = client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "clave-segura-123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _upload(
    client: TestClient,
    csrf: str,
    *,
    filename: str = "sensi.cfg",
    content: bytes = b"touch=0.5\n",
    name: str = "Sensi Pro",
    category: str = "sensibilidad",
    description: str = "Configuración de sensibilidad para Free Fire probada por la comunidad.",
    version: str = "1.0",
    tags: str = "sensi,free fire",
):
    return client.post(
        "/api/v2/community-tools",
        data={
            "name": name,
            "description": description,
            "category": category,
            "version": version,
            "tags": tags,
        },
        files={"file": (filename, content, "application/octet-stream")},
        headers=_headers(csrf),
    )


def test_upload_list_download_and_metadata(client):
    account = _register(client, "tools@example.com", "Tools")
    created = _upload(client, account["csrf"])
    assert created.status_code == 201, created.text
    tool = created.json()["tool"]
    assert tool["name"] == "Sensi Pro"
    assert tool["category"] == "sensibilidad"
    assert tool["size_bytes"] == len(b"touch=0.5\n")
    assert len(tool["sha256"]) == 64
    assert tool["analysis_status"] == "basic_ok"
    assert tool["is_owner"] is True
    assert tool["tags"] == ["sensi", "free fire"]

    listed = client.get("/api/v2/community-tools")
    assert listed.status_code == 200, listed.text
    payload = listed.json()
    assert payload["total"] == 1
    assert payload["items"][0]["id"] == tool["id"]
    assert payload["storage"]["user_files"] == 1
    assert payload["storage"]["used_bytes"] == tool["size_bytes"]

    detail = client.get(f"/api/v2/community-tools/{tool['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["tool"]["my_rating"] == 0

    downloaded = client.get(f"/api/v2/community-tools/{tool['id']}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == b"touch=0.5\n"
    assert "attachment" in downloaded.headers["content-disposition"]
    assert downloaded.headers["x-content-type-options"] == "nosniff"

    after = client.get(f"/api/v2/community-tools/{tool['id']}").json()["tool"]
    assert after["downloads"] == 1


def test_owner_can_edit_but_other_user_cannot(client):
    owner = _register(client, "owner-tool@example.com", "Owner")
    tool = _upload(client, owner["csrf"]).json()["tool"]

    edited = client.patch(
        f"/api/v2/community-tools/{tool['id']}",
        json={
            "name": "Sensi Pro v2",
            "description": "Nueva descripción de la herramienta.",
            "category": "configuracion",
            "version": "2.0",
            "tags": "config, ff",
        },
        headers=_headers(owner["csrf"]),
    )
    assert edited.status_code == 200, edited.text
    changed = edited.json()["tool"]
    assert changed["name"] == "Sensi Pro v2"
    assert changed["category"] == "configuracion"
    assert changed["version"] == "2.0"

    other = _register(client, "other-tool@example.com", "Other")
    forbidden = client.patch(
        f"/api/v2/community-tools/{tool['id']}",
        json={"name": "Robada"},
        headers=_headers(other["csrf"]),
    )
    assert forbidden.status_code == 403


def test_rating_is_one_per_user_and_updates_average(client):
    owner = _register(client, "rate-owner@example.com", "Rate Owner")
    tool = _upload(client, owner["csrf"]).json()["tool"]

    first = client.post(
        f"/api/v2/community-tools/{tool['id']}/rating",
        json={"score": 5},
        headers=_headers(owner["csrf"]),
    )
    assert first.status_code == 200, first.text
    assert first.json()["tool"]["rating"] == 5.0
    assert first.json()["tool"]["rating_count"] == 1

    updated = client.post(
        f"/api/v2/community-tools/{tool['id']}/rating",
        json={"score": 2},
        headers=_headers(owner["csrf"]),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["tool"]["rating"] == 2.0
    assert updated.json()["tool"]["rating_count"] == 1

    other = _register(client, "rate-other@example.com", "Rate Other")
    second = client.post(
        f"/api/v2/community-tools/{tool['id']}/rating",
        json={"score": 4},
        headers=_headers(other["csrf"]),
    )
    assert second.status_code == 200, second.text
    assert second.json()["tool"]["rating"] == 3.0
    assert second.json()["tool"]["rating_count"] == 2


def test_reports_are_deduplicated_and_mark_tool_after_threshold(client):
    owner = _register(client, "report-owner@example.com", "Report Owner")
    tool = _upload(client, owner["csrf"]).json()["tool"]
    reporters = [owner]
    for index in range(2):
        reporters.append(_register(client, f"reporter-{index}@example.com", f"Reporter {index}"))

    emails = ["report-owner@example.com", "reporter-0@example.com", "reporter-1@example.com"]
    for index, account in enumerate(reporters):
        logged = _login(client, emails[index])
        response = client.post(
            f"/api/v2/community-tools/{tool['id']}/reports",
            json={"reason": "malware", "details": "No confío en este archivo."},
            headers=_headers(logged["csrf"]),
        )
        assert response.status_code == 200, response.text
        if index < 2:
            assert response.json()["already_reported"] is False
            assert response.json()["tool"]["analysis_status"] == "basic_ok"

    third = client.post(
        f"/api/v2/community-tools/{tool['id']}/reports",
        json={"reason": "malware", "details": "Sigue sin convencerme."},
        headers=_headers(_login(client, "reporter-1@example.com")["csrf"]),
    )
    assert third.status_code == 200, third.text
    assert third.json()["tool"]["report_count"] == 3
    assert third.json()["tool"]["analysis_status"] == "reported"

    duplicate = client.post(
        f"/api/v2/community-tools/{tool['id']}/reports",
        json={"reason": "spam"},
        headers=_headers(_login(client, "reporter-1@example.com")["csrf"]),
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["already_reported"] is True
    assert duplicate.json()["tool"]["report_count"] == 3


def test_rejects_executables_and_suspicious_zip(client):
    account = _register(client, "reject@example.com", "Reject")
    executable = _upload(
        client, account["csrf"], filename="tool.cfg", content=b"MZ\x90\x00"
    )
    assert executable.status_code == 422
    assert executable.json()["detail"]["code"] == "ejecutable_no_permitido"

    disallowed = _upload(
        client, account["csrf"], filename="tool.exe", content=b"not a real exe"
    )
    assert disallowed.status_code == 422
    assert disallowed.json()["detail"]["code"] == "tipo_no_permitido"

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("commands.txt", "touch=0.5")
        archive.writestr("install.bat", "del /f /q C:\\*")
    suspicious = _upload(
        client,
        account["csrf"],
        filename="pack.zip",
        content=buffer.getvalue(),
        category="comandos",
    )
    assert suspicious.status_code == 422
    assert suspicious.json()["detail"]["code"] == "archivo_sospechoso"


def test_upload_limits_and_delete_frees_file(client, session):
    account = _register(client, "limits@example.com", "Limits")
    original_max = settings.tool_max_bytes
    object.__setattr__(settings, "tool_max_bytes", 4)
    try:
        too_big = _upload(client, account["csrf"], content=b"12345")
        assert too_big.status_code == 413
    finally:
        object.__setattr__(settings, "tool_max_bytes", original_max)

    object.__setattr__(settings, "tool_user_quota_bytes", 5)
    try:
        over_quota = _upload(client, account["csrf"], content=b"123456")
        assert over_quota.status_code == 422
        assert over_quota.json()["detail"]["code"] == "cuota_usuario"
    finally:
        object.__setattr__(settings, "tool_user_quota_bytes", 500 * 1024 * 1024)

    created = _upload(client, account["csrf"])
    assert created.status_code == 201, created.text
    tool = created.json()["tool"]
    assert "storage_name" not in tool
    row = session.get(CommunityTool, tool["id"])
    assert row is not None
    path = uploads.tool_file_path(row.storage_name)
    assert path is not None and path.is_file()

    deleted = client.delete(
        f"/api/v2/community-tools/{tool['id']}",
        headers=_headers(account["csrf"]),
    )
    assert deleted.status_code == 200, deleted.text
    assert client.get(f"/api/v2/community-tools/{tool['id']}").status_code == 404
    assert client.get(f"/api/v2/community-tools/{tool['id']}/download").status_code == 404
    assert not path.is_file()


def test_blocked_tool_is_not_downloadable(client, session):
    account = _register(client, "blocked@example.com", "Blocked")
    tool = _upload(client, account["csrf"]).json()["tool"]
    row = session.get(CommunityTool, tool["id"])
    assert row is not None
    row.analysis_status = "blocked"
    row.analysis_note = "Bloqueada por moderación."
    session.commit()

    downloaded = client.get(f"/api/v2/community-tools/{tool['id']}/download")
    assert downloaded.status_code == 423
    assert downloaded.json()["detail"]["code"] == "bloqueada"
    detail = client.get(f"/api/v2/community-tools/{tool['id']}")
    assert detail.status_code == 200
    assert detail.json()["tool"]["analysis_status"] == "blocked"
