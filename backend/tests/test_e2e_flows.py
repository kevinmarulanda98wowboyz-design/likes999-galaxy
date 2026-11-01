"""Mission 2, Phase 2: the fifteen end-to-end flows (A..O).

These exercise the real HTTP API through FastAPI's TestClient, so they cover
routing, auth, serialisation and the service layer together. Every value is
synthetic; no provider or player is contacted.

The flows are labelled with the mission's letters so coverage is auditable.
"""

from __future__ import annotations

import concurrent.futures as cf

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app.main import app
from app.providers import register, reset_registry_for_tests
from app.providers.simulated import SimulatedProvider


@pytest.fixture()
def keys(api_keys):
    return api_keys()


@pytest.fixture()
def client(temp_db, session, keys, set_setting):
    set_setting("active_provider", "simulated")
    c = TestClient(app)
    c.headers.update({"X-API-Key": keys["operator"]})
    return c


@pytest.fixture()
def viewer(temp_db, session, keys, set_setting):
    c = TestClient(app)
    c.headers.update({"X-API-Key": keys["viewer"]})
    return c


# =========================================================================== #
# A. Register a participant with explicit consent
# =========================================================================== #
def test_flow_a_register_with_consent(client):
    r = client.post("/api/followers", json={"uid": "123456789", "region": "BR", "consent": True})
    assert r.status_code == 201
    body = r.json()
    assert body["uid"] == "123456789"
    assert body["consent_given"] is True
    assert body["consent_at"] is not None
    assert body["state"] == "active"


# =========================================================================== #
# B. Reject absent or invalid consent
# =========================================================================== #
@pytest.mark.parametrize("payload", [
    {"uid": "123456789", "region": "BR"},              # absent
    {"uid": "123456789", "region": "BR", "consent": False},
    {"uid": "123456789", "region": "BR", "consent": "yes"},
    {"uid": "123456789", "region": "BR", "consent": 1},
    {"uid": "123456789", "region": "BR", "consent": None},
])
def test_flow_b_invalid_consent_is_refused(client, payload):
    r = client.post("/api/followers", json=payload)
    # A non-literal consent is refused by the schema (422); an explicit False
    # reaches the service and is refused there (400). Either way it is a 4xx.
    assert r.status_code in (400, 422)
    if r.status_code == 400:
        assert r.json()["detail"]["code"] == "consentimiento_requerido"


def test_flow_b_rejected_registration_creates_no_row(client, session):
    client.post("/api/followers", json={"uid": "123456789", "region": "BR", "consent": False})
    assert session.query(db_module.Follower).count() == 0


# =========================================================================== #
# C. Withdraw consent and confirm later operations are blocked
# =========================================================================== #
def test_flow_c_withdrawal_blocks_later_operations(client):
    fid = client.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    ).json()["id"]

    deleted = client.delete(f"/api/followers/{fid}")
    assert deleted.status_code == 200
    assert deleted.json()["state"] == "deleted"

    # Reading it back is a 404, and reactivation is refused.
    assert client.get(f"/api/followers/{fid}").status_code == 404
    # A deleted record is not addressable, so reactivation is a 404 too.
    reactivate = client.post(f"/api/followers/{fid}/state", json={"state": "active"})
    assert reactivate.status_code == 404


# =========================================================================== #
# D. Delete participant data; only audit remains
# =========================================================================== #
def test_flow_d_deletion_leaves_no_identifying_data(client, session):
    fid = client.post(
        "/api/followers",
        json={"uid": "123456789", "region": "BR", "consent": True, "nickname": "Alguien"},
    ).json()["id"]
    client.delete(f"/api/followers/{fid}")

    row = session.get(db_module.Follower, fid)
    # Everything that could identify the person is gone.
    assert row.uid == ""
    assert row.declared_region == ""
    assert row.nickname == ""
    assert row.consent_at is None
    assert row.consent_given is False
    assert row.last_likes is None

    # What remains is the audit trail: that a withdrawal happened.
    events = client.get(f"/api/followers/{fid}/events")
    assert events.status_code == 200
    kinds = [e["kind"] for e in events.json()]
    assert "consentimiento_retirado" in kinds


def test_flow_d_deleted_row_is_absent_from_every_listing(client):
    fid = client.post(
        "/api/followers", json={"uid": "123456789", "region": "BR", "consent": True}
    ).json()["id"]
    client.delete(f"/api/followers/{fid}")

    listing = client.get("/api/followers").json()
    assert all(item["id"] != fid for item in listing["items"])
    stats = client.get("/api/followers/stats").json()
    assert stats["active"] == 0


