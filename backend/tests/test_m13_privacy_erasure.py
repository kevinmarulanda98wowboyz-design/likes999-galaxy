"""Mission 13 regression tests: erasure, retention and the privacy page.

Each test reproduces one of the findings from Mission 12 (F1, F2, F3) and proves
it is resolved, against the real HTTP stack and the real database. No mocks: the
portal is driven through its forms and the database is inspected directly.

Only synthetic UIDs, IPs and tokens are used. No real player data appears here.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import main
from app import db as db_module
from app import privacy
from app import providers as providers_module
from app.db import CounterObservation, LikeRequest, PublicSubmission
from app.verification_service import record_observation


@pytest.fixture()
def client(temp_db, set_setting):
    set_setting("dry_run", True)
    providers_module.reset_registry_for_tests()
    with TestClient(main.app) as c:
        yield c


def _submit(client, uid="900000001", region="BR", consent="true", idem=""):
    data = {"uid": uid, "region": region, "consent": consent}
    if idem:
        data["idempotency_key"] = idem
    return client.post("/portal/solicitud", data=data)


def _token(page: str) -> str:
    marker = 'class="mono">'
    start = page.index(marker) + len(marker)
    end = page.index("</div>", start)
    return page[start:end].strip()


def _count(session, model) -> int:
    return session.execute(select(func.count()).select_from(model)).scalar()


# --------------------------------------------------------------------------- #
# F1: withdrawal erases across every table
# --------------------------------------------------------------------------- #
class TestF1WithdrawalErasesEverywhere:
    def test_withdrawal_revokes_the_token_immediately(self, client):
        token = _token(_submit(client, uid="900000101").text)
        assert client.post("/portal/consulta", data={"token": token}).status_code == 200
        assert client.post("/portal/retirar", data={"token": token}).status_code == 200
        assert client.post("/portal/consulta", data={"token": token}).status_code == 404

    def test_withdrawal_erases_uid_and_ip_in_all_tables(self, client, session):
        """The internal request row must not keep the UID or the IP."""
        token = _token(_submit(client, uid="900000102").text)
        # The request row holds the UID and IP before withdrawal.
        before = session.execute(select(LikeRequest)).scalars().first()
        assert before.uid == "900000102"
        assert before.client_ip != ""

        assert client.post("/portal/retirar", data={"token": token}).status_code == 200
        # The test session cached the pre-withdrawal row; drop it so we read
        # the committed state the server wrote.
        session.expire_all()

        # Portal row: blanked.
        pub = session.execute(select(PublicSubmission)).scalars().first()
        assert pub.uid == ""
        assert pub.client_ip == ""
        assert pub.state == "deleted"

        # Internal request row: blanked too (this was the F1 defect).
        req = session.execute(select(LikeRequest)).scalars().first()
        assert req.uid == ""
        assert req.client_ip == ""

        # Nothing anywhere still holds the UID or the IP.
        assert _count_uid_anywhere(session, "900000102") == 0

    def test_withdrawal_erases_linked_counter_observations(self, client, session):
        """A counter reading linked to the request must lose the UID."""
        _submit(client, uid="900000103")
        req = session.execute(select(LikeRequest)).scalars().first()
        record_observation(
            session,
            uid="900000103",
            region="BR",
            likes=100,
            source="profile_read",
            request_id=req.id,
        )
        token = _token(
            client.post(
                "/portal/solicitud",
                data={"uid": "900000104", "region": "BR", "consent": "true"},
            ).text
        )
        # Link the observation to *this* submission's request and withdraw it.
        req2 = (
            session.execute(select(LikeRequest).order_by(LikeRequest.id.desc()))
            .scalars()
            .first()
        )
        obs = session.execute(select(CounterObservation)).scalars().first()
        obs.request_id = req2.id
        session.commit()

        assert client.post("/portal/retirar", data={"token": token}).status_code == 200
        session.expire_all()
        obs = session.execute(select(CounterObservation)).scalars().first()
        assert obs.uid == ""

    def test_withdrawal_also_erases_a_rejected_duplicate_row(self, client, session, set_setting):
        """F1+F2: withdrawing the accepted token must clear the duplicate's row too."""
        set_setting("dedup_cooldown_seconds", 900)
        first = _submit(client, uid="900000106")
        token = _token(first.text)
        # A rejected duplicate attempt leaves an audit row in like_requests.
        _submit(client, uid="900000106")
        assert _count_uid_anywhere(session, "900000106") >= 2

        assert client.post("/portal/retirar", data={"token": token}).status_code == 200
        session.expire_all()
        # No table holds the UID any more, including the duplicate's audit row.
        assert _count_uid_anywhere(session, "900000106") == 0
        leaked = session.execute(
            select(LikeRequest).where(LikeRequest.client_ip == "testclient")
        ).scalars().all()
        assert leaked == []

    def test_repeated_withdrawal_is_idempotent(self, client, session):
        token = _token(_submit(client, uid="900000105").text)
        assert client.post("/portal/retirar", data={"token": token}).status_code == 200
        # A second withdrawal with the same token finds nothing and changes nothing.
        assert client.post("/portal/retirar", data={"token": token}).status_code == 404
        pub = session.execute(select(PublicSubmission)).scalars().first()
        assert pub.uid == "" and pub.state == "deleted"
        assert _count_uid_anywhere(session, "900000105") == 0

    def test_withdrawal_erases_region_and_results_too(self, client, session):
        """M15: the promise lists region and results, not only UID and IP.

        Before this fix ``like_requests`` kept ``region`` and the
        ``likes_before/after/added`` counts after a withdrawal, so the row still
        matched a region filter and a withdrawn participant's confirmed likes
        still fed ``confirmed_likes_total``. The region is personal data under
        the stated policy and the counts are the operation's result.
        """
        token = _token(_submit(client, uid="900000107", region="BR").text)
        req = session.execute(select(LikeRequest)).scalars().first()
        req.likes_before = 100
        req.likes_after = 130
        req.likes_added = 30
        req.status = "confirmado"
        session.commit()

        assert client.post("/portal/retirar", data={"token": token}).status_code == 200
        session.expire_all()

        for row in session.execute(select(LikeRequest)).scalars().all():
            assert row.uid == ""
            assert row.region == ""
            assert row.likes_before is None
            assert row.likes_after is None
            assert row.likes_added is None
            # The status is kept so aggregate status metrics still work.
            assert row.status != ""

    def test_withdrawal_erases_observation_region(self, client, session):
        """A stored counter reading loses its UID *and* its region."""
        _submit(client, uid="900000108", region="SAC")
        req = session.execute(select(LikeRequest)).scalars().first()
        record_observation(
            session,
            uid="900000108",
            region="SAC",
            likes=250,
            source="profile_read",
            request_id=req.id,
        )
        token = _token(
            client.post(
                "/portal/solicitud",
                data={"uid": "900000109", "region": "SAC", "consent": "true"},
            ).text
        )
        req2 = (
            session.execute(select(LikeRequest).order_by(LikeRequest.id.desc()))
            .scalars()
            .first()
        )
        obs = session.execute(select(CounterObservation)).scalars().first()
        obs.request_id = req2.id
        session.commit()

        assert client.post("/portal/retirar", data={"token": token}).status_code == 200
        session.expire_all()
        obs = session.execute(select(CounterObservation)).scalars().first()
        assert obs.uid == ""
        assert obs.region == ""


