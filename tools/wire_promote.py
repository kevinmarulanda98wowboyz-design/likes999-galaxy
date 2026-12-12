"""Promueve una superficie enlazando evidencia y hashes SHA-256 en el YAML.

No imprime ni guarda secretos. Solo lee archivos de evidencia ya redactados.
La validación y la escritura viven en ``backend.app.wire.evidence``.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

try:  # ejecución como módulo desde la raíz o con PYTHONPATH=backend
    from backend.app.wire.evidence import EvidenceError, record
except ModuleNotFoundError:  # pragma: no cover - layout alternativo
    from app.wire.evidence import EvidenceError, record

REPO_ROOT = Path(__file__).resolve().parents[1]


def _block_bounds(lines: list[str], surface: str) -> tuple[int, int]:
    start = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("- name:") or stripped.startswith("- nombre:"):
            name = stripped.split(":", 1)[1].strip().strip("'\"")
            if name == surface:
                start = i
                break
    if start is None:
        raise SystemExit(f"superficie no encontrada en el contrato: {surface}")
    end = len(lines)
    for j in range(start + 1, len(lines)):
        line = lines[j]
        if line.startswith("  - ") or (line and not line.startswith(" ")):
            end = j
            break
    return start, end


def _set_scalar(block: list[str], key: str, value: str) -> None:
    pattern = re.compile(rf"^(\s*){re.escape(key)}:\s*.*$")
    for i, line in enumerate(block):
        match = pattern.match(line)
        if match:
            block[i] = f"{match.group(1)}{key}: {value}"
            return
    block.append(f"    {key}: {value}")


def promote(
    contract_path: Path,
    surface: str,
    ev_dir: Path,
    *,
    dry_run: bool = False,
) -> dict:
    try:
        result = record(
            contract_path,
            surface,
            ev_dir,
            dry_run=dry_run,
            promote=True,
            require_delta=True,
        )
    except EvidenceError as exc:
        raise SystemExit(str(exc)) from exc
    return {
        "surface": result.surface,
        "evidence": list(result.evidence),
        "sha256": dict(result.sha256),
        "dry_run": result.dry_run,
        "promoted": result.promoted,
    }


def set_surface_fields(contract_path: Path, surface: str, **fields: object) -> None:
    """Actualiza campos escalares de una superficie sin tocar las demás."""
    lines = contract_path.read_text(encoding="utf-8").splitlines()
    start, end = _block_bounds(lines, surface)
    block = lines[start:end]
    for key, value in fields.items():
        _set_scalar(block, key, str(value))
    contract_path.write_text("\n".join(lines[:start] + block + lines[end:]) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--surface", required=True)
    parser.add_argument("--dir", required=True)
    parser.add_argument("--contract", default=str(REPO_ROOT / "contracts" / "mirror.surfaces.yaml"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    result = promote(Path(args.contract), args.surface, Path(args.dir), dry_run=args.dry_run)
    print(f"superficie: {result['surface']}")
    for name, digest in result["sha256"].items():
        print(f"{name}: {digest}")
    print("dry_run" if result["dry_run"] else "yaml_actualizado")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