# =========================================================================== #
# E. Declared region is never marked as verified
# =========================================================================== #
def test_flow_e_declared_region_is_not_verified(client):
    body = client.post(
        "/api/followers", json={"uid": "123456789", "region": "SAC", "consent": True}
    ).json()
    assert body["declared_region"] == "SAC"
    assert body["verified_region"] == ""
    assert body["validation_state"] == "pendiente"


# =========================================================================== #
# F. A simulated operation keeps its simulated status
# =========================================================================== #
def test_flow_f_simulated_request_stays_simulated(client, set_setting):
    set_setting("dry_run", True)
    r = client.post("/api/requests", json={"uid": "123456789", "region": "BR", "amount": 100})
    assert r.status_code == 200
    req = r.json()["request"]
    assert req["status"] == "simulado"
    assert req["is_confirmed"] is False
    assert req["likes_before"] is None
    assert req["likes_after"] is None


# =========================================================================== #
# G. A manual reading records its provenance and timestamp
# =========================================================================== #
def test_flow_g_manual_reading_keeps_source_and_time(client):
    r = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "region": "BR", "likes": 1500, "source": "manual"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["source"] == "manual"
    assert body["likes"] == 1500
    assert body["observed_at"] is not None
    assert body["validity"] == "valida"


def test_flow_g_reading_without_source_is_refused(client):
    r = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "region": "BR", "likes": 1500, "source": ""},
    )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "fuente_requerida"


# =========================================================================== #
# H. An independent reading requires a documented source
# =========================================================================== #
def test_flow_h_unknown_source_is_refused(client):
    r = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "likes": 10, "source": "ffinfo.site"},
    )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "fuente_desconocida"


def test_flow_h_known_independent_source_is_accepted(client):
    for source in ("profile_read", "manual"):
        r = client.post(
            "/api/verification/observations",
            json={"uid": "123456789", "region": "BR", "likes": 100, "source": source},
        )
        assert r.status_code == 201, source


# =========================================================================== #
# I. PROVIDER_DISPATCH never confirms on its own
# =========================================================================== #
def test_flow_i_provider_dispatch_never_confirms(client):
    a = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "region": "BR", "likes": 1000, "source": "provider_dispatch"},
    ).json()
    b = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "region": "BR", "likes": 1200, "source": "provider_dispatch"},
    ).json()
    verdict = client.post(
        "/api/verification/evaluate",
        json={"uid": "123456789", "before_id": a["id"], "after_id": b["id"]},
    ).json()
    assert verdict["confirmed"] is False
    assert verdict["verdict"] == "inconcluso"


def test_flow_i_independent_pair_does_confirm(client):
    a = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "region": "BR", "likes": 1000, "source": "profile_read"},
    ).json()
    b = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "region": "BR", "likes": 1150, "source": "profile_read"},
    ).json()
    verdict = client.post(
        "/api/verification/evaluate",
        json={"uid": "123456789", "before_id": a["id"], "after_id": b["id"]},
    ).json()
    assert verdict["confirmed"] is True
    assert verdict["delta"] == 150


# =========================================================================== #
# J. The no_verificable and inconcluso verdicts
# =========================================================================== #
def test_flow_j_no_readings_is_no_verificable(client):
    verdict = client.post("/api/verification/evaluate", json={"uid": "999999999"}).json()
    assert verdict["verdict"] == "no_verificable"
    assert verdict["confirmed"] is False


def test_flow_j_mixed_sources_is_inconcluso(client):
    a = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "region": "BR", "likes": 100, "source": "profile_read"},
    ).json()
    b = client.post(
        "/api/verification/observations",
        json={"uid": "123456789", "region": "BR", "likes": 300, "source": "provider_dispatch"},
    ).json()
    verdict = client.post(
        "/api/verification/evaluate",
        json={"uid": "123456789", "before_id": a["id"], "after_id": b["id"]},
    ).json()
    assert verdict["verdict"] == "inconcluso"
    assert verdict["confirmed"] is False


# =========================================================================== #
# K. A timeout is never retried automatically
# =========================================================================== #
def test_flow_k_timeout_is_not_retried(session, set_setting, temp_db):
    from app.providers.gateway import ErrorClass, check_retry, classify_error

    assert classify_error("timeout") is ErrorClass.INCIERTO
    decision = check_retry(
        SimulatedProvider().declared_capabilities(), ErrorClass.INCIERTO
    )
    assert decision.allowed is False
    assert decision.requires_status_check is True


