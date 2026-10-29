#!/usr/bin/env python3
"""LIKES999 GALAXY engine — the operator's command line (M59).

One entry point that wires the modules that already exist (the M52 observer, the
M54 experiment engine, the M58 readiness report) together with the new M59
pieces (persistent task queue, account registry, Android agent). It adds no new
provider and no new simulator: it drives what is there.

Commands
--------
    python -m scripts.galaxy_engine status
    python -m scripts.galaxy_engine doctor
    python -m scripts.galaxy_engine accounts list
    python -m scripts.galaxy_engine accounts add ALIAS --uid U --region BR
    python -m scripts.galaxy_engine observe --uid U --region BR [--mode lab|real]
    python -m scripts.galaxy_engine report --latest
    python -m scripts.galaxy_engine tasks list

Run from the ``backend/`` directory (or from the repository root as
``python -m backend.scripts.galaxy_engine ...``). State lives under ``--home``
(default ``$LIKES999_HOME`` or ``~/.likes999``) and never holds a secret.

Honesty rules baked in
----------------------
* ``observe`` in ``real`` mode reports the block when no authorized source is
  configured; it never fabricates a reading.
* Nothing here dispatches a like. The dispatch path stays behind the service
  gate and the dry-run flag.
* A command that is blocked prints ``bloqueado`` and exits non-zero; it never
  prints success it did not achieve.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.account_registry import AccountRegistry, AccountRegistryError  # noqa: E402
from app.android_agent import AndroidAgent  # noqa: E402
from app.config import settings  # noqa: E402
from app.discrepancy_classifier import (  # noqa: E402
    DiscrepancyContext,
    classify,
    summarize,
)
from app.event_trace import Provenance  # noqa: E402
from app.guided_session import (  # noqa: E402
    DECLARED_STEPS,
    GuidedSession,
    SessionError,
    SessionStore,
    begin,
    finish,
    record_step,
)
from app.integration_readiness import assess_readiness  # noqa: E402
from app.root_cause_investigation import (  # noqa: E402
    build_report as build_root_cause_report,
    render_markdown as render_root_cause_markdown,
)
from app.traffic_lab import sha256_file  # noqa: E402
from app.profile_observer import (  # noqa: E402
    ObserverConfig,
    ObserverMode,
    ProfileObserver,
    SessionPaths,
)
from app.task_queue import TaskQueue  # noqa: E402

ENGINE_VERSION = "1.0.0"
EXIT_OK = 0
EXIT_BLOCKED = 3
EXIT_ERROR = 1


# --------------------------------------------------------------------------- #
# State layout
# --------------------------------------------------------------------------- #
def _home(args) -> Path:
    root = args.home or os.environ.get("LIKES999_HOME") or str(Path.home() / ".likes999")
    path = Path(root)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _session_paths(home: Path, uid: str) -> SessionPaths:
    return SessionPaths(home / "sessions" / f"uid-{uid}")


def _emit(payload: dict) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


# --------------------------------------------------------------------------- #
# status
# --------------------------------------------------------------------------- #
def cmd_status(args) -> int:
    home = _home(args)
    readiness = assess_readiness()
    queue = TaskQueue(home / "tasks.db")
    observer_state = ""
    last_session = ""
    sessions_dir = home / "sessions"
    if sessions_dir.exists():
        candidates = sorted(p for p in sessions_dir.iterdir() if p.is_dir())
        if candidates:
            last_session = candidates[-1].name
            state_file = candidates[-1] / "state.json"
            if state_file.exists():
                try:
                    observer_state = json.loads(state_file.read_text(encoding="utf-8")).get("state", "")
                except (ValueError, OSError):
                    observer_state = ""
    _emit(
        {
            "engine_version": ENGINE_VERSION,
            "execution": {
                "dry_run": bool(settings.dry_run),
                "active_provider": settings.active_provider,
                "profile_resolver": settings.profile_resolver,
                "environment": settings.environment,
            },
            "provider_readiness": readiness.to_dict(),
            "observer": {
                "home": str(home),
                "last_session": last_session,
                "state": observer_state,
            },
            "tasks": queue.stats(),
            "verdict": (
                "bloqueado" if not readiness.ready_for_real_dispatch else "operativo"
            ),
            "note": (
                "El motor gestiona y observa. No envia likes: no hay proveedor "
                "autorizado y el dry-run sigue activo."
            ),
        }
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
# doctor
# --------------------------------------------------------------------------- #
def _check(name: str, ok: bool, detail: str, *, blocking: bool = False) -> dict:
    return {"name": name, "ok": bool(ok), "detail": detail, "blocking": blocking}


def cmd_doctor(args) -> int:
    home = _home(args)
    checks: list[dict] = []

    checks.append(
        _check(
            "python",
            sys.version_info >= (3, 10),
            f"{sys.version.split()[0]} (>=3.10 requerido)",
        )
    )

    # Dependencies: the engine itself needs none beyond the stdlib + SQLite.
    for module in ("sqlite3", "json", "hashlib"):
        try:
            __import__(module)
            checks.append(_check(f"modulo:{module}", True, "importable"))
        except Exception as exc:  # noqa: BLE001
            checks.append(_check(f"modulo:{module}", False, f"{type(exc).__name__}: {exc}", blocking=True))
    # httpx is optional: only the real HTTP transport needs it.
    try:
        import httpx  # noqa: F401

        checks.append(_check("modulo:httpx", True, "importable (transporte HTTP real disponible)"))
    except Exception:  # noqa: BLE001
        checks.append(
            _check("modulo:httpx", False, "no importable (solo afecta al transporte real)", blocking=False)
        )

    # Writable state directory.
    try:
        probe = home / ".doctor_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        checks.append(_check("estado_escribible", True, f"{home}"))
    except OSError as exc:
        checks.append(_check("estado_escribible", False, str(exc), blocking=True))

    # Registry and queue open cleanly.
    try:
        AccountRegistry(home / "accounts.json").list()
        checks.append(_check("registro_cuentas", True, "legible"))
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("registro_cuentas", False, f"{type(exc).__name__}: {exc}"))
    try:
        TaskQueue(home / "tasks.db").stats()
        checks.append(_check("cola_tareas", True, "abierta"))
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("cola_tareas", False, f"{type(exc).__name__}: {exc}", blocking=True))

    # Observer internals, without real traffic.
    try:
        obs = ProfileObserver(
            _session_paths(home, args.uid or "100000001"),
            ObserverConfig(uid=args.uid or "100000001", region=args.region or "BR", mode=ObserverMode.LAB),
        )
        selftest = obs.selftest()
        checks.append(
            _check("observador", selftest["ok"], f"estado={selftest['state']}")
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("observador", False, f"{type(exc).__name__}: {exc}"))

    # Android: report what is available, never assume.
    agent = AndroidAgent()
    android = agent.device_info()
    checks.append(
        _check(
            "android",
            android["is_android"],
            android.get("note", f"release={android.get('android_release', '')}"),
        )
    )

    # Provider readiness: the external blocker, reported as its own kind.
    readiness = assess_readiness()
    checks.append(
        _check(
            "proveedor_autorizado",
            readiness.ready_for_real_dispatch,
            readiness.blocking_reason,
            blocking=True,
        )
    )

    blocking = [c for c in checks if c["blocking"] and not c["ok"]]
    _emit(
        {
            "engine_version": ENGINE_VERSION,
            "checks": checks,
            "blocking_failures": [c["name"] for c in blocking],
            "ok": not blocking,
            "note": (
                "doctor no modifica datos: solo lee configuracion, abre estado en "
                "modo lectura/escritura de sonda y no hace trafico externo."
            ),
        }
    )
    return EXIT_BLOCKED if blocking else EXIT_OK


# --------------------------------------------------------------------------- #
# accounts
# --------------------------------------------------------------------------- #
def cmd_accounts(args) -> int:
    home = _home(args)
    registry = AccountRegistry(home / "accounts.json")
    alias = args.alias or getattr(args, "alias_pos", "") or ""
    if args.action == "list":
        accounts = registry.list()
        _emit(
            {
                "accounts": [a.to_dict() for a in accounts],
                "count": len(accounts),
                "note": "Solo alias, UID y region. Este registro no guarda credenciales.",
            }
        )
        return EXIT_OK
    if args.action == "add":
        try:
            account = registry.add(
                alias, uid=args.uid, region=args.region, label=args.label
            )
        except AccountRegistryError as exc:
            _emit({"ok": False, "code": exc.code, "message": exc.message})
            return EXIT_ERROR
        _emit({"ok": True, "account": account.to_dict()})
        return EXIT_OK
    if args.action == "remove":
        removed = registry.remove(alias)
        _emit({"ok": removed, "alias": alias})
        return EXIT_OK if removed else EXIT_ERROR
    _emit({"ok": False, "message": f"accion desconocida: {args.action}"})
    return EXIT_ERROR


# --------------------------------------------------------------------------- #
# observe
# --------------------------------------------------------------------------- #
def cmd_observe(args) -> int:
    home = _home(args)
    uid = str(args.uid or "").strip()
    region = str(args.region or "").strip().upper()
    if not uid.isdigit():
        _emit({"ok": False, "code": "uid_invalido", "message": "El UID debe ser numerico."})
        return EXIT_ERROR

    mode = ObserverMode(args.mode)
    paths = _session_paths(home, uid)
    observer = ProfileObserver(
        paths,
        ObserverConfig(
            uid=uid,
            region=region,
            mode=mode,
            interval_seconds=max(15.0, args.interval),
        ),
    )
    source_info = observer.source_describe()
    source_is_real = bool(source_info.get("returns_real_data")) and bool(source_info.get("configured"))

    if mode is ObserverMode.REAL and not source_is_real:
        _emit(
            {
                "ok": False,
                "code": "fuente_real_no_configurada",
                "uid": uid,
                "region": region,
                "mode": mode.value,
                "source": source_info,
                "message": (
                    "No hay fuente de perfil real y autorizada configurada. No se "
                    "inventa ninguna lectura; usa --mode lab o configura una fuente."
                ),
            }
        )
        return EXIT_BLOCKED

    # Run under a queued task so a restart cannot double an observation.
    queue = TaskQueue(home / "tasks.db")
    key = f"observe:{uid}:{region}:{mode.value}:{args.ticks}"
    task, created = queue.enqueue(
        "observe",
        idempotency_key=key,
        timeout_seconds=max(60, int(args.interval) * (args.ticks + 1)),
        provenance=Provenance.REAL if source_is_real else Provenance.SANDBOX,
        synthetic=not source_is_real,
    )
    if not created and task.state in ("completada",):
        _emit(
            {
                "ok": True,
                "task": task.to_dict(),
                "reused": True,
                "message": "Ya existe una observacion identica completada; se devuelve su resultado.",
            }
        )
        return EXIT_OK

    queue.claim(task.id)
    readings = []
    try:
        for _ in range(max(1, args.ticks)):
            reading = observer.snapshot(reason="galaxy_engine")
            readings.append(reading.to_dict())
        report = observer.report()
        summary = {
            "ok": True,
            "task_id": task.id,
            "uid": uid,
            "region": region,
            "mode": mode.value,
            "source": source_info,
            "synthetic": not source_is_real,
            "readings": readings,
            "report": report,
        }
        queue.complete(task.id, result={"readings": len(readings), "state": report.get("state")})
    except Exception as exc:  # noqa: BLE001
        queue.fail(task.id, f"{type(exc).__name__}: {exc}", uncertain=True)
        _emit({"ok": False, "task_id": task.id, "error": str(exc), "code": "observacion_fallida"})
        return EXIT_ERROR

    _emit(summary)
    return EXIT_OK


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #
def cmd_report(args) -> int:
    home = _home(args)
    sessions_dir = home / "sessions"
    if not sessions_dir.exists():
        _emit({"ok": False, "code": "sin_sesiones", "message": "No hay sesiones registradas."})
        return EXIT_ERROR
    candidates = sorted(p for p in sessions_dir.iterdir() if p.is_dir())
    if not candidates:
        _emit({"ok": False, "code": "sin_sesiones", "message": "No hay sesiones registradas."})
        return EXIT_ERROR
    session = candidates[-1]
    if args.uid:
        session = sessions_dir / f"uid-{args.uid}"
        if not session.exists():
            _emit({"ok": False, "code": "sesion_inexistente", "message": f"No existe la sesion {session.name}."})
            return EXIT_ERROR
    observer = ProfileObserver(
        SessionPaths(session),
        ObserverConfig(uid=session.name.replace("uid-", ""), region=args.region or "", mode=ObserverMode.LAB),
    )
    report = observer.report()
    _emit(
        {
            "ok": True,
            "session": session.name,
            "report": report,
            "files": report.get("report_files", {}),
            "note": "Un cambio observado es correlacion temporal, no una entrega confirmada.",
        }
    )
    return EXIT_OK


# --------------------------------------------------------------------------- #
# tasks
# --------------------------------------------------------------------------- #
def cmd_tasks(args) -> int:
    home = _home(args)
    queue = TaskQueue(home / "tasks.db")
    if args.action == "recover":
        _emit({"ok": True, **queue.recover()})
        return EXIT_OK
    tasks = queue.list(state=args.state, limit=args.limit)
    _emit({"tasks": [t.to_dict() for t in tasks], "count": len(tasks), "stats": queue.stats()})
    return EXIT_OK


# --------------------------------------------------------------------------- #
# M61 — guided session
# --------------------------------------------------------------------------- #
def cmd_session(args) -> int:
    home = _home(args)
    store = SessionStore(home)
    action = args.action

    if action == "list":
        _emit({"ok": True, "sessions": store.list()})
        return EXIT_OK

    if action == "begin":
        try:
            session = begin(
                store,
                args.trial,
                uid=args.uid,
                region=args.region,
                client_version=args.client_version,
                resume=args.resume,
            )
        except SessionError as exc:
            _emit({"ok": False, "code": exc.code, "message": exc.message})
            return EXIT_ERROR
        _emit({"ok": True, "session": session.to_dict()})
        return EXIT_OK

    if action == "show":
        try:
            session = store.load(args.trial)
        except SessionError as exc:
            _emit({"ok": False, "code": exc.code, "message": exc.message})
            return EXIT_ERROR
        _emit({"ok": True, "session": session.to_dict()})
        return EXIT_OK

    # step-style actions: mark, capture, finish, cancel
    try:
        session = store.load(args.trial)
    except SessionError as exc:
        _emit({"ok": False, "code": exc.code, "message": exc.message})
        return EXIT_ERROR

    if action in ("finish", "cancel"):
        try:
            payload = finish(store, session, cancel=(action == "cancel"))
        except SessionError as exc:
            _emit({"ok": False, "code": exc.code, "message": exc.message})
            return EXIT_ERROR
        _emit({"ok": True, "session": payload})
        return EXIT_OK

    step = args.step or action
    payload = {}
    if action == "capture":
        if not args.path:
            _emit({"ok": False, "code": "ruta_requerida", "message": "Indica --path de la captura."})
            return EXIT_ERROR
        p = Path(args.path)
        if not p.exists():
            _emit({"ok": False, "code": "archivo_inexistente", "message": f"No existe {p}."})
            return EXIT_ERROR
        payload = {"capture_path": str(p), "sha256": sha256_file(p), "size_bytes": p.stat().st_size}
    if action == "contador_actualizado":
        if args.likes is None:
            _emit({"ok": False, "code": "valor_requerido", "message": "Indica --likes."})
            return EXIT_ERROR
        payload = {"likes": args.likes, "source": args.source, "independent": bool(args.independent)}
    if action in DECLARED_STEPS:
        payload = {"declared": True, "note": args.note}

    try:
        event, created = record_step(store, session, step, detail=args.note, payload=payload)
    except SessionError as exc:
        _emit({"ok": False, "code": exc.code, "message": exc.message})
        return EXIT_ERROR
    _emit(
        {
            "ok": True,
            "created": created,
            "reused": not created,
            "event": event.to_dict(),
            "session_state": session.state,
            "note": (
                "Un paso declarado por el usuario NO es un evento observado de forma "
                "independiente; se guardan por separado."
            ),
        }
    )
    return EXIT_OK


def cmd_diagnose(args) -> int:
    """Classify the discrepancies of one session (or a standalone context)."""
    home = _home(args)
    ctx = DiscrepancyContext(
        visual_likes=args.visual_likes,
        reading_likes=args.reading_likes,
        reading_age_seconds=args.reading_age,
        reading_provenance=args.provenance or None,
        independent_reading=(None if args.independent is None else args.independent),
        declared_region=args.region or None,
        returned_region=args.returned_region or None,
        requested_uid=args.uid or None,
        returned_uid=args.returned_uid or None,
        http_status=args.http_status,
        app_error=args.app_error or None,
        outcome_uncertain=(None if args.uncertain is None else args.uncertain),
        process_running=(None if args.process_running is None else args.process_running),
        session_evidence=(None if args.session_evidence is None else args.session_evidence),
        ui_event=(None if args.ui_event is None else args.ui_event),
        counter_changed=(None if args.counter_changed is None else args.counter_changed),
        connection_attributed=(None if args.attributed is None else args.attributed),
    )
    if args.session:
        try:
            session = SessionStore(home).load(args.session)
        except SessionError as exc:
            _emit({"ok": False, "code": exc.code, "message": exc.message})
            return EXIT_ERROR
        ctx = _context_from_session(session, ctx)

    readiness = assess_readiness()
    if ctx.real_source_configured is None:
        ctx = DiscrepancyContext(**{**ctx.__dict__, "real_source_configured": readiness.ready_for_real_dispatch})
    found = classify(ctx)
    _emit(
        {
            "ok": True,
            "command": "diagnose",
            "summary": summarize(found),
            "discrepancies": [d.to_dict() for d in found],
            "readiness": readiness.to_dict(),
        }
    )
    return EXIT_OK


def _context_from_session(session: GuidedSession, base: DiscrepancyContext) -> DiscrepancyContext:
    """Fill what the session can prove: declared vs observed, counters, source."""
    data = base.__dict__.copy()
    data["requested_uid"] = data["requested_uid"] or (session.uid or None)
    data["declared_region"] = data["declared_region"] or (session.region or None)
    data["ui_event"] = session.has_step("pulsacion_like") or data["ui_event"]
    counters = [e for e in session.events if e.step == "contador_actualizado"]
    if counters:
        last = counters[-1]
        data["reading_likes"] = data["reading_likes"] if data["reading_likes"] is not None else last.payload.get("likes")
        data["independent_reading"] = (
            data["independent_reading"] if data["independent_reading"] is not None
            else bool(last.payload.get("independent"))
        )
        data["reading_source_key"] = last.payload.get("source")
    if data["counter_changed"] is None and len(counters) >= 2:
        data["counter_changed"] = counters[0].payload.get("likes") != counters[-1].payload.get("likes")
    if data["counter_changed"] is None and counters and session.has_step("pulsacion_like"):
        # A single counter read after a declared press cannot show a change.
        data["counter_changed"] = False
    return DiscrepancyContext(**data)


def cmd_investigate(args) -> int:
    """Root-cause investigation report (Fase 4-6)."""
    home = _home(args)
    report = build_root_cause_report()
    out_dir = Path(args.out) if args.out else home / "investigation"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "root_cause_report.json"
    md_path = out_dir / "root_cause_report.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_root_cause_markdown(report), encoding="utf-8")
    _emit(
        {
            "ok": True,
            "command": "investigate",
            "matrix_by_state": report["matrix_by_state"],
            "invariants": report["invariants"],
            "conclusion": report["conclusion"],
            "files": {
                "json": str(json_path),
                "markdown": str(md_path),
                "json_sha256": sha256_file(json_path),
                "markdown_sha256": sha256_file(md_path),
            },
        }
    )
    return EXIT_OK


def cmd_catalog(args) -> int:
    """M62: catalogo de proveedores investigados (solo lectura, con evidencia)."""
    from app.providers.discovery import SEEN, by_key, catalog, comparable

    if args.key:
        record = by_key(args.key)
        if record is None:
            _emit({"ok": False, "command": "catalog", "error": "clave_desconocida", "key": args.key})
            return EXIT_BLOCKED
        _emit({"ok": True, "command": "catalog", "observed_at": SEEN, "record": record.to_dict()})
        return EXIT_OK

    rows = comparable()
    _emit(
        {
            "ok": True,
            "command": "catalog",
            "observed_at": SEEN,
            "count": len(rows),
            "integrables_hoy": sum(1 for r in rows if r["integrates_today"]),
            "providers": rows,
        }
    )
    return EXIT_OK


def cmd_normalize(args) -> int:
    """M62: normaliza una respuesta de proveedor y emite un veredicto honesto."""
    from app.providers.normalization_pipeline import run as run_pipeline
    from app.providers.response_schema import explain_fields

    if args.fields:
        _emit({"ok": True, "command": "normalize", "fields": explain_fields()})
        return EXIT_OK

    payload = _load_payload(args)
    if payload is None:
        _emit({"ok": False, "command": "normalize", "error": "json_invalido"})
        return EXIT_BLOCKED

    independent = bool(args.before_independent or args.after_independent)
    result = run_pipeline(
        payload,
        uid=args.uid,
        region=args.region,
        before=args.before,
        after=args.after,
        before_independent=args.before_independent,
        after_independent=args.after_independent,
    )
    _emit({"ok": True, "command": "normalize", "independent_readings": independent, **result.to_dict()})
    return EXIT_OK


def cmd_player_info(args) -> int:
    """M62B: normaliza Player Info (REST o TCP) y declara su procedencia."""
    from app.providers.player_info import SOURCES, normalize_player_info

    if args.fields:
        _emit(
            {
                "ok": True,
                "command": "player-info",
                "sources": list(SOURCES),
                "carries_like_counter": {"rest_profile": False, "tcp_profile": True},
                "note": (
                    "rest_profile (REST /api/v1/info) da identidad, nivel, rango y clan; "
                    "el ejemplo publicado no trae likes. tcp_profile (GetPlayerPersonalShow) "
                    "si trae AccountInfo.Likes."
                ),
            }
        )
        return EXIT_OK

    payload = _load_payload(args)
    if payload is None:
        _emit({"ok": False, "command": "player-info", "error": "json_invalido"})
        return EXIT_BLOCKED
    try:
        info = normalize_player_info(payload, source=args.source or None)
    except ValueError as exc:
        _emit({"ok": False, "command": "player-info", "error": str(exc)})
        return EXIT_BLOCKED
    _emit({"ok": True, "command": "player-info", "player": info.to_dict()})
    return EXIT_OK


def cmd_key_origin(args) -> int:
    """M62B: clasifica QUE es una 'API key' segun la evidencia aportada."""
    from app.providers.key_provenance import KEY_KINDS, classify_key, may_authorize_likes

    if args.fields:
        from app.providers.key_provenance import AUTHORIZES

        _emit({"ok": True, "command": "key-origin", "kinds": list(KEY_KINDS), "authorizes": AUTHORIZES})
        return EXIT_OK
    if not args.text:
        _emit({"ok": False, "command": "key-origin", "error": "texto_requerido"})
        return EXIT_BLOCKED
    verdict = classify_key(args.text)
    _emit(
        {
            "ok": True,
            "command": "key-origin",
            "verdict": verdict.to_dict(),
            "may_authorize_likes": may_authorize_likes(verdict),
        }
    )
    return EXIT_OK


def cmd_clan_method(args) -> int:
    """M62B: metodo del clan, con nivel de evidencia por afirmacion."""
    from app.providers.clan_method import (
        demonstrated,
        hypotheses,
        method_claims,
        unevidenced,
    )

    _emit(
        {
            "ok": True,
            "command": "clan-method",
            "claims": [c.to_dict() for c in method_claims()],
            "counts": {
                "demostrado": len(demonstrated()),
                "hipotesis_plausible": len(hypotheses()),
                "sin_evidencia": len(unevidenced()),
            },
        }
    )
    return EXIT_OK


def _load_payload(args) -> dict | None:
    """Read the payload from --json or --file. Never invents a value."""
    raw = ""
    if getattr(args, "json", ""):
        raw = args.json
    elif getattr(args, "file", ""):
        try:
            raw = Path(args.file).read_text(encoding="utf-8")
        except OSError:
            return None
    else:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


# --------------------------------------------------------------------------- #
# parser
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="galaxy_engine", description="LIKES999 GALAXY engine (M59)")
    parser.add_argument("--home", default="", help="directorio de estado (por defecto ~/.likes999)")
    parser.add_argument("--uid", default="", help="UID objetivo (algunos comandos)")
    parser.add_argument("--region", default="", help="region, p.ej. BR")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="modo de ejecucion, proveedor y estado de servicios")
    sub.add_parser("doctor", help="comprueba dependencias, permisos y configuracion sin modificar datos")

    p_acc = sub.add_parser("accounts", help="registro de alias (sin credenciales)")
    p_acc.add_argument("action", choices=["list", "add", "remove"])
    p_acc.add_argument("alias_pos", nargs="?", default="", help="alias (para add/remove)")
    p_acc.add_argument("--alias", default="")
    p_acc.add_argument("--uid", default="")
    p_acc.add_argument("--region", default="")
    p_acc.add_argument("--label", default="")

    p_obs = sub.add_parser("observe", help="inicia una observacion permitida")
    p_obs.add_argument("--uid", required=True)
    p_obs.add_argument("--region", default="")
    p_obs.add_argument("--mode", choices=["lab", "real"], default="lab")
    p_obs.add_argument("--ticks", type=int, default=2)
    p_obs.add_argument("--interval", type=float, default=15.0)

    p_rep = sub.add_parser("report", help="informe JSON/Markdown de la ultima observacion")
    p_rep.add_argument("--latest", action="store_true")
    p_rep.add_argument("--uid", default="")
    p_rep.add_argument("--region", default="")

    p_task = sub.add_parser("tasks", help="cola persistente de tareas")
    p_task.add_argument("action", choices=["list", "recover"], default="list", nargs="?")
    p_task.add_argument("--state", default="")
    p_task.add_argument("--limit", type=int, default=50)

    p_ses = sub.add_parser("session", help="sesion guiada: registra un ensayo paso a paso")
    p_ses.add_argument(
        "action",
        choices=["list", "begin", "show", "capture", "perfil_abierto", "pulsacion_like",
                 "resultado_visible", "error_visible", "contador_actualizado", "finish", "cancel"],
    )
    p_ses.add_argument("--trial", default="", help="identificador del ensayo")
    p_ses.add_argument("--uid", default="")
    p_ses.add_argument("--region", default="")
    p_ses.add_argument("--client-version", default="")
    p_ses.add_argument("--resume", action="store_true")
    p_ses.add_argument("--path", default="", help="ruta de la captura o registro")
    p_ses.add_argument("--note", default="")
    p_ses.add_argument("--step", default="", help="paso explicito (opcional)")
    p_ses.add_argument("--likes", type=int, default=None)
    p_ses.add_argument("--source", default="", help="fuente de la lectura de contador")
    p_ses.add_argument("--independent", action="store_true", help="la lectura es de una fuente independiente")

    p_diag = sub.add_parser("diagnose", help="clasifica discrepancias de un ensayo o contexto")
    p_diag.add_argument("--session", default="", help="ensayo del que tomar los datos")
    p_diag.add_argument("--uid", default="")
    p_diag.add_argument("--region", default="")
    p_diag.add_argument("--returned-region", default="")
    p_diag.add_argument("--returned-uid", default="")
    p_diag.add_argument("--visual-likes", type=int, default=None)
    p_diag.add_argument("--reading-likes", type=int, default=None)
    p_diag.add_argument("--reading-age", type=float, default=None)
    p_diag.add_argument("--provenance", default="")
    p_diag.add_argument("--independent", dest="independent", action="store_true", default=None)
    p_diag.add_argument("--no-independent", dest="independent", action="store_false")
    p_diag.add_argument("--http-status", type=int, default=None)
    p_diag.add_argument("--app-error", default="")
    p_diag.add_argument("--uncertain", dest="uncertain", action="store_true", default=None)
    p_diag.add_argument("--process-running", dest="process_running", action="store_true", default=None)
    p_diag.add_argument("--session-evidence", dest="session_evidence", action="store_true", default=None)
    p_diag.add_argument("--ui-event", dest="ui_event", action="store_true", default=None)
    p_diag.add_argument("--counter-changed", dest="counter_changed", action="store_true", default=None)
    p_diag.add_argument("--attributed", dest="attributed", action="store_true", default=None)

    p_inv = sub.add_parser("investigate", help="informe de causa raiz y matriz (M61)")
    p_inv.add_argument("--out", default="")

    p_cat = sub.add_parser("catalog", help="catalogo de proveedores investigados (M62, solo lectura)")
    p_cat.add_argument("--key", default="", help="muestra solo un proveedor por su clave")

    p_norm = sub.add_parser("normalize", help="normaliza una respuesta de proveedor (M62)")
    p_norm.add_argument("--json", default="", help="respuesta JSON del proveedor")
    p_norm.add_argument("--file", default="", help="archivo con la respuesta JSON")
    p_norm.add_argument("--before", type=int, default=None, help="contador previo (lectura independiente)")
    p_norm.add_argument("--after", type=int, default=None, help="contador posterior (lectura independiente)")
    p_norm.add_argument("--before-independent", action="store_true", help="el 'before' proviene de una fuente independiente")
    p_norm.add_argument("--after-independent", action="store_true", help="el 'after' proviene de una fuente independiente")
    p_norm.add_argument("--fields", action="store_true", help="explica que significa cada campo")

    p_pinfo = sub.add_parser("player-info", help="normaliza Player Info REST o TCP (M62B)")
    p_pinfo.add_argument("--json", default="", help="respuesta JSON del perfil")
    p_pinfo.add_argument("--file", default="", help="archivo con la respuesta JSON")
    p_pinfo.add_argument("--source", default="", choices=["", "rest_profile", "tcp_profile"], help="fuente declarada")
    p_pinfo.add_argument("--fields", action="store_true", help="explica las fuentes y quien trae el contador")

    p_key = sub.add_parser("key-origin", help="clasifica QUE es una 'API key' (M62B)")
    p_key.add_argument("--text", default="", help="descripcion/evidencia de la clave")
    p_key.add_argument("--fields", action="store_true", help="lista los tipos de clave y que autoriza cada uno")

    sub.add_parser("clan-method", help="metodo del clan con nivel de evidencia (M62B)")

    return parser


_DISPATCH = {
    "status": cmd_status,
    "doctor": cmd_doctor,
    "accounts": cmd_accounts,
    "observe": cmd_observe,
    "report": cmd_report,
    "tasks": cmd_tasks,
    "session": cmd_session,
    "diagnose": cmd_diagnose,
    "investigate": cmd_investigate,
    "catalog": cmd_catalog,
    "normalize": cmd_normalize,
    "player-info": cmd_player_info,
    "key-origin": cmd_key_origin,
    "clan-method": cmd_clan_method,
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = _DISPATCH.get(args.command)
    if handler is None:
        parser.error(f"comando desconocido: {args.command}")
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
