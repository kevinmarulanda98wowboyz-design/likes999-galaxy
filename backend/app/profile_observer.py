"""Persistent profile observer with temporal correlation and anomaly detection (M52).

The observer watches **one** player profile -- the user's own UID, configured
explicitly -- by taking periodic *read-only* counter readings. It never sends
likes, never opens a write path and never touches a credential. Its whole job is
to record what it could honestly see, when it saw it, and to say plainly what
that does and does not prove.

Why a separate process
----------------------
A single request cannot observe a window: it sees one value. Observing means
reading repeatedly across the user's own test, keeping a baseline before it,
and continuing after it ends. So the observer is a small daemon with a
file-based control channel (``control/`` command files plus a ``state.json``),
which works identically in a terminal and under Termux on Android where opening
a socket to a cloud process is not the same thing as running on the phone.

The honesty rules this module enforces
--------------------------------------
* **A live process is proven, not assumed.** ``STATUS`` reads the PID file and
  checks liveness in *this* runtime. It never reports ``EJECUTANDO`` because a
  command returned 0.
* **A real source is required to say ``ESPERANDO_PRUEBA``.** That state needs a
  configured real source *and* at least one valid real reading. Without a real
  source the real-mode session is ``BLOQUEADO_SIN_FUENTE_REAL``, and the lab
  mode is ``LABORATORIO_LISTO`` -- it never pretends to read the real profile.
* **Readings are honest objects.** See :mod:`app.profile_readings`: a 200 with
  an error body is not a reading, a missing counter is ``None`` and never ``0``,
  and identity is checked on every reading.
* **A change is not a cause.** The verdict comes from
  :mod:`app.temporal_correlation` and is never auto-elevated to confirmed.
* **The record is append-only and chained.** See :mod:`app.forensic_store`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import socket
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from .catalog import ItemCatalog
from .discord_events import (
    DiscordEvent,
    DiscordEventProvenance,
    compare_event_with_readings,
    detect_event_anomalies,
    event_from_text,
)
from .forensic_store import ForensicStore
from .player_profile import ProfileErrorCode, ProfileFetch, ProfileFetchStatus
from .profile_anomalies import Anomaly, detect_reading_anomalies
from .profile_readings import (
    DEFAULT_STALE_AFTER_SECONDS,
    Reading,
    ReadingStatus,
    reading_from_fetch,
)
from .profile_sandbox import ProfileSandbox, ProfileSandboxState
from .profile_source import HttpProfileSource, OfflineSampleProfileSource, ProfileSource
from .temporal_correlation import (
    DEFAULT_CORRELATION_WINDOW_SECONDS,
    Correlation,
    correlate,
)

#: Bumped when the on-disk layout changes incompatibly.
OBSERVER_VERSION = "1.0.0"

#: Lower bound on the polling interval. The observer is a guest on someone
#: else's service; it does not hammer it. One reading every 15s is already
#: attentive for a like counter that moves on human timescales.
MIN_INTERVAL_SECONDS = 15.0

#: Ceiling for the progressive backoff when the source errors or rate-limits.
MAX_INTERVAL_SECONDS = 900.0


class ObserverMode(str, Enum):
    """Which kind of source a session uses. Never inferred from a value."""

    #: A real, authorized remote source. Required for a real test.
    REAL = "real"
    #: A local loopback / sample source, clearly labelled as synthetic.
    LAB = "lab"


class ObserverState(str, Enum):
    """The observer's honest state. Each has a precise meaning."""

    #: Install and checks completed; no session running.
    PREPARADO = "PREPARADO"
    #: The process is alive and verifiable.
    EJECUTANDO = "EJECUTANDO"
    #: Alive, storage working, real source validated, at least one valid reading.
    ESPERANDO_PRUEBA = "ESPERANDO_PRUEBA"
    #: Synthetic mode ready; explicitly *not* reading the real profile.
    LABORATORIO_LISTO = "LABORATORIO_LISTO"
    #: No authorized, operational real source exists.
    BLOQUEADO_SIN_FUENTE_REAL = "BLOQUEADO_SIN_FUENTE_REAL"
    #: Session closed.
    DETENIDO = "DETENIDO"
    #: A session was started but its process is no longer alive and no STOP was
    #: recorded (a crash, a killed terminal, a reboot). Distinct from DETENIDO on
    #: purpose: an interrupted session can be RESUMEd without rewriting records,
    #: and the operator must be able to tell "closed" from "died".
    SESION_INTERRUMPIDA = "SESION_INTERRUMPIDA"


class Command(str, Enum):
    """The control commands the observer understands."""

    START = "START"
    STATUS = "STATUS"
    SNAPSHOT = "SNAPSHOT"
    MARK_START = "MARK_START"
    MARK_END = "MARK_END"
    STOP = "STOP"
    REPORT = "REPORT"
    SELFTEST = "SELFTEST"
    #: Continue an interrupted session without duplicating or rewriting records.
    RESUME = "RESUME"
    #: Lab-only: change the synthetic authority's counter. This models an
    #: *external* actor moving the value (the M46 experiment). It is refused in
    #: real mode and it never sends a like: it only changes a local test double.
    LAB_SET_LIKES = "LAB_SET_LIKES"
    #: Record a Hyperlikes card the user supplied (authorized route). The event
    #: is stored with its provenance; it is never treated as a live read.
    RECORD_EVENT = "RECORD_EVENT"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(moment: dt.datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc).isoformat()


def _runtime() -> str:
    """Best-effort name of the runtime we are in. Reported, never assumed."""
    if "ANDROID_ROOT" in os.environ or "com.termux" in os.environ.get("PREFIX", ""):
        return "termux-android"
    if os.environ.get("LIKES999_CLOUD"):
        return "cloud"
    return "linux"


@dataclass(frozen=True)
class ObserverConfig:
    """Everything a session needs, all explicit."""

    uid: str
    region: str
    mode: ObserverMode = ObserverMode.LAB
    interval_seconds: float = 30.0
    max_readings: int = 0  # 0 = no limit
    stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS
    correlation_window_seconds: int = DEFAULT_CORRELATION_WINDOW_SECONDS
    #: For lab mode only: the synthetic counter the sandbox starts from.
    lab_initial_likes: int = 1000

    def normalised_interval(self) -> float:
        return max(MIN_INTERVAL_SECONDS, float(self.interval_seconds))

    def to_dict(self) -> dict:
        return {
            "uid": self.uid,
            "region": self.region,
            "mode": self.mode.value,
            "interval_seconds": self.normalised_interval(),
            "max_readings": self.max_readings,
            "stale_after_seconds": self.stale_after_seconds,
            "correlation_window_seconds": self.correlation_window_seconds,
        }


