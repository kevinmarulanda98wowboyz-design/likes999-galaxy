#!/usr/bin/env python3
"""Vigila ventanas horarias y la cola pendiente de la capa ``wire``.

Uso:
    python3 tools/harvest/window_watch.py
    python3 tools/harvest/window_watch.py --at 2026-12-12T03:00:00+00:00
    python3 tools/harvest/window_watch.py --state-dir /tmp/likes999-wire --json

No envía likes. Solo informa qué superficies están abiertas, cuándo abre la
siguiente y qué solicitudes esperan en la cola.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.wire.pending import PendingQueue  # noqa: E402
from backend.app.wire.windows import WindowSchedule  # noqa: E402

SURFACES = ("likeff", "likesff", "limitelike", "likesffx")


def _at(value: str) -> dt.datetime:
    if not value:
        return dt.datetime.now(dt.timezone.utc)
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="", help="Ruta de wire_windows.yaml")
    parser.add_argument("--at", default="", help="Momento ISO-8601 UTC")
    parser.add_argument("--state-dir", default="", help="Directorio de estado del pipeline")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    moment = _at(args.at)
    schedule = WindowSchedule.from_path(args.config or None)
    state_dir = Path(args.state_dir or "/tmp/likes999-wire")
    queue = PendingQueue(state_dir / "pending.json")
    surfaces = []
    for name in SURFACES:
        next_open = schedule.next_open(name, moment)
        surfaces.append(
            {
                "name": name,
                "open": schedule.is_open(name, moment),
                "next_open": next_open.isoformat() if next_open else None,
            }
        )
    report = {
        "at": moment.isoformat(),
        "surfaces": surfaces,
        "pending": queue.items(),
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    for item in surfaces:
        state = "ABIERTA" if item["open"] else "cerrada"
        print(f"{item['name']:12} {state:8} next_open={item['next_open'] or '-'}")
    if report["pending"]:
        print(f"cola: {len(report['pending'])} pendiente(s)")
        for item in report["pending"]:
            print(
                f"  {item.get('surface')} uid={item.get('uid')} "
                f"region={item.get('region')} reason={item.get('reason')}"
            )
    else:
        print("cola: vacía")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
