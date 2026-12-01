"""M122: Uncommon Ear como proveedor musical, con politica de licencias.

Se prueba el cliente real (construccion de la peticion, cabecera Bearer, codigos
de error) con un transporte HTTP simulado, y la logica pura de normalizacion y
filtrado. Ninguna prueba consume cuota real de la API.
"""

from __future__ import annotations

import io
import json
import urllib.error

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.music import licenses, service, uncommon_ear


def _track(track_id: str = "ue-1", **overrides):
    data = {
        "id": track_id,
        "title": "Midnight Drive",
        "artist": "Neon Maker",
        "kind": "music",
        "duration_s": 132.4,
        "bpm": 118,
        "tags": {
            "genre": ["electronic", "synthwave"],
            "mood": ["intense"],
            "use": ["loop"],
            "instrument": ["synth"],
            "sfx": [],
        },
        "category": {"id": "c1", "label": "Electronic", "top_id": "t1", "top_label": "Music"},
        "license": {
            "id": "cc0",
            "name": "CC0 1.0",
            "url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "status": "verified",
        },
        "terms": {"commercial": True, "credit": "none", "share_alike": False},
        "attribution": "optional",
        "credit_line": "",
        "original_url": "https://cdn.example/original.mp3",
        "source_page": "https://example.org/track",
        "preview_url": "https://cdn.example/preview.mp3",
        "page_url": "https://uncommonear.com/track/ue-1",
    }
    data.update(overrides)
    return data


def _cc_by(track_id: str = "ue-2"):
    return _track(
        track_id,
        license={
            "id": "cc-by-4.0",
            "name": "CC BY 4.0",
            "url": "https://creativecommons.org/licenses/by/4.0/",
            "status": "verified",
        },
        terms={"commercial": True, "credit": "required", "share_alike": False},
        attribution="required",
        credit_line='"Midnight Drive" by Neon Maker, CC BY 4.0',
    )


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("UNCOMMON_EAR_API_KEY", "test-key-not-real")
    monkeypatch.setenv("LIKES999_UNCOMMON_EAR_API_BASE", "https://api.test")
    uncommon_ear.clear_cache()
    yield
    uncommon_ear.clear_cache()


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": "Jugador"},
    )
    assert response.status_code == 201, response.text
    return response.json()


# --- cliente HTTP -----------------------------------------------------------


