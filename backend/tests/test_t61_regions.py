"""T-61 — SAC es una region valida del importador."""

from __future__ import annotations

import base64
import datetime as dt

import pytest

from app.guests import importer

HEADER = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
KEY = base64.b64encode(b"k" * 32).decode()
NOW = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")


def _row(uid, region):
    return (
        f"{uid},{region},ACCESS-SECRET,REFRESH-SECRET,h-{uid},Pixel 7,"
        f"2026-01-02T03:04:05+00:00,l1,\n"
    )


def _import(text, tmp_path):
    return importer.import_csv(
        text, db_path=tmp_path / "guests.db", cooldown_hours=0, now=NOW
    )


class TestSac:
    def test_sac_is_an_allowed_region(self):
        """El resolutor ya trataba SAC como valida; el importador se quedaba corto."""
        assert "SAC" in importer.allowed_regions()

    def test_a_row_with_sac_is_accepted_by_default(self, tmp_path):
        result = _import(HEADER + _row("100000001", "SAC"), tmp_path)
        assert result["insertadas"] == 1
        assert result["rechazadas"] == 0

    def test_an_invented_region_is_still_rejected(self, tmp_path):
        result = _import(HEADER + _row("100000002", "XX"), tmp_path)
        assert result["insertadas"] == 0
        assert result["rechazadas"] == 1
        assert any("region" in p for p in result["rechazos"][0]["problems"])
