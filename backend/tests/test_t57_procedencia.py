"""T-57 — procedencia de endpoints: ``repos`` prueba, no cobra."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import boost
from app.guests import garena
from app.guests.adapter import GuestPoolAdapter
from app.guests.pool import PoolHealth


def _yaml(tmp_path, *, procedencia="repos", verificado_en="", estado="capturado"):
    """``procedencia=None`` escribe un YAML anterior a T-57 (sin la clave)."""
    keys = ""
    if procedencia is not None:
        keys = f'    procedencia: "{procedencia}"\n    verificado_en: "{verificado_en}"\n'
    body = f'''version: 1
endpoints:
  refresh:
    estado: {estado}
{keys}    modo: credencial
    host: "https://client.example"
    method: "POST"
    path: "/refresh"
    headers: {{}}
    body: {{}}
    response_fields: ["access_token"]
  like:
    estado: {estado}
{keys}    host: "https://client.example"
    method: "POST"
    path: "/like"
    headers: {{}}
    body: {{}}
    response_fields: ["transaction_id"]
  profile:
    estado: {estado}
{keys}    host: "https://read.example"
    method: "GET"
    path: "/profile"
    headers: {{}}
    body: {{}}
    response_fields: ["likes"]
  register:
    estado: pendiente
    procedencia: ""
    verificado_en: ""
    host: ""
    method: ""
    path: ""
    headers: {{}}
    body: {{}}
    response_fields: []
'''
    path = tmp_path / "garena.yaml"
    path.write_text(body, encoding="utf-8")
    return path


@pytest.fixture()
def ready_pool(monkeypatch, tmp_path):
    """Pool sano para que la unica variable sea la procedencia."""
    monkeypatch.setenv("GUESTS_DISPATCH_ENABLED", "1")
    monkeypatch.setenv("GUEST_TOKEN_KEY", "clave-de-prueba")
    monkeypatch.setattr(
        "app.guests.adapter.pool_health",
        lambda **kwargs: PoolHealth(vivas=5, reclamables=5, libres=5),
    )
    monkeypatch.setattr("app.guests.adapter.canary_green", lambda **kwargs: True)
    return tmp_path / "pool.sqlite"


class TestProvenance:
    def test_the_default_config_is_captured_from_repos_and_unverified(self):
        status = garena.endpoints_status()
        for name in ("refresh", "like", "profile"):
            assert status[name]["estado"] == "capturado"
            assert status[name]["procedencia"] == "repos"
            assert status[name]["verificado_en"] == ""
            assert status[name]["verificado"] is False
        assert status["register"]["estado"] == "capturado"
        assert status["register"]["procedencia"] == "repos"
        assert status["register"]["verificado_en"] == "2026-12-10"
        assert status["register"]["verificado"] is True

    def test_a_repos_endpoint_has_shape_but_is_not_verified(self, tmp_path):
        path = _yaml(tmp_path)
        endpoints = garena.load_endpoints(path)
        assert endpoints["like"].captured is True
        assert endpoints["like"].verified is False
        status = garena.endpoints_status(path)
        assert status["like"]["procedencia"] == "repos"
        assert garena.unverified_endpoints(status) == ["refresh", "like"]

    def test_a_captured_endpoint_counts_without_a_date(self, tmp_path):
        path = _yaml(tmp_path, procedencia="capturado")
        assert garena.load_endpoints(path)["like"].verified is True
        assert garena.unverified_endpoints(garena.endpoints_status(path)) == []

    def test_a_yaml_from_before_t57_is_inherited_as_captured(self, tmp_path):
        """Compatibilidad: sin la clave, ``estado: capturado`` ya era captura."""
        path = _yaml(tmp_path, procedencia=None)
        endpoints = garena.load_endpoints(path)
        assert endpoints["like"].procedencia == ""
        assert endpoints["like"].verified is True
        assert garena.unverified_endpoints(garena.endpoints_status(path)) == []

    def test_a_verified_date_turns_repos_into_verified(self, tmp_path):
        path = _yaml(tmp_path, procedencia="repos", verificado_en="2026-12-06")
        endpoints = garena.load_endpoints(path)
        assert endpoints["like"].procedencia == "repos"
        assert endpoints["like"].verified is True
        assert garena.unverified_endpoints(garena.endpoints_status(path)) == []


class TestGates:
    def test_repos_closes_payment_but_opens_test_dispatch(
        self, tmp_path, ready_pool
    ):
        adapter = GuestPoolAdapter(
            endpoints_path=_yaml(tmp_path), db_path=ready_pool
        )
        allowed, reason = adapter.payment_allowed()
        assert allowed is False
        assert reason == "endpoint_no_verificado:refresh,like"

        allowed, reason = adapter.dispatch_allowed()
        assert allowed is True, reason

    def test_a_verified_repos_endpoint_opens_payment(self, tmp_path, ready_pool):
        adapter = GuestPoolAdapter(
            endpoints_path=_yaml(tmp_path, verificado_en="2026-12-06"),
            db_path=ready_pool,
        )
        allowed, reason = adapter.payment_allowed()
        assert allowed is True, reason


class TestProviderState:
    def test_money_stays_closed_and_the_warning_is_visible(self, monkeypatch):
        monkeypatch.setattr(
            boost, "settings", SimpleNamespace(dry_run=False, active_provider="ff-guests")
        )
        monkeypatch.setattr(
            "app.public_portal.has_authorized_provider", lambda: False
        )
        monkeypatch.setattr(
            boost,
            "pool_ready",
            lambda *, for_payment=True: (
                (False, "endpoint_no_verificado:refresh,like")
                if for_payment
                else (True, "")
            ),
        )
        monkeypatch.setattr(
            boost,
            "_endpoints_summary",
            lambda: {
                "refresh": {"procedencia": "repos", "verificado": False, "verificado_en": ""},
                "like": {"procedencia": "repos", "verificado": False, "verificado_en": ""},
            },
        )

        state = boost.provider_state()

        assert state["delivery_ready"] is False
        assert state["real_delivery"] is False
        assert state["test_dispatch_ready"] is True
        assert state["delivery_reason"] == "endpoint_no_verificado:refresh,like"
        assert "repos" in state["procedencia_warning"]
        assert state["delivery_note"].startswith("Cobro cerrado")
        assert "repos" in boost.delivery_reason_text(state["delivery_reason"])
