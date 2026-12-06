"""T-07 — importador CSV del pool: cifrado, duplicados y fail-closed."""

from __future__ import annotations

import base64
import datetime as dt
import os

import pytest

from app.guests import crypto, importer, store

HEADER = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
KEY = base64.b64encode(b"k" * 32).decode()


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _row(uid="100000001", region="BR", token="ACCESS-TOKEN-SECRET", huella="h1", lote="l1", nota=""):
    return (
        f"{uid},{region},{token},REFRESH-TOKEN-SECRET,{huella},Pixel 7,"
        f"2026-01-02T03:04:05+00:00,{lote},{nota}\n"
    )


def _import(text, tmp_path, **kwargs):
    return importer.import_csv(text, db_path=tmp_path / "guests.db", **kwargs)


class TestHappyPath:
    def test_inserta_y_cuenta_el_techo(self, tmp_path):
        result = _import(HEADER + _row() + _row(uid="100000002", huella="h2"), tmp_path)
        assert result["insertadas"] == 2
        assert result["rechazadas"] == 0
        # T-13: ``techo_real`` cuenta solo guests reclamables AHORA. El import
        # deja un calentamiento de 24 h, asi que recien importados son 0.
        assert result["techo_real"] == 0

        sin_espera = importer.import_csv(
            HEADER + _row(uid="100000003", huella="h3"),
            db_path=tmp_path / "sin_espera.db",
            cooldown_hours=0,
        )
        assert sin_espera["techo_real"] == 1

        conn = store.connect(tmp_path / "guests.db")
        rows = conn.execute("SELECT * FROM guest ORDER BY uid").fetchall()
        conn.close()
        assert [row["uid"] for row in rows] == ["100000001", "100000002"]
        assert all(row["state"] == "libre" for row in rows)
        assert all(row["region"] == "BR" for row in rows)
        cooldown = dt.datetime.fromisoformat(rows[0]["cooldown_until"])
        assert cooldown > dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=23)

    def test_el_token_plano_no_aparece_en_la_base(self, tmp_path):
        _import(HEADER + _row(), tmp_path)
        db = tmp_path / "guests.db"
        blobs = db.read_bytes()
        for suffix in ("-wal", "-shm"):
            extra = db.with_name(db.name + suffix)
            if extra.exists():
                blobs += extra.read_bytes()
        assert b"ACCESS-TOKEN-SECRET" not in blobs
        assert b"REFRESH-TOKEN-SECRET" not in blobs

    def test_el_blob_se_descifra_con_la_clave(self, tmp_path):
        _import(HEADER + _row(), tmp_path)
        conn = store.connect(tmp_path / "guests.db")
        row = conn.execute("SELECT * FROM guest").fetchone()
        conn.close()
        assert crypto.decrypt(row["access_token_cifrado"], version=row["key_version"]) == (
            "ACCESS-TOKEN-SECRET"
        )


class TestFailClosed:
    def test_sin_clave_no_escribe_nada(self, tmp_path, monkeypatch):
        monkeypatch.delenv("GUEST_TOKEN_KEY", raising=False)
        with pytest.raises(crypto.MissingKeyError):
            _import(HEADER + _row(), tmp_path)
        assert not (tmp_path / "guests.db").exists()

    def test_clave_corta_no_vale(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GUEST_TOKEN_KEY", base64.b64encode(b"short").decode())
        with pytest.raises(crypto.MissingKeyError):
            _import(HEADER + _row(), tmp_path)

    def test_cabecera_inexacta_aborta(self, tmp_path):
        text = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote\n" + _row()
        with pytest.raises(importer.ImportAbort) as exc:
            _import(text, tmp_path)
        assert exc.value.code == "columnas"

    def test_uid_duplicado_en_el_archivo_aborta_todo(self, tmp_path):
        text = HEADER + _row() + _row(huella="h2")
        with pytest.raises(importer.ImportAbort) as exc:
            _import(text, tmp_path)
        assert exc.value.code == "uid_duplicado"
        assert not (tmp_path / "guests.db").exists()

    def test_uid_existente_en_la_base_aborta(self, tmp_path):
        _import(HEADER + _row(), tmp_path)
        with pytest.raises(importer.ImportAbort) as exc:
            _import(HEADER + _row(uid="100000003", huella="h9") + _row(), tmp_path)
        assert exc.value.code == "uid_en_base"
        conn = store.connect(tmp_path / "guests.db")
        assert conn.execute("SELECT COUNT(*) FROM guest").fetchone()[0] == 1
        conn.close()


class TestValidation:
    def test_region_fuera_de_lista_se_rechaza_y_el_resto_entra(self, tmp_path):
        text = HEADER + _row(uid="100000001") + _row(uid="100000002", region="XX", huella="h2")
        result = _import(text, tmp_path)
        assert result["insertadas"] == 1
        assert result["rechazadas"] == 1
        assert "region_no_permitida:XX" in result["rechazos"][0]["problems"]

    def test_un_uid_con_separadores_se_rechaza(self, tmp_path):
        # T-26: el ``openId`` real es hexadecimal y se acepta; lo que no entra
        # es un identificador con espacios, barras o demasiado corto.
        result = _import(HEADER + _row(uid="a b/c"), tmp_path)
        assert result["insertadas"] == 0
        assert "uid_invalido" in result["rechazos"][0]["problems"]

    def test_huella_repetida_en_el_lote_avisa_y_sigue(self, tmp_path):
        result = _import(HEADER + _row() + _row(uid="100000002", huella="h1"), tmp_path)
        assert result["insertadas"] == 2
        assert result["avisadas"] == 1


class TestDryRun:
    def test_dry_run_no_escribe(self, tmp_path):
        result = _import(HEADER + _row(), tmp_path, dry_run=True)
        assert result["insertadas"] == 0
        assert result["dry_run"] is True
        assert not (tmp_path / "guests.db").exists()


class TestForce:
    def test_force_reimporta_solo_quemadas(self, tmp_path):
        _import(HEADER + _row(), tmp_path)
        conn = store.connect(tmp_path / "guests.db")
        conn.execute("UPDATE guest SET state='quemada' WHERE uid='100000001'")
        conn.close()
        result = _import(HEADER + _row(token="NEW-TOKEN"), tmp_path, force=True)
        assert result["insertadas"] == 1
        conn = store.connect(tmp_path / "guests.db")
        row = conn.execute("SELECT * FROM guest WHERE uid='100000001'").fetchone()
        conn.close()
        assert row["state"] == "libre"
        assert crypto.decrypt(row["access_token_cifrado"], version=row["key_version"]) == "NEW-TOKEN"

    def test_force_no_toca_una_libre(self, tmp_path):
        _import(HEADER + _row(), tmp_path)
        with pytest.raises(importer.ImportAbort) as exc:
            _import(HEADER + _row(), tmp_path, force=True)
        assert exc.value.code == "uid_en_base"


class TestCli:
    def test_el_cli_existe_y_aborta_sin_clave(self, tmp_path, monkeypatch):
        import importlib.util
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        spec = importlib.util.spec_from_file_location(
            "import_guests_cli", root / "tools" / "import_guests.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        csv_path = tmp_path / "guests.csv"
        csv_path.write_text(HEADER + _row(), encoding="utf-8")
        monkeypatch.delenv("GUEST_TOKEN_KEY", raising=False)
        assert module.main(["--csv", str(csv_path)]) == 2