class _Response(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_sin_clave_falla_en_cerrado(monkeypatch):
    monkeypatch.delenv("UNCOMMON_EAR_API_KEY", raising=False)
    monkeypatch.delenv("LIKES999_UNCOMMON_EAR_API_KEY", raising=False)
    assert uncommon_ear.configured() is False
    with pytest.raises(uncommon_ear.MusicNotConfigured):
        uncommon_ear.search("phonk")
    assert service.provider() == ""
    assert service.status()["provider"] == "none"


def test_una_base_que_no_sea_https_no_abre_socket(monkeypatch):
    monkeypatch.setenv("LIKES999_UNCOMMON_EAR_API_BASE", "file:///etc/passwd")
    opened: list = []

    def fake_urlopen(*args, **kwargs):
        opened.append(args)
        raise AssertionError("no debe abrirse ninguna peticion")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(uncommon_ear.MusicUnavailable):
        uncommon_ear.search("phonk")
    assert opened == []


def test_peticion_lleva_bearer_y_no_pone_la_clave_en_la_url(monkeypatch):
    captured: dict = {}

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["auth"] = request.get_header("Authorization")
        return _Response(json.dumps({"tracks": [], "cursor": None, "total": 0}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    uncommon_ear.get("/v1/search", {"q": "phonk", "limit": 5})
    assert captured["auth"] == "Bearer test-key-not-real"
    assert "test-key-not-real" not in captured["url"]
    assert "q=phonk" in captured["url"]


def test_error_401_es_una_credencial_rechazada(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 401, "no", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(uncommon_ear.MusicUnauthorized):
        uncommon_ear.get("/v1/meta")


def test_error_429_respeta_retry_after(monkeypatch):
    def fake_urlopen(request, timeout=None):
        headers = {"Retry-After": "7"}
        raise urllib.error.HTTPError(
            request.full_url, 429, "slow", headers, io.BytesIO(b'{"error":"rate_limited"}')
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(uncommon_ear.MusicRateLimited) as caught:
        uncommon_ear.get("/v1/meta")
    assert caught.value.retry_after == 7


def test_error_404_es_pista_inexistente(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 404, "no", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(uncommon_ear.MusicNotFound):
        uncommon_ear.track("nope")


def test_json_invalido_no_revienta_con_traza(monkeypatch):
    def fake_urlopen(request, timeout=None):
        return _Response(b"<html>bad gateway</html>")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(uncommon_ear.MusicUnavailable):
        uncommon_ear.get("/v1/meta")


def test_busqueda_pide_solo_uso_comercial_y_sin_share_alike(monkeypatch):
    captured: dict = {}

    def fake_get(path, params=None):
        captured["path"] = path
        captured["params"] = params
        return {"tracks": [], "cursor": None}

    monkeypatch.setattr(uncommon_ear, "get", fake_get)
    uncommon_ear.search("phonk", limit=10, genre="electronic")
    assert captured["path"] == "/v1/search"
    assert captured["params"]["commercial"] == "true"
    assert captured["params"]["share_alike"] == "false"
    assert captured["params"]["kind"] == "music"
    assert captured["params"]["genre"] == "electronic"


# --- politica de licencias --------------------------------------------------


def test_cc0_se_acepta():
    verdict = licenses.evaluate(_track())
    assert verdict["allowed"] is True
    assert verdict["credit_required"] is False


def test_cc_by_se_acepta_con_credito():
    verdict = licenses.evaluate(_cc_by())
    assert verdict["allowed"] is True
    assert verdict["credit_required"] is True
    assert verdict["credit_line"].startswith('"Midnight Drive"')


def test_cc_by_sin_linea_de_credito_se_rechaza():
    raw = _cc_by()
    raw["credit_line"] = ""
    verdict = licenses.evaluate(raw)
    assert verdict["allowed"] is False
    assert verdict["reason"] == licenses.REASON_CREDIT_MISSING


@pytest.mark.parametrize(
    "override, reason",
    [
        (
            {"license": {"id": "cc-by-nc-4.0", "name": "CC BY-NC 4.0", "url": "u", "status": "verified"}},
            licenses.REASON_LICENSE_NOT_ALLOWED,
        ),
        (
            {"terms": {"commercial": False, "credit": "none", "share_alike": False}},
            licenses.REASON_NOT_COMMERCIAL,
        ),
        (
            {"terms": {"commercial": True, "credit": "none", "share_alike": True}},
            licenses.REASON_SHARE_ALIKE,
        ),
        (
            {"license": {"id": "cc0", "name": "CC0 1.0", "url": "u", "status": "listed"}},
            licenses.REASON_UNVERIFIED,
        ),
        (
            {"license": {"id": "propietaria", "name": "X", "url": "u", "status": "verified"}},
            licenses.REASON_LICENSE_NOT_ALLOWED,
        ),
        ({"license": {}}, licenses.REASON_LICENSE_MISSING),
    ],
)
def test_licencias_rechazadas(override, reason):
    verdict = licenses.evaluate(_track(**override))
    assert verdict["allowed"] is False
    assert verdict["reason"] == reason


# --- normalizacion y busqueda ----------------------------------------------


def test_original_y_preview_nulos_se_respetan():
    raw = _track(original_url=None, preview_url=None)
    track = service.normalise_uncommon(raw)
    assert track["original_url"] == ""
    assert track["original_available"] is False
    assert track["preview_url"] == ""
    assert track["preview_available"] is False
    assert track["is_preview_only"] is True


def test_busqueda_filtra_por_licencia_y_cuenta_descartes(monkeypatch):
    def fake_get(path, params=None):
        return {
            "tracks": [
                _track("ok-1"),
                _track("nc-1", license={"id": "cc-by-nc-4.0", "name": "NC", "url": "u", "status": "verified"}),
                _cc_by("ok-2"),
            ],
            "cursor": "123",
            "total": 3,
        }

    monkeypatch.setattr(uncommon_ear, "get", fake_get)
    page = service.search_page("gaming", limit=10)
    assert [track["id"] for track in page["tracks"]] == ["ok-1", "ok-2"]
    assert page["filtered_out"] == 1
    assert page["cursor"] == "123"
    assert page["more"] is True
    assert page["provider"] == "uncommon_ear"


def test_pagina_vacia_no_inventa_pistas(monkeypatch):
    monkeypatch.setattr(uncommon_ear, "get", lambda path, params=None: {"tracks": [], "cursor": None})
    page = service.search_page("nada")
    assert page["tracks"] == []
    assert page["more"] is False


def test_seleccion_valida_guarda_licencia_y_credito(monkeypatch):
    monkeypatch.setattr(uncommon_ear, "track", lambda track_id: _cc_by(track_id))
    verified = service.verify_selection(
        {"track_id": "ue-2", "start_seconds": 0, "end_seconds": 999}
    )
    assert verified["provider"] == "uncommon_ear"
    assert verified["license_id"] == "cc-by-4.0"
    assert verified["credit_line"].startswith('"Midnight Drive"')
    assert verified["terms_commercial"] is True
    assert verified["end_seconds"] - verified["start_seconds"] == service.MAX_FRAGMENT_SECONDS


def test_seleccion_rechazada_por_licencia(monkeypatch):
    nc = _track(license={"id": "cc-by-nc-4.0", "name": "NC", "url": "u", "status": "verified"})
    monkeypatch.setattr(uncommon_ear, "track", lambda track_id: nc)
    with pytest.raises(service.SelectionError) as caught:
        service.verify_selection({"track_id": "ue-1", "start_seconds": 0, "end_seconds": 10})
    assert caught.value.code == "licencia_no_permitida"


def test_seleccion_sin_clave_no_guarda_nada(monkeypatch):
    monkeypatch.delenv("UNCOMMON_EAR_API_KEY", raising=False)
    with pytest.raises(service.SelectionError) as caught:
        service.verify_selection({"track_id": "ue-1", "start_seconds": 0, "end_seconds": 10})
    assert caught.value.code == "musica_no_configurada"


def test_similares_aplican_el_mismo_filtro(monkeypatch):
    monkeypatch.setattr(
        uncommon_ear,
        "similar",
        lambda track_id, limit=20, cursor="": {
            "tracks": [_track("a"), _track("b", terms={"commercial": False, "credit": "none", "share_alike": False})],
            "cursor": None,
        },
    )
    page = service.similar("a")
    assert [track["id"] for track in page["tracks"]] == ["a"]
    assert page["filtered_out"] == 1


def test_estado_no_expone_la_clave():
    status = service.status()
    serialised = json.dumps(status)
    assert "test-key-not-real" not in serialised
    assert status["provider"] == "uncommon_ear"
    assert status["license_policy"]["commercial_only"] is True
    assert status["rate_limit"] == {"per_minute": 20, "per_day": 300}


# --- endpoints --------------------------------------------------------------


def test_endpoint_busqueda_devuelve_pistas_y_cursor(client, monkeypatch):
    def fake_get(path, params=None):
        return {"tracks": [_track("ok-1"), _cc_by("ok-2")], "cursor": "9", "total": 2}

    monkeypatch.setattr(uncommon_ear, "get", fake_get)
    user = _register(client, "ue-search@example.com")
    response = client.get("/api/v2/music/search?q=phonk", headers={"X-CSRF-Token": user["csrf"]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "uncommon_ear"
    assert [track["id"] for track in body["tracks"]] == ["ok-1", "ok-2"]
    assert body["cursor"] == "9"
    assert body["tracks"][1]["credit_line"].startswith('"Midnight Drive"')
    assert "test-key-not-real" not in response.text


def test_endpoint_busqueda_sin_sesion(client):
    response = client.get("/api/v2/music/search?q=phonk")
    assert response.status_code == 401


def test_endpoint_detalle_404(client, monkeypatch):
    def fake_track(track_id):
        raise uncommon_ear.MusicNotFound("no")

    monkeypatch.setattr(uncommon_ear, "track", fake_track)
    user = _register(client, "ue-detail@example.com")
    response = client.get("/api/v2/music/tracks/nope", headers={"X-CSRF-Token": user["csrf"]})
    assert response.status_code == 404


def test_endpoint_limite_devuelve_retry_after(client, monkeypatch):
    def fake_get(path, params=None):
        raise uncommon_ear.MusicRateLimited("lento", retry_after=12)

    monkeypatch.setattr(uncommon_ear, "get", fake_get)
    user = _register(client, "ue-limit@example.com")
    response = client.get("/api/v2/music/search?q=phonk", headers={"X-CSRF-Token": user["csrf"]})
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "12"
    assert response.json()["detail"]["code"] == "musica_limite"


def test_endpoint_filtros_usa_las_facetas_del_proveedor(client, monkeypatch):
    monkeypatch.setattr(
        uncommon_ear,
        "meta",
        lambda: {
            "facets": {
                "music": {
                    "genre": [
                        {"id": "phonk", "label": "Phonk", "track_count": 12, "applies_to": ["music"]}
                    ],
                    "mood": [],
                    "use": [],
                    "energy": [],
                    "tone": [],
                }
            }
        },
    )
    user = _register(client, "ue-filters@example.com")
    response = client.get("/api/v2/music/filters", headers={"X-CSRF-Token": user["csrf"]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "provider"
    assert body["genre"] == [{"id": "phonk", "label": "Phonk", "track_count": 12}]