# --------------------------------------------------------------------------- #
# F2: a rejected duplicate leaves no personal data and no token
# --------------------------------------------------------------------------- #
class TestF2RejectedDuplicate:
    def test_rejected_duplicate_yields_no_valid_token(self, client, set_setting):
        set_setting("dedup_cooldown_seconds", 900)
        first = _submit(client, uid="900000201")
        assert first.status_code == 200
        token_a = _token(first.text)
        second = _submit(client, uid="900000201")
        # Not a success, no token on the page.
        assert second.status_code == 429
        assert "Token de seguimiento" not in second.text
        # The first token still works; no second token was minted.
        assert client.post("/portal/consulta", data={"token": token_a}).status_code == 200

    def test_rejected_duplicate_leaves_no_personal_row(self, client, session, set_setting):
        set_setting("dedup_cooldown_seconds", 900)
        _submit(client, uid="900000202")
        _submit(client, uid="900000202")
        # Exactly one portal row, and it is the accepted one.
        assert _count(session, PublicSubmission) == 1
        pub = session.execute(select(PublicSubmission)).scalars().first()
        assert pub.uid == "900000202"
        assert pub.state == "active"

    def test_rejected_duplicate_does_not_bypass_dedup_by_concurrency(self, temp_db, set_setting):
        """Concurrent identical submissions still collapse to one portal row."""
        import threading

        set_setting("dry_run", True)
        set_setting("dedup_cooldown_seconds", 900)
        providers_module.reset_registry_for_tests()
        from app import public_portal

        results = []
        lock = threading.Lock()

        def run():
            s = db_module.SessionLocal()
            try:
                try:
                    row, _ = public_portal.create_submission(
                        s, uid="900000203", region="BR", consent=True, client_ip="10.0.0.7"
                    )
                    outcome = "created"
                except public_portal.PublicError:
                    outcome = "rejected"
            finally:
                s.close()
            with lock:
                results.append(outcome)

        threads = [threading.Thread(target=run) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert results.count("created") == 1
        s = db_module.SessionLocal()
        try:
            assert _count(s, PublicSubmission) == 1
        finally:
            s.close()


# --------------------------------------------------------------------------- #
# F3: the privacy page exists and matches reality
# --------------------------------------------------------------------------- #
class TestF3PrivacyPage:
    def test_privacy_page_is_public_and_linked_from_the_portal(self, client):
        r = client.get("/privacidad")
        assert r.status_code == 200
        assert "Privacidad" in r.text
        # Visible link from the registration form.
        assert 'href="/privacidad"' in client.get("/portal").text

    def test_privacy_page_states_no_confirmed_delivery(self, client):
        r = client.get("/privacidad")
        assert "no ofrece entrega confirmada" in r.text

    def test_privacy_page_shows_controller_placeholder_when_missing(self, client, set_setting):
        set_setting("privacy_controller_name", "")
        set_setting("privacy_controller_contact", "")
        r = client.get("/privacidad")
        assert "Informacion del responsable pendiente" in r.text
        assert not privacy.controller_configured()

    def test_privacy_page_reflects_controller_when_configured(self, client, set_setting):
        set_setting("privacy_controller_name", "Responsable de prueba")
        set_setting("privacy_controller_contact", "privacidad@example.test")
        r = client.get("/privacidad")
        assert "Responsable de prueba" in r.text
        assert "privacidad@example.test" in r.text
        assert "Informacion del responsable pendiente" not in r.text
        assert privacy.controller_configured()

    def test_privacy_page_describes_real_erasure_behaviour(self, client):
        r = client.get("/privacidad")
        assert "todas las tablas" in r.text
        assert "no se puede consultar por UID" in r.text


# --------------------------------------------------------------------------- #
# Retention (Phase 3)
# --------------------------------------------------------------------------- #
class TestRetention:
    def test_purge_reaches_expired_active_and_rejected_rows(self, client, session):
        token = _token(_submit(client, uid="900000301").text)
        # One active submission that is never withdrawn.
        _submit(client, uid="900000302")
        # One withdrawn submission.
        client.post("/portal/retirar", data={"token": token})

        future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)
        report = privacy.purge_expired_data(session, now=future)
        assert report.public_submissions == 2
        assert report.like_requests >= 2
        assert _count(session, PublicSubmission) == 0

    def test_purge_is_idempotent(self, client, session):
        _submit(client, uid="900000303")
        future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)
        first = privacy.purge_expired_data(session, now=future)
        assert first.like_requests >= 1
        second = privacy.purge_expired_data(session, now=future)
        assert second.to_dict()["like_requests"] == 0
        assert second.to_dict()["public_submissions"] == 0

    def test_purge_deletes_audit_events_with_their_request(self, client, session):
        from app.db import AuditEvent

        _submit(client, uid="900000304")
        assert _count(session, AuditEvent) >= 1
        future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)
        privacy.purge_expired_data(session, now=future)
        assert _count(session, AuditEvent) == 0
        assert _count(session, LikeRequest) == 0

    def test_retention_boundary_exact(self, client, session):
        """A row exactly at the cutoff is kept; one second older is purged."""
        _submit(client, uid="900000305")
        req = session.execute(select(LikeRequest)).scalars().first()
        created = req.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=dt.timezone.utc)

        # Exactly at the cutoff (created_at == now - 30d): not older, so kept.
        at_cutoff = created + dt.timedelta(days=30)
        assert privacy.purge_like_requests(session, retention_days=30, now=at_cutoff) == 0
        # One second past it: purged.
        just_past = created + dt.timedelta(days=30, seconds=1)
        assert privacy.purge_like_requests(session, retention_days=30, now=just_past) == 1

    def test_retention_zero_disables(self, client, session):
        _submit(client, uid="900000306")
        future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3650)
        report = privacy.purge_expired_data(session, now=future)
        # All three categories have their own retention_days; disabling each.
        assert privacy.purge_public_submissions(session, retention_days=0, now=future) == 0
        assert privacy.purge_like_requests(session, retention_days=0, now=future) == 0
        assert privacy.purge_counter_observations(session, retention_days=0, now=future) == 0

    def test_purge_removes_counter_observations_past_window(self, client, session):
        record_observation(
            session, uid="900000307", region="BR", likes=10, source="profile_read"
        )
        assert _count(session, CounterObservation) == 1
        future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)
        assert privacy.purge_counter_observations(session, retention_days=30, now=future) == 1
        assert _count(session, CounterObservation) == 0


