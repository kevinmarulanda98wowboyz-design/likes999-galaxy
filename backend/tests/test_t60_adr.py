"""T-60 — el ADR del alta por API conserva sus invariantes, límites y objeciones."""

from __future__ import annotations

import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[2] / "docs" / "garena" / "ALTA-POR-API.md"


def _text() -> str:
    return DOC.read_text(encoding="utf-8")


def _flat() -> str:
    """El documento va a 80 columnas: se compara sin saltos de línea."""
    return " ".join(_text().split())


class TestAdr:
    def test_the_adr_exists_and_keeps_the_four_invariants(self):
        flat = _flat().lower()
        assert DOC.is_file()
        for invariant in (
            "authorization=tolerated se mantiene",
            "el client_secret público identifica a la app, no autoriza a un tercero",
            "nada produce confirmado sin lectura independiente",
            "los voluntarios siguen siendo preferentes",
        ):
            assert invariant in flat, invariant

    def test_the_three_limitations_are_listed(self):
        flat = _flat().lower()
        assert "un invitado sirve una vez por uid destino" in flat
        assert "30 likes requieren 30 invitados" in flat
        assert "techo de 4 likes por cuenta y día" in flat
        assert "el invitado nace sin perfil" in flat

    def test_the_objections_section_is_present_and_substantial(self):
        """Sin la sección de objeciones el ADR sería un permiso, no un registro."""
        raw = _text()
        assert "## 7. Objeciones del agente" in raw
        section = raw.split("## 7. Objeciones del agente", 1)[1]
        items = re.findall(r"^\d+\. \*\*", section, re.MULTILINE)
        assert len(items) >= 6, f"solo {len(items)} objeciones"
        assert len(section) > 1500

    def test_the_decision_is_recorded_as_not_approved(self):
        flat = _flat().lower()
        assert "no aprobada por el agente" in flat
        assert "no hay decisión tomada" in flat