def test_flow_k_timeout_request_is_incierto_without_confirmation(client, set_setting):
    provider = SimulatedProvider(fail_mode="timeout", base_latency_ms=0)
    reset_registry_for_tests()
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)
    r = client.post("/api/requests", json={"uid": "123456789", "region": "BR", "amount": 10})
    req = r.json()["request"]
    # A timeout is unknown, not a confirmed failure.
    assert req["status"] == "incierto"
    assert req["is_confirmed"] is False
    assert req["error_code"] == "timeout"


# =========================================================================== #
# L. Unknown errors are never treated as success
# =========================================================================== #
def test_flow_l_unknown_error_is_permanent_not_success():
    from app.providers.gateway import ErrorClass, classify_error

    assert classify_error("codigo_nunca_visto") is ErrorClass.PERMANENTE
    assert classify_error("") is ErrorClass.PERMANENTE
    assert classify_error("algo_raro", 500) is ErrorClass.INCIERTO


def test_flow_l_provider_failure_never_confirms(client, set_setting):
    provider = SimulatedProvider(fail_mode="error", base_latency_ms=0)
    reset_registry_for_tests()
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)
    r = client.post("/api/requests", json={"uid": "123456789", "region": "BR", "amount": 10})
    req = r.json()["request"]
    assert req["is_confirmed"] is False
    assert req["status"] in {"incierto", "no_confirmado"}


# =========================================================================== #
# M. Nothing enables real dispatch
# =========================================================================== #
def test_flow_m_missing_pepper_does_not_enable_dispatch():
    """An incomplete configuration must not open the gate.

    The gate does not consult configuration at all; it consults the adapter's
    own declaration. So even with no secrets configured, a real adapter is
    refused and the simulated one is not a real dispatch.
    """
    from app.providers import dispatch_allowed
    from app.providers.template import TemplateLikeProvider

    allowed, reason = dispatch_allowed(TemplateLikeProvider())
    assert allowed is False
    assert reason


def test_flow_m_restart_keeps_the_gate_closed(temp_db, set_setting):
    """A fresh registry (as after a restart) still has no real provider."""
    reset_registry_for_tests()
    from app.providers import list_providers

    providers = list_providers()
    assert [p.key for p in providers] == ["simulated"]
    assert all(p.performs_real_side_effects is False for p in providers)


def test_flow_m_database_error_does_not_confirm(session, set_setting, temp_db, monkeypatch):
    import app.service as service_module

    provider = SimulatedProvider(base_latency_ms=0)
    reset_registry_for_tests()
    register(provider)
    set_setting("active_provider", provider.key)
    set_setting("dry_run", False)

    original = service_module._transition

    def boom(session_, req, status, detail=""):
        if status.value == "confirmado":
            raise RuntimeError("fallo de base de datos simulado")
        return original(session_, req, status, detail)

    monkeypatch.setattr(service_module, "_transition", boom)
    with pytest.raises(RuntimeError):
        service_module.submit_request(
            session, uid="123456789", region="BR", amount=10, force_dry_run=False
        )


def test_flow_m_no_provider_is_authorized_by_default():
    """No adapter that performs a real side effect may be dispatchable."""
    from app.providers import dispatch_allowed, list_providers

    for provider in list_providers():
        if provider.performs_real_side_effects:
            allowed, _ = dispatch_allowed(provider)
            assert allowed is False, provider.key


# =========================================================================== #
# N. Auth, authorisation, validation, rate limits, isolation
# =========================================================================== #
def test_flow_n_missing_key_is_401(temp_db, set_setting):
    c = TestClient(app)
    assert c.post("/api/requests", json={"uid": "123456789", "region": "BR"}).status_code == 401
    assert c.get("/api/followers").status_code == 401
    assert c.post("/api/gateway/estimate", json={"amount": 10}).status_code == 401


def test_flow_n_insufficient_role_is_403(temp_db, viewer):
    # viewer may read but not write followers.
    assert viewer.get("/api/followers").status_code == 200
    r = viewer.post("/api/followers", json={"uid": "123456789", "region": "BR", "consent": True})
    assert r.status_code == 403


def test_flow_n_bad_key_is_401(temp_db, set_setting):
    c = TestClient(app)
    c.headers.update({"X-API-Key": "k999_clave-que-no-existe"})
    assert c.get("/api/followers").status_code == 401


