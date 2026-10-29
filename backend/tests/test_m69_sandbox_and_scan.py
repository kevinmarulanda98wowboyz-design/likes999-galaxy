"""Mission 69 — controlled dispatch and UID metadata scan.

Two capabilities are pinned here:

1. the **UID scanner** (``app/services/profile_scanner.py`` and ``POST
   /api/scan``): read-only, never guesses a region, never invents a value, and
   labels sample data as sample;
2. the **controlled sandbox dispatch** (``app/services/sandbox_dispatch.py`` and
   ``POST /api/sandbox/dispatch``): fenced by two switches plus a host allowlist
   plus an SSRF guard, with no transport by default and ``confirmed`` always
   ``false``.

No test performs a real network request. The sandbox transport is injected, and
every HTTP test uses the in-process ``TestClient``.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import galaxy as galaxy_module
from app.config import settings
from app.main import app
from app.services.profile_scanner import ProfileScanner
from app.services.sandbox_dispatch import (
    CODE_DESTINO_PROHIBIDO,
    CODE_HOST_NO_PERMITIDO,
    CODE_SANDBOX_DESHABILITADO,
    CODE_SIN_TRANSPORTE,
    CODE_TRANSPORTE_INCIERTO,
    SandboxDispatcher,
    SandboxOutcome,
    build_sandbox_dispatcher,
    is_side_effect_free,
)


def _set(setting_name: str, value: object) -> None:
    object.__setattr__(settings, setting_name, value)


@pytest.fixture()
def client(temp_db):
    """A TestClient with a fresh (lazy) galaxy service.

    The scan endpoint reads through the process-wide galaxy singleton; clearing
    it after each test keeps one test's source from leaking into the next.
    """
    galaxy_module.set_galaxy_service(None)
    yield TestClient(app)
    galaxy_module.set_galaxy_service(None)


# --------------------------------------------------------------------------- #
# UID scanner
# --------------------------------------------------------------------------- #
class _FakeField:
    def __init__(self, value, known=True):
        self.value = value
        self.known = known


class _FakeItem:
    def __init__(self, slot, item_id, catalog_known=False, name=None):
        self.slot = slot
        self.item_id = item_id
        self.name = name
        self.category = None
        self.rarity = None
        self.catalog_known = catalog_known


class _FakeProfile:
    def __init__(self):
        self.nickname = _FakeField("JugadorBR")
        self.level = _FakeField(65)
        self.likes = _FakeField(1234)
        self.equipped = [_FakeItem("torso", "205000051")]
        self.sections = {"basic": "disponible"}


class _FakeFetch:
    def __init__(self, *, found=True, profile=None, status="completa", region="BR"):
        self.uid = "100000001"
        self.status = type("S", (), {"value": status})()
        self.profile = profile
        self.region = region
        self.requested_region = None
        self.detail = "ok"
        self.http_status = 200
        self.latency_ms = 5
        self.error_code = None
        self.found = found
        self.has_real_profile = found and profile is not None
        self._returns_real = False

    def data_status(self, *, returns_real_data: bool):
        if self.profile is None:
            return "no_disponible"
        return "real_verificado" if returns_real_data else "simulado"


class _FakeSource:
    key = "offline-sample"
    returns_real_data = False


class _FakeCatalog:
    def enrich(self, item_id, slot=""):
        return {"image_url": None, "known": False}


class _FakeGalaxy:
    def __init__(self, fetch=None):
        self.source = _FakeSource()
        self.catalog = _FakeCatalog()
        self._fetch = fetch or _FakeFetch(profile=_FakeProfile())

    def fetch_profile(self, uid, region="", use_cache=True):
        return self._fetch, {"hit": False, "ttl_seconds": 0}


class _FakeResolver:
    def __init__(self, status, region=None, candidates=(), detail=""):
        self._result = type(
            "R",
            (),
            {
                "status": status,
                "region": region,
                "candidate_regions": candidates,
                "source": "fake-resolver:1",
                "detail": detail,
            },
        )()

    def resolve(self, uid):
        return self._result


@pytest.fixture()
def resolver(monkeypatch):
    """Patch the active resolver used by the scanner."""

    def _install(result):
        import app.services.profile_scanner as mod

        monkeypatch.setattr(mod, "active_resolver", lambda: result)

    return _install


def _resolution(status_name):
    from app.providers.profile import ResolutionStatus

    return ResolutionStatus[status_name]


def test_scan_reports_profile_with_sample_label(resolver):
    resolver(_FakeResolver(_resolution("RESUELTA"), region="BR"))
    result = ProfileScanner(_FakeGalaxy()).scan("100000001")

    assert result.found is True
    assert result.nickname == "JugadorBR"
    assert result.level == 65
    assert result.likes == 1234
    assert result.region == "BR"
    assert result.region_status == "confirmada"
    # Sample source: never labelled as real data.
    assert result.is_real_data is False
    assert result.data_status == "simulado"
    assert result.equipped[0].slot == "torso"


def test_scan_declared_region_is_never_confirmada(resolver):
    resolver(_FakeResolver(_resolution("INDETERMINADA")))
    result = ProfileScanner(_FakeGalaxy()).scan("100000001", "SAC")
    assert result.region == "SAC"
    assert result.region_status == "declarada"


def test_scan_ambiguous_region_yields_null_and_candidates(resolver):
    resolver(
        _FakeResolver(
            _resolution("AMBIGUA"),
            region=None,
            candidates=("ME", "SG"),
            detail="cluster agrupa varias regiones",
        )
    )
    result = ProfileScanner(_FakeGalaxy()).scan("100000001")
    assert result.region_status == "ambigua"
    assert result.region is None
    assert set(result.candidate_regions) == {"ME", "SG"}


def test_scan_malformed_uid_is_a_normal_result_not_an_exception(resolver):
    resolver(_FakeResolver(_resolution("RESUELTA"), region="BR"))
    result = ProfileScanner(_FakeGalaxy()).scan("not-a-uid")
    assert result.found is False
    assert result.data_status == "no_disponible"
    assert result.error_code == "uid_invalido"
    assert result.nickname is None


def test_scan_never_invents_a_missing_level(resolver):
    resolver(_FakeResolver(_resolution("RESUELTA"), region="BR"))
    profile = _FakeProfile()
    profile.level = _FakeField(None, known=False)
    profile.likes = _FakeField(None, known=False)
    result = ProfileScanner(_FakeGalaxy(_FakeFetch(profile=profile))).scan("100000001")
    assert result.level is None
    assert result.likes is None
    assert result.nickname == "JugadorBR"


def test_scanner_module_performs_no_dispatch_import():
    """The scanner must not pull in the dispatch/dispatch-gate machinery."""
    import inspect

    import app.services.profile_scanner as mod

    source = inspect.getsource(mod)
    assert "request_likes" not in source
    assert "dispatch_allowed" not in source


# --------------------------------------------------------------------------- #
# Sandbox policy
# --------------------------------------------------------------------------- #
def _dispatcher(**kw):
    defaults = dict(
        enabled=True,
        allowed_hosts=("sandbox.example.invalid",),
        allow_private_hosts=False,
        resolver=lambda host: ["93.184.216.34"],
        transport=None,
    )
    defaults.update(kw)
    return SandboxDispatcher(**defaults)


def test_sandbox_disabled_refuses_everything():
    d = _dispatcher(enabled=False)
    decision = d.evaluate_target("https://sandbox.example.invalid/like")
    assert decision.allowed is False
    assert decision.code == CODE_SANDBOX_DESHABILITADO
    assert is_side_effect_free(decision.code)


def test_sandbox_empty_allowlist_allows_nothing():
    d = _dispatcher(allowed_hosts=())
    decision = d.evaluate_target("https://sandbox.example.invalid/like")
    assert decision.allowed is False
    assert decision.code == CODE_HOST_NO_PERMITIDO


def test_sandbox_host_matching_is_exact_not_suffix():
    d = _dispatcher(allowed_hosts=("sandbox.example.invalid",))
    # A suffix rule would wrongly accept this host.
    decision = d.evaluate_target("https://evil-sandbox.example.invalid/like")
    assert decision.allowed is False
    assert decision.code == CODE_HOST_NO_PERMITIDO


def test_sandbox_rejects_loopback_resolution():
    d = _dispatcher(resolver=lambda host: ["127.0.0.1"])
    decision = d.evaluate_target("https://sandbox.example.invalid/like")
    assert decision.allowed is False
    assert decision.code == CODE_DESTINO_PROHIBIDO


def test_sandbox_rejects_metadata_address():
    d = _dispatcher(resolver=lambda host: ["169.254.169.254"])
    decision = d.evaluate_target("https://sandbox.example.invalid/like")
    assert decision.allowed is False
    assert decision.code == CODE_DESTINO_PROHIBIDO


def test_sandbox_private_allowed_only_when_opted_in():
    d = _dispatcher(resolver=lambda host: ["10.0.0.5"], allow_private_hosts=True)
    decision = d.evaluate_target("https://sandbox.example.invalid/like")
    assert decision.allowed is True


def test_sandbox_rejects_non_http_scheme():
    d = _dispatcher()
    decision = d.evaluate_target("ftp://sandbox.example.invalid/like")
    assert decision.allowed is False
    assert decision.code != ""


def test_sandbox_dry_run_sends_nothing():
    called = []

    def transport(url, body, headers, timeout):
        called.append(url)
        return 200, {"success": True}

    d = _dispatcher(transport=transport)
    result = d.dispatch(
        "https://sandbox.example.invalid/like", uid="1", region="BR", amount=10, dry_run=True
    )
    assert result.outcome is SandboxOutcome.DESHABILITADO
    assert called == []


def test_sandbox_without_transport_refuses():
    d = _dispatcher(transport=None)
    result = d.dispatch(
        "https://sandbox.example.invalid/like", uid="1", region="BR", amount=10, dry_run=False
    )
    assert result.outcome is SandboxOutcome.ERROR
    assert result.error_code == CODE_SIN_TRANSPORTE
    assert result.accepted is False


def test_sandbox_accepted_is_not_confirmed():
    def transport(url, body, headers, timeout):
        return 200, {"success": True, "request_id": "abc", "likes_enviados": 10}

    d = _dispatcher(transport=transport)
    result = d.dispatch(
        "https://sandbox.example.invalid/like", uid="1", region="BR", amount=10, dry_run=False
    )
    assert result.outcome is SandboxOutcome.ACEPTADO
    assert result.accepted is True
    assert result.request_id == "abc"
    # A claim, never a measurement.
    assert result.reported_likes == 10
    assert result.uncertain is False


def test_sandbox_error_body_with_200_is_a_rejection():
    def transport(url, body, headers, timeout):
        return 200, {"success": False, "error": "AUTH_001"}

    d = _dispatcher(transport=transport)
    result = d.dispatch(
        "https://sandbox.example.invalid/like", uid="1", region="BR", amount=10, dry_run=False
    )
    assert result.outcome is SandboxOutcome.RECHAZADO
    assert result.accepted is False


def test_sandbox_transport_exception_is_uncertain_and_not_retried():
    def transport(url, body, headers, timeout):
        raise TimeoutError("boom")

    d = _dispatcher(transport=transport)
    result = d.dispatch(
        "https://sandbox.example.invalid/like", uid="1", region="BR", amount=10, dry_run=False
    )
    assert result.outcome is SandboxOutcome.INCIERTO
    assert result.uncertain is True
    assert result.error_code == CODE_TRANSPORTE_INCIERTO


def test_sandbox_5xx_is_uncertain():
    def transport(url, body, headers, timeout):
        return 503, {}

    d = _dispatcher(transport=transport)
    result = d.dispatch(
        "https://sandbox.example.invalid/like", uid="1", region="BR", amount=10, dry_run=False
    )
    assert result.outcome is SandboxOutcome.INCIERTO
    assert result.uncertain is True


def test_build_sandbox_dispatcher_defaults_to_no_transport():
    d = build_sandbox_dispatcher(settings=settings)
    assert d._transport is None
    # Default settings: sandbox disabled and no hosts.
    assert d.enabled is False
    assert d.allowed_hosts == ()


def test_sandbox_result_never_reports_confirmed_field():
    """The result carries no ``confirmed`` field: this path cannot confirm."""
    d = _dispatcher(transport=lambda *a: (200, {"success": True}))
    result = d.dispatch(
        "https://sandbox.example.invalid/like", uid="1", region="BR", amount=5, dry_run=False
    )
    assert "confirmed" not in result.to_dict()


# --------------------------------------------------------------------------- #
# HTTP surface
# --------------------------------------------------------------------------- #
def test_api_scan_is_read_only_and_labelled(client, api_keys):
    keys = api_keys()
    r = client.post(
        "/api/scan",
        json={"uid": "100000001"},
        headers={"X-API-Key": keys["viewer"]},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["uid"] == "100000001"
    # The default source is the offline sample: never labelled real.
    assert body["is_real_data"] is False
    assert body["data_status"] in ("simulado", "no_disponible")
    # No dispatch vocabulary leaks into a read-only scan.
    assert "confirmed" not in body


def test_api_scan_requires_authentication(client):
    r = client.post("/api/scan", json={"uid": "100000001"})
    assert r.status_code in (401, 403)


def test_api_scan_rejects_malformed_uid_without_error_status(client, api_keys):
    keys = api_keys()
    r = client.post(
        "/api/scan",
        json={"uid": "abc"},
        headers={"X-API-Key": keys["viewer"]},
    )
    # A malformed UID is a normal outcome, not a 5xx.
    assert r.status_code == 200, r.text
    assert r.json()["found"] is False


def test_api_sandbox_status_reports_blocks(client, api_keys):
    keys = api_keys()
    r = client.get("/api/sandbox/status", headers={"X-API-Key": keys["viewer"]})
    assert r.status_code == 200, r.text
    body = r.json()
    # Default deployment: dry-run on, sandbox off, no hosts.
    assert body["dry_run"] is True
    assert body["enabled"] is False
    assert body["allowed_hosts"] == []
    assert body["ready_for_controlled_dispatch"] is False
    assert body["blocking_reason"]


def test_api_sandbox_dispatch_requires_admin(client, api_keys):
    keys = api_keys()
    r = client.post(
        "/api/sandbox/dispatch",
        json={"uid": "100000001", "region": "BR", "amount": 10, "url": "https://x.invalid/like"},
        headers={"X-API-Key": keys["operator"]},
    )
    assert r.status_code == 403


def test_api_sandbox_dispatch_is_noop_in_dry_run(client, api_keys):
    keys = api_keys()
    r = client.post(
        "/api/sandbox/dispatch",
        json={"uid": "100000001", "region": "BR", "amount": 10, "url": "https://x.invalid/like"},
        headers={"X-API-Key": keys["admin"]},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # Dry-run short-circuits: nothing sent, never confirmed.
    assert body["outcome"] == "deshabilitado"
    assert body["dry_run"] is True
    assert body["confirmed"] is False
    assert body["accepted"] is False


def test_api_sandbox_dispatch_rejects_unknown_fields(client, api_keys):
    keys = api_keys()
    r = client.post(
        "/api/sandbox/dispatch",
        json={
            "uid": "100000001",
            "region": "BR",
            "amount": 10,
            "url": "https://x.invalid/like",
            "provider_api_key": "smuggled",
        },
        headers={"X-API-Key": keys["admin"]},
    )
    # Strict model: an extra field is rejected outright.
    assert r.status_code == 422


# --------------------------------------------------------------------------- #
# Controlled real dispatch against a local sandbox (loopback)
# --------------------------------------------------------------------------- #
@pytest.fixture()
def sandbox_server():
    """Run the sandbox target on an ephemeral loopback port for one test."""
    import threading

    from scripts.sandbox_target import serve

    server = serve("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[0], server.server_address[1]
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _http_transport():
    """A real httpx-based transport, matching the dispatcher's call contract."""
    import httpx

    def _call(url, body, headers, timeout):
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=body, headers=headers)
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            return response.status_code, payload

    return _call


