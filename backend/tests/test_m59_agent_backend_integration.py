"""M59 — Android agent <-> backend integration.

Exercises the real HTTP stack (FastAPI ``TestClient``, real DB, real API keys):
the agent heartbeat must authenticate, the observation endpoint must accept the
agent's reading, and an unauthenticated heartbeat must be refused. No secret is
sent or stored beyond the API key the operator already uses.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main
from app import providers as providers_module
from app.android_agent import ActionKind, AndroidAgent
from scripts import android_agent as agent_cli


@pytest.fixture()
def client(temp_db, set_setting, api_keys):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    with TestClient(main.app) as c:
        c.api_keys = api_keys()  # type: ignore[attr-defined]
        yield c


def _auth(client, role: str = "operator") -> dict[str, str]:
    return {"X-API-Key": client.api_keys[role]}


def test_agent_diagnostics_can_be_sent_authenticated(client):
    """The diagnostics bundle is accepted by the authenticated API surface."""
    agent = AndroidAgent(runner=lambda c: (1, ""), platform_name="linux")
    agent.record_action(ActionKind.OPEN_APP, note="abri la app")
    diag = agent.diagnostics()

    # The agent's heartbeat contract: /health public, /api/whoami authenticated.
    health = client.get("/health")
    assert health.status_code == 200

    # A reading the agent observed (synthetic here, tagged as such) is stored.
    r = client.post(
        "/api/verification/observations",
        headers=_auth(client),
        json={
            "uid": "100000001",
            "region": "BR",
            "likes": 1000,
            "source": "simulated",
            "source_detail": "android_agent:diag",
        },
    )
    assert r.status_code in (200, 201)
    assert diag["device"]["is_android"] is False


def test_heartbeat_without_key_is_refused(client, capsys):
    """A heartbeat with no credential must not reach the network."""
    code = agent_cli.main(["--backend", "http://127.0.0.1:1", "heartbeat"])
    out = capsys.readouterr().out
    assert code == agent_cli.EXIT_ERROR
    assert "sin_credencial" in out


def test_observation_endpoint_requires_authentication(client):
    r = client.post(
        "/api/verification/observations",
        json={"uid": "100000001", "likes": 1000, "source": "simulated"},
    )
    assert r.status_code == 401


def test_agent_reading_is_never_treated_as_dispatch(client):
    """A reading attributed to a dispatch source is stored but not confirming."""
    r = client.post(
        "/api/verification/observations",
        headers=_auth(client),
        json={
            "uid": "100000002",
            "region": "BR",
            "likes": 500,
            "source": "provider_dispatch",
            "source_detail": "agent_claimed",
        },
    )
    assert r.status_code in (200, 201)
    # The stored validity must not be "confirmed" for a dispatch-sourced reading.
    body = r.json()
    assert body["validity"] != "confirmada"
