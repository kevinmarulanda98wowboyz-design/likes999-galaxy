"""T-37 — pausa configurable y presupuesto de tiempo por pedido.

El reloj es inyectable: ninguna prueba duerme de verdad.
"""

from __future__ import annotations

import base64
import datetime as dt

import pytest

from app.guests import adapter, crypto, store, worker

KEY = base64.b64encode(b"k" * 32).decode()
TARGET = "7340922937"


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(0.0, float(seconds))

    def spend(self, seconds: float) -> None:
        self.now += max(0.0, float(seconds))


class _Response:
    def __init__(self) -> None:
        self.data = {"transaction_id": "tx"}
        self.status_code = 200


class StubClient:
    def __init__(self, clock: FakeClock, cost: float = 0.0) -> None:
        self.clock = clock
        self.cost = cost

    def send_like(self, token, target, region):  # noqa: ARG002
        self.clock.spend(self.cost)
        return _Response()

    def refresh(self, token):  # pragma: no cover - los guests no caducan
        raise AssertionError("no se esperaba refresco")


def _pool(tmp_path, count: int):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    access, version = crypto.encrypt("ACCESS")
    refresh, _ = crypto.encrypt("REFRESH", version=version)
    for index in range(count):
        store.insert_guest(
            conn,
            store.GuestRow(
                uid=f"g{index:04d}",
                region="BR",
                access_token_cifrado=access,
                refresh_token_cifrado=refresh,
                key_version=version,
                creado_en="2026-01-01T00:00:00+00:00",
                caduca_en="2030-01-01T00:00:00+00:00",
                state="libre",
                cooldown_until="",
                last_used_at="",
            ),
        )
    conn.commit()
    conn.close()
    return path


def _worker(db, clock, *, pause=0.8, budget=45.0, cost=0.0):
    return worker.GuestPoolWorker(
        client=StubClient(clock, cost=cost),
        db_path=db,
        pause_seconds=pause,
        budget_seconds=budget,
        sleep=clock.sleep,
        clock=clock,
    )


def _counts(db):
    conn = store.connect(db, create=False)
    try:
        sent = conn.execute("SELECT COUNT(*) FROM like_sent").fetchone()[0]
        ocupadas = conn.execute(
            "SELECT COUNT(*) FROM guest WHERE state='ocupada'"
        ).fetchone()[0]
        return int(sent), int(ocupadas)
    finally:
        conn.close()


def test_the_pause_comes_from_the_environment_and_falls_back(monkeypatch):
    monkeypatch.delenv("GUESTS_PAUSE_BETWEEN_SENDS", raising=False)
    assert worker.pause_between_sends() == 0.8
    monkeypatch.setenv("GUESTS_PAUSE_BETWEEN_SENDS", "1.5")
    assert worker.pause_between_sends() == 1.5
    monkeypatch.setenv("GUESTS_PAUSE_BETWEEN_SENDS", "5s")
    assert worker.pause_between_sends() == 0.8


def test_the_budget_comes_from_the_environment_and_falls_back(monkeypatch):
    monkeypatch.delenv("GUESTS_ORDER_BUDGET_SECONDS", raising=False)
    assert worker.order_budget_seconds() == 45.0
    monkeypatch.setenv("GUESTS_ORDER_BUDGET_SECONDS", "12")
    assert worker.order_budget_seconds() == 12.0
    monkeypatch.setenv("GUESTS_ORDER_BUDGET_SECONDS", "pronto")
    assert worker.order_budget_seconds() == 45.0


def test_an_order_of_25_fits_in_45_seconds(tmp_path):
    db = _pool(tmp_path, 30)
    clock = FakeClock()
    outcome = _worker(db, clock, cost=0.4).dispatch_many(
        order_id="o25", target_uid=TARGET, region="BR", amount=25
    )
    assert outcome.status == "aceptado"
    assert outcome.entregados == 25
    assert clock.now <= 45.0


def test_an_order_of_40_does_not_fit_and_returns_parcial(tmp_path):
    db = _pool(tmp_path, 45)
    clock = FakeClock()
    outcome = _worker(db, clock, cost=0.4).dispatch_many(
        order_id="o40", target_uid=TARGET, region="BR", amount=40
    )
    assert outcome.status == "parcial"
    assert outcome.detail == "presupuesto_agotado"
    assert 0 < outcome.entregados < 40
    assert clock.now >= 44.0  # se para antes de pasarse


def test_a_partial_order_leaves_no_reservation_and_no_busy_guest(tmp_path):
    db = _pool(tmp_path, 45)
    clock = FakeClock()
    outcome = _worker(db, clock, cost=0.4).dispatch_many(
        order_id="o40b", target_uid=TARGET, region="BR", amount=40
    )
    sent, ocupadas = _counts(db)
    assert sent == outcome.entregados
    assert ocupadas == 0


def test_without_a_budget_the_order_runs_to_the_end(tmp_path):
    db = _pool(tmp_path, 30)
    clock = FakeClock()
    outcome = _worker(db, clock, budget=0.0, cost=0.4).dispatch_many(
        order_id="o25b", target_uid=TARGET, region="BR", amount=25
    )
    assert outcome.status == "aceptado"
    assert outcome.entregados == 25


def test_the_budget_stops_before_starting_the_next_send(tmp_path):
    db = _pool(tmp_path, 10)
    clock = FakeClock()
    outcome = _worker(db, clock, pause=0.8, budget=1.0, cost=0.5).dispatch_many(
        order_id="tiny", target_uid=TARGET, region="BR", amount=10
    )
    assert outcome.status == "parcial"
    assert outcome.detail == "presupuesto_agotado"
    assert outcome.entregados == 1
    sent, ocupadas = _counts(db)
    assert (sent, ocupadas) == (1, 0)


def test_the_per_order_ceiling_still_applies(monkeypatch, tmp_path):
    monkeypatch.setenv("GUESTS_MAX_LIKES_PER_ORDER", "30")
    assert adapter.max_likes_per_order() == 30
    guard = adapter.GuestPoolAdapter(client=StubClient(FakeClock()), db_path=tmp_path / "g.db")
    result = guard.dispatch(order_id="big", uid=TARGET, region="BR", amount=31)
    assert result.status == "rechazado"
    assert result.detail == "amount_excede_max:30"
