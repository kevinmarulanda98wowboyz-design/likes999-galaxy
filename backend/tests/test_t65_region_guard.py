"""T-65 — el generador solo acepta regiones que el importador acepta.

Sin red: todo pasa por ``--dry-run`` o por un transporte que falla si se le
llama. Lo que se fija es la guarda, no la llamada.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "guest_provision.py"
_spec = importlib.util.spec_from_file_location("guest_provision", TOOL)
gp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gp)


def _boom(*_args, **_kwargs):
    raise AssertionError("no debia llamarse al transporte")


@pytest.fixture(autouse=True)
def _sin_region_por_entorno(monkeypatch):
    monkeypatch.delenv("GARENA_REGION", raising=False)
    monkeypatch.delenv("LIKES999_GUEST_REGIONS", raising=False)


def _run(tmp_path, *args, transport=_boom):
    out = tmp_path / "lote.csv"
    code = gp.main(
        ["--out", str(out), *args],
        transport=transport,
        sleep_fn=lambda _s: None,
    )
    # --dry-run escribe en <out>.dryrun.csv y deja el CSV real intacto.
    dry = out.with_suffix(".dryrun.csv")
    return code, (dry if dry.exists() else out)


class TestAcceptedRegions:
    @pytest.mark.parametrize("region", ["US", "SAC", "BR", "us", "sac", "br"])
    def test_us_sac_br_pass_the_guard(self, tmp_path, region, capsys):
        code, out = _run(tmp_path, "--region", region, "--dry-run")
        assert code == 0, capsys.readouterr().out
        assert out.exists()
        assert json.loads(capsys.readouterr().out)["region"] == region.upper()

    def test_the_whitelist_matches_the_importer(self):
        from app.guests import importer

        assert tuple(gp.DEFAULT_REGIONS) == tuple(importer.DEFAULT_REGIONS)


class TestRejectedRegions:
    def test_unknown_region_stops_before_any_request(self, tmp_path, capsys):
        code, out = _run(tmp_path, "--region", "BRA", "--cantidad", "1")
        assert code == 2
        assert not out.exists()
        payload = json.loads(capsys.readouterr().out)
        assert "no soportada" in payload["error"]
        assert {"US", "SAC", "BR"} <= set(payload["regiones"])

    def test_empty_region_still_asks_for_it(self, tmp_path, capsys):
        code, out = _run(tmp_path, "--dry-run")
        assert code == 2
        assert not out.exists()
        assert "Falta --region" in json.loads(capsys.readouterr().out)["error"]

    def test_env_extends_the_whitelist(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("LIKES999_GUEST_REGIONS", "XX, us")
        assert gp.allowed_regions() == {"XX", "US"}
        code, out = _run(tmp_path, "--region", "XX", "--dry-run")
        assert code == 0, capsys.readouterr().out
        assert out.exists()

    def test_env_replaces_instead_of_adding(self, tmp_path, monkeypatch):
        monkeypatch.setenv("LIKES999_GUEST_REGIONS", "XX")
        assert "SAC" not in gp.allowed_regions()
        code, _ = _run(tmp_path, "--region", "SAC", "--dry-run")
        assert code == 2
