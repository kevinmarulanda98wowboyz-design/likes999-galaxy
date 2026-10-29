#!/usr/bin/env python3
"""Command-line control for the LIKES999 profile observer (M52).

This is the operator's entry point. It works the same in a terminal and under
Termux on Android; nothing here needs a network service of its own.

Commands
--------
    python -m scripts.profile_observer SELFTEST
    python -m scripts.profile_observer START   --uid U --region BR --mode real|lab
    python -m scripts.profile_observer STATUS
    python -m scripts.profile_observer SNAPSHOT
    python -m scripts.profile_observer MARK_START
    python -m scripts.profile_observer MARK_END
    python -m scripts.profile_observer REPORT
    python -m scripts.profile_observer STOP
    python -m scripts.profile_observer RUN    --ticks N     # bounded loop, in-process
    python -m scripts.profile_observer DAEMON --uid U ...   # long-running, in-process
    python -m scripts.profile_observer RESUME --uid U ...   # continue after a crash

How START works
---------------
``START`` launches a **detached background process** that runs the monitor loop
and writes its own PID file, then returns immediately. ``STATUS`` reads that PID
file and checks liveness in *this* runtime, so it never claims the session is
running because a command exited 0. While that process is alive, ``SNAPSHOT``,
``MARK_START``, ``MARK_END``, ``REPORT`` and ``STOP`` are routed through a
file-based control channel (``<dir>/control``) so a second terminal does not
write to the store concurrently. Pass ``--foreground`` to run START in-process
instead (used by tests).

Session state lives under ``--dir`` (default ``observer_session``). The store is
append-only JSONL and chained; see :mod:`app.forensic_store`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.profile_observer import (  # noqa: E402
    ObserverConfig,
    ObserverMode,
    ProfileObserver,
    SessionPaths,
    check_liveness,
)

DEFAULT_DIR = "observer_session"

#: Commands a live daemon should execute on our behalf, through the control file.
_ROUTABLE = {
    "SNAPSHOT", "MARK_START", "MARK_END", "REPORT", "STOP", "LAB_SET_LIKES",
    "RECORD_EVENT",
}


def _build(args) -> ProfileObserver:
    uid = args.uid or os.environ.get("LIKES999_OBSERVER_UID", "")
    region = args.region or os.environ.get("LIKES999_OBSERVER_REGION", "")
    mode = ObserverMode(args.mode)
    config = ObserverConfig(
        uid=uid,
        region=region,
        mode=mode,
        interval_seconds=args.interval,
        max_readings=args.max_readings,
        lab_initial_likes=args.lab_likes,
    )
    return ProfileObserver(SessionPaths(args.dir), config)


def _print(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _spawn_daemon(args) -> int:
    """Start a detached monitor process and return its PID."""
    log_path = Path(args.dir) / "daemon.log"
    Path(args.dir).mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-m", "scripts.profile_observer", "DAEMON",
        "--dir", args.dir,
        "--uid", args.uid,
        "--region", args.region,
        "--mode", args.mode,
        "--interval", str(args.interval),
        "--max-readings", str(args.max_readings),
        "--lab-likes", str(args.lab_likes),
    ]
    with open(log_path, "ab") as log:
        proc = subprocess.Popen(
            cmd,
            cwd=str(Path(__file__).resolve().parents[1]),
            stdout=log,
            stderr=log,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    # Give the daemon a moment to write its PID/state files before we report.
    for _ in range(60):
        time.sleep(0.05)
        if (Path(args.dir) / "observer.pid").exists():
            break
    return proc.pid


def _send_control(args, command: str, timeout: float = 15.0, **extra) -> dict | None:
    """Ask a live daemon to run a command; return its result or None on timeout."""
    paths = SessionPaths(args.dir).ensure()
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    cmd_file = paths.control / f"cmd-{stamp}-{os.getpid()}-{command}.json"
    result_file = cmd_file.with_name(cmd_file.name.replace("cmd-", "result-"))
    cmd_file.write_text(
        json.dumps({"command": command, "at": stamp, **extra}, ensure_ascii=False),
        encoding="utf-8",
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if result_file.exists():
            try:
                payload = json.loads(result_file.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                time.sleep(0.05)
                continue
            try:
                result_file.unlink()
            except OSError:
                pass
            return payload
        time.sleep(0.05)
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="profile_observer",
        description="Observador persistente de perfil (LIKES999, mision M52).",
    )
    parser.add_argument(
        "command",
        choices=[
            "START", "STATUS", "SNAPSHOT", "MARK_START", "MARK_END", "STOP",
            "REPORT", "SELFTEST", "RUN", "DAEMON", "RESUME", "LAB_SET_LIKES",
            "RECORD_EVENT",
        ],
        help="START|STATUS|SNAPSHOT|MARK_START|MARK_END|STOP|REPORT|SELFTEST|RUN|DAEMON|RESUME|LAB_SET_LIKES|RECORD_EVENT",
    )
    parser.add_argument("--dir", default=DEFAULT_DIR, help="directorio de la sesion")
    parser.add_argument("--uid", default="", help="UID objetivo (obligatorio salvo SELFTEST/STATUS)")
    parser.add_argument("--region", default="", help="region, p.ej. BR")
    parser.add_argument("--mode", default="lab", choices=["real", "lab"], help="fuente: real o laboratorio")
    parser.add_argument("--interval", type=float, default=30.0, help="segundos entre lecturas (min 15)")
    parser.add_argument("--max-readings", type=int, default=0, help="limite de lecturas (0 = sin limite)")
    parser.add_argument("--lab-likes", type=int, default=1000, help="contador inicial del sandbox de laboratorio")
    parser.add_argument("--ticks", type=int, default=3, help="numero de lecturas en RUN")
    parser.add_argument("--likes", type=int, default=None, help="LAB_SET_LIKES: nuevo contador sintetico")
    parser.add_argument(
        "--text", default="", help="RECORD_EVENT: texto de la tarjeta aportada por el usuario"
    )
    parser.add_argument(
        "--text-file", default="", help="RECORD_EVENT: archivo con el texto de la tarjeta"
    )
    parser.add_argument(
        "--provenance", default="user_transcription",
        help="RECORD_EVENT: procedencia (user_transcription|user_screenshot|unknown)",
    )
    parser.add_argument("--source-ref", default="", help="RECORD_EVENT: enlace discord.com/channels/...")
    parser.add_argument("--bot-name", default="", help="RECORD_EVENT: nombre visible del bot")
    parser.add_argument("--captured-at", default="", help="RECORD_EVENT: fecha/hora de captura (UTC)")
    parser.add_argument(
        "--foreground", action="store_true",
        help="START en primer plano (no lanza un proceso en segundo plano)",
    )
    args = parser.parse_args(argv)

    command = args.command.upper()

    if command == "SELFTEST":
        if not args.uid:
            args.uid = "100000001"
        result = _build(args).selftest()
        _print(result)
        return 0 if result.get("ok") else 1

    if command == "DAEMON":
        if not args.uid:
            print("ERROR: DAEMON requiere --uid", file=sys.stderr)
            return 2
        observer = _build(args)
        observer.start()
        try:
            observer.run()
        except KeyboardInterrupt:
            pass
        finally:
            observer.stop()
        return 0

    if command == "RUN":
        if not args.uid:
            print("ERROR: RUN requiere --uid", file=sys.stderr)
            return 2
        observer = _build(args)
        observer.start()
        observer.run(max_ticks=args.ticks, sleep=lambda _s: None)
        return 0

    if command == "START":
        if not args.uid:
            print("ERROR: START requiere --uid", file=sys.stderr)
            return 2
        liveness = check_liveness(SessionPaths(args.dir))
        if liveness.alive:
            _print({"state": "YA_EJECUTANDO", "liveness": liveness.to_dict()})
            return 0
        if args.foreground:
            observer = _build(args)
            observer.start()
            _print(observer.status())
            return 0
        pid = _spawn_daemon(args)
        _print(
            {
                "started": True,
                "daemon_pid": pid,
                "dir": args.dir,
                "note": "Proceso en segundo plano; comprueba con STATUS.",
            }
        )
        return 0

    if command == "STATUS":
        _print(_build(args).status())
        return 0

    if command == "RECORD_EVENT":
        text = args.text
        if args.text_file:
            try:
                text = Path(args.text_file).read_text(encoding="utf-8")
            except OSError as exc:
                print(f"ERROR: no se pudo leer --text-file: {exc}", file=sys.stderr)
                return 2
        if not text.strip():
            print("ERROR: RECORD_EVENT requiere --text o --text-file", file=sys.stderr)
            return 2
        extra = {
            "text": text,
            "provenance": args.provenance,
            "captured_at": args.captured_at,
            "source_ref": args.source_ref,
            "bot_name": args.bot_name,
        }
        liveness = check_liveness(SessionPaths(args.dir))
        if liveness.alive:
            result = _send_control(args, command, **extra)
            if result is not None:
                _print(result)
                return 0
            print("ERROR: el proceso vivo no respondio al comando", file=sys.stderr)
            return 1
        _print(_build(args).handle(command, **extra))
        return 0

    # Everything else: if a live daemon owns the session, route through control.
    liveness = check_liveness(SessionPaths(args.dir))
    if command in _ROUTABLE and liveness.alive:
        extra = {"likes": args.likes} if command == "LAB_SET_LIKES" and args.likes is not None else {}
        result = _send_control(args, command, **extra)
        if result is not None:
            _print(result)
            return 0
        print("ERROR: el proceso vivo no respondio al comando", file=sys.stderr)
        return 1

    if not args.uid and command in ("MARK_START", "MARK_END", "SNAPSHOT", "REPORT", "RESUME"):
        print(f"ERROR: {command} requiere --uid", file=sys.stderr)
        return 2

    observer = _build(args)
    extra = {}
    if command == "LAB_SET_LIKES" and args.likes is not None:
        extra["likes"] = args.likes
    result = observer.handle(command, **extra)
    _print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
