import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as value:
        yield value


def test_app_update_manifest_and_apk_are_public(client, tmp_path, monkeypatch):
    from app import v2_surface

    manifest = {
        "versionCode": 2,
        "versionName": "1.0.1",
        "url": "https://griid.online/v2/downloads/griid.apk",
        "notes": "Prueba",
    }
    (tmp_path / "app-update.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "griid.apk").write_bytes(b"PK\x03\x04test")
    (tmp_path / "griid-galaxy.apk").write_bytes(b"PK\x03\x04galaxy")
    monkeypatch.setattr(v2_surface, "DOWNLOADS", tmp_path)
    monkeypatch.setattr(v2_surface, "DEV_RELEASES", tmp_path)

    response = client.get("/v2/app-update.json")
    assert response.status_code == 200
    assert response.json() == manifest
    assert response.headers["cache-control"] == "no-store"

    apk = client.get("/v2/downloads/griid.apk")
    assert apk.status_code == 200
    assert apk.headers["content-type"] == "application/vnd.android.package-archive"
    assert apk.content == b"PK\x03\x04test"
    assert "attachment" in apk.headers["content-disposition"]

    galaxy = client.get("/v2/downloads/griid-galaxy.apk")
    assert galaxy.status_code == 200
    assert galaxy.content == b"PK\x03\x04galaxy"
    assert client.get("/v2/downloads/otra.apk").status_code == 404


def test_app_update_is_404_when_not_published(client, tmp_path, monkeypatch):
    from app import v2_surface

    monkeypatch.setattr(v2_surface, "DOWNLOADS", tmp_path)
    monkeypatch.setattr(v2_surface, "DEV_RELEASES", tmp_path)
    assert client.get("/v2/app-update.json").status_code == 404
    assert client.get("/v2/downloads/griid.apk").status_code == 404
