#!/usr/bin/env python3
"""T-41 — ¿el token del invitado sobrevive a que el operador cierre sesión?

    python3 tools/token_survives_logout.py --uid <guest_uid>
    # cierra sesión en el juego y repite:
    python3 tools/token_survives_logout.py --uid <guest_uid> --after

Solo lectura: llama a ``profile`` antes y después. Veredicto:

* ``sobrevive=si``   — 200 antes y 200 después.
* ``sobrevive=no``   — después 401/403 (o antes ya estaba muerto).
* ``sobrevive=incierto`` — fallo de red/servidor en cualquiera de las dos.

Un guest que no está en el pool sale con **3** (no se inventa un token). Nunca
imprime tokens: el UID va enmascarado y solo se publican códigos HTTP.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.guests import crypto, garena, store  # noqa: E402

EXIT_OK = 0
EXIT_NO_GUEST = 3
EXIT_USAGE = 2


def mask(uid: str) -> str:
    text = str(uid or "")
    if len(text) <= 6:
        return "***"
    return f"{text[:2]}...{text[-2:]}"


def code_of(exc: Exception) -> str:
    if isinstance(exc, garena.GarenaAuthError):
        return str(getattr(exc, "status_code", None) or "401")
    if isinstance(exc, garena.GarenaRejectedError):
        return str(getattr(exc, "status_code", None) or "400")
    return "incierto"


def read_once(client, *, uid: str, region: str, access_token: str) -> str:
    """Código HTTP de una lectura de perfil, o ``incierto``."""
    try:
        client.read_profile(uid, region)
        return "200"
    except (garena.GarenaAuthError, garena.GarenaRejectedError) as exc:
        return code_of(exc)
    except (garena.GarenaTransportError, garena.GarenaServerError):
        return "incierto"
    except garena.EndpointPending:
        return "pendiente"


def verdict(before: str | None, after: str) -> str:
    if after == "200":
        return "si" if before in (None, "200") else "no"
    if after in ("401", "403"):
        return "no"
    return "incierto"


def _guest(db_path, uid: str):
    conn = store.connect(db_path, create=False)
    try:
        return conn.execute(
            "SELECT uid, region, access_token_cifrado, key_version, game_uid"
            " FROM guest WHERE uid=?",
            (uid,),
        ).fetchone()
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Supervivencia del token (T-41)")
    parser.add_argument("--uid", required=True, help="openId del guest en el pool")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--state", type=Path, default=Path("token_probe.json"))
    parser.add_argument("--after", action="store_true")
    args = parser.parse_args(argv)

    try:
        row = _guest(args.db, args.uid)
    except FileNotFoundError:
        print("error: no existe la base del pool", file=sys.stderr)
        return EXIT_NO_GUEST
    if row is None:
        print(f"error: guest {mask(args.uid)} no esta en el pool", file=sys.stderr)
        return EXIT_NO_GUEST

    before = None
    if args.after:
        try:
            before = json.loads(args.state.read_text(encoding="utf-8")).get("antes")
        except (OSError, ValueError):
            print(
                "error: no hay medicion previa; ejecuta sin --after primero",
                file=sys.stderr,
            )
            return EXIT_USAGE
        if before is None:
            print("error: el estado previo no tiene 'antes'", file=sys.stderr)
            return EXIT_USAGE

    access = crypto.decrypt(row["access_token_cifrado"], version=row["key_version"])
    target = str(row["game_uid"] or row["uid"])
    client = garena.GarenaClient(endpoints_path=args.config)

    if not args.after:
        before = read_once(
            client, uid=target, region=str(row["region"]), access_token=access
        )
        args.state.write_text(
            json.dumps(
                {"uid": mask(args.uid), "antes": before},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            json.dumps(
                {"uid": mask(args.uid), "antes": before, "siguiente": "cierra sesion y usa --after"},
                ensure_ascii=False,
                indent=2,
            )
        )
        return EXIT_OK

    after = read_once(
        client, uid=target, region=str(row["region"]), access_token=access
    )
    result = {
        "uid": mask(args.uid),
        "antes": before,
        "despues": after,
        "sobrevive": verdict(before, after),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
