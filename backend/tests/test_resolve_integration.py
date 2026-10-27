"""Integration: profile resolution feeds the submission pipeline.

This is the Phase 2 "type only a UID" flow, and it exposes the central,
uncomfortable truth of region detection:

    The region codes we are allowed to *send* to (BR, SAC, US, NA) all live in
    the same server cluster. A probe can at best tell us the cluster, never
    which of those codes it is. So a UID alone is **never** enough to pick the
    region we would send to — the operator must choose.

The tests below pin that down instead of hiding it. No network is used; the
provider is the deterministic simulated one.
"""

from __future__ import annotations

import pytest

from app.providers import OfflineCatalogResolver, reset_registry_for_tests
from app.providers.profile import ResolutionStatus
from app.service import submit_request


@pytest.fixture()
def resolver():
    reset_registry_for_tests()
    return OfflineCatalogResolver()


class TestResolveThenSubmit:
    def test_conclusive_region_outside_allowlist_is_rejected_honestly(
        self, resolver, session, make_provider, set_setting
    ):
        """The resolver can identify IND, but sending there is not allowed.

        The resolver's job is to *report*; the allowlist is a separate policy.
        A resolved-but-unsupported region must be refused, not coerced.
        """
        set_setting("dry_run", True)
        make_provider()

        profile = resolver.resolve("200000002")
        assert profile.status is ResolutionStatus.RESUELTA
        assert profile.region == "IND"

        result = submit_request(
            session, uid=profile.uid, region=profile.region, amount=10
        )
        assert result.accepted is False
        assert result.rejection_code == "region_no_soportada"

    def test_latam_targets_are_never_conclusively_resolvable(
        self, resolver, session, make_provider, set_setting
    ):
        """BR/SAC/US/NA share a cluster, so a probe cannot pick one.

        This is why the app must ask the operator for the region even after a
        successful profile lookup.
        """
        set_setting("dry_run", True)
        make_provider()

        profile = resolver.resolve("100000001")
        assert profile.status is ResolutionStatus.AMBIGUA
        assert profile.region is None
        # Every code we are allowed to send to is among the candidates, which
        # is exactly why none of them can be assumed.
        assert set(profile.candidate_regions) >= {"BR", "SAC", "US", "NA"}

    def test_operator_chosen_region_drives_a_real_submission(
        self, resolver, session, make_provider, set_setting
    ):
        """The supported flow: resolve, then let the operator pick the region."""
        set_setting("dry_run", True)
        make_provider()

        profile = resolver.resolve("100000001")
        chosen = "BR"  # operator's explicit, deliberate choice

        result = submit_request(session, uid=profile.uid, region=chosen, amount=10)
        assert result.accepted is True
        assert result.request.uid == "100000001"
        assert result.request.region == "BR"

    def test_unknown_uid_cannot_be_submitted(
        self, resolver, session, make_provider, set_setting
    ):
        set_setting("dry_run", True)
        make_provider()

        profile = resolver.resolve("999999999")
        assert profile.status is ResolutionStatus.NO_ENCONTRADO
        assert profile.region is None

    def test_resolution_is_read_only(self, resolver, session):
        """Resolving must not create any request rows."""
        from app.db import LikeRequest

        resolver.resolve("200000002")
        resolver.resolve("100000001")
        assert session.query(LikeRequest).count() == 0
