"""T-05 — reclamo, ciclo de vida y worker del pool de guests."""

from __future__ import annotations

import base64
import datetime as dt

import pytest

from app.guests import crypto, store, worker
from app.guests.garena import EndpointPending, GarenaAuthError, GarenaTransportError

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    yield path, conn
    conn.close()


def _add(
    conn,
    uid,
    *,
    state="libre",
    region="BR",
    cooldown="",
    last_used="2026-03-01T10:00:00+00:00",
    caduca="2026-03-02T00:00:00+00:00",
    password=None,
):
    access, version = crypto.encrypt(f"ACCESS-{uid}")
    refresh, _ = crypto.encrypt(f"REFRESH-{uid}", version=version)
    guest_password, _ = crypto.encrypt(password or f"PASS-{uid}", version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid=uid,
            region=region,
            access_token_cifrado=access,
            refresh_token_cifrado=refresh,
            key_version=version,
            creado_en="2026-02-01T00:00:00+00:00",
            state=state,
            cooldown_until=cooldown,
            last_used_at=last_used,
            caduca_en=caduca,
            guest_password=guest_password,
        ),
    )


class _Endpoint:
    response_fields = ("transaction_id",)


class FakeClient:
    def __init__(self, *, refresh_ok=True, send_error=None, txn="txn-1"):
        self.refresh_ok = refresh_ok
        self.send_error = send_error
        self.txn = txn
        self.refresh_calls = 0
        self.refresh_password_calls = 0
        self.send_calls = 0
        self.last_endpoint = _Endpoint()

    def refresh(self, token):
        self.refresh_calls += 1
        if not self.refresh_ok:
            raise GarenaAuthError("refresh 401")
        return True

    def refresh_with_password(self, uid, password):
        self.refresh_password_calls += 1
        if not self.refresh_ok:
            raise GarenaAuthError("refresh 401")
        return type("R", (), {"data": {"access_token": "NEW-ACCESS"}})()

    def send_like(self, access_token, target_uid, region):
        self.send_calls += 1
        if self.send_error is not None:
            raise self.send_error
        return type("R", (), {"field": staticmethod(lambda name: self.txn)})()


class TestClaim:
    def test_reclama_un_libre(self, db):
        _, conn = db
        _add(conn, "100")
        assert store.claim(conn, "999", now=NOW) == "100"
        assert store.state_of(conn, "100") == "ocupada"

    def test_no_reclama_durmiendo_ni_quemada(self, db):
        _, conn = db
        _add(conn, "100", state="durmiendo")
        _add(conn, "200", state="quemada")
        assert store.claim(conn, "999", now=NOW) is None

    def test_no_reclama_con_cooldown_futuro(self, db):
        _, conn = db
        _add(conn, "100", cooldown="2026-03-01T18:00:00+00:00")
        assert store.claim(conn, "999", now=NOW) is None

    def test_no_reclama_si_ya_likeo_ese_target(self, db):
        _, conn = db
        _add(conn, "100")
        store.mark_success(conn, "100", "999", "order-1", now=NOW)
        conn.execute(
            "UPDATE guest SET cooldown_until='' WHERE uid='100'"
        )  # cooldown vencido a mano
        assert store.claim(conn, "999", now=NOW + dt.timedelta(hours=24)) is None
        # ...pero si sirve para otro target
        assert store.claim(conn, "888", now=NOW + dt.timedelta(hours=24)) == "100"

    def test_dos_pedidos_no_reciben_el_mismo_guest(self, db):
        _, conn = db
        _add(conn, "100")
        first = store.claim(conn, "111", now=NOW)
        second = store.claim(conn, "222", now=NOW)
        assert first == "100"
        assert second is None


