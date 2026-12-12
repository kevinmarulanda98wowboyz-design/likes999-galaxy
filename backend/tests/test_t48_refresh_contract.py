"""T-48 — contrato del refresco: token o credencial, y la fila revocada."""

from __future__ import annotations

import base64
import datetime as dt
import json

import pytest

from app.guests import crypto, garena, importer, refresh, store
from app.guests.garena import Endpoint, GarenaResponse

HEADER = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


class _Client:
    def __init__(self, response=None, error=None):
        self.calls = []
        self.response = response or GarenaResponse(200, {"access_token": "NEW-ACCESS"})
        self.error = error

    def refresh(self, token):
        self.calls.append(("token", token))
        if self.error:
            raise self.error
        return self.response

    def refresh_with_password(self, uid, password):
        self.calls.append(("credencial", uid, password))
        if self.error:
            raise self.error
        return self.response

    def send_like(self, access_token, target_uid, region):
        self.calls.append(("like", access_token, target_uid, region))
        self.last_endpoint = None
        return GarenaResponse(200, {"transaction_id": "tx-1"})


def _endpoints(modo):
    return {"refresh": Endpoint(name="refresh", estado="capturado", host="https://x",
                                method="POST", path="/r", response_fields=("access_token",),
                                modo=modo)}


class TestMode:
    def test_the_default_mode_is_token(self):
        assert refresh.mode_of({}) == "token"
        assert refresh.mode_of(_endpoints("token")) == "token"

    def test_the_yaml_declares_credencial(self):
        assert refresh.mode_of(_endpoints("credencial")) == "credencial"

    def test_an_unknown_mode_falls_back_to_token(self):
        assert refresh.mode_of({"refresh": Endpoint(name="refresh", estado="x", host="",
                                                    method="", path="", modo="raro")}) == "token"


class TestRenew:
    def test_token_mode_uses_the_refresh_token(self):
        client = _Client()
        outcome = refresh.renew(client, modo="token", refresh_token="R1")
        assert outcome.renewed
        assert client.calls == [("token", "R1")]

    def test_token_mode_without_token_fails_cleanly(self):
        outcome = refresh.renew(_Client(), modo="token", refresh_token="")
        assert outcome.status == refresh.STATUS_FALLIDO
        assert outcome.detail == "guest:sin_refresh"

    def test_credencial_without_password_does_not_call_the_service(self):
        client = _Client()
        outcome = refresh.renew(client, modo="credencial", uid="abc", password="")
        assert outcome.status == refresh.STATUS_CREDENCIAL_AUSENTE
        assert client.calls == []

    def test_credencial_with_password_refreshes_and_returns_tokens(self):
        client = _Client(
            GarenaResponse(200, {"accessToken": "A2", "refreshToken": "R2"})
        )
        outcome = refresh.renew(client, modo="credencial", uid="abc", password="pw")
        assert outcome.renewed
        assert outcome.access_token == "A2"
        assert outcome.refresh_token == "R2"
        assert client.calls == [("credencial", "abc", "pw")]

    def test_a_rejected_credential_is_not_retried(self):
        client = _Client(error=garena.GarenaAuthError("401", status_code=401))
        outcome = refresh.renew(
            client, modo="credencial", uid="abc", password="pw", retries=3
        )
        assert outcome.status == refresh.STATUS_FALLIDO
        assert len(client.calls) == 1


class TestWorker:
    def _row(self, path, *, password=""):
        conn = store.connect(path, create=True)
        store.ensure_schema(conn)
        access, version = crypto.encrypt("ACCESS")
        refresh_blob, _ = crypto.encrypt("REFRESH", version=version)
        password_blob = (
            crypto.encrypt(password, version=version)[0] if password else ""
        )
        store.insert_guest(
            conn,
            store.GuestRow(
                uid="g0001",
                region="BR",
                access_token_cifrado=access,
                refresh_token_cifrado=refresh_blob,
                key_version=version,
                creado_en="2026-01-01T00:00:00+00:00",
                caduca_en="2026-01-01T00:00:00+00:00",  # vencido: toca refrescar
                guest_password=password_blob,
            ),
        )
        conn.commit()
        return conn

    def test_a_row_without_password_uses_the_refresh_token(self, tmp_path, monkeypatch):
        from app.guests.worker import GuestPoolWorker

        path = tmp_path / "guests.db"
        conn = self._row(path)
        client = _Client()
        worker = GuestPoolWorker(client=client, db_path=path)
        monkeypatch.setattr(worker, "_endpoints", lambda: _endpoints("credencial"))
        outcome = worker._use_guest(conn, "g0001", "order-1", "999999999", "BR", NOW)
        assert outcome.status == "enviado"
        assert client.calls[0] == ("token", "REFRESH")
        assert store.state_of(conn, "g0001") != "revocada"

    def test_a_row_with_password_refreshes_and_persists_the_token(
        self, tmp_path, monkeypatch
    ):
        from app.guests.worker import GuestPoolWorker

        path = tmp_path / "guests.db"
        conn = self._row(path, password="pw-del-voluntario")
        worker = GuestPoolWorker(client=_Client(), db_path=path)
        monkeypatch.setattr(worker, "_endpoints", lambda: _endpoints("credencial"))
        worker._use_guest(conn, "g0001", "order-1", "999999999", "BR", NOW)
        row = conn.execute("SELECT access_token_cifrado FROM guest").fetchone()
        assert crypto.decrypt(row["access_token_cifrado"], version="1") == "NEW-ACCESS"


class TestPasswordNeverLeaks:
    def test_the_importer_reports_a_count_and_never_the_value(self, tmp_path):
        text = (
            HEADER
            + "100000001,BR,A,R,h1,Pixel,2026-01-02T03:04:05+00:00,l1,\n"
        )
        result = importer.import_csv(
            text,
            db_path=tmp_path / "guests.db",
            cooldown_hours=0,
            now=NOW,
            password="pw-super-secreta",
        )
        assert result["con_password"] == 1
        assert "pw-super-secreta" not in json.dumps(result, ensure_ascii=False)
        conn = store.connect(tmp_path / "guests.db", create=False)
        try:
            row = conn.execute("SELECT guest_password FROM guest").fetchone()
            assert row["guest_password"]
            assert crypto.decrypt(row["guest_password"], version="1") == "pw-super-secreta"
        finally:
            conn.close()