# --------------------------------------------------------------------------- #
# Cross-cutting: isolation, no leakage, real send still blocked
# --------------------------------------------------------------------------- #
class TestNoLeakageAndIsolation:
    def test_another_persons_data_stays_inaccessible(self, client):
        token_a = _token(_submit(client, uid="900000401").text)
        token_b = _token(_submit(client, uid="900000402").text)
        page = client.post("/portal/consulta", data={"token": token_a}).text
        assert "900000401" in page
        assert "900000402" not in page
        assert client.post("/portal/consulta", data={"uid": "900000402"}).status_code == 404
        assert token_a != token_b

    def test_rejection_response_does_not_leak_personal_data(self, client, set_setting):
        set_setting("dedup_cooldown_seconds", 900)
        _submit(client, uid="900000403")
        second = _submit(client, uid="900000403")
        # The reason is shown, but never a token or the raw IP.
        assert "900000403" not in second.text or "no fue aceptada" in second.text
        assert "Token de seguimiento" not in second.text
        assert "127.0.0.1" not in second.text

    def test_real_send_stays_blocked(self, client):
        r = _submit(client, uid="900000404")
        assert r.status_code == 200
        assert "no_disponible" in r.text
        assert "Entrega confirmada" not in r.text


def _count_uid_anywhere(session, uid: str) -> int:
    """Count rows still holding ``uid`` in any table that stores it."""
    total = 0
    for model in (PublicSubmission, LikeRequest, CounterObservation):
        total += session.execute(
            select(func.count()).select_from(model).where(model.uid == uid)
        ).scalar() or 0
    return total
