"""M129: la clave musical debe llegar al contenedor y el estado debe explicarlo.

El fallo reportado no era del adaptador: el backend corria con M122 pero sin
``UNCOMMON_EAR_API_KEY`` en el entorno, asi que ``/api/v2/music/status`` decia
``provider=none``. Estas pruebas fijan el contrato de despliegue y el diagnostico.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.main import app
from app.music import service

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"


def _backend_env() -> dict:
    data = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    return data["services"]["likes999-backend"]["environment"]


def test_compose_transmite_la_clave_musical_al_backend():
    env = _backend_env()
    assert "UNCOMMON_EAR_API_KEY" in env, (
        "sin esta variable el proveedor musical se queda en 'none' aunque la "
        "clave exista en el entorno del operador"
    )
    assert "LIKES999_UNCOMMON_EAR_API_BASE" in env
    assert env["LIKES999_UNCOMMON_EAR_API_BASE"].startswith("${LIKES999_UNCOMMON_EAR_API_BASE")


def test_compose_no_incrusta_ninguna_clave():
    text = COMPOSE.read_text(encoding="utf-8")
    # Las claves entran por interpolacion; un literal ``ue_...`` seria una fuga.
    assert "ue_" not in text


def test_el_proveedor_musical_no_depende_de_likes999_provider(monkeypatch):
    monkeypatch.setenv("LIKES999_PROVIDER", "simulated")
    monkeypatch.setenv("UNCOMMON_EAR_API_KEY", "clave-de-prueba-no-real")
    assert service.provider() == "uncommon_ear"


def test_status_sin_clave_explica_el_motivo_sin_filtrar_nada(monkeypatch):
    monkeypatch.delenv("UNCOMMON_EAR_API_KEY", raising=False)
    monkeypatch.delenv("LIKES999_UNCOMMON_EAR_API_KEY", raising=False)
    status = service.status()
    assert status["configured"] is False
    assert status["provider"] == "none"
    assert status["auth"]["key_present"] is False
    assert status["auth"]["env_var"] == "UNCOMMON_EAR_API_KEY"
    assert status["auth"]["missing_reason"] == "uncommon_ear_api_key_ausente"
    assert status["auth"]["base_url"] == ""


def test_status_con_clave_reporta_proveedor_y_base_sin_el_valor(monkeypatch):
    secreto = "clave-de-prueba-no-real"
    monkeypatch.setenv("UNCOMMON_EAR_API_KEY", secreto)
    monkeypatch.setenv("LIKES999_UNCOMMON_EAR_API_BASE", "https://api.uncommonear.com")
    status = service.status()
    serialised = json.dumps(status)
    assert status["configured"] is True
    assert status["provider"] == "uncommon_ear"
    assert status["auth"]["key_present"] is True
    assert status["auth"]["base_url"] == "https://api.uncommonear.com"
    assert secreto not in serialised
    assert "Bearer" not in serialised


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def test_endpoint_status_publica_el_diagnostico(client, monkeypatch):
    monkeypatch.delenv("UNCOMMON_EAR_API_KEY", raising=False)
    monkeypatch.delenv("LIKES999_UNCOMMON_EAR_API_KEY", raising=False)
    response = client.get("/api/v2/music/status")
    assert response.status_code == 200
    body = response.json()
    assert body["auth"]["key_present"] is False
    assert "ue_" not in response.text


def test_el_cliente_se_identifica_porque_cloudflare_bloquea_urllib(monkeypatch):
    """Error 1010: sin User-Agent propio, la API responde 403 con la clave buena."""
    from app.music import uncommon_ear

    seen: list = []

    class _Response:
        def read(self):
            return b'{"ok": true}'

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout=0):
        seen.append(request)
        return _Response()

    monkeypatch.setenv("UNCOMMON_EAR_API_KEY", "clave-de-prueba-no-real")
    monkeypatch.setattr(uncommon_ear.urllib.request, "urlopen", fake_urlopen)
    uncommon_ear.clear_cache()
    assert uncommon_ear.get("/v1/meta") == {"ok": True}
    headers = {name.lower(): value for name, value in seen[0].header_items()}
    assert headers["user-agent"].startswith("GRIID/")
    assert headers["authorization"].startswith("Bearer ")


def test_un_corte_de_red_se_reintenta_una_vez(monkeypatch):
    """El proveedor tarda hasta ~14 s: un GET de solo lectura se reintenta."""
    from app.music import uncommon_ear

    calls = []

    class _Response:
        def read(self):
            return b'{"ok": true}'

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def flaky(request, timeout=0):
        calls.append(timeout)
        if len(calls) == 1:
            raise TimeoutError("read timed out")
        return _Response()

    monkeypatch.setenv("UNCOMMON_EAR_API_KEY", "clave-de-prueba-no-real")
    monkeypatch.setattr(uncommon_ear.urllib.request, "urlopen", flaky)
    monkeypatch.setattr(uncommon_ear.time, "sleep", lambda _s: None)
    uncommon_ear.clear_cache()
    assert uncommon_ear.get("/v1/meta") == {"ok": True}
    assert len(calls) == 2
