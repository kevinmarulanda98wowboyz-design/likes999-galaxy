"""Reglas del pool: auto-like, par usado, cap diario y sospechosa."""

from __future__ import annotations

import base64
import json
import sqlite3

import httpx
import pytest

from app.wire import like_pool, provider_code
from app.wire.garena_link import GarenaSession
from app.providers.likesff import SendResult
from app.wire.like_pool import LikeOutcome, PoolSession


class FakeCreds:
    def __init__(self, uids: list[str]) -> None:
        self.uids = uids
        self.puts: list[tuple[str, str]] = []

    def list_active(self, provider: str):
        assert provider == "garena"
        return [(uid, _session(uid).to_store()) for uid in self.uids]

    def put(self, user_id, provider, value):
        self.puts.append((str(user_id), str(value)))


def _session(uid: str) -> GarenaSession:
    return GarenaSession(
        access_token="access",
        refresh_token="refresh",
        open_id="open",
        uid=uid,
        platform="3",
        jwt="jwt",
        server_url="https://client.us.freefiremobile.com",
        region="US",
        platform_type="3",
    )


def _sender(results: dict[str, LikeOutcome], calls: list[str]):
    def send(session: PoolSession, target: str, region: str) -> LikeOutcome:
        calls.append(session.uid)
        return results.get(session.uid, LikeOutcome(False, None, "sin_delta"))

    return send


def _row(path, sql: str, params=()):
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        return db.execute(sql, params).fetchone()


def test_pool_skips_self_and_marks_only_measured_likes(tmp_path):
    db = tmp_path / "pool.db"
    creds = FakeCreds(["111", "222", "333"])
    order = like_pool.enqueue_order("u1", "333", 2, path=db)
    calls: list[str] = []
    sender = _sender(
        {
            "111": LikeOutcome(True, 1),
            "222": LikeOutcome(True, 1),
            "333": LikeOutcome(True, 1),
        },
        calls,
    )
    stats = like_pool.run_pool(
        creds=creds, sender=sender, sleep=lambda _: None, pause=0, path=db
    )
    assert stats["entregados"] == 2
    assert calls == ["111", "222"]  # 333 es el objetivo y se salta
    row = _row(db, "SELECT * FROM like_orders WHERE id=?", (order,))
    assert (row["entregados"], row["estado"]) == (2, "completado")
    pairs = _row(db, "SELECT COUNT(*) AS n FROM like_pairs")
    assert pairs["n"] == 2


def test_pool_marks_suspicious_after_two_zeroes(tmp_path):
    db = tmp_path / "pool.db"
    creds = FakeCreds(["333"])
    like_pool.enqueue_order("u1", "999", 1, path=db)
    like_pool.enqueue_order("u1", "888", 1, path=db)
    calls: list[str] = []
    sender = _sender({"333": LikeOutcome(False, 0, "sin_delta")}, calls)
    like_pool.run_pool(
        creds=creds, sender=sender, sleep=lambda _: None, pause=0, path=db
    )
    assert calls == ["333", "333"]
    row = _row(db, "SELECT * FROM sender_daily WHERE uid='333'")
    assert (row["fallos"], row["sospechosa"]) == (2, 1)


def test_pool_respects_daily_cap(tmp_path, monkeypatch):
    monkeypatch.setenv("LIKES999_LIKE_DAILY_CAP", "1")
    db = tmp_path / "pool.db"
    creds = FakeCreds(["111"])
    like_pool.enqueue_order("u1", "999", 1, path=db)
    like_pool.enqueue_order("u1", "888", 1, path=db)
    calls: list[str] = []
    sender = _sender({"111": LikeOutcome(True, 1)}, calls)
    like_pool.run_pool(
        creds=creds, sender=sender, sleep=lambda _: None, pause=0, path=db
    )
    assert calls == ["111"]  # el segundo objetivo ya no cabe en el cap
    row = _row(db, "SELECT * FROM sender_daily WHERE uid='111'")
    assert row["objetivos"] == 1