def test_flow_n_input_validation(client):
    assert client.post("/api/requests", json={"uid": "", "region": "BR"}).json()["rejection_code"] == "uid_requerido"
    assert client.post("/api/requests", json={"uid": "12", "region": "BR"}).json()["rejection_code"] == "uid_longitud_invalida"
    assert client.post("/api/requests", json={"uid": "123456789", "region": "MARS"}).json()["rejection_code"] == "region_no_soportada"
    # Out-of-range amount is rejected by the schema before the pipeline.
    assert client.post("/api/requests", json={"uid": "123456789", "region": "BR", "amount": 999999}).status_code == 422


def test_flow_n_rate_limit_per_uid(client, set_setting):
    set_setting("dedup_cooldown_seconds", 0)
    set_setting("max_requests_per_uid_per_day", 2)
    assert client.post("/api/requests", json={"uid": "123456789", "region": "BR"}).json()["accepted"] is True
    assert client.post("/api/requests", json={"uid": "123456789", "region": "BR"}).json()["accepted"] is True
    third = client.post("/api/requests", json={"uid": "123456789", "region": "BR"}).json()
    assert third["accepted"] is False
    assert third["rejection_code"] == "limite_uid"


def test_flow_n_cooldown_blocks_immediate_repeat(client, set_setting):
    set_setting("dedup_cooldown_seconds", 900)
    assert client.post("/api/requests", json={"uid": "123456789", "region": "BR"}).json()["accepted"] is True
    second = client.post("/api/requests", json={"uid": "123456789", "region": "BR"}).json()
    assert second["accepted"] is False
    assert second["rejection_code"] == "duplicado_en_espera"


def test_flow_n_participant_isolation(client):
    """One participant's data never leaks into another's record."""
    a = client.post("/api/followers", json={"uid": "111111111", "region": "BR", "consent": True}).json()
    b = client.post("/api/followers", json={"uid": "222222222", "region": "SAC", "consent": True}).json()

    got_a = client.get(f"/api/followers/{a['id']}").json()
    got_b = client.get(f"/api/followers/{b['id']}").json()
    assert got_a["uid"] == "111111111" and got_a["declared_region"] == "BR"
    assert got_b["uid"] == "222222222" and got_b["declared_region"] == "SAC"

    # A filter for one never returns the other.
    filtered = client.get("/api/followers?uid=111111111").json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["uid"] == "111111111"


def test_flow_n_wildcard_filter_cannot_enumerate(client):
    client.post("/api/followers", json={"uid": "111111111", "region": "BR", "consent": True})
    client.post("/api/followers", json={"uid": "222222222", "region": "SAC", "consent": True})
    assert client.get("/api/followers?uid=%25").json()["total"] == 0


def test_flow_n_concurrent_duplicate_creates_one_record(client, session):
    def attempt(_):
        c = TestClient(app)
        c.headers.update(client.headers)
        return c.post(
            "/api/followers", json={"uid": "333333333", "region": "BR", "consent": True}
        ).status_code

    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(attempt, range(6)))
    assert codes.count(201) == 1
    assert codes.count(409) == 5
    assert session.query(db_module.Follower).filter(db_module.Follower.uid == "333333333").count() == 1


# =========================================================================== #
# O. The smoke test picks a free port and cleans up
# =========================================================================== #
def test_flow_o_smoke_script_picks_a_free_port():
    import pathlib

    script = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "smoke.sh"
    text = script.read_text(encoding="utf-8")
    # The default port is no longer hardcoded: the OS picks a free one.
    assert 'PORT="${1:-}"' in text
    assert "socket" in text and "getsockname" in text
    # The trap kills the server it started.
    assert "trap" in text and "kill" in text


def test_flow_o_smoke_script_never_passes_html_as_an_argument():
    """El HTML va por archivo, no por linea de comandos.

    Una pagina del portal pasa ya de los 128 KB de ``ARG_MAX``: interpolar la
    respuesta en ``python -c "..."`` mata el proceso con "Argument list too
    long" y el smoke falla con un "UID borrado" que no tiene nada que ver.
    """
    import pathlib

    script = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "smoke.sh"
    text = script.read_text(encoding="utf-8")
    assert "t=\'\'\'$P2\'\'\'" not in text, "el HTML vuelve a viajar como argumento"
    # Ambas extracciones de token leen de un archivo guardado con curl -o.
    assert text.count("t=open(") >= 2
