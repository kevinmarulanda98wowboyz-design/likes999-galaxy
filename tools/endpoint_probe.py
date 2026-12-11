"""Sonda de rutas y cuerpos candidatos guiada por contrato YAML (ADR-0007)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from app.guests import cipher  # noqa: E402
except AttributeError:
    import os
    from types import SimpleNamespace
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    class _FallbackCipherNotConfigured(RuntimeError):
        code = "cipher_sin_clave"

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

    def _fallback_encrypt(plaintext: bytes) -> bytes:
        k = _read_hex_env("GARENA_MAIN_KEY")
        iv = _read_hex_env("GARENA_MAIN_IV")
        if k is None or len(k) not in (16, 24, 32) or iv is None or len(iv) != 16:
            raise _FallbackCipherNotConfigured()
        pad_len = 16 - (len(plaintext) % 16)
        padded = plaintext + bytes([pad_len]) * pad_len
        enc = Cipher(algorithms.AES(k), modes.CBC(iv)).encryptor()
        return enc.update(padded) + enc.finalize()

    cipher = SimpleNamespace(
        CipherNotConfigured=_FallbackCipherNotConfigured,
        configured=_fallback_configured,
        encrypt=_fallback_encrypt,
    )


def _parse_simple_yaml(raw_text: str) -> dict[str, Any]:
    """Parser minimalista sin dependencias externas para contracts/*.yaml."""
    data: dict[str, Any] = {"headers": {}, "cuerpos": [], "rutas": []}
    section: str | None = None

    for raw_line in raw_text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0 and stripped.endswith(":"):
            key = stripped[:-1].strip()
            section = key if key in ("headers", "cuerpos", "rutas") else None
            continue

        if indent == 0 and ":" in stripped:
            k, v = [part.strip().strip("\x27\"") for part in stripped.split(":", 1)]
            section = None
            data[k] = int(v) if v.isdigit() else v
            continue

        if section == "headers" and ":" in stripped:
            k, v = stripped.split(":", 1)
            data["headers"][k.strip().strip("\x27\"")] = v.strip().strip("\x27\"")
        elif section == "cuerpos" and stripped.startswith("- "):
            data["cuerpos"].append(stripped[2:].strip().strip("\x27\""))
        elif section == "rutas" and stripped.startswith("- "):
            item_raw = stripped[2:].strip()
            if item_raw.startswith("{") and item_raw.endswith("}"):
                entry: dict[str, str] = {}
                for part in item_raw[1:-1].split(","):
                    if ":" in part:
                        rk, rv = part.split(":", 1)
                        entry[rk.strip()] = rv.strip().strip("\x27\"")
                if "path" in entry:
                    data["rutas"].append(entry)

    return data


def load_contract(contract_path: Path) -> dict[str, Any]:
    """Carga y valida la estructura mínima del contrato de rutas."""
    if not contract_path.exists():
        raise FileNotFoundError(f"Contrato no encontrado: {contract_path}")
    raw = contract_path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore[import-not-found]

        loaded = yaml.safe_load(raw)
        if isinstance(loaded, dict):
            return loaded
    except Exception:
        pass
    return _parse_simple_yaml(raw)


def build_candidate_body(kind: str, uid: str = "100000001") -> bytes:
    """Construye el plaintext candidato antes de cifrar; falla cerrado si falta cifrado."""
    if not cipher.configured():
        raise cipher.CipherNotConfigured()

    if kind == "vacio":
        return b""
    if kind == "pb_vacio":
        return b"\x0a\x00"
    if kind == "pb_uid":
        raw_uid = uid.encode("utf-8")
        return b"\x0a" + bytes([len(raw_uid)]) + raw_uid
    if kind == "pb_cero":
        return b"\x08\x00"
    if kind == "pb_uno":
        return b"\x08\x01"
    raise ValueError(f"Cuerpo candidato desconocido: {kind}")


def render_headers(raw_headers: dict[str, str], jwt: str = "", ua_login: str = "") -> dict[str, str]:
    """Sustituye variables de plantilla en cabeceras leídas del contrato."""
    out: dict[str, str] = {}
    for k, v in raw_headers.items():
        val = str(v).replace("$jwt", jwt).replace("$ua_login", ua_login)
        out[k] = val
    return out


def classify_response(status_code: int, body: bytes) -> str:
    """Clasificación estricta: SignError primero, luego códigos HTTP."""
    if body.startswith(b"SignError"):
        return "SignError"
    if status_code == 200:
        return "EXISTE"
    if status_code == 400:
        return "existe-cuerpo-mal"
    if status_code == 404:
        return "no-existe"
    if status_code in (401, 403):
        return "auth"
    if status_code == 429:
        return "rate-limit"
    return f"http-{status_code}"


def run_probe(
    contract_path: Path,
    *,
    uid: str = "100000001",
    jwt: str = "",
    ua_login: str = "",
    requester: Callable[[str, dict[str, str], bytes], tuple[int, bytes]] | None = None,
) -> list[dict[str, Any]]:
    """Ejecuta la sonda sobre rutas y cuerpos del contrato (fail-closed sin cifrado)."""
    if not cipher.configured():
        raise cipher.CipherNotConfigured()

    contract = load_contract(contract_path)
    rutas = contract.get("rutas") or []
    cuerpos = contract.get("cuerpos") or ["vacio"]
    headers = render_headers(contract.get("headers") or {}, jwt=jwt, ua_login=ua_login)

    results: list[dict[str, Any]] = []
    for route_entry in rutas:
        path = route_entry["path"]
        estado_contrato = route_entry.get("estado", "pendiente")
        for body_kind in cuerpos:
            plain = build_candidate_body(body_kind, uid=uid)
            encrypted = cipher.encrypt(plain)
            if requester is None:
                status_code, resp_body = 0, b""
            else:
                status_code, resp_body = requester(path, headers, encrypted)
            classification = classify_response(status_code, resp_body)
            results.append(
                {
                    "path": path,
                    "estado_contrato": estado_contrato,
                    "cuerpo": body_kind,
                    "status_code": status_code,
                    "clasificacion": classification,
                    "bytes_enviados": len(encrypted),
                }
            )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sonda de rutas por contrato")
    parser.add_argument(
        "--contract",
        type=Path,
        default=REPO_ROOT / "contracts" / "garena.routes.yaml",
    )
    parser.add_argument("--uid", default="100000001")
    parser.add_argument("--jwt", default="")
    parser.add_argument("--ua-login", default="")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        rows = run_probe(
            args.contract,
            uid=args.uid,
            jwt=args.jwt,
            ua_login=args.ua_login,
            requester=None,
        )
    except cipher.CipherNotConfigured as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    for row in rows:
        print(f"{row['path']} [{row['cuerpo']}] -> {row['clasificacion']}")

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
