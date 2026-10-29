"""M61 — Guided session for the GALAXY engine.

A resumable, step-by-step trial recorder. It is meant to be driven from a
terminal or from Termux, one command at a time, so an operator can build a
control/action pair without writing long paths or losing their place.

Two rules shape the whole module:

* A **declared** action (the operator says they pressed the button) is stored as
  ``declarado_por_usuario``. An **observed** event (a counter read, a file hash)
  is stored as ``observado``. The two are never merged.
* Events are de-duplicated by a stable key, so resuming or re-running a step
  never doubles a record.

State lives in ``<home>/sessions/<trial_id>.json`` and each meaningful step also
lands in the forensic chain, so the evidence keeps its integrity link.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

from app.event_trace import Provenance
from app.forensic_store import ForensicStore
from app.task_queue import TaskQueue

#: The ordered steps of a guided session. ``finish`` closes it.
STEPS = (
    "begin",       # create the trial
    "capture",     # attach the capture or log file
    "perfil_abierto",
    "pulsacion_like",
    "resultado_visible",
    "error_visible",
    "contador_actualizado",
    "finish",
)

#: Steps the operator declares by hand. Recorded as declared, never as observed.
DECLARED_STEPS = ("perfil_abierto", "pulsacion_like", "resultado_visible", "error_visible")

#: Steps that carry a value we read from a file (a hash) or a source.
OBSERVED_STEPS = ("capture", "contador_actualizado")

#: Session lifecycle states.
STATES = ("abierta", "finalizada", "cancelada")


class SessionError(Exception):
    """Raised for an invalid session operation."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


@dataclass
class SessionEvent:
    """One recorded step, with the origin of the claim kept explicit."""

    step: str
    at: str
    origin: str                 # "declarado_por_usuario" | "observado"
    key: str                    # de-duplication key
    detail: str = ""
    payload: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "step": self.step,
            "at": self.at,
            "origin": self.origin,
            "key": self.key,
            "detail": self.detail,
            "payload": self.payload,
        }


@dataclass
class GuidedSession:
    """A single resumable trial."""

    trial_id: str
    uid: str = ""
    region: str = ""
    client_version: str = ""
    state: str = "abierta"
    created_at: str = ""
    updated_at: str = ""
    events: list[SessionEvent] = field(default_factory=list)

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict:
        return {
            "trial_id": self.trial_id,
            "uid": self.uid,
            "region": self.region,
            "client_version": self.client_version,
            "state": self.state,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "events": [e.to_dict() for e in self.events],
            "declared_vs_observed": {
                "declarado_por_usuario": [e.step for e in self.events if e.origin == "declarado_por_usuario"],
                "observado": [e.step for e in self.events if e.origin == "observado"],
            },
        }

    @property
    def keys(self) -> set[str]:
        return {e.key for e in self.events}

    def has_step(self, step: str) -> bool:
        return any(e.step == step for e in self.events)


