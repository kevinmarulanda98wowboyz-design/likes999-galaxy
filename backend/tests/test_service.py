"""End-to-end service tests: status semantics, dedup, limits, persistence."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db import AuditEvent, LikeRequest
from app.domain import RequestStatus
from app.service import submit_request


def _submit(session, **kwargs):
    kwargs.setdefault("uid", "123456789")
    kwargs.setdefault("region", "BR")
    kwargs.setdefault("amount", 50)
    return submit_request(session, **kwargs)


class TestStatusSemantics:
    """The central invariant: only measured evidence yields 'confirmado'."""

    def test_dry_run_never_confirms(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        make_provider()
        result = _submit(session)
        assert result.accepted is True
        assert result.request.status == RequestStatus.SIMULADO.value
        assert result.request.is_confirmed is False
        assert result.request.likes_before is None
        assert result.request.likes_after is None

    def test_accepted_with_measured_delta_is_confirmed(
        self, session, make_provider, set_setting
    ):
        set_setting("dry_run", False)
        make_provider()
        result = _submit(session, amount=30)
        req = result.request
        assert req.status == RequestStatus.CONFIRMADO.value
        assert req.is_confirmed is True
        assert req.likes_after > req.likes_before
        assert req.likes_added == 30

    def test_provider_says_success_but_no_change_is_not_confirmed(
        self, session, make_provider, set_setting
    ):
        set_setting("dry_run", False)
        make_provider(fail_mode="no_change")
        result = _submit(session)
        req = result.request
        assert req.provider_outcome == "aceptado"  # provider claimed success
        assert req.http_status == 200
        assert req.status == RequestStatus.NO_CONFIRMADO.value
        assert req.is_confirmed is False
        assert req.likes_added == 0

    def test_partial_delivery_reports_real_delta(
        self, session, make_provider, set_setting
    ):
        set_setting("dry_run", False)
        make_provider(delta_applied=7)
        result = _submit(session, amount=100)
        req = result.request
        assert req.status == RequestStatus.CONFIRMADO.value
        assert req.likes_added == 7  # not the requested 100
        assert req.requested_amount == 100

    def test_unreadable_counter_yields_no_confirmado(
        self, session, make_provider, set_setting
    ):
        set_setting("dry_run", False)
        make_provider(fail_mode="read_unavailable")
        result = _submit(session)
        req = result.request
        assert req.status == RequestStatus.NO_CONFIRMADO.value
        assert req.verification_outcome == "no_verificable"
        assert req.is_confirmed is False


class TestProviderFailures:
    def test_timeout_is_incierto_not_a_confirmed_failure(self, session, make_provider, set_setting):
        # A timeout may or may not have reached the provider: recording it as a
        # confirmed failure would overstate what we know.
        set_setting("dry_run", False)
        make_provider(fail_mode="timeout")
        result = _submit(session)
        assert result.request.status == RequestStatus.INCIERTO.value
        assert result.request.error_code == "timeout"
        assert result.request.is_confirmed is False

    def test_upstream_error_is_incierto_not_a_confirmed_failure(
        self, session, make_provider, set_setting
    ):
        # A 502 may have been produced after the side effect was applied.
        set_setting("dry_run", False)
        make_provider(fail_mode="error")
        result = _submit(session)
        assert result.request.status == RequestStatus.INCIERTO.value
        assert result.request.http_status == 502
        assert result.request.is_confirmed is False

    def test_quota_rejection_is_fallido(self, session, make_provider, set_setting):
        # A rejection is a confirmed failure: the provider refused outright, so
        # nothing was dispatched and the outcome is not uncertain.
        set_setting("dry_run", False)
        make_provider(fail_mode="reject")
        result = _submit(session)
        assert result.request.status == RequestStatus.FALLIDO.value
        assert result.request.http_status == 429


class TestValidationRejections:
    def test_bad_uid_is_rejected_without_touching_provider(
        self, session, make_provider, set_setting
    ):
        set_setting("dry_run", True)
        make_provider()
        result = submit_request(session, uid="abc", region="BR", amount=10)
        assert result.accepted is False
        assert result.rejection_code == "uid_invalido"

    def test_bad_region_is_rejected(self, session, make_provider, set_setting):
        make_provider()
        result = submit_request(session, uid="123456", region="ZZ", amount=10)
        assert result.accepted is False
        assert result.rejection_code == "region_no_soportada"


class TestDeduplication:
    def test_second_immediate_request_is_rejected_as_duplicate(
        self, session, make_provider, set_setting
    ):
        set_setting("dry_run", True)
        set_setting("dedup_cooldown_seconds", 900)
        make_provider()
        first = _submit(session)
        assert first.accepted is True
        second = _submit(session)
        assert second.accepted is False
        assert second.rejection_code == "duplicado_en_espera"

    def test_different_region_is_not_a_duplicate(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        make_provider()
        assert _submit(session, region="BR").accepted is True
        assert _submit(session, region="SAC").accepted is True

    def test_different_uid_is_not_a_duplicate(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        make_provider()
        assert _submit(session, uid="111111").accepted is True
        assert _submit(session, uid="222222").accepted is True

    def test_rejected_requests_do_not_count_toward_limits(
        self, session, make_provider, set_setting
    ):
        set_setting("dry_run", True)
        make_provider()
        # 5 invalid attempts must not consume the uid quota.
        for _ in range(5):
            submit_request(session, uid="bad", region="BR", amount=1)
        assert _submit(session).accepted is True


class TestLimits:
    def test_per_uid_daily_limit_enforced(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        set_setting("dedup_cooldown_seconds", 0)
        set_setting("max_requests_per_uid_per_day", 3)
        make_provider()
        outcomes = [_submit(session).accepted for _ in range(4)]
        assert outcomes == [True, True, True, False]
        last = _submit(session)
        assert last.rejection_code == "limite_uid"

    def test_global_hourly_limit_enforced(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        set_setting("dedup_cooldown_seconds", 0)
        set_setting("max_requests_global_per_hour", 2)
        set_setting("max_requests_per_uid_per_day", 100)
        make_provider()
        assert _submit(session, uid="100001").accepted is True
        assert _submit(session, uid="100002").accepted is True
        third = _submit(session, uid="100003")
        assert third.accepted is False
        assert third.rejection_code == "limite_global"


class TestPersistenceAndAudit:
    def test_request_survives_reload(self, session, make_provider, set_setting, temp_db):
        set_setting("dry_run", False)
        make_provider()
        result = _submit(session, amount=25)
        req_id = result.request.id

        # Simulate a fresh process reading the same database file.
        from app import db as db_module

        db_module.reset_engine(f"sqlite:///{temp_db}")
        fresh = db_module.SessionLocal()
        try:
            reloaded = fresh.get(LikeRequest, req_id)
            assert reloaded is not None
            assert reloaded.uid == "123456789"
            assert reloaded.status == RequestStatus.CONFIRMADO.value
            assert reloaded.likes_added == 25
        finally:
            fresh.close()

    def test_audit_trail_records_transitions(self, session, make_provider, set_setting):
        set_setting("dry_run", False)
        make_provider()
        result = _submit(session)
        events = (
            session.execute(
                select(AuditEvent)
                .where(AuditEvent.request_id == result.request.id)
                .order_by(AuditEvent.id)
            )
            .scalars()
            .all()
        )
        transitions = [e.to_status for e in events]
        assert transitions == ["solicitado", "enviado", "confirmado"]

    def test_no_credentials_stored_anywhere(self, session, make_provider, set_setting):
        set_setting("dry_run", True)
        make_provider()
        _submit(session)
        rows = session.execute(select(LikeRequest)).scalars().all()
        for row in rows:
            blob = " ".join(
                str(getattr(row, col)) for col in row.__table__.columns.keys()
            ).lower()
            for forbidden in ("password", "passwd", "secret", "bearer"):
                assert forbidden not in blob

    def test_provider_payload_is_redacted_before_storage(
        self, session, make_provider, set_setting
    ):
        set_setting("dry_run", False)

        class LeakyProvider(make_provider().__class__):
            key = "leaky"

            def request_likes(self, uid, region, amount, *, dry_run, operation_id=""):
                result = super().request_likes(uid, region, amount, dry_run=dry_run)
                result.raw_response["api_key"] = "super-secret-key"
                result.raw_response["password"] = "hunter2"
                return result

        from app import providers as providers_module

        leaky = LeakyProvider(base_latency_ms=0)
        providers_module.register(leaky)
        set_setting("active_provider", "leaky")

        result = _submit(session)
        assert "super-secret-key" not in result.request.response_excerpt
        assert "hunter2" not in result.request.response_excerpt
        assert "<redactado>" in result.request.response_excerpt