def test_capacity_excludes_suspicious_senders(tmp_path, monkeypatch):
    monkeypatch.setenv("LIKES999_LIKE_DAILY_CAP", "20")
    db = tmp_path / "pool.db"
    creds = FakeCreds(["111", "222"])
    with like_pool._connect(db) as conn, conn:
        conn.execute(
            "INSERT INTO sender_daily(dia,uid,objetivos,fallos,sospechosa)"
            " VALUES(?,?,0,2,1)",
            ("2026-12-13", "111"),
        )
    stats = like_pool.capacity(creds, path=db, day="2026-12-13")
    assert stats["cuentas"] == 1
    assert stats["capacidad"] == 20
    assert stats["sospechosas"] == 1


def test_available_for_target_reports_used_pairs(tmp_path):
    db = tmp_path / "pool.db"
    creds = FakeCreds(["111", "222"])
    sender = _sender(
        {"111": LikeOutcome(True, 1), "222": LikeOutcome(True, 1)}, []
    )
    assert like_pool.available_for_target(creds, "999", path=db)["disponibles"] == 2
    like_pool.enqueue_order("u1", "999", 2, path=db)
    like_pool.run_pool(
        creds=creds, sender=sender, sleep=lambda _: None, pause=0, path=db
    )
    after = like_pool.available_for_target(creds, "999", path=db)
    assert after["disponibles"] == 0
    assert after["par_usado"] == 2


def test_available_for_target_skips_self_but_counts_others(tmp_path):
    db = tmp_path / "pool.db"
    creds = FakeCreds(["111", "222", "333", "444"])
    result = like_pool.available_for_target(creds, "111", path=db)
    assert result["disponibles"] == 3
    assert result["auto_like"] == 1


def test_self_uid_is_skipped_but_others_deliver(tmp_path):
    db = tmp_path / "pool.db"
    creds = FakeCreds(["8587184740", "222", "333", "444"])
    calls: list[str] = []
    sender = _sender(
        {
            "8587184740": LikeOutcome(True, 1),
            "222": LikeOutcome(True, 1),
            "333": LikeOutcome(True, 1),
            "444": LikeOutcome(True, 1),
        },
        calls,
    )
    like_pool.enqueue_order("u1", "8587184740", 4, path=db)
    result = like_pool.run_pool(
        creds=creds, sender=sender, sleep=lambda _: None, pause=0, path=db
    )
    assert result["entregados"] == 3
    assert "8587184740" not in calls


def test_duplicate_uid_is_counted_once(tmp_path):
    db = tmp_path / "pool.db"
    creds = FakeCreds(["111", "111", "222"])
    assert len(like_pool.load_sessions(creds)) == 2
    assert like_pool.capacity(creds, path=db)["cuentas"] == 2


def test_pool_charge_debits_and_refunds_the_unused_part(session):
    from app import credits
    from app.db import CreditLedger, User

    user = User(email="pool-credit@example.com", password_hash="x", credits_balance=100)
    session.add(user)
    session.commit()
    session.refresh(user)

    assert credits.charge_pool_order(session, user, cost=50, reference="pool:1") == 50
    session.refresh(user)
    assert user.credits_balance == 50
    charge = session.query(CreditLedger).filter_by(user_id=user.id, reason="pool_like").one()
    assert charge.amount == -50

    assert credits.refund_pool_order(user.id, amount=25, reference="pool:1") == 25
    session.expire_all()
    assert session.get(User, user.id).credits_balance == 75
    refund = session.query(CreditLedger).filter_by(
        user_id=user.id, reason="pool_like_refund"
    ).one()
    assert refund.amount == 25


def test_pool_refund_rounds_up_and_is_idempotent(session, tmp_path, monkeypatch):
    from app import credits
    from app.api_public_like import _settle_pool_order
    from app.db import CreditLedger, User

    pool_path = tmp_path / "pool.db"
    monkeypatch.setenv("LIKES999_LIKE_POOL_DB", str(pool_path))
    user = User(email="pool-round@example.com", password_hash="x", credits_balance=100)
    session.add(user)
    session.commit()
    session.refresh(user)

    assert credits.charge_pool_order(session, user, cost=50, reference="pool:1") == 50
    order_id = like_pool.enqueue_order(
        user.id, "999", 6, cost_credits=50, path=pool_path
    )
    with like_pool._connect(pool_path) as db, db:
        db.execute(
            "UPDATE like_orders SET entregados=5, estado='parcial' WHERE id=?",
            (order_id,),
        )

    order = like_pool.order_status(order_id, path=pool_path)
    _settle_pool_order(order)
    session.expire_all()
    assert session.get(User, user.id).credits_balance == 59  # 100 - 50 + ceil(50/6)
    refunds = (
        session.query(CreditLedger)
        .filter_by(user_id=user.id, reason="pool_like_refund")
        .all()
    )
    assert [row.amount for row in refunds] == [9]

    _settle_pool_order(like_pool.order_status(order_id, path=pool_path))
    session.expire_all()
    assert session.get(User, user.id).credits_balance == 59
    assert (
        session.query(CreditLedger)
        .filter_by(user_id=user.id, reason="pool_like_refund")
        .count()
        == 1
    )
    settled = like_pool.order_status(order_id, path=pool_path)
    assert settled["refunded_credits"] == 9
    assert like_pool.pending_refunds(path=pool_path) == []


