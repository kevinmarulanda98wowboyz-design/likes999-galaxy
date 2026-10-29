#!/usr/bin/env python3
"""LIKES999 Traffic Lab — command line (M60).

Local, offline analysis of packet captures and event logs. It runs the same in a
terminal and in Termux; it needs only the Python standard library.

Commands
--------
    python -m scripts.traffic_lab_cli analyze --pcap FILE
    python -m scripts.traffic_lab_cli compare --control A --action B --trial T [--mark ISO:label]
    python -m scripts.traffic_lab_cli report  --json REPORTS/trial_T.json
    python -m scripts.traffic_lab_cli patterns --json R1.json --json R2.json

State (task queue + forensic records) lives under ``--home`` (default
``$LIKES999_HOME`` or ``~/.likes999``). Nothing here contacts the network: the
lab reads files the operator already has.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.event_trace import Provenance  # noqa: E402
from app.forensic_store import ForensicStore  # noqa: E402
from app.task_queue import TaskQueue  # noqa: E402
from app.traffic_lab import (  # noqa: E402
    CaptureError,
    Finding,
    ManualMark,
    compare_trials,
    load_capture,
    repeated_patterns,
    render_markdown,
    sha256_file,
    write_report,
)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_BLOCKED = 3


def _home(args) -> Path:
    root = args.home or os.environ.get("LIKES999_HOME") or str(Path.home() / ".likes999")
    path = Path(root)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _emit(payload: dict) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def _parse_marks(args) -> list[ManualMark]:
    marks: list[ManualMark] = []
    for raw in args.mark or []:
        label, _, when = raw.rpartition(":") if raw.count(":") > 1 else (raw, "", "")
        # Accept "ISO:label" or "label:ISO"; detect which side is a timestamp.
        left, _, right = raw.partition(":")
        candidate = _epoch(left)
        if candidate is not None:
            marks.append(ManualMark(label=right or "marca", at=candidate))
            continue
        candidate = _epoch(right)
        if candidate is not None:
            marks.append(ManualMark(label=left or "marca", at=candidate))
            continue
        raise CaptureError("marca_invalida", f"No entiendo la marca '{raw}'; usa ISO:etiqueta.")
    if args.marks_file:
        for line in Path(args.marks_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            obj = json.loads(line)
            at = _epoch(str(obj.get("at") or ""))
            if at is None:
                continue
            marks.append(ManualMark(label=str(obj.get("label") or "marca"), at=at, tz=str(obj.get("tz") or "UTC")))
    return marks


def _epoch(text: str) -> float | None:
    from app.traffic_lab import _to_epoch  # narrow reuse of the parser helper

    value = _to_epoch(text)
    if value is not None:
        return value
    # A bare number is treated as epoch seconds (handy for synthetic captures).
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _record(home: Path, event: str, payload: dict) -> None:
    store = ForensicStore(home / "traffic_lab" / "records.jsonl")
    store.open()
    store.append(event, session_id="traffic_lab", at=payload.get("generated_at", ""), payload=payload)


# --------------------------------------------------------------------------- #
# analyze
# --------------------------------------------------------------------------- #
def cmd_analyze(args) -> int:
    try:
        capture = load_capture(args.pcap, max_bytes=args.max_mb * 1024 * 1024)
    except CaptureError as exc:
        _emit({"ok": False, "code": exc.code, "message": exc.message})
        return EXIT_ERROR
    _emit(
        {
            "ok": True,
            "command": "analyze",
            "capture": capture.to_dict(),
            "connections": [c.to_dict() for c in capture.connections],
            "note": (
                "Datos leidos del archivo. Los flujos cifrados son opacos y el DNS "
                "solo aparece si va en texto claro."
            ),
        }
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
# compare
# --------------------------------------------------------------------------- #
def cmd_compare(args) -> int:
    home = _home(args)
    try:
        control = load_capture(args.control, max_bytes=args.max_mb * 1024 * 1024)
        action = load_capture(args.action, max_bytes=args.max_mb * 1024 * 1024)
        marks = _parse_marks(args)
    except CaptureError as exc:
        _emit({"ok": False, "code": exc.code, "message": exc.message})
        return EXIT_ERROR
    except (ValueError, OSError) as exc:
        _emit({"ok": False, "code": "entrada_invalida", "message": str(exc)})
        return EXIT_ERROR

    queue = TaskQueue(home / "tasks.db")
    key = f"traffic:{args.trial}:{control.sha256[:16]}:{action.sha256[:16]}"
    task, created = queue.enqueue(
        "traffic_compare",
        idempotency_key=key,
        timeout_seconds=args.timeout,
        provenance=Provenance.SANDBOX,
        synthetic=True,
    )
    if not created and task.state == "completada":
        _emit({"ok": True, "reused": True, "task": task.to_dict(), "message": "Ensayo ya analizado."})
        return EXIT_OK

    queue.claim(task.id)
    try:
        report = compare_trials(
            args.trial, control, action, marks=marks, correlation_window=args.window
        )
        out_dir = Path(args.out) if args.out else home / "traffic_lab" / "reports"
        files = write_report(report, out_dir)
        payload = report.to_dict()
        payload["report_files"] = files
        _record(home, "traffic_trial", payload)
        queue.complete(task.id, result={"trial": args.trial, "new_connections": len(report.new_connections)})
    except Exception as exc:  # noqa: BLE001
        queue.fail(task.id, f"{type(exc).__name__}: {exc}", uncertain=False)
        _emit({"ok": False, "code": "analisis_fallido", "message": str(exc)})
        return EXIT_ERROR

    _emit({"ok": True, "task_id": task.id, "report": payload, "files": files})
    return EXIT_OK


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #
def cmd_report(args) -> int:
    path = Path(args.json)
    if not path.exists():
        _emit({"ok": False, "code": "informe_inexistente", "message": f"No existe {path}."})
        return EXIT_ERROR
    payload = json.loads(path.read_text(encoding="utf-8"))
    _emit(
        {
            "ok": True,
            "command": "report",
            "source": str(path),
            "sha256": sha256_file(path),
            "conclusion": payload.get("conclusion", ""),
            "findings": payload.get("findings", []),
            "limitations": payload.get("limitations", []),
            "markdown_preview": _preview(path.with_suffix(".md")),
        }
    )
    return EXIT_OK


def _preview(md_path: Path) -> str:
    if not md_path.exists():
        return ""
    return "\n".join(md_path.read_text(encoding="utf-8").splitlines()[:20])


# --------------------------------------------------------------------------- #
# patterns
# --------------------------------------------------------------------------- #
def cmd_patterns(args) -> int:
    reports = []
    for raw in args.json or []:
        path = Path(raw)
        if not path.exists():
            _emit({"ok": False, "code": "informe_inexistente", "message": f"No existe {path}."})
            return EXIT_ERROR
        data = json.loads(path.read_text(encoding="utf-8"))
        reports.append(data)
    if len(reports) < 2:
        _emit({"ok": False, "code": "pocos_ensayos", "message": "Se necesitan al menos 2 ensayos."})
        return EXIT_ERROR

    counts: dict[tuple, int] = {}
    for data in reports:
        seen = {
            (c["dst_ip"], c["dst_port"], c["protocol"]) for c in data.get("new_connections", [])
        }
        for key in seen:
            counts[key] = counts.get(key, 0) + 1

    patterns = [
        Finding(
            level="probable",
            kind="patron_repetido",
            detail=f"{ip}:{port}/{proto} aparecio como nueva en {n} de {len(reports)} ensayos",
            evidence={"dst_ip": ip, "dst_port": port, "protocol": proto, "trials": n},
        )
        for (ip, port, proto), n in sorted(counts.items(), key=lambda kv: -kv[1])
        if n >= args.min_trials
    ]
    _emit(
        {
            "ok": True,
            "command": "patterns",
            "trials": len(reports),
            "patterns": [p.to_dict() for p in patterns],
            "note": (
                "Un patron que se repite es PROBABLE, no demostrado: la repeticion "
                "temporal no prueba causalidad."
            ),
        }
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="traffic_lab_cli", description="LIKES999 Traffic Lab (M60)")
    parser.add_argument("--home", default="", help="directorio de estado (por defecto ~/.likes999)")
    parser.add_argument("--max-mb", type=int, default=64, help="tamano maximo de captura en MB")
    sub = parser.add_subparsers(dest="command", required=True)

    p_a = sub.add_parser("analyze", help="analiza una captura o registro")
    p_a.add_argument("--pcap", required=True)

    p_c = sub.add_parser("compare", help="compara control y accion")
    p_c.add_argument("--control", required=True)
    p_c.add_argument("--action", required=True)
    p_c.add_argument("--trial", required=True)
    p_c.add_argument("--mark", action="append", default=[], help="ISO:etiqueta (repetible)")
    p_c.add_argument("--marks-file", default="", help="JSONL con {at,label,tz}")
    p_c.add_argument("--window", type=float, default=10.0, help="ventana de correlacion en segundos")
    p_c.add_argument("--out", default="", help="directorio de informes")
    p_c.add_argument("--timeout", type=int, default=120)

    p_r = sub.add_parser("report", help="lee un informe JSON y su Markdown")
    p_r.add_argument("--json", required=True)

    p_p = sub.add_parser("patterns", help="detecta patrones repetidos entre ensayos")
    p_p.add_argument("--json", action="append", default=[])
    p_p.add_argument("--min-trials", type=int, default=2)

    return parser


_DISPATCH = {
    "analyze": cmd_analyze,
    "compare": cmd_compare,
    "report": cmd_report,
    "patterns": cmd_patterns,
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return _DISPATCH[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