class SessionStore:
    """Loads and saves guided sessions under ``<home>/sessions``."""

    def __init__(self, home: str | Path) -> None:
        self.home = Path(home)
        self.dir = self.home / "sessions"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, trial_id: str) -> Path:
        safe = "".join(ch for ch in trial_id if ch.isalnum() or ch in "-_")[:64]
        if not safe:
            raise SessionError("trial_invalido", "El identificador de ensayo no es valido.")
        return self.dir / f"{safe}.json"

    def exists(self, trial_id: str) -> bool:
        return self._path(trial_id).exists()

    def load(self, trial_id: str) -> GuidedSession:
        path = self._path(trial_id)
        if not path.exists():
            raise SessionError("ensayo_inexistente", f"No existe el ensayo '{trial_id}'.")
        data = json.loads(path.read_text(encoding="utf-8"))
        events = [SessionEvent(**e) for e in data.pop("events", [])]
        data.pop("declared_vs_observed", None)
        return GuidedSession(events=events, **data)

    def save(self, session: GuidedSession) -> None:
        session.updated_at = _utcnow().isoformat()
        path = self._path(session.trial_id)
        path.write_text(json.dumps(session.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    def list(self) -> list[str]:
        return sorted(p.stem for p in self.dir.glob("*.json"))


def begin(
    store: SessionStore,
    trial_id: str,
    *,
    uid: str = "",
    region: str = "",
    client_version: str = "",
    resume: bool = False,
) -> GuidedSession:
    """Create a new trial, or resume an existing one.

    Resuming is the default-safe path: if the trial exists and ``resume`` is
    False, this raises instead of silently overwriting evidence.
    """
    if store.exists(trial_id):
        if not resume:
            raise SessionError(
                "ensayo_ya_existe",
                f"El ensayo '{trial_id}' ya existe; usa --resume para continuar.",
            )
        session = store.load(trial_id)
        if session.state != "abierta":
            raise SessionError("ensayo_cerrado", f"El ensayo '{trial_id}' esta '{session.state}'.")
        return session
    if not uid or not str(uid).strip():
        raise SessionError("uid_requerido", "Se requiere un UID objetivo (no se guardan secretos).")
    now = _utcnow().isoformat()
    session = GuidedSession(
        trial_id=trial_id,
        uid=str(uid).strip()[:32],
        region=str(region).strip().upper()[:8],
        client_version=str(client_version).strip()[:64],
        state="abierta",
        created_at=now,
        updated_at=now,
    )
    _append_event(
        session,
        step="begin",
        origin="observado",
        key="begin",
        detail=f"ensayo creado; uid={session.uid}; region={session.region or '(sin declarar)'}",
        payload={"uid": session.uid, "region": session.region, "client_version": session.client_version},
    )
    store.save(session)
    return session


def record_step(
    store: SessionStore,
    session: GuidedSession,
    step: str,
    *,
    detail: str = "",
    payload: dict | None = None,
    key: str = "",
) -> tuple[SessionEvent, bool]:
    """Record one step. Returns ``(event, created)``; ``created`` is False on a replay.

    The de-duplication key defaults to the step name, so calling the same step
    twice does not duplicate the record unless the caller supplies distinct keys.
    """
    if step not in STEPS:
        raise SessionError("paso_invalido", f"Paso desconocido: '{step}'.")
    if session.state != "abierta":
        raise SessionError("ensayo_cerrado", f"El ensayo esta '{session.state}'; no admite mas pasos.")
    origin = "declarado_por_usuario" if step in DECLARED_STEPS else "observado"
    dedup = key or step
    if dedup in session.keys:
        existing = next(e for e in session.events if e.key == dedup)
        return existing, False
    event = _append_event(
        session, step=step, origin=origin, key=dedup, detail=detail, payload=payload or {}
    )
    store.save(session)
    return event, True


def _append_event(
    session: GuidedSession,
    *,
    step: str,
    origin: str,
    key: str,
    detail: str = "",
    payload: dict | None = None,
) -> SessionEvent:
    event = SessionEvent(
        step=step,
        at=_utcnow().isoformat(),
        origin=origin,
        key=key,
        detail=str(detail)[:400],
        payload=payload or {},
    )
    session.events.append(event)
    return event


def finish(
    store: SessionStore,
    session: GuidedSession,
    *,
    forensic_home: Path | None = None,
    cancel: bool = False,
) -> dict:
    """Close the session and write a final forensic record.

    ``cancel`` marks it cancelled without pretending it completed. Either way the
    events already recorded are kept.
    """
    if session.state != "abierta":
        raise SessionError("ensayo_cerrado", f"El ensayo ya esta '{session.state}'.")
    session.state = "cancelada" if cancel else "finalizada"
    _append_event(
        session,
        step="finish",
        origin="observado",
        key="finish",
        detail="ensayo cancelado" if cancel else "ensayo finalizado",
        payload={"state": session.state, "event_count": len(session.events)},
    )
    store.save(session)

    home = Path(forensic_home) if forensic_home else store.home
    store_fs = ForensicStore(home / "sessions" / "records.jsonl")
    store_fs.open()
    store_fs.append("guided_session_closed", session_id=session.trial_id, at=session.updated_at, payload=session.to_dict())
    return session.to_dict()


def session_hashes(session: GuidedSession) -> dict:
    """SHA-256 hashes of the files the session attached (from recorded payloads)."""
    hashes: dict[str, str] = {}
    for event in session.events:
        sha = event.payload.get("sha256")
        path = event.payload.get("capture_path") or event.payload.get("path")
        if sha and path:
            hashes[str(path)] = str(sha)
    return hashes


def enqueue_comparison(
    queue: TaskQueue,
    session: GuidedSession,
    *,
    control_sha: str = "",
    action_sha: str = "",
) -> tuple[object, bool]:
    """Enqueue the comparison for this session, idempotently."""
    key = f"session:{session.trial_id}:{control_sha[:16]}:{action_sha[:16]}"
    return queue.enqueue(
        "session_compare",
        idempotency_key=key,
        timeout_seconds=180,
        provenance=Provenance.SANDBOX,
        synthetic=True,
    )


__all__ = [
    "DECLARED_STEPS",
    "OBSERVED_STEPS",
    "STATES",
    "STEPS",
    "GuidedSession",
    "SessionError",
    "SessionEvent",
    "SessionStore",
    "begin",
    "enqueue_comparison",
    "finish",
    "record_step",
    "session_hashes",
]