def _read_counter(base_url: str, uid: str, region: str) -> int:
    import httpx

    with httpx.Client(timeout=5) as client:
        response = client.get(f"{base_url}/counter", params={"uid": uid, "region": region})
        return int(response.json()["likes"])


def test_controlled_dispatch_against_local_sandbox_measures_a_delta(sandbox_server):
    """The full controlled path: read before, dispatch, read after, measure.

    This is a genuine network round trip, but to a sandbox we control on
    loopback. It proves the dispatch really leaves the process and that the
    before/after reading is meaningful — without touching any third party.
    """
    dispatcher = SandboxDispatcher(
        enabled=True,
        allowed_hosts=("127.0.0.1",),
        allow_private_hosts=True,  # a local sandbox we operate
        resolver=lambda host: ["127.0.0.1"],
        transport=_http_transport(),
    )

    uid, region = "900000001", "BR"
    before = _read_counter(sandbox_server, uid, region)

    result = dispatcher.dispatch(
        f"{sandbox_server}/like",
        uid=uid,
        region=region,
        amount=7,
        dry_run=False,
    )

    after = _read_counter(sandbox_server, uid, region)

    assert result.outcome is SandboxOutcome.ACEPTADO
    assert result.accepted is True
    assert result.http_status == 200
    # The measurement is the point: the counter really moved by what we asked.
    assert after - before == 7
    # Acceptance is still not "confirmed"; the dispatcher never claims it.
    assert "confirmed" not in result.to_dict()
    assert result.uncertain is False


