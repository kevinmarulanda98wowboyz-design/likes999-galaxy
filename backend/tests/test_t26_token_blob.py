"""T-26 — ``token_blob`` en el importador y en el pool.

El blob es el JSON original de la captura (T-25). Se cifra como el resto de
tokens, se usa para el refresh y, si no viene, se reconstruye marcando
``blob_reconstruido``. El worker renueva al 80 % de la vida útil del access
token, no en cada uso.
"""

from __future__ import annotations

import base64
import datetime as dt
import json

import pytest

from app.guests import crypto, importer, store, worker

KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
HEADER = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
BLOB_HEADER = HEADER.rstrip("\n") + ",token_blob,caduca_en,refresh_caduca_en\n"


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")
    monkeypatch.setenv("LIKES999_GUEST_REGIONS", "BR")


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    yield path, conn
    conn.close()


def _row(uid="100000001", region="BR", *, extra="") -> str:
    base = (
        f'{uid},{region},ACCESS-{uid},REFRESH-{uid},h-{uid},emu,'
        f"2026-02-01T00:00:00+00:00,lote,nota"
    )
    return base + extra + "\n"


def _guest(conn, uid="100000001", *, region="BR", blob="", reconstruido=False,
           caduca_en="", refresh_caduca_en="", creado="2026-02-01T00:00:00+00:00",
           refresh_token="REFRESH-columna"):
    access, version = crypto.encrypt(f"ACCESS-{uid}")
    refresh, _ = crypto.encrypt(refresh_token, version=version)
    blob_blob = ""
    if blob:
        blob_blob, _ = crypto.encrypt(blob, version=version)
    store.insert_guest(
        conn,
        store.GuestRow(
            uid=uid,
            region=region,
            access_token_cifrado=access,
            refresh_token_cifrado=refresh,
            key_version=version,
            creado_en=creado,
            state="libre",
            cooldown_until="",
            last_used_at="2026-02-01T00:00:00+00:00",
            token_blob_cifrado=blob_blob,
            caduca_en=caduca_en,
            refresh_caduca_en=refresh_caduca_en,
            blob_reconstruido=reconstruido,
        ),
    )


class _Endpoint:
    response_fields = ("transaction_id",)


class FakeClient:
    def __init__(self, *, refresh_ok=True):
        self.refresh_ok = refresh_ok
        self.refresh_tokens: list[str] = []
        self.refresh_calls = 0
        self.send_calls = 0
        self.last_endpoint = _Endpoint()

    def refresh(self, token):
        self.refresh_calls += 1
        self.refresh_tokens.append(token)
        if not self.refresh_ok:
            from app.guests.garena import GarenaAuthError

            raise GarenaAuthError("refresh 401")
        return type("R", (), {"data": {"access_token": "NEW-ACCESS"}})()

    def send_like(self, access_token, target_uid, region):
        self.send_calls += 1
        return type("R", (), {"field": staticmethod(lambda name: "txn-1")})()


class TestImport:
    def test_a_blob_is_encrypted_and_kept_intact(self, db, tmp_path):
        _, conn = db
        payload = json.dumps(
            {"authToken": "A", "refreshToken": "R", "openId": "100000001", "extra": 7},
            sort_keys=True,
        )
        text = BLOB_HEADER + _row(extra=f",\"{payload.replace(chr(34), chr(34) * 2)}\",2026-12-21T01:12:16+00:00,2027-01-05T01:12:16+00:00")
        importer.import_csv(text, db_path=tmp_path / "guests.db", now=NOW)

        row = conn.execute(
            "SELECT token_blob_cifrado, caduca_en, refresh_caduca_en, blob_reconstruido"
            " FROM guest WHERE uid='100000001'"
        ).fetchone()
        assert row["blob_reconstruido"] == 0
        assert row["caduca_en"] == "2026-12-21T01:12:16+00:00"
        assert row["refresh_caduca_en"] == "2027-01-05T01:12:16+00:00"
        decoded = json.loads(crypto.decrypt(row["token_blob_cifrado"], version="1"))
        assert decoded == json.loads(payload)
        assert decoded["extra"] == 7  # el JSON original, no una reconstruccion

    def test_without_a_blob_it_is_rebuilt_and_marked(self, db, tmp_path):
        _, conn = db
        importer.import_csv(HEADER + _row(), db_path=tmp_path / "guests.db", now=NOW)
        row = conn.execute(
            "SELECT token_blob_cifrado, blob_reconstruido FROM guest"
        ).fetchone()
        assert row["blob_reconstruido"] == 1
        decoded = json.loads(crypto.decrypt(row["token_blob_cifrado"], version="1"))
        assert decoded == {
            "authToken": "ACCESS-100000001",
            "refreshToken": "REFRESH-100000001",
            "openId": "100000001",
        }

    def test_a_blob_that_is_not_json_aborts_the_file(self, tmp_path):
        text = BLOB_HEADER + _row(extra=",no-json,,")
        with pytest.raises(importer.ImportAbort) as exc:
            importer.import_csv(text, db_path=tmp_path / "guests.db", now=NOW)
        assert exc.value.code == "token_blob"

    def test_a_row_without_region_needs_the_flag(self, tmp_path):
        result = importer.import_csv(
            HEADER + _row(region=""),
            db_path=tmp_path / "guests.db",
            now=NOW,
        )
        assert result["insertadas"] == 0
        assert "region_no_permitida:(vacia)" in result["rechazos"][0]["problems"]

        result = importer.import_csv(
            HEADER + _row(region="", uid="100000002"),
            db_path=tmp_path / "guests.db",
            now=NOW,
            allow_unknown_region=True,
        )
        assert result["insertadas"] == 1


