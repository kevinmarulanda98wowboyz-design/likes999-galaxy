"""Mission 46: the local read-only profile sandbox and the end-to-end experiment.

These run the real HTTP source, parser and bridge against the loopback sandbox,
so the read path is exercised over a socket without any external host, key or
account. They pin the two properties the experiment depends on: reading never
writes, and the counter only moves when the authority moves it.
"""

from __future__ import annotations

import json

import pytest

from app.catalog import ItemCatalog
from app.counter_source import observe_counter
from app.galaxy import GalaxyService, ProfileCache
from app.player_profile import ProfileFetchStatus
from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
from app.profile_source import HttpProfileSource


def _catalog() -> ItemCatalog:
    return ItemCatalog.from_bytes(json.dumps({"version": "t", "items": []}).encode())


def _service(sandbox: ProfileSandbox) -> GalaxyService:
    return GalaxyService(
        catalog=_catalog(),
        source=HttpProfileSource(
            base_url=sandbox.base_url, api_key=sandbox.state.api_key, catalog=_catalog()
        ),
        cache=ProfileCache(ttl_seconds=0),
        max_concurrent_fetches=4,
    )


def test_sandbox_serves_a_readable_counter():
    with ProfileSandbox(ProfileSandboxState(likes=777)) as sb:
        service = _service(sb)
        fetch, _ = service.fetch_profile("100000001", "BR")
        assert fetch.status in (ProfileFetchStatus.COMPLETA, ProfileFetchStatus.PARCIAL)
        cand = observe_counter(fetch, uid="100000001", region="BR")
        assert cand.likes == 777
        assert cand.eligible_for_confirmation is True


def test_reading_never_changes_the_authoritative_counter():
    with ProfileSandbox(ProfileSandboxState(likes=1000)) as sb:
        service = _service(sb)
        for _ in range(5):
            fetch, _ = service.fetch_profile("100000001", "BR")
            observe_counter(fetch, uid="100000001", region="BR")
        assert sb.state.likes == 1000


def test_wrong_key_is_authentication_error_not_a_profile():
    with ProfileSandbox(ProfileSandboxState()) as sb:
        src = HttpProfileSource(
            base_url=sb.base_url, api_key="wrong-key", catalog=_catalog()
        )
        fetch = src.fetch("100000001", "BR")
        assert fetch.status is ProfileFetchStatus.ERROR
        assert fetch.error_code == "autenticacion"


def test_200_error_body_is_not_a_profile():
    with ProfileSandbox(ProfileSandboxState(mode="auth")) as sb:
        fetch = _service(sb).fetch_profile("100000001", "BR")[0]
        assert fetch.status is ProfileFetchStatus.ERROR
        cand = observe_counter(fetch, uid="100000001", region="BR")
        assert cand.eligible_for_confirmation is False
        assert cand.likes is None


def test_missing_counter_is_never_zero():
    with ProfileSandbox(ProfileSandboxState(mode="missing_counter")) as sb:
        fetch = _service(sb).fetch_profile("100000001", "BR")[0]
        cand = observe_counter(fetch, uid="100000001", region="BR")
        assert cand.likes is None
        assert cand.eligible_for_confirmation is False


def test_post_is_rejected_the_sandbox_is_read_only():
    import urllib.error
    import urllib.request

    with ProfileSandbox(ProfileSandboxState()) as sb:
        req = urllib.request.Request(sb.base_url + "/info", data=b"x", method="POST")
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(req, timeout=5)
        assert excinfo.value.code == 405
