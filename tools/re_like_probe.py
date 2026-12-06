#!/usr/bin/env python3
"""T-33 — ¿el servicio permite re-likear al mismo UID? Medido, no supuesto.

``like_sent`` usa PK ``(guest_uid, target_uid)``: nuestro pool gasta un par para
siempre. Si la API del juego resetea el botón, la capacidad pasa de "guests" a
"guests × 1/día" y el dimensionamiento cambia. Este probe lo mide con dos brazos
separados en el tiempo:

    python3 tools/re_like_probe.py --arm a --uid 123456789 \\
        --db ~/.likes999/guests.db --state probe.json
    # 24 h después
    python3 tools/re_like_probe.py --arm b --state probe.json

Brazo A: un guest likea a ``--uid`` y otro guest a ``--control-uid``. Guarda en
``--state`` el guest, el instante, el estado y el contador antes/después.
Brazo B: **los mismos guests** repiten. El primero vuelve al MISMO target
(re-like); el segundo va a un target NUEVO (control de que el guest sigue vivo).

Veredicto ``re_like=si`` solo si el brazo 1 da 2xx **y** el contador sube **y**
el brazo 2 da 2xx. Cualquier otra combinación es ``re_like=no`` con motivo:
``credenciales`` (401/403), ``limite`` (4xx de negocio), ``incierto`` (5xx o
timeout), ``sin_cambio`` (2xx pero el contador no subió).

El probe **no** escribe en ``like_sent``: mide la API, no consume el pool. Solo
reclama y libera el guest. Nunca imprime tokens: el UID del guest sale
enmascarado (8 + 4).

Salida: 0 si ``re_like=si``, 1 si ``no``, 2 si falta el estado del brazo A.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.guests import crypto, store  # noqa: E402
from app.guests.counter import CounterUnavailable, NotIndependentRoute  # noqa: E402
from app.guests.garena import (  # noqa: E402
    EndpointPending,
    GarenaAuthError,
    GarenaRejectedError,
    GarenaClient,
    GarenaServerError,
    GarenaTransportError,
)
from app.guests.worker import needs_refresh  # noqa: E402

EXIT_YES = 0
EXIT_NO = 1
EXIT_NO_STATE = 2


class ProbeError(RuntimeError):
    """El probe no puede continuar (estado ilegible, pool ausente, etc.)."""


def mask_guest(uid: object) -> str:
    """8 primeros + 4 últimos. Nunca el identificador completo."""
    text = str(uid or "")
    if len(text) <= 12:
        return text[:2] + "..." + text[-2:] if len(text) > 4 else "***"
    return f"{text[:8]}...{text[-4:]}"


def public_result(value):
    """Copia con todo ``guest`` enmascarado: lo unico que se imprime."""
    if isinstance(value, dict):
        return {
            key: (
                mask_guest(item)
                if key == "guest" and isinstance(item, str)
                else public_result(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [public_result(item) for item in value]
    return value


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).isoformat()


def classify_error(exc: BaseException) -> str:
    """Motivo corto y estable para un fallo del proveedor."""
    if isinstance(exc, EndpointPending):
        return "pendiente"
    if isinstance(exc, GarenaAuthError):
        code = getattr(exc, "status_code", None)
        return "credenciales" if code in (401, 403) else "limite"
    if isinstance(exc, GarenaRejectedError):
        return "limite"
    if isinstance(exc, (GarenaServerError, GarenaTransportError)):
        return "incierto"
    return "error"


def _likes(counter, uid: str, region: str, moment: dt.datetime) -> int | None:
    try:
        reading = counter.read(uid, region, now=moment)
    except (CounterUnavailable, NotIndependentRoute):
        return None
    return int(getattr(reading, "likes", 0))


def _access_token(client, conn, guest_uid: str, moment: dt.datetime) -> str:
    row = conn.execute(
        "SELECT access_token_cifrado, refresh_token_cifrado, key_version,"
        " caduca_en, creado_en FROM guest WHERE uid=?",
        (str(guest_uid),),
    ).fetchone()
    if row is None:
        raise ProbeError(f"guest {mask_guest(guest_uid)} no esta en el pool")
    access = crypto.decrypt(row["access_token_cifrado"], version=row["key_version"])
    if needs_refresh(
        moment,
        caduca_en=str(row["caduca_en"] or ""),
        creado_en=str(row["creado_en"] or ""),
    ):
        refresh = crypto.decrypt(row["refresh_token_cifrado"], version=row["key_version"])
        if not str(refresh).strip():
            raise ProbeError("el guest no tiene refresh token")
        response = client.refresh(refresh)
        renewed = str((response.data or {}).get("access_token") or "").strip()
        if not renewed:
            raise ProbeError("el refresco no devolvio access_token")
        access = renewed
    return str(access)


def _send_once(
    *,
    client,
    counter,
    conn,
    guest_uid: str,
    target: str,
    region: str,
    moment: dt.datetime,
    wait,
    wait_seconds: float,
) -> dict:
    """Un like directo (sin reserva) con lectura de contador antes/después."""
    entry: dict = {
        "guest": str(guest_uid),
        "target": str(target),
        "sent_at": _iso(moment),
        "status": "error",
        "motivo": "",
        "likes_before": None,
        "likes_after": None,
        "delta": None,
    }
    before = _likes(counter, target, region, moment)
    entry["likes_before"] = before
    if before is None:
        # Sin contador no hay medicion: no se gasta el like a ciegas.
        entry["status"] = "sin_contador"
        entry["motivo"] = "contador_no_disponible"
        return entry
    try:
        token = _access_token(client, conn, guest_uid, moment)
        client.send_like(token, target, region)
        entry["status"] = "aceptado"
    except ProbeError as exc:
        entry["motivo"] = str(exc)
        return entry
    except Exception as exc:  # noqa: BLE001 - se clasifica, nunca se propaga
        entry["motivo"] = classify_error(exc)
        return entry
    wait(wait_seconds)
    after = _likes(counter, target, region, moment)
    entry["likes_after"] = after
    if before is not None and after is not None:
        entry["delta"] = int(after) - int(before)
    return entry


def arm_a(
    *,
    client,
    counter,
    db_path,
    target: str,
    control_target: str,
    region: str,
    now: dt.datetime | None = None,
    wait=None,
    wait_seconds: float = 30.0,
) -> dict:
    """Primer like de cada guest y estado para el brazo B."""
    moment = now or _utcnow()
    wait = wait or time.sleep
    try:
        conn = store.connect(db_path, create=False)
    except (FileNotFoundError, OSError) as exc:
        raise ProbeError(f"no hay pool en {db_path}") from exc
    result: dict = {
        "version": 1,
        "created_at": _iso(moment),
        "region": str(region).strip().upper(),
    }
    try:
        for name, wanted in (("primary", target), ("control", control_target)):
            guest = store.claim(conn, str(wanted), region=result["region"], now=moment)
            if guest is None:
                result[name] = {
                    "target": str(wanted),
                    "guest": "",
                    "status": "sin_capacidad",
                    "motivo": "sin_guest_libre",
                    "sent_at": _iso(moment),
                }
                continue
            try:
                result[name] = _send_once(
                    client=client,
                    counter=counter,
                    conn=conn,
                    guest_uid=guest,
                    target=str(wanted),
                    region=result["region"],
                    moment=moment,
                    wait=wait,
                    wait_seconds=wait_seconds,
                )
            finally:
                store.release(conn, guest, now=moment)
    finally:
        conn.close()
    return result


def verdict(brazo1: dict, brazo2: dict) -> tuple[str, str]:
    """``("si"|"no", motivo)``. Solo el conjunto completo autoriza un ``si``."""
    if brazo1.get("status") != "aceptado":
        return "no", str(brazo1.get("motivo") or "sin_respuesta")
    if brazo1.get("delta") is None:
        return "no", "sin_contador"
    if not (isinstance(brazo1.get("delta"), int) and brazo1["delta"] >= 1):
        return "no", "sin_cambio"
    if brazo2.get("status") != "aceptado":
        return "no", str(brazo2.get("motivo") or "control_sin_respuesta")
    return "si", ""


def arm_b(
    *,
    client,
    counter,
    state: dict,
    now: dt.datetime | None = None,
    wait=None,
    wait_seconds: float = 30.0,
    new_target: str = "",
) -> dict:
    """Los mismos guests: re-like al mismo target y like a uno nuevo."""
    moment = now or _utcnow()
    wait = wait or time.sleep
    primary = state.get("primary") or {}
    control = state.get("control") or {}
    guest1 = str(primary.get("guest") or "")
    target1 = str(primary.get("target") or "")
    guest2 = str(control.get("guest") or "")
    target2 = str(control.get("target") or "")
    if not guest1 or not target1 or not guest2 or not target2:
        raise ProbeError("el estado del brazo A esta incompleto")
    region = str(state.get("region") or "").strip().upper()
    fresh_target = str(new_target or "").strip()
    if not fresh_target:
        fresh_target = str(int(target2) + 1) if target2.isdigit() else f"{target2}0"

    try:
        conn = store.connect(state.get("db") or None, create=False)
    except (FileNotFoundError, OSError) as exc:
        raise ProbeError("no hay pool: pasa --db al brazo b") from exc
    try:
        brazo1 = _send_once(
            client=client,
            counter=counter,
            conn=conn,
            guest_uid=guest1,
            target=target1,
            region=region,
            moment=moment,
            wait=wait,
            wait_seconds=wait_seconds,
        )
        brazo2 = _send_once(
            client=client,
            counter=counter,
            conn=conn,
            guest_uid=guest2,
            target=fresh_target,
            region=region,
            moment=moment,
            wait=wait,
            wait_seconds=wait_seconds,
        )
    finally:
        conn.close()

    answer, motivo = verdict(brazo1, brazo2)
    return {
        "arm": "b",
        "re_like": answer,
        "motivo": motivo,
        "brazo1": brazo1,
        "brazo2": brazo2,
        "guests": [mask_guest(guest1), mask_guest(guest2)],
        "at": _iso(moment),
    }


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    path.chmod(0o600)


def load_state(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProbeError(f"estado ilegible: {path}") from exc
    if not isinstance(data, dict) or "primary" not in data:
        raise ProbeError("el estado no tiene brazo A")
    return data


def _build_client(config: str | None) -> GarenaClient:
    return GarenaClient(endpoints_path=config, timeout=15.0, retries=0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Probe de re-like (T-33)")
    parser.add_argument("--arm", choices=("a", "b"), required=True)
    parser.add_argument("--uid", default="", help="target del brazo 1 (arm a)")
    parser.add_argument("--control-uid", default="", help="target de control (arm a)")
    parser.add_argument("--new-target", default="", help="target nuevo del control (arm b)")
    parser.add_argument("--db", default="", help="guests.db")
    parser.add_argument("--state", required=True, help="fichero JSON del probe")
    parser.add_argument("--region", default="BR")
    parser.add_argument("--wait", type=float, default=30.0)
    parser.add_argument("--config", default=None, help="YAML de endpoints")
    args = parser.parse_args(argv)

    state_path = Path(args.state)
    client = _build_client(args.config)
    from app.guests.counter import IndependentCounter

    # El contador necesita la misma config que el cliente: sin ella comprobarla
    # independencia contra config/garena.yaml (pendiente) y no leeria nada.
    counter = IndependentCounter(client=client, endpoints_path=args.config)

    try:
        if args.arm == "a":
            if not str(args.uid).isdigit():
                print("--uid debe ser numerico para el brazo A", file=sys.stderr)
                return EXIT_NO_STATE
            control = args.control_uid or str(int(args.uid) + 1)
            state = arm_a(
                client=client,
                counter=counter,
                db_path=args.db or None,
                target=args.uid,
                control_target=control,
                region=args.region,
                wait_seconds=args.wait,
            )
            save_state(state_path, state)
            ok = all(
                state[name].get("status") == "aceptado" for name in ("primary", "control")
            )
            print(
                json.dumps(
                    {
                        "arm": "a",
                        "state": str(state_path),
                        "primary": {**state["primary"], "guest": mask_guest(state["primary"].get("guest", ""))},
                        "control": {**state["control"], "guest": mask_guest(state["control"].get("guest", ""))},
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return EXIT_YES if ok else EXIT_NO
        state = load_state(state_path)
        state.setdefault("db", args.db)
        result = arm_b(
            client=client,
            counter=counter,
            state=state,
            wait_seconds=args.wait,
            new_target=args.new_target,
        )
    except ProbeError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return EXIT_NO_STATE

    print(json.dumps(public_result(result), ensure_ascii=False, sort_keys=True))
    return EXIT_YES if result["re_like"] == "si" else EXIT_NO


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