class TestRefreshPolicy:
    def test_before_eighty_percent_no_refresh_is_needed(self):
        assert worker.needs_refresh(
            NOW,
            caduca_en="2026-03-01T20:00:00+00:00",
            creado_en="2026-03-01T00:00:00+00:00",
        ) is False

    def test_at_eighty_percent_it_refreshes(self):
        assert worker.needs_refresh(
            NOW,
            caduca_en="2026-03-01T15:00:00+00:00",  # 15 h de 15 h: 80 % a las 12
            creado_en="2026-03-01T00:00:00+00:00",
        ) is True

    def test_an_expired_token_always_refreshes(self):
        assert worker.needs_refresh(
            NOW, caduca_en="2026-03-01T11:59:59+00:00", creado_en="2026-03-01T00:00:00+00:00"
        ) is True

    def test_without_a_date_it_refreshes_before_use(self):
        assert worker.needs_refresh(NOW) is True


class TestWorker:
    def test_a_fresh_token_skips_the_refresh_and_sends(self, db):
        _, conn = db
        _guest(conn, caduca_en="2026-03-01T20:00:00+00:00", creado="2026-03-01T00:00:00+00:00")
        client = FakeClient()
        out = worker.GuestPoolWorker(client=client, db_path=db[0]).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "enviado"
        assert client.refresh_calls == 0
        assert client.send_calls == 1

    def test_the_blob_refresh_token_is_the_one_used(self, db, tmp_path):
        _, conn = db
        blob = json.dumps({"refreshToken": "REFRESH-del-blob", "openId": "100000001"})
        _guest(conn, blob=blob, refresh_token="REFRESH-columna", caduca_en="2026-03-01T11:00:00+00:00")
        client = FakeClient()
        token_config = tmp_path / "garena-token.yaml"
        token_config.write_text(
            "version: 1\nendpoints:\n  refresh:\n    estado: capturado\n    modo: token\n",
            encoding="utf-8",
        )
        client._path = token_config
        worker.GuestPoolWorker(client=client, db_path=db[0]).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert client.refresh_tokens == ["REFRESH-del-blob"]

    def test_an_expired_token_without_refresh_is_revoked(self, db):
        _, conn = db
        _guest(
            conn,
            refresh_token=" ",
            caduca_en="2026-03-01T11:00:00+00:00",
            creado="2026-03-01T00:00:00+00:00",
        )
        client = FakeClient()
        out = worker.GuestPoolWorker(client=client, db_path=db[0]).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert out.status == "fallido"
        assert out.detail == "guests_agotados"
        assert store.state_of(conn, "100000001") == "revocada"

    def test_credential_mode_without_password_uses_the_refresh_token(self, db):
        _, conn = db
        _guest(
            conn,
            caduca_en="2026-03-01T11:00:00+00:00",
            creado="2026-03-01T00:00:00+00:00",
        )
        client = FakeClient()
        out = worker.GuestPoolWorker(client=client, db_path=db[0]).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        assert client.refresh_tokens == ["REFRESH-columna"]
        assert out.status == "enviado"
        assert client.send_calls == 1

    def test_a_failed_refresh_burns_the_guest(self, db):
        _, conn = db
        _guest(conn, caduca_en="2026-03-01T11:00:00+00:00", creado="2026-03-01T00:00:00+00:00")
        client = FakeClient(refresh_ok=False)
        out = worker.GuestPoolWorker(client=client, db_path=db[0]).dispatch(
            order_id="o", target_uid="999", region="BR", now=NOW
        )
        # El worker sigue con otro guest; con uno solo, el pedido termina
        # agotado y el guest queda quemado.
        assert out.status == "fallido"
        assert out.detail == "guests_agotados"
        assert store.state_of(conn, "100000001") == "quemada"


class TestMigration:
    def test_an_old_schema_gains_the_new_columns(self, tmp_path):
        import sqlite3

        path = tmp_path / "old.db"
        conn = sqlite3.connect(path)
        conn.executescript(
            "CREATE TABLE guest (uid TEXT PRIMARY KEY, access_token_cifrado TEXT NOT NULL,"
            " refresh_token_cifrado TEXT NOT NULL, key_version TEXT NOT NULL,"
            " region TEXT NOT NULL, state TEXT NOT NULL, cooldown_until TEXT NOT NULL,"
            " last_used_at TEXT NOT NULL DEFAULT '', creado_en TEXT NOT NULL);"
        )
        conn.close()

        conn = store.connect(path, create=True)
        store.ensure_schema(conn)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(guest)")}
        conn.close()
        for name in ("token_blob_cifrado", "caduca_en", "refresh_caduca_en", "blob_reconstruido", "game_uid"):
            assert name in columns
