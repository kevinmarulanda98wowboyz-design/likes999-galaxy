"""Tests for the future-integration seams and retention (Mission 4).

The seams are deliberately inert: an adapter must not be able to perform a real
side effect until someone explicitly authorizes it *and* records where that
authorization comes from. These tests pin that property down.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import main
from app import providers as providers_module
from app.integrations import (
    NotificationChannel,
    OutboundMessage,
    RecordingNotificationChannel,
    RecordingRewardProvider,
    RewardProvider,
)


@pytest.fixture()
def client(temp_db, set_setting):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    with TestClient(main.app) as c:
        yield c


class TestNotificationSeam:
    def test_default_channel_is_inert(self):
        """A fresh adapter must not claim to deliver anything."""
        assert NotificationChannel.performs_real_side_effects is False
        assert NotificationChannel.authorized is False

    def test_recording_channel_performs_no_side_effect(self):
        channel = RecordingNotificationChannel()
        assert channel.performs_real_side_effects is False
        assert channel.authorized is False

    def test_recording_channel_captures_messages(self):
        channel = RecordingNotificationChannel()
        msg = OutboundMessage(recipient="chat-1", body="Tu solicitud fue registrada.")
        assert channel.send(msg) is True
        assert channel.sent == [msg]


class TestRewardSeam:
    def test_default_provider_is_inert(self):
        assert RewardProvider.performs_real_side_effects is False
        assert RewardProvider.authorized is False

    def test_recording_provider_records_grants(self):
        provider = RecordingRewardProvider()
        assert provider.grant(participant_ref="p1", amount=10, reason="test") is True
        assert provider.granted == [("p1", 10, "test")]


class TestPublicRetention:
    def _withdrawn(self, session, client, uid="100000001"):
        r = client.post(
            "/portal/solicitud",
            data={"uid": uid, "region": "US", "consent": "true"},
        )
        marker = 'class="mono">'
        start = r.text.index(marker) + len(marker)
        end = r.text.index("</div>", start)
        token = r.text[start:end].strip()
        client.post("/portal/retirar", data={"token": token})
        return token

    def test_withdrawn_rows_are_purged_after_the_window(self, client, session, set_setting):
        from app import public_portal

        self._withdrawn(session, client)
        # Nothing to purge inside the window.
        assert public_portal.purge_expired(session, retention_days=30) == 0
        # Move the clock far forward and purge again.
        future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)
        assert public_portal.purge_expired(session, retention_days=30, now=future) == 1

    def test_retention_zero_disables_purging(self, client, session):
        from app import public_portal

        self._withdrawn(session, client)
        future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3650)
        assert public_portal.purge_expired(session, retention_days=0, now=future) == 0

    def test_active_rows_are_purged_once_past_the_window(self, client, session):
        """Mission 13: an active (never-withdrawn) submission must not live forever.

        Inside the window it is kept; past it, the retention purge removes it.
        """
        from app import public_portal

        client.post(
            "/portal/solicitud",
            data={"uid": "100000001", "region": "US", "consent": "true"},
        )
        # Inside the window: nothing is purged.
        assert public_portal.purge_expired(session, retention_days=30) == 0
        # Past the window: the active row is removed too.
        future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)
        assert public_portal.purge_expired(session, retention_days=30, now=future) == 1

    def test_token_is_not_stored_in_plaintext(self, client, session):
        """The database must hold only the hash of the token."""
        from app.db import PublicSubmission
        from sqlalchemy import select

        r = client.post(
            "/portal/solicitud",
            data={"uid": "100000001", "region": "US", "consent": "true"},
        )
        marker = 'class="mono">'
        start = r.text.index(marker) + len(marker)
        end = r.text.index("</div>", start)
        token = r.text[start:end].strip()

        rows = session.execute(select(PublicSubmission)).scalars().all()
        assert len(rows) == 1
        stored = rows[0].token_hash
        assert stored != token
        assert len(stored) == 64  # sha256 hex
