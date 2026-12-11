"""Pruebas offline del orquestador de capa wire (ADR-0007)."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

from backend.app.wire.service import evaluate_surface_action, get_surface_by_name

REPO_ROOT = Path(__file__).resolve().parent.parent
MIRROR_CONTRACT = REPO_ROOT / "contracts" / "mirror.surfaces.yaml"


class WireServiceTests(unittest.TestCase):
    def test_unknown_surface_raises_key_error(self) -> None:
        with self.assertRaises(KeyError):
            get_surface_by_name(MIRROR_CONTRACT, "superficie_inexistente")

    def test_fail_closed_when_cipher_required_and_missing(self) -> None:
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("GARENA_MAIN_KEY", "GARENA_MAIN_IV")
        }
        with mock.patch.dict(os.environ, clean_env, clear=True):
            res = evaluate_surface_action(
                MIRROR_CONTRACT,
                "entrega_web_principal",
                likes_before=10,
                likes_after=20,
                require_cipher=True,
            )
        self.assertFalse(res.cipher_ready)
        self.assertFalse(res.decision.allowed)
        self.assertEqual(res.decision.reason, "cipher_sin_clave")

    def test_pending_surface_cannot_charge_even_with_delta(self) -> None:
        res = evaluate_surface_action(
            MIRROR_CONTRACT,
            "entrega_web_principal",
            likes_before=10,
            likes_after=25,
            require_cipher=False,
        )
        self.assertFalse(res.decision.allowed)
        self.assertEqual(res.decision.reason, "procedencia_pendiente")


if __name__ == "__main__":
    unittest.main()