def test_controlled_dispatch_sandbox_5xx_is_uncertain_but_reached(sandbox_server):
    dispatcher = SandboxDispatcher(
        enabled=True,
        allowed_hosts=("127.0.0.1",),
        allow_private_hosts=True,
        resolver=lambda host: ["127.0.0.1"],
        transport=_http_transport(),
    )
    result = dispatcher.dispatch(
        f"{sandbox_server}/fail",
        uid="900000002",
        region="BR",
        amount=5,
        dry_run=False,
    )
    assert result.outcome is SandboxOutcome.INCIERTO
    assert result.uncertain is True


def test_controlled_dispatch_refuses_host_not_in_allowlist(sandbox_server):
    """Even a reachable local server is refused when it is not allowlisted."""
    dispatcher = SandboxDispatcher(
        enabled=True,
        allowed_hosts=("otro-host.invalid",),
        allow_private_hosts=True,
        resolver=lambda host: ["127.0.0.1"],
        transport=_http_transport(),
    )
    result = dispatcher.dispatch(
        f"{sandbox_server}/like", uid="900000003", region="BR", amount=5, dry_run=False
    )
    assert result.outcome is SandboxOutcome.DESHABILITADO
    assert result.error_code == CODE_HOST_NO_PERMITIDO
    assert result.accepted is False