def test_pool_charge_refuses_without_balance(session):
    from app import credits
    from app.db import User

    user = User(email="pool-broke@example.com", password_hash="x", credits_balance=10)
    session.add(user)
    session.commit()
    session.refresh(user)

    with pytest.raises(credits.CreditError) as exc:
        credits.charge_pool_order(session, user, cost=50, reference="pool:2")
    assert exc.value.code == "creditos_insuficientes"
    assert exc.value.status_code == 402
    session.expire_all()
    assert session.get(User, user.id).credits_balance == 10

def test_provider_bridge_completes_an_order_without_sessions(tmp_path, monkeypatch):
    db = tmp_path / "pool.db"
    order = like_pool.enqueue_order("u1", "999", 1, path=db)
    monkeypatch.setattr(like_pool, "load_sessions", lambda creds: [])
    monkeypatch.setattr(
        like_pool,
        "_provider_sender",
        lambda measure=None: lambda target, region: LikeOutcome(
            True, 5, "ok", before=10, after=15
        ),
    )
    monkeypatch.setattr(like_pool.provider_code, "clear_code", lambda: None)
    stats = like_pool.run_pool(creds=object(), sleep=lambda _: None, pause=0, path=db)
    assert stats["entregados"] == 1
    row = like_pool.order_status(order, user_id="u1", path=db)
    assert row is not None
    assert (row["entregados"], row["estado"], row["likes_before"], row["likes_after"]) == (
        1,
        "completado",
        10,
        15,
    )


def test_provider_code_rejects_a_payment_url(tmp_path, monkeypatch):
    monkeypatch.setenv("LIKES999_LIMITELIKE_CODE_FILE", str(tmp_path / "code"))
    with pytest.raises(ValueError):
        provider_code.set_code("https://api-recompensas-br.pagostore.com/pay?token=x")
    provider_code.set_code("ABC123")
    assert provider_code.get_code() == "ABC123"


def test_provider_ready_requires_a_code(monkeypatch):
    monkeypatch.setenv("LIKES999_AUTH_SOURCES", "limitelike")
    monkeypatch.setattr(like_pool.provider_code, "get_code", lambda: "")
    assert like_pool.provider_ready() is False
    monkeypatch.setattr(like_pool.provider_code, "get_code", lambda: "code")
    assert like_pool.provider_ready() is True


def test_rejected_provider_code_is_cleared(monkeypatch):
    cleared: list[int] = []
    monkeypatch.setattr(like_pool.provider_code, "get_code", lambda: "code")
    monkeypatch.setattr(like_pool.provider_code, "clear_code", lambda: cleared.append(1))

    class FakeProvider:
        def __init__(self, *args, **kwargs):
            pass

        async def send(self, *args, **kwargs):
            return SendResult("rejected", "codigo vencido")

    monkeypatch.setattr(like_pool, "LimiteLikeProvider", FakeProvider)
    outcome = like_pool._provider_sender()("123", "US")
    assert outcome.ok is False
    assert outcome.reason == "rejected"
    assert cleared == [1]


def test_order_status_records_measured_counters_and_is_scoped(tmp_path):
    db = tmp_path / "pool.db"
    creds = FakeCreds(["111"])
    order = like_pool.enqueue_order("u1", "999", 1, path=db)

    def sender(session, target, region):
        return LikeOutcome(True, 1, "ok", before=10, after=11)

    like_pool.run_pool(
        creds=creds, sender=sender, sleep=lambda _: None, pause=0, path=db
    )
    row = like_pool.order_status(order, user_id="u1", path=db)
    assert row is not None
    assert (row["likes_before"], row["likes_after"], row["entregados"]) == (10, 11, 1)
    assert like_pool.order_status(order, user_id="u2", path=db) is None



