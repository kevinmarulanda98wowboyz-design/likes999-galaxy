"""T-14 — cierres de la auditoria: canario, persistencia y CLI."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


class TestCanaryNeverRaises:
    def test_base_ilegible_devuelve_false(self, monkeypatch):
        from app.guests import canary

        def boom():
            raise RuntimeError("supply.db ilegible")

        monkeypatch.setattr(canary, "_registration", boom)
        assert canary.canary_green() is False

    def test_el_checkout_no_propaga_la_excepcion(self, monkeypatch):
        from app import plans
        from app.guests import canary

        monkeypatch.setattr(plans, "provider_authorized", lambda: True)
        monkeypatch.setattr(
            canary, "_registration", lambda: (_ for _ in ()).throw(RuntimeError("x"))
        )
        monkeypatch.setattr("app.plans.settings", plans.settings)
        assert plans.checkout_enabled() in (False, True)  # no lanza


class TestProviderDeclarationPersists:
    def test_kind_y_authorization_sobreviven_al_upsert(self, tmp_path, monkeypatch):
        from app.supply.store import SupplyStore

        store = SupplyStore(tmp_path / "supply.db")
        store.upsert_provider(
            {
                "id": "ff-guests",
                "name": "Pool",
                "provider_type": "internal",
                "adapter_key": "guest_pool",
                "kind": "guest_pool",
                "authorization": "tolerated",
                "authorized": False,
            }
        )
        fresh = SupplyStore(tmp_path / "supply.db")
        provider = fresh.get_provider("ff-guests")
        assert provider is not None
        assert provider.kind == "guest_pool"
        assert provider.authorization == "tolerated"

    def test_la_migracion_anade_columnas_a_una_base_vieja(self, tmp_path):
        import sqlite3

        from app.supply.store import SupplyStore

        path = tmp_path / "vieja.db"
        conn = sqlite3.connect(path)
        conn.execute(
            "CREATE TABLE supply_providers (id TEXT PRIMARY KEY, name TEXT NOT NULL,"
            " provider_type TEXT NOT NULL DEFAULT 'simulated', state TEXT NOT NULL"
            " DEFAULT 'active', adapter_key TEXT NOT NULL DEFAULT 'simulated',"
            " regions TEXT NOT NULL DEFAULT '[]', capacity_available INTEGER NOT NULL"
            " DEFAULT 0, capacity_max INTEGER NOT NULL DEFAULT 0,"
            " max_concurrent INTEGER NOT NULL DEFAULT 1, estimated_seconds INTEGER"
            " NOT NULL DEFAULT 5, cooldown_seconds INTEGER NOT NULL DEFAULT 0,"
            " priority INTEGER NOT NULL DEFAULT 100, internal_cost_points INTEGER"
            " NOT NULL DEFAULT 1, real_capacity INTEGER NOT NULL DEFAULT 0,"
            " authorized INTEGER NOT NULL DEFAULT 0, authorization_reference TEXT"
            " NOT NULL DEFAULT '', health TEXT NOT NULL DEFAULT 'ok', notes TEXT NOT"
            " NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT '', updated_at TEXT"
            " NOT NULL DEFAULT '')"
        )
        conn.commit()
        conn.close()

        store = SupplyStore(path)
        store.upsert_provider(
            {"id": "p1", "name": "P1", "kind": "guest_pool", "authorization": "tolerated"}
        )
        provider = store.get_provider("p1")
        assert provider is not None
        assert provider.kind == "guest_pool"


class TestImporterCli:
    def _run(self, monkeypatch, capsys, argv):
        sys.path.insert(0, str(ROOT))
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "import_guests_cli", ROOT / "tools" / "import_guests.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        code = module.main(argv)
        out = capsys.readouterr().out
        return code, out

    def test_csv_inexistente_devuelve_json_y_exit_2(self, monkeypatch, capsys, tmp_path):
        code, out = self._run(
            monkeypatch, capsys, ["--csv", str(tmp_path / "no-existe.csv")]
        )
        assert code == 2
        payload = json.loads(out)
        assert payload["abortado"] == "error_inesperado"
        assert "Traceback" not in out
