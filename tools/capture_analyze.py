#!/usr/bin/env python3
"""T-46 — ¿la captura basta? Analiza un HAR **antes** de implementar nada.

    python3 tools/capture_analyze.py --har captura.har --labels etiquetas.txt
    python3 tools/capture_analyze.py --har captura.har --labels etiquetas.txt \
        --fixture-out /tmp/like_body.bin

Por cada endpoint etiquetado informa el content-type, si el cuerpo es JSON
legible u opaco, su longitud y qué veredicto saca la comparación entre
peticiones iguales:

* ``json_estatico``      — cuerpo JSON y siempre igual: la plantilla basta.
* ``json_dinamico``      — JSON pero cambia entre peticiones: hay que generar
  algún campo (timestamp, nonce).
* ``cifrado_estatico``   — cuerpo opaco **idéntico** en las dos peticiones:
  se puede reenviar tal cual (cifrado con clave fija, sin nonce).
* ``cifrado_dinamico``   — cuerpo opaco y **distinto**: hay nonce/timestamp
  dentro del cifrado y hay que generarlo antes de enviar.
* ``refresh_pide_password`` — el cuerpo o la query del refresco lleva un campo
  de credencial (``password``/``passwd``/``clave``/``secret``). Un backup no
  guarda contraseñas: el camino de backup se acaba y hace falta Frida.
* ``opaco``              — cuerpo opaco con una sola petición: no hay con qué
  comparar; repite el paso (la guía v2 pide dos likes idénticos).
* ``sin_cuerpo``         — la petición no lleva cuerpo (GET).
* ``sin_captura``        — la etiqueta no casa con ninguna petición del HAR.

Sale **1** si ``like`` o ``refresh`` necesitan trabajo (``opaco``,
``json_dinamico``, ``cifrado_dinamico``, ``refresh_pide_password``,
``sin_captura``). Nunca imprime cuerpos, tokens ni contraseñas: solo
longitudes, tipo, claves y nombres de campo.

``--fixture-out`` escribe el cuerpo del **primer** ``like`` como binario
(decodificando base64/hex si hace falta) para que ``tools/cipher_key_check.py``
(T-47) pueda probar la clave sin volver a tocar el HAR.

``etiquetas.txt``: una por línea, ``nombre = trozo-de-url`` (si se omite el
``=``, el nombre se usa como trozo). Ejemplo::

    like = /LikeProfile
    refresh = /RefreshToken
    profile = /GetPlayerPersonalShow
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import re
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_NEEDS_CIPHER = 1
EXIT_USAGE = 2

#: Endpoints cuya respuesta decide el veredicto global.
DECISIVE = ("like", "refresh")

#: Veredictos que impiden dar la captura por buena.
NEEDS_WORK = (
    "opaco",
    "json_dinamico",
    "cifrado_dinamico",
    "refresh_pide_password",
    "sin_captura",
)

#: Nombres de campo que delatan un login por credenciales.
CREDENTIAL_FIELDS = ("password", "passwd", "clave", "secret", "contraseña")

_HEX = re.compile(r"^[0-9a-fA-F]+$")
_BASE64 = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")


def parse_labels(text: str) -> dict[str, str]:
    labels: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" in line:
            name, pattern = line.split("=", 1)
            name, pattern = name.strip(), pattern.strip()
        else:
            name = pattern = line
        if name:
            labels[name] = pattern or name
    return labels


def load_har(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"HAR ilegible: {exc}") from exc
    entries = ((data or {}).get("log") or {}).get("entries")
    if not isinstance(entries, list):
        raise ValueError("HAR sin log.entries")
    return [entry for entry in entries if isinstance(entry, dict)]


def _url(entry: dict) -> str:
    return str(((entry.get("request") or {}).get("url")) or "")


def _post_data(entry: dict) -> dict:
    post = (entry.get("request") or {}).get("postData") or {}
    return post if isinstance(post, dict) else {}


def _body_text(entry: dict) -> str | None:
    text = _post_data(entry).get("text")
    if text is None:
        params = _post_data(entry).get("params") or []
        if params:
            return "&".join(
                f"{p.get('name')}={p.get('value')}" for p in params if isinstance(p, dict)
            )
        return None
    return str(text)


def _query_params(entry: dict) -> list[str]:
    names: list[str] = []
    for param in ((entry.get("request") or {}).get("queryString") or []):
        if isinstance(param, dict):
            names.append(str(param.get("name") or "").lower())
    url = _url(entry)
    if "?" in url:
        query = url.split("?", 1)[1].split("#", 1)[0]
        for pair in query.split("&"):
            if pair:
                names.append(pair.split("=", 1)[0].lower())
    return names


def _body_field_names(text: str | None) -> list[str]:
    if not text:
        return []
    names: list[str] = []
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        names.extend(str(key).lower() for key in parsed)
    # También ``a=1&password=...`` y ``{"password":"..."}`` con JSON ilegible.
    for pair in re.split(r"[&;\s]", text):
        if "=" in pair:
            names.append(pair.split("=", 1)[0].strip('"{} ').lower())
        elif ":" in pair:
            names.append(pair.split(":", 1)[0].strip('"{} ').lower())
    return names


def credential_fields(entry: dict) -> list[str]:
    """Campos de credencial presentes en la query o el cuerpo de la petición."""
    found = {
        name
        for name in _query_params(entry) + _body_field_names(_body_text(entry))
        if any(field in name for field in CREDENTIAL_FIELDS)
    }
    return sorted(found)


def _content_type(entry: dict) -> str:
    declared = str(_post_data(entry).get("mimeType") or "").strip()
    if declared:
        return declared
    for header in ((entry.get("request") or {}).get("headers") or []):
        if isinstance(header, dict) and str(header.get("name", "")).lower() == "content-type":
            return str(header.get("value") or "").strip()
    return ""


def _json_keys(text: str) -> list[str] | None:
    try:
        parsed = json.loads(text)
    except ValueError:
        return None
    if isinstance(parsed, dict):
        return sorted(str(key) for key in parsed)
    if isinstance(parsed, list):
        return ["[lista]"]
    return []


def _looks_opaque(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if _HEX.match(stripped) and len(stripped) >= 32 and len(stripped) % 2 == 0:
        return True
    if _BASE64.match(stripped) and len(stripped) >= 24 and len(stripped) % 4 == 0:
        return not stripped.startswith("{")
    return False


def decode_body(text: str) -> bytes:
    """Bytes del cuerpo: hex o base64 si el texto lo parece, si no UTF-8."""
    stripped = text.strip()
    if _HEX.match(stripped) and len(stripped) >= 32 and len(stripped) % 2 == 0:
        try:
            return bytes.fromhex(stripped)
        except ValueError:
            pass
    if _BASE64.match(stripped) and len(stripped) >= 24 and len(stripped) % 4 == 0:
        try:
            return base64.b64decode(stripped, validate=True)
        except (binascii.Error, ValueError):
            pass
    return stripped.encode("utf-8")


def classify(bodies: list[str | None]) -> str:
    if not bodies:
        return "sin_captura"
    present = [body for body in bodies if body is not None and body.strip()]
    if not present:
        return "sin_cuerpo"
    if any(_json_keys(body) is None for body in present):
        if len(present) < 2:
            return "opaco"
        return "cifrado_estatico" if len(set(present)) == 1 else "cifrado_dinamico"
    if len(present) > 1 and len(set(present)) > 1:
        return "json_dinamico"
    return "json_estatico"


def _nonce(bodies: list[str | None]) -> str:
    present = [body for body in bodies if body is not None and body.strip()]
    if len(present) < 2:
        return "desconocido"
    return "si" if len(set(present)) > 1 else "no"


def like_body(entries: list[dict]) -> bytes | None:
    """Bytes del primer cuerpo de ``like`` que traiga contenido."""
    for entry in entries:
        body = _body_text(entry)
        if body is not None and body.strip():
            return decode_body(body)
    return None


def export_fixture(entries: list[dict], path: Path) -> dict:
    """Escribe el cuerpo del primer ``like`` como binario. Sin secretos en el log."""
    for entry in entries:
        body = _body_text(entry)
        if body is None or not body.strip():
            continue
        raw = decode_body(body)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return {"ruta": str(path), "bytes": len(raw), "encoding": "hex/base64/utf-8"}
    raise ValueError("no hay cuerpo de 'like' que exportar")


def analyze(
    har_entries: list[dict],
    labels: dict[str, str],
    *,
    fixture_out: Path | None = None,
) -> dict:
    report: dict[str, dict] = {}
    for name, pattern in labels.items():
        needle = pattern.lower()
        matches = [entry for entry in har_entries if needle in _url(entry).lower()]
        bodies = [_body_text(entry) for entry in matches]
        verdict = classify(bodies)
        creds = sorted({field for entry in matches for field in credential_fields(entry)})
        if name == "refresh" and creds:
            # Un refresco que pide la contraseña cierra el camino de backup.
            verdict = "refresh_pide_password"
        keys: list[str] = []
        for body in bodies:
            if body and _json_keys(body) is not None:
                keys = _json_keys(body) or []
                break
        lengths = [len(body.encode("utf-8")) for body in bodies if body is not None]
        report[name] = {
            "veredicto": verdict,
            "peticiones": len(matches),
            "content_type": _content_type(matches[0]) if matches else "",
            "longitud": lengths[0] if lengths else 0,
            "nonce_detectado": _nonce(bodies),
            "claves": keys,
            "campos_credencial": creds,
        }
    fixture: dict = {}
    if fixture_out is not None:
        like_entries = [
            entry
            for entry in har_entries
            if "like" in labels and labels["like"].lower() in _url(entry).lower()
        ]
        try:
            fixture = export_fixture(like_entries, fixture_out)
        except ValueError as exc:
            fixture = {"error": str(exc)}
    decisive = {name: report[name]["veredicto"] for name in DECISIVE if name in report}
    needs = [name for name, verdict in decisive.items() if verdict in NEEDS_WORK]
    return {
        "endpoints": report,
        "decisivos": decisive,
        "necesita_t40": needs,
        "fixture": fixture,
        "salida": EXIT_NEEDS_CIPHER if needs else EXIT_OK,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analiza un HAR (T-46)")
    parser.add_argument("--har", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument(
        "--fixture-out",
        type=Path,
        default=None,
        help="escribe el cuerpo del like como binario para T-47",
    )
    args = parser.parse_args(argv)
    try:
        entries = load_har(args.har)
        labels = parse_labels(args.labels.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if not labels:
        print("error: el fichero de etiquetas esta vacio", file=sys.stderr)
        return EXIT_USAGE
    report = analyze(entries, labels, fixture_out=args.fixture_out)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    if report["necesita_t40"]:
        print(
            "La captura NO basta para: " + ", ".join(report["necesita_t40"])
            + ". Revisa la guia v2 (tools/capture_guide.py) antes de seguir.",
            file=sys.stderr,
        )
    return int(report["salida"])


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