class SessionPaths:
    """The files of one session directory. Layout is part of the contract."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root)
        self.records = self.root / "records.jsonl"
        self.state = self.root / "state.json"
        self.pid = self.root / "observer.pid"
        self.marks = self.root / "marks.json"
        self.control = self.root / "control"
        self.reports = self.root / "reports"

    def ensure(self) -> "SessionPaths":
        self.root.mkdir(parents=True, exist_ok=True)
        self.control.mkdir(parents=True, exist_ok=True)
        self.reports.mkdir(parents=True, exist_ok=True)
        return self


@dataclass
class ProcessLiveness:
    """Whether a session's process is alive *in this runtime*."""

    pid: int | None
    hostname: str
    same_host: bool
    alive: bool
    runtime: str

    def to_dict(self) -> dict:
        return {
            "pid": self.pid,
            "hostname": self.hostname,
            "same_host": self.same_host,
            "alive": self.alive,
            "runtime": self.runtime,
        }


def _pid_alive(pid: int) -> bool:
    """Check a PID in this runtime without assuming the process is ours."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Exists but owned by someone else: alive, just not ours to signal.
        return True
    except OSError:
        return False
    return True


def check_liveness(paths: SessionPaths) -> ProcessLiveness:
    """Read the PID file and verify liveness in this runtime.

    A PID file written on another host proves nothing here: a remote process
    must never be reported as if it were observing the phone. That is why
    ``same_host`` is part of the answer.
    """
    if not paths.pid.exists():
        return ProcessLiveness(None, socket.gethostname(), True, False, _runtime())
    try:
        info = json.loads(paths.pid.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return ProcessLiveness(None, socket.gethostname(), True, False, _runtime())
    pid = int(info.get("pid", 0) or 0)
    host = str(info.get("hostname", ""))
    here = socket.gethostname()
    same = host == here
    alive = _pid_alive(pid) if same else False
    return ProcessLiveness(pid, host, same, alive, str(info.get("runtime", "")))


class ProfileObserver:
    """A persistent, read-only observer for one profile."""

    def __init__(
        self,
        paths: SessionPaths,
        config: ObserverConfig,
        *,
        source: ProfileSource | None = None,
        returns_real_data: bool | None = None,
        sandbox: ProfileSandbox | None = None,
        now=dt.datetime.now,
    ) -> None:
        self.paths = paths.ensure()
        self.config = config
        self._now = now
        self.store = ForensicStore(self.paths.records)
        self._sandbox = sandbox
        self._source = source
        self._returns_real = returns_real_data
        self._cached_source: ProfileSource | None = None
        self._cached_real = False
        self.session_id = self._new_session_id()
        self._started_at: dt.datetime | None = None
        self._stopped_at: dt.datetime | None = None
        self._interval = config.normalised_interval()
        self._readings_count = 0
        self._consecutive_errors = 0
        self._last_reading: Reading | None = None
        self._last_error: str = ""

    # ------------------------------------------------------------------ #
    # Identity of the session
    # ------------------------------------------------------------------ #
    def _new_session_id(self) -> str:
        raw = f"{self.config.uid}:{_iso(_utcnow())}:{os.getpid()}"
        return "s-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    # ------------------------------------------------------------------ #
    # Source
    # ------------------------------------------------------------------ #
    def _build_source(self) -> tuple[ProfileSource, bool, ProfileSandbox | None]:
        """Return (source, returns_real_data, sandbox_handle).

        The source is built **once** and cached. Rebuilding it per reading would
        restart the lab sandbox (losing its counter state and leaking a socket
        each tick) and would re-read settings mid-session; one session observes
        one source.
        """
        if self._source is not None:
            real = (
                self._returns_real
                if self._returns_real is not None
                else self._source.returns_real_data
            )
            return self._source, bool(real), self._sandbox
        if self._cached_source is not None:
            return self._cached_source, self._cached_real, self._sandbox
        catalog = ItemCatalog.from_bytes(b'{"version":"t","items":[]}')
        if self.config.mode is ObserverMode.LAB:
            state = ProfileSandboxState(
                uid=self.config.uid,
                likes=self.config.lab_initial_likes,
                region=self.config.region or "BR",
            )
            sandbox = ProfileSandbox(state).start()
            src = HttpProfileSource(
                base_url=sandbox.base_url,
                api_key=state.api_key,
                catalog=catalog,
            )
            self._sandbox = sandbox
            self._cached_source, self._cached_real = src, False
            return src, False, sandbox
        from .config import settings

        src = HttpProfileSource(
            base_url=settings.profile_api_base_url,
            api_key=settings.profile_api_key,
            catalog=catalog,
            timeout=settings.profile_api_timeout_seconds,
            user_agent=settings.profile_api_user_agent,
        )
        self._cached_source, self._cached_real = src, True
        return src, True, None

    def source_describe(self) -> dict:
        """Describe the source *without* starting it or performing I/O.

        A status query from a separate process must not spawn a lab sandbox or
        open anything; it only reports what the source *is*. This is why it does
        not call :meth:`_build_source` (which starts the sandbox in lab mode).
        """
        if self._source is not None:
            info = self._source.describe()
            real = (
                self._returns_real
                if self._returns_real is not None
                else self._source.returns_real_data
            )
            info["returns_real_data"] = bool(real)
            info["configured"] = _is_configured(self._source)
            return info
        if self.config.mode is ObserverMode.LAB:
            return {
                "key": "remote-http",
                "display_name": "HTTP remoto (sandbox local de laboratorio)",
                "version": "1.0.0",
                "is_remote": True,
                "returns_real_data": False,
                "requires_region": True,
                "configured": True,
                "lab": True,
                "note": "Sandbox de loopback: NO es el perfil real.",
            }
        from .config import settings

        return {
            "key": "remote-http",
            "display_name": "HTTP remoto (solo lectura, requiere configuracion)",
            "version": "1.0.0",
            "is_remote": True,
            "returns_real_data": True,
            "requires_region": True,
            "configured": bool(settings.profile_api_base_url and settings.profile_api_key),
            "base_url": settings.profile_api_base_url,
        }

    # ------------------------------------------------------------------ #
    # State file
    # ------------------------------------------------------------------ #
    def _write_state(self, **extra) -> dict:
        liveness = check_liveness(self.paths)
        # A command run from a fresh CLI process (SNAPSHOT, MARK_*) has no
        # in-memory started_at; without this it would overwrite the session's
        # real start time with None and the session would look "PREPARADO".
        # The persisted session is the source of truth for lifecycle fields.
        persisted = self.read_state()
        started_at = self._started_at or _parse(persisted.get("started_at"))
        stopped_at = self._stopped_at or _parse(persisted.get("stopped_at"))
        state = {
            "observer_version": OBSERVER_VERSION,
            "session_id": persisted.get("session_id", self.session_id),
            "state": self._state().value,
            "config": self.config.to_dict(),
            "runtime": _runtime(),
            "hostname": socket.gethostname(),
            "started_at": _iso(started_at) if started_at else None,
            "stopped_at": _iso(stopped_at) if stopped_at else None,
            "updated_at": _iso(_utcnow()),
            "readings": self._readings_count or _count_readings(self.store),
            "last_reading": self._last_reading.to_dict() if self._last_reading else persisted.get("last_reading"),
            "last_error": self._last_error,
            "interval_seconds": self._interval,
            "liveness": liveness.to_dict(),
        }
        state.update(extra)
        tmp = self.paths.state.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.paths.state)
        return state

    def read_state(self) -> dict:
        if not self.paths.state.exists():
            return {"state": ObserverState.PREPARADO.value, "session_id": self.session_id}
        try:
            return json.loads(self.paths.state.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {"state": ObserverState.PREPARADO.value, "session_id": self.session_id}

    def _state(self) -> ObserverState:
        """Derive the honest state from the facts, not from a command's exit.

        The state must be right even when asked from a *different* process than
        the one observing (the CLI asking about a daemon). So the persisted
        session (state.json + PID file) is consulted, not just this object's
        in-memory flags. Liveness is always checked in *this* runtime.
        """
        liveness = check_liveness(self.paths)
        persisted = self.read_state()
        started_at = self._started_at or _parse(persisted.get("started_at"))
        stopped_at = self._stopped_at or _parse(persisted.get("stopped_at"))
        if stopped_at is not None or _has_stop_record(self.store):
            return ObserverState.DETENIDO
        if started_at is None:
            return ObserverState.PREPARADO
        # Alive means: this object is driving the session, or a live process of
        # this same host holds the PID file. A PID file from another host proves
        # nothing here, so a remote process is never reported as observing.
        alive = self._in_process_alive() or liveness.alive
        if not alive:
            # A started session whose process is gone and that was never
            # stopped. Reported as interrupted, never as closed or as running.
            return ObserverState.SESION_INTERRUMPIDA
        if self.config.mode is ObserverMode.LAB:
            return ObserverState.LABORATORIO_LISTO
        source, real, _ = self._build_source()
        if not (real and _is_configured(source)):
            return ObserverState.BLOQUEADO_SIN_FUENTE_REAL
        last = self._last_reading or _last_reading_from_store(self.store)
        if last is not None and last.is_real:
            return ObserverState.ESPERANDO_PRUEBA
        return ObserverState.EJECUTANDO

    def _in_process_alive(self) -> bool:
        """True while this object is the live observer of this session."""
        return self._started_at is not None and self._stopped_at is None

    # ------------------------------------------------------------------ #
    # Marks
    # ------------------------------------------------------------------ #
    def _read_marks(self) -> dict:
        if not self.paths.marks.exists():
            return {}
        try:
            return json.loads(self.paths.marks.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}

    def _write_marks(self, marks: dict) -> None:
        tmp = self.paths.marks.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(marks, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.paths.marks)

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def start(self) -> dict:
        """Open the store, write the PID file and record the session start."""
        report = self.store.open(recover=True)
        self._started_at = _utcnow()
        self.paths.pid.write_text(
            json.dumps(
                {
                    "pid": os.getpid(),
                    "hostname": socket.gethostname(),
                    "runtime": _runtime(),
                    "started_at": _iso(self._started_at),
                    "session_id": self.session_id,
                    "uid": self.config.uid,
                    "region": self.config.region,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        source, real, _ = self._build_source()
        self.store.append(
            "session_start",
            session_id=self.session_id,
            at=_iso(self._started_at),
            payload={
                "uid": self.config.uid,
                "region": self.config.region,
                "mode": self.config.mode.value,
                "runtime": _runtime(),
                "hostname": socket.gethostname(),
                "pid": os.getpid(),
                "source": source.describe(),
                "returns_real_data": real,
                "interval_seconds": self._interval,
                "chain_ok_before_start": report.ok,
            },
        )
        return self._write_state()

    def resume(self) -> dict:
        """Continue an interrupted session: same chain, new start marker."""
        report = self.store.open(recover=True)
        if self._started_at is None:
            self._started_at = _utcnow()
        self.paths.pid.write_text(
            json.dumps(
                {
                    "pid": os.getpid(),
                    "hostname": socket.gethostname(),
                    "runtime": _runtime(),
                    "started_at": _iso(self._started_at),
                    "session_id": self.session_id,
                    "uid": self.config.uid,
                    "region": self.config.region,
                    "resumed": True,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self.store.append(
            "session_resume",
            session_id=self.session_id,
            at=_iso(_utcnow()),
            payload={
                "uid": self.config.uid,
                "chain_ok": report.ok,
                "records_before_resume": report.records,
                "quarantined_lines": list(report.quarantined_lines),
            },
        )
        return self._write_state()

    def mark_start(self) -> dict:
        marks = self._read_marks()
        marks["mark_start"] = _iso(_utcnow())
        self._write_marks(marks)
        self.store.append(
            "mark_start",
            session_id=self.session_id,
            at=marks["mark_start"],
            payload={"uid": self.config.uid},
        )
        return self._write_state()

    def mark_end(self) -> dict:
        marks = self._read_marks()
        marks["mark_end"] = _iso(_utcnow())
        self._write_marks(marks)
        self.store.append(
            "mark_end",
            session_id=self.session_id,
            at=marks["mark_end"],
            payload={"uid": self.config.uid},
        )
        return self._write_state()

    def stop(self) -> dict:
        """Close the session safely: final record, remove PID, mark stopped.

        Idempotent. A STOP can arrive twice (once through the control channel and
        once from the monitor loop's ``finally``), and a second ``session_stop``
        record would be a duplicate event that the anomaly detector would rightly
        flag. Closing an already-closed session is a no-op.
        """
        if self._stopped_at is not None or _has_stop_record(self.store):
            self._stopped_at = self._stopped_at or _parse(
                self.read_state().get("stopped_at")
            ) or _utcnow()
            if self._sandbox is not None:
                self._sandbox.stop()
                self._sandbox = None
            return self.read_state()
        self._stopped_at = _utcnow()
        self.store.append(
            "session_stop",
            session_id=self.session_id,
            at=_iso(self._stopped_at),
            payload={
                "uid": self.config.uid,
                "readings": self._readings_count or _count_readings(self.store),
                "manifest": self.store.manifest(),
            },
        )
        if self.paths.pid.exists():
            try:
                self.paths.pid.unlink()
            except OSError:
                pass
        if self._sandbox is not None:
            self._sandbox.stop()
            self._sandbox = None
        return self._write_state(stopped_reason="command")

    # ------------------------------------------------------------------ #
    # Readings
    # ------------------------------------------------------------------ #
    def _fetch(self) -> ProfileFetch:
        source, _real, sandbox = self._build_source()
        self._sandbox = sandbox
        try:
            return source.fetch(self.config.uid, self.config.region)
        except Exception as exc:  # noqa: BLE001 - a source failure is an outcome
            return ProfileFetch(
                uid=self.config.uid,
                status=ProfileFetchStatus.ERROR,
                error_code=ProfileErrorCode.FUENTE_ERROR.value,
                detail=f"Excepcion al consultar la fuente: {type(exc).__name__}",
            )

    def snapshot(self, *, reason: str = "manual") -> Reading:
        """Take one reading, persist it and update the state file."""
        source, real, _sandbox = self._build_source()
        fetch = self._fetch()
        reading = reading_from_fetch(
            fetch,
            target_uid=self.config.uid,
            returns_real_data=real,
            now=_utcnow(),
            stale_after_seconds=self.config.stale_after_seconds,
            endpoint=_endpoint_of(source),
        )
        self._readings_count += 1
        self._last_reading = reading
        if reading.status in (ReadingStatus.ERROR, ReadingStatus.NO_CONSULTADO):
            self._consecutive_errors += 1
            self._last_error = reading.note
        else:
            self._consecutive_errors = 0
            self._last_error = ""
        anomalies = detect_reading_anomalies(self._all_readings() + [reading])
        self.store.append(
            "reading",
            session_id=self.session_id,
            at=_iso(reading.observed_at),
            payload={
                "reason": reason,
                "sequence": self._readings_count,
                **reading.to_dict(),
                "anomalies": [a.code for a in anomalies],
            },
        )
        self._write_state()
        return reading

    def _all_readings(self) -> list[Reading]:
        """Reconstruct the readings recorded so far (for cross-reading rules)."""
        out: list[Reading] = []
        for rec in self.store.records():
            if rec.event_type != "reading":
                continue
            reading = _safe_reading_from_record(rec.payload)
            if reading is not None:
                out.append(reading)
        return out

    # ------------------------------------------------------------------ #
    # Self test
    # ------------------------------------------------------------------ #
    def selftest(self) -> dict:
        """Verify storage, clock, config and internals without real traffic."""
        checks: list[dict] = []

        # Storage: write, read back and verify a probe record in a temp file.
        probe_path = self.paths.root / "selftest_probe.jsonl"
        try:
            if probe_path.exists():
                probe_path.unlink()
            probe = ForensicStore(probe_path)
            probe.open()
            probe.append("selftest", session_id="selftest", at=_iso(_utcnow()), payload={"ok": True})
            report = probe.verify()
            checks.append(
                {
                    "name": "almacenamiento",
                    "ok": report.ok and report.records == 1,
                    "detail": f"cadena_ok={report.ok} registros={report.records}",
                }
            )
            probe_path.unlink()
        except Exception as exc:  # noqa: BLE001
            checks.append({"name": "almacenamiento", "ok": False, "detail": f"{type(exc).__name__}: {exc}"})

        # Clock: UTC now must be sane and monotonic-ish.
        now = _utcnow()
        sane = now.year >= 2024 and now.tzinfo is not None
        t0 = time.monotonic()
        t1 = time.monotonic()
        checks.append(
            {
                "name": "reloj",
                "ok": sane and t1 >= t0,
                "detail": f"utc={_iso(now)} monotono={t1 >= t0}",
            }
        )

        # Config: uid length and region present.
        uid_ok = self.config.uid.isdigit() and 6 <= len(self.config.uid) <= 12
        checks.append(
            {
                "name": "configuracion",
                "ok": uid_ok,
                "detail": f"uid_valido={uid_ok} region={self.config.region!r} modo={self.config.mode.value}",
            }
        )

        # Source: describe and say whether it is configured. No real call.
        try:
            info = self.source_describe()
            if self.config.mode is ObserverMode.REAL:
                ok = bool(info.get("returns_real_data")) and bool(info.get("configured"))
            else:
                ok = True
            checks.append(
                {
                    "name": "fuente",
                    "ok": ok,
                    "detail": f"key={info.get('key')} remota={info.get('is_remote')} "
                    f"datos_reales={info.get('returns_real_data')} configurada={info.get('configured')}",
                }
            )
        except Exception as exc:  # noqa: BLE001
            checks.append({"name": "fuente", "ok": False, "detail": f"{type(exc).__name__}: {exc}"})

        # Internals: correlation + anomalies on synthetic fixtures.
        try:
            r1 = _fixture_reading("100000001", 1000, minutes=0)
            r2 = _fixture_reading("100000001", 1030, minutes=1)
            corr = correlate([r1, r2], mark_start=r1.observed_at, mark_end=r2.observed_at)
            anoms = detect_reading_anomalies([r1, r2])
            ok = corr.verdict.value in ("correlacion_temporal", "cambio_observado")
            checks.append(
                {
                    "name": "internos",
                    "ok": ok,
                    "detail": f"veredicto={corr.verdict.value} anomalias={len(anoms)}",
                }
            )
        except Exception as exc:  # noqa: BLE001
            checks.append({"name": "internos", "ok": False, "detail": f"{type(exc).__name__}: {exc}"})

        all_ok = all(c["ok"] for c in checks)
        result = {
            "ok": all_ok,
            "state": ObserverState.PREPARADO.value if all_ok else "SELFTEST_FALLIDO",
            "checks": checks,
            "runtime": _runtime(),
            "observer_version": OBSERVER_VERSION,
            "at": _iso(_utcnow()),
        }
        return result

    # ------------------------------------------------------------------ #
    # Report
    # ------------------------------------------------------------------ #
    def report(self) -> dict:
        """Build the session report: correlation, anomalies, manifest, summary."""
        readings = self._all_readings()
        marks = self._read_marks()
        mark_start = _parse(marks.get("mark_start"))
        mark_end = _parse(marks.get("mark_end"))
        real_readings = [r for r in readings if r.provenance.value == "real"]
        provider_evidence_valid = False
        independent_confirms = _independent_confirms(readings)
        corr = correlate(
            readings,
            mark_start=mark_start,
            mark_end=mark_end,
            provider_evidence_valid=provider_evidence_valid,
            independent_source_confirms=independent_confirms,
            correlation_window_seconds=self.config.correlation_window_seconds,
            expected_interval_seconds=self.config.normalised_interval(),
        )
        anomalies = detect_reading_anomalies(readings)
        events = self._events_from_store()
        event_anomalies = []
        event_comparisons = []
        for event in events:
            event_anomalies.extend(detect_event_anomalies(event))
            event_comparisons.append(
                compare_event_with_readings(event, readings).to_dict()
            )
        anomalies = anomalies + event_anomalies
        manifest = self.store.manifest()
        summary = {
            "session_id": self.session_id,
            "uid": self.config.uid,
            "region": self.config.region,
            "mode": self.config.mode.value,
            "state": self._state().value,
            "runtime": _runtime(),
            "hostname": socket.gethostname(),
            "mark_start": marks.get("mark_start"),
            "mark_end": marks.get("mark_end"),
            "readings_total": len(readings),
            "readings_real": len(real_readings),
            "correlation": corr.to_dict(),
            "discord_events": [e.to_dict() for e in events],
            "discord_event_comparisons": event_comparisons,
            "anomalies": [a.to_dict() for a in anomalies],
            "anomalies_by_severity": _by_severity(anomalies),
            "manifest": manifest,
            "honesty": {
                "dispatch_performed": False,
                "real_source_read": bool(real_readings),
                "note": (
                    "El observador solo lee. Un cambio observado no demuestra "
                    "causalidad; se informa como correlacion, no como entrega."
                ),
            },
        }
        self._write_report_files(summary)
        return summary

    def _write_report_files(self, summary: dict) -> None:
        stamp = _utcnow().strftime("%Y%m%dT%H%M%SZ")
        json_path = self.paths.reports / f"report_{stamp}.json"
        json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        md_path = self.paths.reports / f"report_{stamp}.md"
        md_path.write_text(render_report_markdown(summary), encoding="utf-8")
        summary["report_files"] = {"json": str(json_path), "markdown": str(md_path)}

    # ------------------------------------------------------------------ #
    # The monitor loop
    # ------------------------------------------------------------------ #
    def next_interval(self) -> float:
        """Progressive backoff on error, reset on success, floored and capped."""
        if self._consecutive_errors:
            grown = self.config.normalised_interval() * (2 ** min(self._consecutive_errors, 5))
            return min(MAX_INTERVAL_SECONDS, max(MIN_INTERVAL_SECONDS, grown))
        return self.config.normalised_interval()

    def should_continue(self) -> bool:
        if self._stopped_at is not None:
            return False
        if self.config.max_readings and self._readings_count >= self.config.max_readings:
            return False
        if (self.paths.control / "stop.flag").exists():
            return False
        return True

    def run(self, *, max_ticks: int | None = None, sleep=time.sleep) -> dict:
        """Run the monitor loop. ``max_ticks`` bounds it for tests/demos.

        Between readings the loop sleeps in short slices and drains the control
        channel on each slice, so a ``SNAPSHOT``/``MARK_*``/``STOP`` from another
        terminal is answered in well under a second instead of waiting for the
        whole polling interval.
        """
        if self._started_at is None:
            self.start()
        ticks = 0
        while self.should_continue():
            if max_ticks is not None and ticks >= max_ticks:
                break
            self.snapshot(reason="interval")
            ticks += 1
            self._drain_control()
            if not self.should_continue():
                break
            if max_ticks is not None and ticks >= max_ticks:
                break
            self._sleep_interruptible(self.next_interval(), sleep=sleep)
        self._drain_control()
        return self._write_state(ticks=ticks)

    def _sleep_interruptible(self, seconds: float, *, sleep=time.sleep, slice_seconds: float = 0.2) -> None:
        """Sleep, but wake often to answer control commands and honour STOP."""
        remaining = max(0.0, float(seconds))
        while remaining > 0 and self.should_continue():
            step = min(slice_seconds, remaining)
            sleep(step)
            remaining -= step
            self._drain_control()

    # ------------------------------------------------------------------ #
    # File-based control channel (for a detached daemon)
    # ------------------------------------------------------------------ #
    def _drain_control(self) -> list[str]:
        """Process any pending control files, writing a result for each."""
        done: list[str] = []
        if not self.paths.control.exists():
            return done
        for path in sorted(self.paths.control.glob("cmd-*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            command = str(payload.get("command", "")).upper()
            extra = {k: v for k, v in payload.items() if k not in ("command", "at")}
            try:
                result = self.handle(command, source="control-file", **extra)
            except ValueError as exc:
                result = {"error": str(exc), "command": command}
            result_path = path.with_name(path.name.replace("cmd-", "result-"))
            result_path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            try:
                path.unlink()
            except OSError:
                pass
            done.append(command)
        return done

    # ------------------------------------------------------------------ #
    # Command dispatch
    # ------------------------------------------------------------------ #
    def handle(self, command: str, *, source: str = "direct", **kwargs) -> dict:
        """Run one command and return its result. Used by CLI and control files."""
        cmd = command.upper()
        if cmd == Command.SELFTEST.value:
            return self.selftest()
        if cmd == Command.START.value:
            return self.start()
        if cmd == Command.RESUME.value:
            return self.resume()
        if cmd == Command.SNAPSHOT.value:
            reading = self.snapshot(reason=kwargs.get("reason", "manual"))
            return {"reading": reading.to_dict(), "state": self._state().value}
        if cmd == Command.MARK_START.value:
            return self.mark_start()
        if cmd == Command.MARK_END.value:
            return self.mark_end()
        if cmd == Command.STOP.value:
            return self.stop()
        if cmd == Command.REPORT.value:
            return self.report()
        if cmd == Command.STATUS.value:
            return self.status()
        if cmd == Command.LAB_SET_LIKES.value:
            return self.lab_set_likes(kwargs.get("likes"))
        if cmd == Command.RECORD_EVENT.value:
            return self.record_event(
                text=kwargs.get("text", ""),
                provenance=kwargs.get("provenance", "user_transcription"),
                captured_at=kwargs.get("captured_at", ""),
                source_ref=kwargs.get("source_ref", ""),
                bot_name=kwargs.get("bot_name", ""),
            )
        raise ValueError(f"comando desconocido: {command!r}")

    def lab_set_likes(self, likes: object) -> dict:
        """Lab only: change the synthetic authority's counter.

        This is the *external actor* of the M46 experiment: it models something
        other than the read path moving the value, which is what lets the
        pipeline observe a before/after pair. It is refused in real mode, and it
        never sends a like -- it edits a local test double's state.
        """
        if self.config.mode is not ObserverMode.LAB:
            raise ValueError(
                "LAB_SET_LIKES solo existe en modo laboratorio; en modo real no "
                "hay ninguna autoridad sintetica que cambiar."
            )
        if not isinstance(likes, int) or isinstance(likes, bool) or likes < 0:
            raise ValueError("LAB_SET_LIKES requiere un entero no negativo.")
        _source, _real, sandbox = self._build_source()
        if sandbox is None:
            raise ValueError("No hay sandbox de laboratorio activo.")
        sandbox.state.likes = likes
        self.store.append(
            "lab_authority_change",
            session_id=self.session_id,
            at=_iso(_utcnow()),
            payload={
                "uid": self.config.uid,
                "new_likes": likes,
                "note": "Cambio sintetico de la autoridad de laboratorio (no es un like real).",
            },
        )
        return {"lab_likes": likes, "note": "Autoridad sintetica actualizada; no se envio ningun like."}

    # ------------------------------------------------------------------ #
    # Authorized Discord / Hyperlikes events
    # ------------------------------------------------------------------ #
    def record_event(
        self,
        *,
        text: str,
        provenance: str = "user_transcription",
        captured_at: str = "",
        source_ref: str = "",
        bot_name: str = "",
    ) -> dict:
        """Record a Hyperlikes card the user supplied, as a forensic event.

        This is the *only* authorized route: a card the user copies from their
        own screen. There is no live Discord reader, because no authorized
        session exists. The event is stored with its provenance and compared
        against the observer's own readings; the card is never treated as
        provider evidence and never confirms a delivery.
        """
        if not text or not text.strip():
            raise ValueError("RECORD_EVENT requiere el texto de la tarjeta.")
        try:
            prov = DiscordEventProvenance(provenance)
        except ValueError as exc:
            raise ValueError(f"procedencia desconocida: {provenance!r}") from exc
        event = event_from_text(
            text,
            provenance=prov,
            captured_at=captured_at or _iso(_utcnow()),
            source_ref=source_ref,
            bot_name=bot_name,
        )
        self.store.append(
            "discord_event",
            session_id=self.session_id,
            at=_iso(_utcnow()),
            payload=event.to_dict(),
        )
        comparison = compare_event_with_readings(event, self._all_readings())
        return {
            "recorded": True,
            "event": event.to_dict(),
            "comparison": comparison.to_dict(),
            "note": (
                "Tarjeta registrada con su procedencia. No es evidencia de "
                "proveedor y no confirma ninguna entrega."
            ),
        }

    def _events_from_store(self) -> list[DiscordEvent]:
        """Rebuild the Discord events recorded so far."""
        out: list[DiscordEvent] = []
        for rec in self.store.records():
            if rec.event_type != "discord_event":
                continue
            event = _safe_event_from_record(rec.payload)
            if event is not None:
                out.append(event)
        return out

    def status(self) -> dict:
        """A truthful snapshot of the observer: state, liveness, source, last read."""
        liveness = check_liveness(self.paths)
        marks = self._read_marks()
        state = self.read_state()
        source_info = self.source_describe()
        manifest = self.store.manifest()
        # In a fresh process (the CLI) the in-memory counter is 0, but the store
        # already holds the session's readings. The persisted truth wins: a
        # reader must never see "0 readings" for a session that has records.
        readings = self._readings_count or _count_readings(self.store)
        last = self._last_reading
        if last is None:
            last = _last_reading_from_store(self.store)
        return {
            "observer_version": OBSERVER_VERSION,
            "session_id": state.get("session_id", self.session_id),
            "state": self._state().value,
            "runtime": _runtime(),
            "hostname": socket.gethostname(),
            "liveness": liveness.to_dict(),
            "pid_file": str(self.paths.pid),
            "records_file": str(self.paths.records),
            "duration_seconds": self._duration_seconds() or state.get("duration_seconds"),
            "source": source_info,
            "marks": marks,
            "readings": readings,
            "last_reading": last.to_dict() if last else state.get("last_reading"),
            "last_error": self._last_error or state.get("last_error", ""),
            "interval_seconds": self._interval,
            "next_interval_seconds": self.next_interval(),
            "chain": manifest,
            "note": _state_note(self._state()),
        }

    def _duration_seconds(self) -> float | None:
        if self._started_at is None:
            return None
        end = self._stopped_at or _utcnow()
        return (end - self._started_at).total_seconds()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _is_configured(source: ProfileSource) -> bool:
    """Whether a source is configured, whether it exposes it as a property or a method."""
    value = getattr(source, "configured", True)
    return bool(value() if callable(value) else value)


def _endpoint_of(source: ProfileSource) -> str:
    base = getattr(source, "base_url", "")
    if base:
        return f"{base}/info?uid=&region="
    return ""


def _parse(value: object) -> dt.datetime | None:
    if not value:
        return None
    try:
        moment = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment


def _reading_from_record(p: dict) -> Reading:
    """Rebuild a :class:`Reading` from a stored payload (for cross-reading rules)."""
    from .profile_readings import ReadingProvenance

    observed = _parse(p.get("observed_at")) or _utcnow()
    likes = p.get("likes")
    return Reading(
        target_uid=str(p.get("target_uid", "")),
        reported_uid=str(p.get("reported_uid", "")),
        reported_uid_issuer=str(p.get("reported_uid_issuer", "")),
        region=str(p.get("region", "")),
        requested_region=str(p.get("requested_region", "")),
        likes=likes if isinstance(likes, int) and not isinstance(likes, bool) else None,
        nickname=p.get("nickname"),
        level=p.get("level") if isinstance(p.get("level"), int) else None,
        observed_at=observed,
        status=ReadingStatus(str(p.get("status", ReadingStatus.NO_CONSULTADO.value))),
        provenance=ReadingProvenance(str(p.get("provenance", ReadingProvenance.SAMPLE.value))),
        source=str(p.get("source", "")),
        endpoint=str(p.get("endpoint", "")),
        http_status=p.get("http_status") if isinstance(p.get("http_status"), int) else None,
        latency_ms=p.get("latency_ms") if isinstance(p.get("latency_ms"), int) else None,
        error_code=str(p.get("error_code", "")),
        identity_mismatch=bool(p.get("identity_mismatch", False)),
        region_mismatch=bool(p.get("region_mismatch", False)),
        stale=bool(p.get("stale", False)),
        incomplete=bool(p.get("incomplete", False)),
        inconsistent=bool(p.get("inconsistent", False)),
        from_cache=bool(p.get("from_cache", False)),
        note=str(p.get("note", "")),
    )


def _fixture_reading(uid: str, likes: int, *, minutes: int) -> Reading:
    from .profile_readings import ReadingProvenance

    at = _utcnow() + dt.timedelta(minutes=minutes)
    return Reading(
        target_uid=uid,
        reported_uid=uid,
        reported_uid_issuer="free_fire",
        region="BR",
        requested_region="BR",
        likes=likes,
        nickname=f"Fixture-{uid[-4:]}",
        observed_at=at,
        status=ReadingStatus.VALIDA,
        provenance=ReadingProvenance.SAMPLE,
        source="selftest",
        note="Lectura de selftest (sintetica).",
    )


def _has_stop_record(store: ForensicStore) -> bool:
    """Whether the store already contains a session_stop record."""
    return any(rec.event_type == "session_stop" for rec in store.records())


def _count_readings(store: ForensicStore) -> int:
    """Count *reading* records in the store, for a process that did not write them.

    The manifest counts every record (session_start, marks, readings...); a
    reader asking "how many readings?" must not be told the total record count.
    """
    return sum(1 for rec in store.records() if rec.event_type == "reading")


def _safe_reading_from_record(payload: dict) -> Reading | None:
    """Rebuild a reading, returning ``None`` for an unusable record.

    A record written by an older schema or corrupted on disk must not abort the
    whole session's report; it is skipped. Returning ``None`` (rather than
    swallowing the error inside the loop) keeps the failure visible in one place.
    """
    try:
        return _reading_from_record(payload)
    except (ValueError, TypeError, KeyError):
        return None


def _safe_event_from_record(payload: dict) -> DiscordEvent | None:
    """Rebuild a Discord event, or ``None`` if the record is unusable."""
    try:
        fields = payload.get("fields") or {}
        from .discord_events import HyperlikeFields

        return DiscordEvent(
            fields=HyperlikeFields(
                nickname=fields.get("nickname"),
                uid=fields.get("uid"),
                region=fields.get("region"),
                likes_before=fields.get("likes_before"),
                likes_added=fields.get("likes_added"),
                likes_after=fields.get("likes_after"),
                quota_used=fields.get("quota_used"),
                quota_limit=fields.get("quota_limit"),
                status=fields.get("status"),
            ),
            provenance=DiscordEventProvenance(payload.get("provenance", "unknown")),
            captured_at=str(payload.get("captured_at", "")),
            guild_id=str(payload.get("guild_id", "")),
            channel_id=str(payload.get("channel_id", "")),
            message_id=str(payload.get("message_id", "")),
            bot_name=str(payload.get("bot_name", "")),
            source_sha256=str(payload.get("source_sha256", "")),
            source_excerpt=str(payload.get("source_excerpt", "")),
        )
    except (ValueError, TypeError, KeyError):
        return None


def _last_reading_from_store(store: ForensicStore) -> Reading | None:
    """The most recent reading in the store, for a fresh CLI process."""
    last: Reading | None = None
    for rec in store.records():
        if rec.event_type == "reading":
            reading = _safe_reading_from_record(rec.payload)
            if reading is not None:
                last = reading
    return last


def _independent_confirms(readings: list[Reading]) -> bool:
    """True only when two different *independent* sources agree on an increase.

    "Independent" here means two distinct source keys that both produced a real
    reading and whose deltas agree. A single source, however many times read, is
    not independent confirmation.
    """
    real = [r for r in readings if r.provenance.value == "real" and r.is_usable]
    by_source: dict[str, list[int]] = {}
    for r in real:
        if r.likes is None:
            continue
        by_source.setdefault(r.source, []).append(r.likes)
    if len(by_source) < 2:
        return False
    deltas = {values[-1] - values[0] for values in by_source.values()}
    return len(deltas) == 1 and next(iter(deltas)) > 0


def _by_severity(anomalies: list[Anomaly]) -> dict:
    out: dict[str, int] = {}
    for a in anomalies:
        out[a.severity.value] = out.get(a.severity.value, 0) + 1
    return out


def _state_note(state: ObserverState) -> str:
    return {
        ObserverState.PREPARADO: "Comprobaciones listas; no hay sesion en curso.",
        ObserverState.EJECUTANDO: "Proceso vivo; aun sin una lectura real valida.",
        ObserverState.ESPERANDO_PRUEBA: (
            "Proceso vivo, almacenamiento operativo y al menos una lectura real valida."
        ),
        ObserverState.LABORATORIO_LISTO: (
            "Modo sintetico listo. NO lee el perfil real; los datos son de laboratorio."
        ),
        ObserverState.BLOQUEADO_SIN_FUENTE_REAL: (
            "No existe una fuente real autorizada y operativa."
        ),
        ObserverState.DETENIDO: "Sesion cerrada; no se realizan mas consultas.",
        ObserverState.SESION_INTERRUMPIDA: (
            "La sesion se inicio pero su proceso ya no esta vivo y no se registro "
            "un STOP. Se puede continuar con RESUME sin reescribir registros."
        ),
    }[state]


def render_report_markdown(summary: dict) -> str:
    """A readable report a human can open on a phone."""
    c = summary.get("correlation", {})
    lines = [
        f"# Informe de observacion — sesion {summary.get('session_id')}",
        "",
        f"- UID objetivo: `{summary.get('uid')}`",
        f"- Region: `{summary.get('region')}`",
        f"- Modo: `{summary.get('mode')}`",
        f"- Estado: `{summary.get('state')}`",
        f"- Runtime: `{summary.get('runtime')}` en `{summary.get('hostname')}`",
        f"- MARK_START: `{summary.get('mark_start')}`",
        f"- MARK_END: `{summary.get('mark_end')}`",
        "",
        "## Contador y correlacion",
        "",
        f"- Contador inicial: {c.get('counter_initial')}",
        f"- Contador final: {c.get('counter_final')}",
        f"- Delta neto: {c.get('net_delta')}",
        f"- Primer incremento: {c.get('first_increase_at')}",
        f"- Segundos desde MARK_END al primer incremento: "
        f"{c.get('seconds_from_mark_end_to_first_increase')}",
        f"- Tiempo hasta estabilizacion (s): {c.get('seconds_to_stabilization')}",
        f"- Veredicto: **{c.get('verdict')}** (confianza {c.get('confidence')})",
        f"- Etiquetas: {', '.join(c.get('labels', [])) or 'ninguna'}",
        "",
        "## Lecturas",
        "",
        f"- Totales: {c.get('readings_total')}",
        f"- Validas: {c.get('readings_valid')}",
        f"- Repetidas: {c.get('readings_repeated')}",
        f"- Con error: {c.get('readings_failed')}",
        f"- Parciales: {c.get('readings_partial')}",
        f"- Intervalos sin datos: {len(c.get('gaps', []))}",
        "",
        "## Anomalias",
        "",
    ]
    anomalies = summary.get("anomalies", [])
    if not anomalies:
        lines.append("Ninguna anomalia detectada.")
    else:
        for a in anomalies:
            hyp = " (hipotesis)" if a.get("hypothesis") else ""
            lines.append(
                f"- **{a.get('code')}** [{a.get('severity')}]{hyp}: {a.get('title')} — "
                f"regla: `{a.get('rule')}`"
            )
    lines += [
        "",
        "## Limitaciones",
        "",
    ]
    for lim in c.get("limitations", []):
        lines.append(f"- {lim}")

    events = summary.get("discord_events", [])
    comparisons = summary.get("discord_event_comparisons", [])
    lines += [
        "",
        "## Eventos de Discord / Hyperlikes (aportados por el usuario)",
        "",
    ]
    if not events:
        lines.append("Ningun evento registrado en esta sesion.")
    else:
        for i, ev in enumerate(events, 1):
            f = ev.get("fields", {})
            ar = ev.get("arithmetic", {})
            lines.append(f"### Evento {i} — procedencia `{ev.get('provenance')}`")
            lines.append("")
            lines.append(f"- Capturado: `{ev.get('captured_at')}`")
            if ev.get("guild_id") or ev.get("channel_id"):
                lines.append(
                    f"- Servidor/canal/mensaje: `{ev.get('guild_id')}` / "
                    f"`{ev.get('channel_id')}` / `{ev.get('message_id')}`"
                )
            lines.append(f"- SHA-256 del texto aportado: `{ev.get('source_sha256')}`")
            lines.append(f"- Apodo: {f.get('nickname')}")
            lines.append(f"- Likes antes (declarado): {f.get('likes_before')}")
            lines.append(f"- Likes enviados (declarado): {f.get('likes_added')}")
            lines.append(f"- Likes despues (declarado): {f.get('likes_after')}")
            if f.get("quota_used") is not None:
                lines.append(
                    f"- Cuota diaria declarada: {f.get('quota_used')}/{f.get('quota_limit')}"
                )
            lines.append(
                f"- Aritmetica: consistente={ar.get('consistent')}, "
                f"despues_derivado={ar.get('derived_after')}"
            )
            lines.append(f"  - {ar.get('detail')}")
        if comparisons:
            lines.append("")
            lines.append("### Comparacion declarado vs medido")
            lines.append("")
            for i, cmp in enumerate(comparisons, 1):
                lines.append(
                    f"- Evento {i}: veredicto **{cmp.get('verdict')}** "
                    f"({', '.join(cmp.get('labels', []))})"
                )
                lines.append(
                    f"  - Declarado antes/despues: {cmp.get('claimed_before')} / "
                    f"{cmp.get('claimed_after')} (enviados {cmp.get('claimed_added')})"
                )
                lines.append(
                    f"  - Medido antes/despues: {cmp.get('measured_before')} / "
                    f"{cmp.get('measured_after')} (delta {cmp.get('measured_delta')})"
                )
                for lim in cmp.get("limitations", []):
                    lines.append(f"  - Limitacion: {lim}")
        lines.append("")
        lines.append(
            "> Una tarjeta de bot es una afirmacion, no evidencia del servidor del "
            "juego. No se marca ninguna entrega como confirmada a partir de ella."
        )

    lines += [
        "",
        "## Integridad",
        "",
        f"- Registros: {summary.get('manifest', {}).get('records')}",
        f"- Cadena valida: {summary.get('manifest', {}).get('chain_ok')}",
        f"- Ultimo hash: `{summary.get('manifest', {}).get('last_hash')}`",
        "",
        "> El observador solo lee. Un cambio observado no demuestra causalidad.",
        "",
    ]
    return "\n".join(lines)


__all__ = [
    "Command",
    "MAX_INTERVAL_SECONDS",
    "MIN_INTERVAL_SECONDS",
    "OBSERVER_VERSION",
    "ObserverConfig",
    "ObserverMode",
    "ObserverState",
    "ProcessLiveness",
    "ProfileObserver",
    "SessionPaths",
    "check_liveness",
    "render_report_markdown",
]
