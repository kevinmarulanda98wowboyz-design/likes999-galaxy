"""T-63 — el origen del CSV manda y el cooldown avisa cuando deja el pool vacio."""

from __future__ import annotations

import base64
import datetime as dt
import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest

from app.guests import importer

HEADER = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota,origen\n"
KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
TOOL = Path(__file__).resolve().parents[2] / "tools" / "import_guests.py"


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("import_guests", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["import_guests"] = module
    spec.loader.exec_module(module)
    return module


def _row(uid, origen):
    return (
        f"{uid},BR,ACCESS-SECRET,REFRESH-SECRET,h-{uid},Pixel 7,"
        f"2026-01-02T03:04:05+00:00,l1,,{origen}\n"
    )


def _import(text, tmp_path, **kwargs):
    kwargs.setdefault("cooldown_hours", 0)
    return importer.import_csv(
        text, db_path=tmp_path / "guests.db", now=NOW, **kwargs
    )


class TestOrigenFromCsv:
    def test_the_csv_origen_wins_when_no_flag_is_given(self, tmp_path):
        """Sin --origen, la columna del CSV decide (antes se reportaba 'propio')."""
        result = _import(HEADER + _row("100000001", "api"), tmp_path, origen="")
        assert result["origenes"] == {"api": 1}

        conn = sqlite3.connect(tmp_path / "guests.db")
        try:
            row = conn.execute("SELECT origen FROM guest WHERE uid='100000001'").fetchone()
        finally:
            conn.close()
        assert row == ("api",)

    def test_a_mixed_csv_reports_every_origin(self, tmp_path):
        text = HEADER + _row("100000001", "api") + _row("100000002", "voluntario")
        result = _import(text, tmp_path, origen="")
        assert result["origenes"] == {"api": 1, "voluntario": 1}


class TestCooldownWarning:
    def test_the_warning_appears_only_when_nobody_can_be_claimed(self, tool):
        warning = tool.aviso_cooldown(24, 0)
        assert "--cooldown-horas 0" in warning
        assert tool.aviso_cooldown(0, 0) == ""
        assert tool.aviso_cooldown(24, 3) == ""

    def test_a_live_uid_still_aborts(self, tmp_path):
        text = HEADER + _row("100000001", "api")
        _import(text, tmp_path)
        with pytest.raises(importer.ImportAbort) as excinfo:
            _import(text, tmp_path)
        assert excinfo.value.code == "uid_en_base"
