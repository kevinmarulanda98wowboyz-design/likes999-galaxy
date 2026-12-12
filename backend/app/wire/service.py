"""Orquestador de evaluación de transporte y puerta de cobro (ADR-0007)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import sys
import tempfile
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from app.guests import cipher  # noqa: E402
except AttributeError:
    def _read_hex_env(name: str) -> bytes | None:
        raw = os.environ.get(name, "").strip()
        if not raw:
            return None
        try:
            return bytes.fromhex(raw)
        except ValueError:
            return None

    def _fallback_configured() -> bool:
        k = _read_hex_env("GARENA_MAIN_KEY")
        iv = _read_hex_env("GARENA_MAIN_IV")
        return k is not None and len(k) in (16, 24, 32) and iv is not None and len(iv) == 16

    cipher = SimpleNamespace(configured=_fallback_configured)

from .contracts import SurfaceContract, load_surface_contracts  # noqa: E402
from .gate import ChargeDecision, allow_charge, allow_dispatch
from .quota import Quota  # noqa: E402


@dataclass(frozen=True)
class WireEvaluationResult:
    surface_name: str
    provenance: str
    cipher_ready: bool
    decision: ChargeDecision


def get_surface_by_name(contract_path: Path, surface_name: str) -> SurfaceContract:
    """Busca una superficie en el contrato; falla cerrado si no existe."""
    target = str(surface_name or "").strip()
    for surface in load_surface_contracts(contract_path):
        if surface.name == target:
            return surface
    raise KeyError(f"Superficie no declarada en contrato: {target}")


def evaluate_surface_action(
    contract_path: Path,
    surface_name: str,
    *,
    likes_before: int | None = None,
    likes_after: int | None = None,
    require_cipher: bool = False,
    quota: Quota | None = None,
    mode: str = "live",
    region: str | None = None,
    vault: object | None = None,
) -> WireEvaluationResult:
    """Evalúa despacho (``probing``) o cobro (``live``) de una superficie."""
    cipher_ready = bool(cipher.configured())
    surface = get_surface_by_name(contract_path, surface_name)

    if require_cipher and not cipher_ready:
        return WireEvaluationResult(
            surface_name=surface.name,
            provenance=surface.provenance,
            cipher_ready=False,
            decision=ChargeDecision(allowed=False, reason="cipher_sin_clave"),
        )

    active_quota = quota if quota is not None else Quota(Path(tempfile.gettempdir()) / "wire_quota")
    if str(mode).strip().lower() in ("probing", "probe", "sonda"):
        decision = allow_dispatch(
            surface,
            mode=mode,
            quota=active_quota,
            region=region,
            vault=vault,
            likes_before=likes_before,
            likes_after=likes_after,
        )
    else:
        decision = allow_charge(
            surface,
            likes_before=likes_before,
            likes_after=likes_after,
            quota=active_quota,
            region=region,
            vault=vault,
        )
    return WireEvaluationResult(
        surface_name=surface.name,
        provenance=surface.provenance,
        cipher_ready=cipher_ready,
        decision=decision,
    )
