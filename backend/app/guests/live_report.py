"""T-64 — informe del pedido real con procedencia y verificacion de endpoints.

`go_live.sh` ya medía el contador; lo que faltaba era decir **de dónde salió la
forma de cada endpoint** y no dejar que una ejecución sobre endpoints copiados
de repos se reportara como confirmada. Las dos reglas:

1. `verificado_en` se escribe en el YAML **solo** si el despacho devolvió un 2xx
   real (`status == "aceptado"`). Un error, un rechazo o un timeout no tocan el
   archivo: verificar exige que el servicio haya contestado.
2. La ejecución que **establece** la verificación no puede además cobrar. El
   veredicto se calcula con la procedencia tomada **antes** del despacho: si
   algún endpoint usado no estaba verificado al empezar, el pedido es una prueba
   técnica y se informa como no confirmado aunque el contador suba (podría haber
   subido por otro motivo).
"""

from __future__ import annotations

import datetime as dt
import os
import re
from pathlib import Path

from . import garena

#: Endpoints que un pedido real usa y cuya procedencia entra en el informe.
USED_ENDPOINTS = ("refresh", "like", "profile")

#: Estado del adaptador que corresponde a un 2xx real del servicio.
ACCEPTED = "aceptado"


def snapshot(path: str | Path | None = None) -> dict[str, dict]:
    """Procedencia y verificación de cada endpoint usado, en este instante."""
    status = garena.endpoints_status(path)
    return {
        name: {
            "procedencia": str(status[name].get("procedencia") or "desconocida"),
            "verificado": bool(status[name].get("verificado")),
            "verificado_en": str(status[name].get("verificado_en") or ""),
        }
        for name in USED_ENDPOINTS
        if name in status
    }


def _block_bounds(lines: list[str], name: str) -> tuple[int, int] | None:
    """Líneas [inicio, fin) del bloque ``  <name>:`` del YAML."""
    pattern = re.compile(rf"^  {re.escape(name)}:\s*(#.*)?$")
    for start, line in enumerate(lines):
        if not pattern.match(line.rstrip("\n")):
            continue
        for end in range(start + 1, len(lines)):
            if re.match(r"^  \S", lines[end]) or re.match(r"^[^\s#]", lines[end]):
                return start, end
        return start, len(lines)
    return None


def mark_verified(
    name: str,
    *,
    result_status: str,
    when: dt.datetime | None = None,
    path: str | Path | None = None,
) -> bool:
    """Escribe ``verificado_en`` solo tras un 2xx real. Devuelve si escribió.

    Nunca lanza: un fallo al anotar no puede tumbar una corrida en la que el
    servicio ya aceptó el pedido. El informe se construye con un ``snapshot``
    posterior, así que si la anotación falló se ve en el resultado.
    """
    if str(result_status or "").strip().lower() != ACCEPTED:
        return False
    target = Path(path) if path else Path(garena.default_path())
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return False
    lines = text.splitlines(keepends=True)
    bounds = _block_bounds(lines, name)
    if bounds is None:
        return False
    start, end = bounds
    block = lines[start:end]
    stamp = (when or dt.datetime.now(dt.timezone.utc)).astimezone(
        dt.timezone.utc
    ).isoformat(timespec="seconds")
    for index, line in enumerate(block):
        if re.match(r"^\s+verificado_en:", line):
            if line.split(":", 1)[1].strip().strip('"'):
                return False  # ya verificado: la fecha no se reescribe
            block[index] = f'    verificado_en: "{stamp}"\n'
            break
    else:
        position = 1
        for index, line in enumerate(block):
            if re.match(r"^\s+estado:", line):
                position = index + 1
                break
        block.insert(position, f'    verificado_en: "{stamp}"\n')
    updated = "".join(lines[:start] + block + lines[end:])
    if updated == text:
        return False
    try:
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(updated, encoding="utf-8")
        os.chmod(temporary, target.stat().st_mode)
        os.replace(temporary, target)
    except OSError:
        return False
    return True


def build_report(
    *,
    order_id: str,
    uid: str,
    region: str,
    solicitados: int,
    entregados: int,
    estado_adapter: str,
    detalle: str,
    contador_antes: int,
    contador_despues: int,
    procedencia_inicial: dict[str, dict],
) -> dict:
    """Informe final. ``confirmado`` exige contador **y** endpoints verificados."""
    solicitados = int(solicitados)
    entregados = int(entregados)
    delta = int(contador_despues) - int(contador_antes)
    sin_verificar = [
        name
        for name in USED_ENDPOINTS
        if name in procedencia_inicial and not procedencia_inicial[name]["verificado"]
    ]
    confirmado_por_contador = bool(delta >= entregados > 0)
    confirmado = confirmado_por_contador and not sin_verificar
    if sin_verificar:
        motivo = "endpoint_no_verificado:" + ",".join(sin_verificar)
    elif not confirmado_por_contador:
        motivo = "sin_delta_medido"
    else:
        motivo = ""
    return {
        "order_id": order_id,
        "uid": uid,
        "region": region,
        "solicitados": solicitados,
        "entregados": entregados,
        "estado_adapter": estado_adapter,
        "detalle": detalle,
        "contador_antes": int(contador_antes),
        "contador_despues": int(contador_despues),
        "delta": delta,
        # Se conserva el nombre anterior para no romper lectores existentes.
        "confirmado_por_contador": confirmado_por_contador,
        "confirmado": confirmado,
        "motivo_no_confirmado": motivo,
        "procedencia": {
            name: row["procedencia"] for name, row in procedencia_inicial.items()
        },
        "endpoints_verificados_al_inicio": {
            name: bool(row["verificado"]) for name, row in procedencia_inicial.items()
        },
    }


__all__ = ["ACCEPTED", "USED_ENDPOINTS", "build_report", "mark_verified", "snapshot"]