# --------------------------------------------------------------------------- #
# Startup validation (fail-closed configuration)
# --------------------------------------------------------------------------- #
def test_sandbox_enabled_without_hosts_is_a_startup_problem(set_setting):
    set_setting("sandbox_dispatch_enabled", True)
    set_setting("sandbox_allowed_hosts", [])
    problems = settings.validate_for_environment()
    assert any("SANDBOX_ALLOWED_HOSTS" in p for p in problems)


def test_sandbox_enabled_with_hosts_and_dry_run_is_fine(set_setting):
    set_setting("environment", "dev")
    set_setting("sandbox_dispatch_enabled", True)
    set_setting("sandbox_allowed_hosts", ["sandbox.example.invalid"])
    # dry_run stays on: the sandbox may be *configured* without being live.
    assert settings.validate_for_environment() == []


def test_sandbox_live_without_authorization_is_a_startup_problem(set_setting):
    set_setting("environment", "dev")
    set_setting("sandbox_dispatch_enabled", True)
    set_setting("sandbox_allowed_hosts", ["sandbox.example.invalid"])
    set_setting("dry_run", False)
    set_setting("provider_authorization_reference", "")
    problems = settings.validate_for_environment()
    assert any("AUTORIZACION" in p or "AUTHORIZATION_REFERENCE" in p for p in problems)