class TestSuccess:
    def test_exito_registra_like_y_cooldown(self, db):
        path, conn = db
        _add(conn, "100")
        out = worker.GuestPoolWorker(client=FakeClient(), db_path=path).dispatch(
            order_id="order-1", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "enviado"
        assert out.transaction_id == "txn-1"
        row = conn.execute("SELECT * FROM like_sent").fetchone()
        assert (row["guest_uid"], row["target_uid"], row["order_id"]) == ("100", "999", "order-1")
        guest = conn.execute("SELECT * FROM guest WHERE uid='100'").fetchone()
        assert guest["state"] == "libre"
        assert guest["cooldown_until"] == (NOW + dt.timedelta(hours=6)).isoformat()

    def test_sin_transaction_id_declarado_devuelve_none(self, db):
        path, _ = db
        _add(db[1], "100")

        class NoTxn:
            response_fields = ("ok",)

        client = FakeClient()
        client.last_endpoint = NoTxn()
        out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "enviado"
        assert out.transaction_id is None


class TestFailures:
    def test_sin_guests_el_pedido_no_se_confirma(self, db):
        path, _ = db
        out = worker.GuestPoolWorker(client=FakeClient(), db_path=path).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "sin_guests"
        assert out.accepted is False

    def test_sin_base_es_sin_guests(self, tmp_path):
        out = worker.GuestPoolWorker(
            client=FakeClient(), db_path=tmp_path / "no-existe.db"
        ).dispatch(order_id="o", target_uid="999", region="BR", now=NOW)
        assert out.status == "sin_guests"

    def test_401_quema_el_guest_y_prueba_otro(self, db):
        path, conn = db
        _add(conn, "100")
        _add(conn, "200")
        client = FakeClient(send_error=GarenaAuthError("401"))
        out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "fallido"
        assert client.send_calls == 2
        assert store.state_of(conn, "100") == "quemada"
        assert store.state_of(conn, "200") == "quemada"

    def test_timeout_es_pendiente_y_no_reintenta_en_el_pedido(self, db):
        path, conn = db
        _add(conn, "100")
        _add(conn, "200")
        client = FakeClient(send_error=GarenaTransportError("timeout"))
        out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "pendiente"
        assert out.uncertain is False
        assert client.send_calls == 1
        # El contrato actual libera la reserva en fallo de transporte.
        row = conn.execute("SELECT state FROM like_sent").fetchone()
        assert row is None

    def test_endpoint_pendiente_no_despacha(self, db):
        path, conn = db
        _add(conn, "100")
        client = FakeClient(send_error=EndpointPending("like", ["estado:capturado"]))
        out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "pendiente"
        assert store.state_of(conn, "100") == "libre"

    def test_refresh_pendiente_no_quema_el_guest(self, db):
        path, conn = db
        _add(conn, "100")
        client = FakeClient()
        client.refresh_with_password = lambda uid, password: (_ for _ in ()).throw(
            EndpointPending("refresh", ["estado:capturado"])
        )
        out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "pendiente"
        assert store.state_of(conn, "100") == "libre"
        assert client.send_calls == 0

    def test_refresh_fallido_quema_con_dos_reintentos(self, db):
        path, conn = db
        _add(conn, "100", caduca="2026-03-01T11:00:00+00:00")
        client = FakeClient(refresh_ok=False)
        out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "fallido"
        assert client.refresh_password_calls == 1
        assert client.send_calls == 0
        assert store.state_of(conn, "100") == "quemada"

    def test_uid_no_numerico_se_rechaza_antes(self, db):
        path, _ = db
        client = FakeClient()
        out = worker.GuestPoolWorker(client=client, db_path=path).dispatch(
            order_id="o", target_uid="abc", region="BR", now=NOW
        )
        assert out.status == "fallido"
        assert out.detail == "uid_no_numerico"
        assert client.send_calls == 0


class TestLifecycle:
    def test_refresh_idle_refresca_o_quema(self, db):
        _, conn = db
        _add(conn, "100", last_used="2026-02-20T00:00:00+00:00")  # > 72 h
        _add(conn, "200", last_used="2026-02-20T00:00:00+00:00")

        def refresh(uid, token):
            return uid == "100"

        counts = store.refresh_idle(conn, now=NOW, refresh=refresh)
        assert counts == {"revisados": 2, "refrescados": 1, "quemados": 1}
        assert store.state_of(conn, "100") == "libre"
        assert store.state_of(conn, "200") == "quemada"

    def test_purga_quemadas_de_mas_de_7_dias(self, db):
        _, conn = db
        _add(conn, "100", state="quemada", last_used="2026-02-01T00:00:00+00:00")
        _add(conn, "200", state="quemada", last_used="2026-02-28T00:00:00+00:00")
        assert store.purge_burned(conn, now=NOW) == 1
        assert store.state_of(conn, "100") is None
        assert store.state_of(conn, "200") == "quemada"

    def test_pool_health_cuenta_vivas_y_techo(self, db):
        from app.guests import pool

        path, conn = db
        _add(conn, "100")
        _add(conn, "200", state="durmiendo")
        _add(conn, "300", state="quemada", last_used=NOW.isoformat())
        health = pool.pool_health(now=NOW, path=path)
        assert health.vivas == 2
        # T-13: solo lo reclamable ahora cuenta; ``durmiendo`` no.
        assert health.techo_real == 1
        assert health.no_reclamables == 1
        assert health.techo_dia == 4
        assert health.quemadas_7d == 1
