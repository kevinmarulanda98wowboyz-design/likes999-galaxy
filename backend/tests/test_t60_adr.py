"""T-60 — contrato del ADR del alta por API y de su referencia en AGENTS.md."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "garena" / "ALTA-POR-API.md"
AGENTS = ROOT / "AGENTS.md"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _flat(path: Path) -> str:
    """Los documentos van a 80 columnas: se compara sin saltos de línea."""
    return " ".join(_text(path).split())


def _section(raw: str, start: str, end: str | None = None) -> str:
    body = raw.split(start, 1)[1]
    if end and end in body:
        body = body.split(end, 1)[0]
    return body


class TestDecision:
    def test_the_adr_records_the_approved_decision(self):
        flat = _flat(DOC).lower()
        assert "aprobada por el titular" in flat
        assert "2026-12-06" in flat
        assert "se adopta la opción (b)" in flat

    def test_the_three_concessions_are_listed(self):
        section = _section(_text(DOC), "### Concesiones registradas")
        items = re.findall(r"^\d+\. ", section, re.MULTILINE)
        assert len(items) == 3, f"se esperaban 3 concesiones y hay {len(items)}"

    def test_the_objections_are_still_recorded(self):
        """La aprobación no borra el desacuerdo: sigue en el registro."""
        section = _section(
            _text(DOC), "## 7. Objeciones del agente", "### Concesiones registradas"
        )
        items = re.findall(r"^\d+\. \*\*", section, re.MULTILINE)
        assert len(items) >= 8, f"solo {len(items)} objeciones"


class TestInvariants:
    def test_the_four_invariants_survive_the_approval(self):
        flat = _flat(DOC).lower()
        for invariant in (
            "authorization=tolerated se mantiene",
            "el client_secret público identifica a la app, no autoriza a un tercero",
            "nada produce confirmado sin lectura independiente",
            "los voluntarios siguen siendo preferentes",
        ):
            assert invariant in flat, invariant

    def test_the_three_limitations_are_listed(self):
        flat = _flat(DOC).lower()
        assert "un invitado sirve una vez por uid destino" in flat
        assert "30 likes requieren 30 invitados" in flat
        assert "techo de 4 likes por cuenta y día" in flat
        assert "el invitado nace sin perfil" in flat


class TestAgentsReference:
    def test_agents_md_has_the_section_and_the_pointer(self):
        raw = _text(AGENTS)
        assert "## Alta por API (T-59 / T-60)" in raw
        section = _section(raw, "## Alta por API (T-59 / T-60)")
        assert "docs/garena/ALTA-POR-API.md" in section
        assert "aprobada por el titular" in " ".join(section.split()).lower()

    def test_rules_11_and_26_carry_the_amendment(self):
        raw = _text(AGENTS)
        rule11 = _section(raw, "\n11. ", "\n12. ")
        rule26 = _section(raw, "\n26. ", "\n27. ")
        for rule in (rule11, rule26):
            assert "Enmienda T-59/T-60 (2026-12-06)" in rule
            assert "ALTA-POR-API.md" in rule
        # El alta manual sigue siendo la preferente; granjas y emuladores no.
        assert "sigue siendo la preferente" in " ".join(rule11.split())
        assert "granjas" in rule11 and "emuladores" in rule11


class TestFormatting:
    def test_no_markers_or_duplicated_links_were_left_behind(self):
        for path in (DOC, AGENTS):
            raw = _text(path)
            assert not re.search(r"span_\d+", raw), path
            assert not re.search(r"\]\(https?://", raw), path


class TestRefusalDocStaysLinked:
    """``ALTA-INVITADOS.md`` decia que la herramienta no existia: ya existe.

    La correccion no es borrar la objecion, es decir que la decision cambio y
    quien la tomo, con el puntero al ADR aprobado.
    """

    REFUSAL = ROOT / "docs" / "garena" / "ALTA-INVITADOS.md"

    def test_the_refusal_points_to_the_approved_decision(self):
        flat = _flat(self.REFUSAL)
        assert "ALTA-POR-API.md" in flat
        assert "2026-12-06" in flat

    def test_it_no_longer_claims_the_tool_was_never_written(self):
        flat = _flat(self.REFUSAL)
        assert "No se implementó y no se va a implementar" not in flat
        assert "tools/guest_provision.py` existe" in flat

    def test_the_objection_is_not_erased(self):
        flat = _flat(self.REFUSAL).lower()
        assert "el agente se negó" in flat
        assert "sin suscribirla" in flat
