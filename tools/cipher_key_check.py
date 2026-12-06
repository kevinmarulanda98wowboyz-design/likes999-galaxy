#!/usr/bin/env python3
"""T-47 — ¿esta MAIN_KEY/MAIN_IV descifra el like de verdad?

    python3 tools/cipher_key_check.py --har captura.har --key <hex> --iv <hex>
    python3 tools/cipher_key_check.py --fixture like_body.bin --key <hex> --iv <hex>

Toma el cuerpo cifrado que exportó ``capture_analyze.py --fixture-out`` (o el
primer ``like`` del HAR), descifra AES-CBC, quita el relleno PKCS7 e intenta
parsear el mensaje protobuf con el esquema ``LikeProfile``.

Veredictos:

* ``clave_valida``     — descifra, el relleno es válido, el protobuf parsea y
  el mensaje trae un UID destino no vacío. Es el único que sale con 0.
* ``padding_invalido`` — el relleno PKCS7 no cuadra: la clave o el IV no son
  los de esa captura (o el cuerpo no es AES-CBC).
* ``parseo_invalido``  — descifra y despeja el relleno, pero el mensaje no
  parsea con el esquema: la clave puede ser buena y el esquema no. No se
  declara válida (fail-closed).
* ``uid_ausente``      — parsea pero no trae UID destino: no sirve para un like.
* ``sin_cuerpo``       — ni el HAR ni el fixture traen un cuerpo de like.

Nunca imprime la clave, el IV ni el texto descifrado: solo el veredicto, el
tamaño y los **nombres** de los campos presentes. Sale 1 si la clave no vale y
2 si el uso es incorrecto.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

EXIT_OK = 0
EXIT_INVALID = 1
EXIT_USAGE = 2


def _hex_bytes(value: str) -> bytes | None:
    try:
        return bytes.fromhex(str(value or "").strip())
    except ValueError:
        return None


def check(ciphertext: bytes, key: bytes, iv: bytes) -> dict:
    """Descifra y verifica. Nunca lanza: devuelve el veredicto en el dict."""
    from app.guests.cipher import pkcs7_unpad
    from app.guests.proto.like_profile_pb2 import LikeProfile
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    base = {"longitud_cifrada": len(ciphertext), "campos": []}
    if not ciphertext:
        return {**base, "veredicto": "sin_cuerpo"}
    if len(ciphertext) % 16:
        return {**base, "veredicto": "padding_invalido", "detalle": "no es multiplo de 16"}

    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    padded = decryptor.update(ciphertext) + decryptor.finalize()
    try:
        plaintext = pkcs7_unpad(padded)
    except ValueError:
        return {**base, "veredicto": "padding_invalido"}

    message = LikeProfile()
    try:
        message.ParseFromString(plaintext)
    except Exception:
        return {**base, "veredicto": "parseo_invalido", "longitud_clara": len(plaintext)}

    uid = str(message.uid or "").strip()
    campos = [
        field.name
        for field, value in message.ListFields()
        if value not in ("", 0)
    ]
    result = {**base, "campos": campos, "longitud_clara": len(plaintext)}
    if not uid:
        return {**result, "veredicto": "uid_ausente"}
    return {
        **result,
        "veredicto": "clave_valida",
        "region_presente": bool(str(message.region or "").strip()),
        "count": int(message.count or 0),
    }


def load_ciphertext(har: Path | None, fixture: Path | None) -> bytes:
    if fixture is not None:
        return fixture.read_bytes()
    from capture_analyze import like_body, load_har

    entries = load_har(har) if har is not None else []
    return like_body(entries) or b""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verifica MAIN_KEY/MAIN_IV por descifrado (T-47)")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--har", type=Path, help="HAR con el like")
    source.add_argument("--fixture", type=Path, help="binario exportado por capture_analyze")
    parser.add_argument("--key", required=True, help="MAIN_KEY en hex")
    parser.add_argument("--iv", required=True, help="MAIN_IV en hex")
    args = parser.parse_args(argv)

    key = _hex_bytes(args.key)
    iv = _hex_bytes(args.iv)
    if key is None or len(key) not in (16, 24, 32) or iv is None or len(iv) != 16:
        print(
            "error: --key debe ser hex de 16/24/32 bytes y --iv hex de 16 bytes",
            file=sys.stderr,
        )
        return EXIT_USAGE
    try:
        ciphertext = load_ciphertext(args.har, args.fixture)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    report = check(ciphertext, key, iv)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return EXIT_OK if report["veredicto"] == "clave_valida" else EXIT_INVALID


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
