"""M54 — run one controlled Hyperlikes experiment, end to end.

This CLI orchestrates the M52 observer (the independent read) and the M54 engine
(the claim-vs-measurement comparison). It is deliberately a *single-event*
workflow: prepare, baseline, event, closing read, report.

It never dispatches a like and never creates accounts. In ``lab`` mode it reads a
local sandbox; in ``real`` mode it reads the configured, authorized profile
source. If no real source is configured, a ``real`` run reports the block instead
of faking a reading.

Examples
--------
::

    # Prepare a lab experiment and take the baseline.
    python -m scripts.experiment start --dir /tmp/e1 --uid 100000001 --region BR --mode lab

    # Record the provider message the user pasted.
    python -m scripts.experiment event --dir /tmp/e1 --text-file card.txt \
        --source-ref "https://discord.com/channels/<guild>/<channel>"

    # Take the closing read, finalize and export.
    python -m scripts.experiment close --dir /tmp/e1

    # One-shot read of the report.
    python -m scripts.experiment report --dir /tmp/e1
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.discord_events import DiscordEventProvenance, event_from_text  # noqa: E402
from app.experiment import (  # noqa: E402
    ExperimentEngine,
    ExperimentState,
    render_experiment_markdown,
)
from app.profile_observer import (  # noqa: E402
    ObserverConfig,
    ObserverMode,
    ProfileObserver,
    SessionPaths,
)
from app.profile_readings import Reading  # noqa: E402

DEFAULT_DIR = "observer_session"


def _observer(args) -> ProfileObserver:
    config = ObserverConfig(
        uid=args.uid,
        region=args.region,
        mode=ObserverMode(args.mode),
        interval_seconds=max(15.0, args.interval),
        stale_after_seconds=args.stale_after,
    )
    return ProfileObserver(SessionPaths(args.dir), config)


def _source_info(observer: ProfileObserver) -> dict:
    """Describe the read source without performing I/O."""
    return observer.source_describe()


def _source_is_real(info: dict) -> bool:
    """A source is *real* for an experiment only when it returns real data AND is
    actually configured. A capable-but-unconfigured source must never be treated
    as real, or a blocked run would look like a real one."""
    return bool(info.get("returns_real_data")) and bool(info.get("configured"))


def _engine(args, observer: ProfileObserver) -> ExperimentEngine:
    """Rebuild the engine from the session's records so runs are resumable."""
    real = _source_is_real(_source_info(observer))
    engine = ExperimentEngine(
        uid=args.uid,
        region=args.region,
        source_is_real=real,
        experiment_id=args.experiment_id or f"exp-{Path(args.dir).name}",
    )
    engine.begin()
    for reading in observer._all_readings():
        engine.add_reading(reading)
    for event in observer._events_from_store():
        engine.add_event(event)
    engine.close()
    return engine


def _export(args, engine: ExperimentEngine) -> dict:
    report = engine.finalize()
    paths = SessionPaths(args.dir).ensure()
    out_dir = Path(args.out) if args.out else paths.root / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{report.experiment_id}_{report.state.value.lower()}"
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    json_path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    md_path.write_text(render_experiment_markdown(report), encoding="utf-8")
    payload = report.to_dict()
    payload["export_files"] = {"json": str(json_path), "markdown": str(md_path)}
    return payload


def _print(payload: dict) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="experiment", description="M54 experimento controlado")
    parser.add_argument(
        "command",
        choices=["start", "event", "close", "report"],
        help="start (base) | event (mensaje) | close (lectura final) | report",
    )
    parser.add_argument("--dir", default=DEFAULT_DIR, help="directorio de la sesion")
    parser.add_argument("--uid", required=True, help="UID objetivo (cuenta propia autorizada)")
    parser.add_argument("--region", default="", help="region, p.ej. BR")
    parser.add_argument("--mode", choices=["lab", "real"], default="lab", help="fuente de lectura")
    parser.add_argument("--interval", type=float, default=15.0, help="segundos entre lecturas")
    parser.add_argument("--stale-after", type=int, default=900, help="antiguedad maxima de una lectura")
    parser.add_argument("--experiment-id", default="", help="identificador del experimento")
    parser.add_argument("--out", default="", help="directorio de exportacion")
    parser.add_argument("--text", default="", help="event: texto del mensaje del proveedor")
    parser.add_argument("--text-file", default="", help="event: archivo con el mensaje")
    parser.add_argument("--provenance", default="user_transcription", help="event: procedencia")
    parser.add_argument("--source-ref", default="", help="event: enlace discord.com/channels/...")
    parser.add_argument("--bot-name", default="", help="event: nombre visible del bot")
    parser.add_argument("--captured-at", default="", help="event: fecha/hora de captura (UTC)")
    args = parser.parse_args(argv)

    observer = _observer(args)

    if args.command == "start":
        if args.mode == "real" and not _source_is_real(_source_info(observer)):
            _print(
                {
                    "started": False,
                    "blocked": True,
                    "reason": "fuente_real_no_configurada",
                    "detail": (
                        "No hay fuente de perfil real y autorizada configurada. "
                        "Configura el endpoint de solo lectura (solo en backend) o usa "
                        "--mode lab para el laboratorio. No se simula una lectura real."
                    ),
                }
            )
            return 3
        observer.start()
        reading = observer.snapshot(reason="baseline")
        _print(
            {
                "started": True,
                "state": observer.status()["state"],
                "baseline_likes": reading.likes,
                "baseline_status": reading.status.value,
                "baseline_is_real": reading.is_real,
                "session_dir": args.dir,
            }
        )
        return 0

    if args.command == "event":
        text = args.text
        if args.text_file:
            try:
                text = Path(args.text_file).read_text(encoding="utf-8")
            except OSError as exc:
                print(f"ERROR: no se pudo leer --text-file: {exc}", file=sys.stderr)
                return 2
        if not text.strip():
            print("ERROR: event requiere --text o --text-file", file=sys.stderr)
            return 2
        result = observer.record_event(
            text=text,
            provenance=args.provenance,
            source_ref=args.source_ref,
            bot_name=args.bot_name,
            captured_at=args.captured_at,
        )
        fields = result.get("event", {}).get("fields", {})
        _print(
            {
                "recorded": result.get("recorded", False),
                "sha256": result.get("event", {}).get("source_sha256", ""),
                "declared": {
                    "before": fields.get("likes_before"),
                    "added": fields.get("likes_added"),
                    "after": fields.get("likes_after"),
                },
                "arithmetic": result.get("event", {}).get("arithmetic", {}),
                "state": ExperimentState.EVENTO_RECIBIDO.value,
            }
        )
        return 0

    if args.command == "close":
        reading = observer.snapshot(reason="closing")
        engine = _engine(args, observer)
        payload = _export(args, engine)
        payload["closing_likes"] = reading.likes
        payload["closing_is_real"] = reading.is_real
        _print(payload)
        return 0

    if args.command == "report":
        engine = _engine(args, observer)
        _print(_export(args, engine))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
