"""Cargador y validador de contratos de transporte (ADR-0007)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALID_PROVENANCE = ("observado", "congelado", "pendiente")


@dataclass(frozen=True)
class SurfaceContract:
    name: str
    provenance: str = "pendiente"
    billing_enabled: bool = False
    evidence: tuple[str, ...] = field(default_factory=tuple)

    def can_charge(self) -> bool:
        """Solo permite cobro si está marcado como observado y tiene evidencia."""
        return (
            self.provenance == "observado"
            and self.billing_enabled
            and len(self.evidence) > 0
        )


def _parse_surfaces_yaml(raw_text: str) -> dict[str, Any]:
    """Parser minimalista sin dependencias externas para contracts/mirror.surfaces.yaml."""
    data: dict[str, Any] = {
        "version": 1,
        "procedencia_por_defecto": "pendiente",
        "env_prefix": "MIRROR_",
        "superficies": [],
    }
    current: dict[str, Any] | None = None
    in_evidence = False

    for raw_line in raw_text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0 and ":" in stripped and not stripped.endswith(":"):
            k, v = [p.strip().strip("\x27\"") for p in stripped.split(":", 1)]
            current = None
            in_evidence = False
            data[k] = int(v) if v.isdigit() else v
            continue

        if indent == 0 and stripped == "superficies:":
            current = None
            in_evidence = False
            continue

        if stripped.startswith("- nombre:"):
            val = stripped.split(":", 1)[1].strip().strip("\x27\"")
            current = {
                "nombre": val,
                "procedencia": data.get("procedencia_por_defecto", "pendiente"),
                "habilitado_cobro": False,
                "evidencia": [],
            }
            data["superficies"].append(current)
            in_evidence = False
            continue

        if current is not None:
            if stripped == "evidencia: []":
                current["evidencia"] = []
                in_evidence = False
                continue
            if stripped == "evidencia:":
                current["evidencia"] = []
                in_evidence = True
                continue
            if in_evidence and stripped.startswith("- "):
                ev_item = stripped[2:].strip().strip("\x27\"")
                if ev_item:
                    current["evidencia"].append(ev_item)
                continue
            if ":" in stripped:
                in_evidence = False
                k, v = [p.strip().strip("\x27\"") for p in stripped.split(":", 1)]
                if v.lower() in ("true", "false"):
                    current[k] = v.lower() == "true"
                else:
                    current[k] = v

    return data


def load_surface_contracts(contract_path: Path) -> list[SurfaceContract]:
    """Carga contratos de superficie y aplica estado pendiente por defecto."""
    if not contract_path.exists():
        raise FileNotFoundError(f"Contrato no encontrado: {contract_path}")

    raw = contract_path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore[import-not-found]

        loaded = yaml.safe_load(raw)
        if not isinstance(loaded, dict):
            loaded = _parse_surfaces_yaml(raw)
    except Exception:
        loaded = _parse_surfaces_yaml(raw)

    default_prov = str(loaded.get("procedencia_por_defecto", "pendiente")).strip()
    if default_prov not in VALID_PROVENANCE:
        default_prov = "pendiente"

    surfaces: list[SurfaceContract] = []
    for item in loaded.get("superficies") or []:
        name = str(item.get("nombre", "")).strip()
        if not name:
            continue
        prov = str(item.get("procedencia", default_prov)).strip()
        if prov not in VALID_PROVENANCE:
            prov = "pendiente"
        enabled = bool(item.get("habilitado_cobro", False))
        evidence_raw = item.get("evidencia") or []
        evidence = tuple(str(x).strip() for x in evidence_raw if str(x).strip())
        # Invariante ADR-0007: sin evidencia, nunca se habilita cobro como observado.
        if prov == "observado" and not evidence:
            enabled = False
        surfaces.append(
            SurfaceContract(
                name=name,
                provenance=prov,
                billing_enabled=enabled,
                evidence=evidence,
            )
        )
    return surfaces
