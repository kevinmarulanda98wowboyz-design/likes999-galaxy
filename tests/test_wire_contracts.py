"""Pruebas offline del cargador de contratos de superficies espejo."""

from __future__ import annotations

import unittest
from pathlib import Path

from backend.app.wire.contracts import load_surface_contracts

REPO_ROOT = Path(__file__).resolve().parent.parent
MIRROR_CONTRACT = REPO_ROOT / "contracts" / "mirror.surfaces.yaml"


class WireContractsTests(unittest.TestCase):
    def test_default_pending_and_no_charge(self) -> None:
        surfaces = load_surface_contracts(MIRROR_CONTRACT)
        self.assertGreater(len(surfaces), 0)
        self.assertTrue({"likesff", "limitelike", "likeff", "likesffx"} <= {s.name for s in surfaces})
        for surface in surfaces:
            self.assertIn(surface.provenance, ("pendiente", "probing"))
            self.assertFalse(surface.can_charge())
        by_name = {surface.name: surface for surface in surfaces}
        self.assertEqual(by_name["likeffbr"].provenance, "probing")
        self.assertEqual(by_name["likeffbr"].limite_dia, 200)


if __name__ == "__main__":
    unittest.main()
