"""M75 — refuerzo del cooldown de 24 h por UID en la via publica.

La consola y el portal anuncian un cooldown de 24 h por UID. Antes, la via
publica solo aplicaba la ventana corta de deduplicacion (uid+region), de modo
que cambiar de region permitia enviar de nuevo. Estas pruebas fijan la garantia
estricta:

* una segunda solicitud del mismo UID se rechaza con 429, aunque cambie la region;
* el cooldown no bloquea a otros UID (no es un bloqueo global);
* el rechazo no acuna token ni deja fila publica;
* el aislamiento (dry_run, simulated) sigue intacto.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def state_home(tmp_path):
    """Apunta los almacenes de cola/cooldown a una carpeta desechable."""
    object.__setattr__(settings, "state_home", str(tmp_path))
    return tmp_path


def _post(client, uid, region):
    return client.post(
        "/portal/solicitud",
        data={"uid": uid, "region": region, "consent": "true"},
    )


class TestStrictUidCooldownOnPublicRoute:
    def test_second_request_same_uid_is_rejected(self, client, state_home):
        first = _post(client, "710000001", "BR")
        assert first.status_code == 200
        assert "Token de seguimiento" in first.text

        second = _post(client, "710000001", "BR")
        assert second.status_code == 429
        assert "Token de seguimiento" not in second.text

    def test_changing_region_does_not_bypass_the_cooldown(self, client, state_home):
        """The cooldown is per UID, not per uid+region.

        Swapping the region must not open a second send for the same UID.
        """
        assert _post(client, "710000002", "BR").status_code == 200
        assert _post(client, "710000002", "US").status_code == 429
        assert _post(client, "710000002", "SAC").status_code == 429

    def test_a_burst_is_rejected_after_the_first(self, client, state_home):
        codes = [_post(client, "710000003", "BR").status_code for _ in range(4)]
        assert codes[0] == 200
        assert all(code == 429 for code in codes[1:])

    def test_the_cooldown_is_not_a_global_lockout(self, client, state_home):
        """A different UID is still served: only the repeated one is blocked."""
        assert _post(client, "710000004", "BR").status_code == 200
        assert _post(client, "710000005", "BR").status_code == 200

    def test_galaxy_route_enforces_the_same_cooldown(self, client, state_home):
        first = client.post(
            "/galaxy/solicitud",
            data={"uid": "710000006", "region": "BR", "consent": "true"},
            follow_redirects=False,
        )
        assert first.status_code == 200
        second = client.post(
            "/galaxy/solicitud",
            data={"uid": "710000006", "region": "US", "consent": "true"},
            follow_redirects=False,
        )
        assert second.status_code == 429

    def test_rejection_leaves_no_public_row(self, client, session, state_home):
        from sqlalchemy import select

        from app.db import PublicSubmission

        assert _post(client, "710000007", "BR").status_code == 200
        assert _post(client, "710000007", "US").status_code == 429

        rows = session.execute(select(PublicSubmission)).scalars().all()
        assert len(rows) == 1


class TestCooldownWindowIsTheConfiguredOne:
    def test_window_follows_the_setting(self, client, state_home, set_setting):
        """A short window frees the UID again; it is not a hard-coded 24 h."""
        set_setting("target_cooldown_seconds", 0)
        assert _post(client, "710000008", "BR").status_code == 200
        # With the strict cooldown disabled, the short dedup window still applies
        # for the same region; a different region is now allowed again.
        assert _post(client, "710000008", "US").status_code == 200


class TestIsolationUnchanged:
    def test_dry_run_and_provider_stay_isolated(self):
        assert settings.dry_run is True
        assert settings.active_provider == "simulated"
