"""Registro y promoción de evidencia de una superficie (ADR-0007/0008).

``record`` escribe la evidencia de una sonda (``request.curl``, ``response.txt``
y ``meta.yaml``) o valida una carpeta existente. Solo se promueve a
``observado`` cuando el meta declara estado observado, respuestas 2xx y un delta
medido positivo. El módulo nunca lee ni imprime secretos: solo calcula SHA-256
de archivos ya redactados.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REQUIRED_FILES = ("request.curl", "response.txt", "meta.yaml")
REPO_ROOT = Path(__file__).resolve().parents[3]


class EvidenceError(ValueError):
    """La evidencia no cumple el contrato; no se promueve."""


@dataclass(frozen=True)
class EvidenceRecord:
    surface: str
    directory: str
    evidence: tuple[str, ...]
    sha256: dict[str, str]
    status: str = ""
    http_status_check: int | None = None
    http_status_like: int | None = None
    delta: int | None = None
    promoted: bool = False
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "surface": self.surface,
            "directory": self.directory,
            "evidence": list(self.evidence),
            "sha256": dict(self.sha256),
            "status": self.status,
            "http_status_check": self.http_status_check,
            "http_status_like": self.http_status_like,
            "delta": self.delta,
            "promoted": self.promoted,
            "dry_run": self.dry_run,
        }

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]


def _as_int(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _meta(ev_dir: Path) -> dict[str, Any]:
    text = (ev_dir / "meta.yaml").read_text(encoding="utf-8")
    loaded: Any = None
    try:
        import yaml  # type: ignore[import-not-found]

        loaded = yaml.safe_load(text)
    except Exception:
        loaded = None
    if isinstance(loaded, dict):
        return loaded
    out: dict[str, Any] = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            out[key.strip()] = value.strip().strip('"')
    return out


def _status(meta: dict[str, Any], *names: str) -> int | None:
    for name in names:
        if name in meta:
            value = _as_int(meta.get(name))
            if value is not None:
                return value
    return None


def _validate(meta: dict[str, Any], *, require_delta: bool) -> tuple[str, int | None, int | None, int | None]:
    raw_status = meta.get("status", "")
    numeric_status = _as_int(raw_status)
    status = str(raw_status).strip().lower()
    check = _status(meta, "http_status_check", "http_status", "status_code")
    like = _status(meta, "http_status_like", "http_status_like_site")
    if numeric_status is not None and 200 <= numeric_status < 300:
        status = "observado"
        check = check if check is not None else numeric_status
    if like is None:
        like = check
    delta = _as_int(meta.get("delta"))
    if status not in ("observado", "ok", "success", "2xx"):
        raise EvidenceError(f"meta.yaml no observado: {status or 'sin status'}")
    if check is None or not 200 <= check < 300:
        raise EvidenceError(f"check sin 2xx: {check}")
    if like is None or not 200 <= like < 300:
        raise EvidenceError(f"like sin 2xx: {like}")
    if require_delta and (delta is None or delta <= 0):
        raise EvidenceError(f"delta no positivo: {delta}")
    return "observado", check, like, delta


def _paths(ev_dir: Path) -> tuple[list[str], dict[str, str]]:
    try:
        base = ev_dir.resolve().relative_to(REPO_ROOT)
    except ValueError:
        base = ev_dir
    files: list[str] = []
    hashes: dict[str, str] = {}
    for name in REQUIRED_FILES:
        path = ev_dir / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        files.append(str(base / name))
        hashes[name] = digest
    return files, hashes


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
        raise EvidenceError(f"superficie no encontrada en el contrato: {surface}")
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


def _set_list(block: list[str], key: str, values: list[str]) -> None:
    start = None
    pattern = re.compile(rf"^\s*{re.escape(key)}:\s*(\[\])?\s*$")
    for i, line in enumerate(block):
        if pattern.match(line):
            start = i
            break
    if start is None:
        block.append(f"    {key}:")
        start = len(block) - 1
    j = start + 1
    while j < len(block) and re.match(r"^\s+-\s+", block[j]):
        del block[j]
    block[start] = f"    {key}:"
    for value in reversed(values):
        block.insert(start + 1, f"      - {value}")


def _update_contract(contract_path: Path, surface: str, files: list[str], hashes: dict[str, str]) -> None:
    lines = contract_path.read_text(encoding="utf-8").splitlines()
    start, end = _block_bounds(lines, surface)
    block = lines[start:end]
    _set_scalar(block, "procedencia", "observado")
    _set_scalar(block, "habilitado_cobro", "true")
    _set_list(block, "evidencia", files)
    _set_list(block, "sha256", [f"{name}={hashes[name]}" for name in REQUIRED_FILES])
    contract_path.write_text("\n".join(lines[:start] + block + lines[end:]) + "\n", encoding="utf-8")


def record(
    contract_path: str | Path | None = None,
    surface: str = "",
    evidence_dir: str | Path | None = None,
    *,
    dir: str | Path | None = None,
    contract: str | Path | None = None,
    root: str | Path | None = None,
    request: str | None = None,
    response: str | None = None,
    status: int | str | None = None,
    region: str = "US",
    operador: str = "operador",
    delta: int | None = None,
    dry_run: bool = False,
    promote: bool = True,
    require_delta: bool = True,
) -> EvidenceRecord | Path:
    """Registra una sonda o valida/promueve una carpeta de evidencia.

    Modo captura (``request`` + ``response``): escribe ``request.curl``,
    ``response.txt`` y ``meta.yaml`` bajo ``<root>/<surface>/<fecha>/`` y
    devuelve la carpeta. Es el camino que cierra el ciclo sin manos humanas.

    Modo promoción (sin ``request``): valida la carpeta y, si procede, enlaza
    la evidencia en el contrato. ``contract``/``dir`` son alias de
    ``contract_path``/``evidence_dir``.
    """
    if request is not None or response is not None:
        if request is None or response is None:
            raise EvidenceError("la captura requiere request y response")
        if not surface:
            raise EvidenceError("falta la superficie")
        if status is None:
            raise EvidenceError("falta el status HTTP de la captura")
        root_path = Path(root or contract_path or dir or contract or "docs/wire/evidence")
        now = dt.datetime.now(dt.timezone.utc)
        day = now.strftime("%Y-%m-%d")
        target = root_path / surface / day
        target.mkdir(parents=True, exist_ok=True)
        (target / "request.curl").write_text(request, encoding="utf-8")
        (target / "response.txt").write_text(response, encoding="utf-8")
        meta: dict[str, Any] = {
            "status": status,
            "http_status_check": status,
            "http_status_like": status,
            "region": region,
            "operador": operador,
            "fecha": now.isoformat(),
            "sha256": {
                "request.curl": hashlib.sha256(request.encode()).hexdigest(),
                "response.txt": hashlib.sha256(response.encode()).hexdigest(),
            },
        }
        if delta is not None:
            meta["delta"] = delta
        try:
            import yaml  # type: ignore[import-not-found]

            text = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True)
        except Exception:
            text = "\n".join(f"{key}: {value}" for key, value in meta.items()) + "\n"
        (target / "meta.yaml").write_text(text, encoding="utf-8")
        return target

    contract_path = Path(contract or contract_path) if (contract or contract_path) else None
    evidence_dir = Path(dir or evidence_dir) if (dir or evidence_dir) else None
    if evidence_dir is None:
        raise EvidenceError("falta la carpeta de evidencia")
    if not surface:
        # docs/wire/evidence/<surface>/<date>/ -> surface
        parts = evidence_dir.resolve().parts
        if "evidence" in parts:
            idx = parts.index("evidence")
            if idx + 1 < len(parts):
                surface = parts[idx + 1]
    if not surface:
        raise EvidenceError("falta la superficie")

    ev_dir = evidence_dir
    missing = [name for name in REQUIRED_FILES if not (ev_dir / name).is_file()]
    if missing:
        raise EvidenceError(f"faltan: {', '.join(missing)}")

    meta = _meta(ev_dir)
    status, check, like, delta = _validate(meta, require_delta=require_delta)
    files, hashes = _paths(ev_dir)
    should_promote = bool(promote and contract_path is not None)
    if should_promote and not dry_run:
        _update_contract(contract_path, surface, files, hashes)
    return EvidenceRecord(
        surface=surface,
        directory=str(ev_dir),
        evidence=tuple(files),
        sha256=hashes,
        status=status,
        http_status_check=check,
        http_status_like=like,
        delta=delta,
        promoted=should_promote and not dry_run,
        dry_run=dry_run,
    )


__all__ = ["EvidenceError", "EvidenceRecord", "REQUIRED_FILES", "record"]