def _jwt_with_account_id(account_id: str) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"account_id": account_id}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    return f"header.{payload}.signature"


class JwtCreds:
    def __init__(self, session: GarenaSession) -> None:
        self.session = session

    def list_active(self, provider: str):
        assert provider == "garena"
        return [("u1", self.session.to_store())]

    def put(self, user_id, provider, value):
        raise AssertionError("no se esperaba guardar")


def test_self_like_uses_game_account_id_from_jwt(tmp_path):
    db = tmp_path / "pool.db"
    session = _session("external-social-id")
    session.jwt = _jwt_with_account_id("449151906")
    result = like_pool.available_for_target(JwtCreds(session), "449151906", path=db)
    assert result["auto_like"] == 1
    assert result["disponibles"] == 0


def test_pool_uses_provider_after_native_route_error(tmp_path, monkeypatch):
    db = tmp_path / "pool.db"
    creds = FakeCreds(["111", "222"])
    order = like_pool.enqueue_order("u1", "999", 3, path=db)

    def blocked(session, target, region):
        return LikeOutcome(False, None, "GarenaServerError")

    monkeypatch.setattr(
        like_pool,
        "_provider_sender",
        lambda measure=None: lambda target, region: LikeOutcome(
            True, 1, "ok", before=10, after=11
        ),
    )
    monkeypatch.setattr(like_pool.provider_code, "clear_code", lambda: None)
    stats = like_pool.run_pool(
        creds=creds, sender=blocked, sleep=lambda _: None, pause=0, path=db
    )
    assert stats["entregados"] == 1
    row = like_pool.order_status(order, user_id="u1", path=db)
    assert row is not None
    assert (row["entregados"], row["estado"]) == (1, "parcial")


def test_probe_like_route_reports_blocked(monkeypatch):
    session = _session("111")
    monkeypatch.setattr(
        like_pool, "load_sessions", lambda creds: [PoolSession(user_id="u1", garena=session)]
    )

    def blocked(self, access_token, region):
        raise like_pool.garena.GarenaServerError("like: HTTP 500")

    monkeypatch.setattr(like_pool.garena.GarenaClient, "probe_like", blocked)
    like_pool._probe_cache.clear()
    assert like_pool.probe_like_route(creds=object()) == (False, "http_5xx")


def test_probe_like_route_accepts_a_live_4xx(monkeypatch):
    session = _session("222")
    monkeypatch.setattr(
        like_pool, "load_sessions", lambda creds: [PoolSession(user_id="u1", garena=session)]
    )

    def alive(self, access_token, region):
        raise like_pool.garena.GarenaRejectedError("like: HTTP 405", status_code=405)

    monkeypatch.setattr(like_pool.garena.GarenaClient, "probe_like", alive)
    like_pool._probe_cache.clear()
    assert like_pool.probe_like_route(creds=object()) == (True, "ok")


def _probe_client(tmp_path, handler):
    path = tmp_path / "garena.yaml"
    path.write_text(
        """
endpoints:
  like:
    estado: capturado
    host: https://like.example.test
    method: POST
    path: /LikeProfile
    cuerpo: cifrado
    headers:
      Authorization: Bearer {access_token}
    response_fields: [transaction_id]
""",
        encoding="utf-8",
    )
    return like_pool.garena.GarenaClient(
        endpoints_path=path, transport=httpx.MockTransport(handler)
    )


def test_probe_like_falls_back_to_one_post_when_get_is_500(tmp_path):
    calls: list[str] = []

    def handler(request):
        calls.append(request.method)
        if request.method == "GET":
            return httpx.Response(500, content=b"\n")
        return httpx.Response(200)

    client = _probe_client(tmp_path, handler)
    assert client.probe_like("jwt", "US") == 200
    assert calls == ["GET", "POST"]


def test_probe_like_reports_5xx_when_the_fallback_post_also_fails(tmp_path):
    def handler(request):
        return httpx.Response(500, content=b"\n")

    client = _probe_client(tmp_path, handler)
    with pytest.raises(like_pool.garena.GarenaServerError):
        client.probe_like("jwt", "US")
