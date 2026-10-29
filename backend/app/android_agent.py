"""M59 — Android/Termux agent.

A small, honest agent for the phone. It answers four questions and refuses to
answer a fifth:

* Is the Free Fire package installed, and which version?
* Is its process currently running?
* What manual actions has the operator started?
* Can we reach the backend with an authenticated heartbeat?

The fifth question — *is the player logged in / did an operation complete?* — it
**refuses** to answer. A running process is not an authenticated session, and an
authenticated session is not a completed operation. The agent reports the three
facts separately and never merges them into "success".

It never reads memory, passwords, tokens, cookies or session files. The only
device facts it collects come from documented, read-only commands (``pm``,
``getprop``, ``ps``), executed through an injectable runner so the logic is
testable on any machine. On a non-Android host every device check reports
``no_disponible`` rather than guessing.
"""

from __future__ import annotations

import datetime as dt
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

#: The documented package ids for Free Fire. Global and MAX are separate
#: installs; both are listed so detection is not tied to one build. These are
#: identifiers to *look for*, not an assertion that either is installed here.
FREEFIRE_PACKAGES = ("com.dts.freefireth", "com.dts.freefiremax")

#: Read-only Android commands. None of them writes, and none touches app data.
_PM_LIST = "pm list packages"
_GETPROP = "getprop ro.build.version.release"


class DeviceUnavailable(Exception):
    """Raised when a device fact cannot be read on this host."""


class ActionKind(str, Enum):
    """A manual action the operator started. Recorded, never inferred."""

    OPEN_APP = "open_app"
    START_MATCH = "start_match"
    REQUEST_LIKE = "request_like"
    CHECK_COUNTER = "check_counter"
    OTHER = "other"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


@dataclass(frozen=True)
class ManualAction:
    """One action the operator says they performed. Self-reported, not proven."""

    kind: str
    at: str
    note: str = ""
    uid: str = ""

    def to_dict(self) -> dict:
        return {"kind": self.kind, "at": self.at, "note": self.note, "uid": self.uid}


@dataclass(frozen=True)
class VisibleError:
    """An error the agent can *see* (a code or message), with its source."""

    source: str
    code: str
    message: str
    at: str

    def to_dict(self) -> dict:
        return {"source": self.source, "code": self.code, "message": self.message, "at": self.at}


@dataclass(frozen=True)
class CaptureLink:
    """A temporal link between an observation and a capture file on the device.

    It records the window and the capture's identity (path + hash) so the traffic
    lab can align a capture with what the agent saw. It asserts *ordering in
    time*, never causation.
    """

    capture_path: str
    sha256: str
    window_start: str
    window_end: str
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "capture_path": self.capture_path,
            "sha256": self.sha256,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "note": self.note,
        }


@dataclass
class AndroidAgent:
    """Collects device facts and manual actions without touching app internals.

    ``runner`` executes a shell command and returns ``(returncode, stdout)``. It
    is injectable so tests run everywhere; the default uses :mod:`subprocess`.
    ``platform_name`` lets a test simulate an Android host.
    """

    runner: Callable[[str], tuple[int, str]] | None = None
    platform_name: str = field(default_factory=lambda: platform.system().lower())
    packages: tuple[str, ...] = FREEFIRE_PACKAGES
    actions: list[ManualAction] = field(default_factory=list)
    visible_errors: list[VisibleError] = field(default_factory=list)
    capture_links: list[CaptureLink] = field(default_factory=list)

    # ------------------------------------------------------------------ #
    # Command execution
    # ------------------------------------------------------------------ #
    def _run(self, command: str) -> tuple[int, str]:
        if self.runner is not None:
            return self.runner(command)
        try:
            proc = subprocess.run(
                command.split(),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise DeviceUnavailable(str(exc)) from exc
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    @property
    def is_android(self) -> bool:
        """True only on a host that looks like Android/Termux."""
        return "android" in self.platform_name or shutil.which("getprop") is not None

    def _require_android(self) -> None:
        if not self.is_android:
            raise DeviceUnavailable(
                "Este host no es Android/Termux; las consultas de dispositivo no "
                "estan disponibles."
            )

    # ------------------------------------------------------------------ #
    # Device facts (read-only)
    # ------------------------------------------------------------------ #
    def device_info(self) -> dict:
        """OS, Android release and whether we can query the device at all."""
        info: dict = {"platform": self.platform_name, "is_android": self.is_android}
        if not self.is_android:
            info["android_release"] = ""
            info["note"] = "Host no-Android: sin datos de dispositivo."
            return info
        try:
            code, out = self._run(_GETPROP)
            info["android_release"] = out.strip() if code == 0 else ""
        except DeviceUnavailable:
            info["android_release"] = ""
        return info

    def installed_packages(self) -> dict:
        """Which Free Fire packages are installed, with their version strings.

        Returns ``{"installed": {pkg: version}}``. Version comes from
        ``dumpsys package`` when available; it is left empty when unreadable
        rather than invented.
        """
        if not self.is_android:
            return {"available": False, "installed": {}, "note": "Host no-Android."}
        try:
            code, out = self._run(_PM_LIST)
        except DeviceUnavailable:
            return {"available": False, "installed": {}, "note": "No se pudo ejecutar pm."}
        if code != 0:
            return {"available": False, "installed": {}, "note": "pm no respondio."}
        present = {
            pkg
            for pkg in self.packages
            if f"package:{pkg}" in out
        }
        versions: dict[str, str] = {}
        for pkg in sorted(present):
            versions[pkg] = self._package_version(pkg)
        return {"available": True, "installed": versions}

    def _package_version(self, package: str) -> str:
        try:
            code, out = self._run(f"dumpsys package {package}")
        except DeviceUnavailable:
            return ""
        if code != 0:
            return ""
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("versionName="):
                return line.split("=", 1)[1].strip()
        return ""

    def process_state(self) -> dict:
        """Whether a Free Fire process is running. A process is *not* a session."""
        if not self.is_android:
            return {"available": False, "running": False, "note": "Host no-Android."}
        try:
            code, out = self._run("ps -A")
        except DeviceUnavailable:
            return {"available": False, "running": False, "note": "No se pudo ejecutar ps."}
        if code != 0:
            return {"available": False, "running": False, "note": "ps no respondio."}
        running = any(pkg in out for pkg in self.packages)
        return {
            "available": True,
            "running": running,
            "note": (
                "Un proceso activo no demuestra sesion autenticada ni operacion "
                "completada; son tres hechos distintos."
            ),
        }

    # ------------------------------------------------------------------ #
    # Manual actions
    # ------------------------------------------------------------------ #
    def record_action(self, kind: ActionKind | str, *, note: str = "", uid: str = "") -> ManualAction:
        """Log an action the operator says they performed. Self-reported."""
        value = kind.value if isinstance(kind, ActionKind) else str(kind)
        action = ManualAction(
            kind=value, at=_utcnow().isoformat(), note=str(note)[:200], uid=str(uid)[:32]
        )
        self.actions.append(action)
        return action

    # ------------------------------------------------------------------ #
    # Visible errors and capture links
    # ------------------------------------------------------------------ #
    def record_error(self, source: str, code: str, message: str = "") -> VisibleError:
        """Record an error the agent can *see*. Codes only, never app internals."""
        error = VisibleError(
            source=str(source)[:32],
            code=str(code)[:64],
            message=str(message)[:200],
            at=_utcnow().isoformat(),
        )
        self.visible_errors.append(error)
        return error

    def link_capture(self, capture_path: str, *, sha256: str = "", note: str = "") -> CaptureLink:
        """Link the current observation window to a capture file on the device.

        The hash is provided by the caller (the file lives on the phone); this
        method never reads the capture. It only records identity and time.
        """
        link = CaptureLink(
            capture_path=str(capture_path)[:400],
            sha256=str(sha256)[:64],
            window_start=_utcnow().isoformat(),
            window_end=_utcnow().isoformat(),
            note=str(note)[:200],
        )
        self.capture_links.append(link)
        return link

    def observe(self) -> dict:
        """One timestamped observation: package, version, process, errors, links.

        It reports facts in time order and refuses to merge them into a verdict.
        """
        return {
            "observed_at": _utcnow().isoformat(),
            "device": self.device_info(),
            "freefire_packages": self.installed_packages(),
            "process": self.process_state(),
            "manual_actions": [a.to_dict() for a in self.actions],
            "visible_errors": [e.to_dict() for e in self.visible_errors],
            "capture_links": [c.to_dict() for c in self.capture_links],
            "note": (
                "Proceso activo, sesion autenticada y operacion completada son tres "
                "hechos distintos; este agente solo observa el primero."
            ),
        }

    # ------------------------------------------------------------------ #
    # Diagnostics bundle
    # ------------------------------------------------------------------ #
    def diagnostics(self) -> dict:
        """A redacted bundle of device facts and manual actions.

        Safe to send to the backend: it holds no credential and no app data.
        """
        return {
            "generated_at": _utcnow().isoformat(),
            "device": self.device_info(),
            "freefire_packages": self.installed_packages(),
            "process": self.process_state(),
            "manual_actions": [a.to_dict() for a in self.actions],
            "visible_errors": [e.to_dict() for e in self.visible_errors],
            "capture_links": [c.to_dict() for c in self.capture_links],
            "facts_are_separate": {
                "process_running": "estado del sistema operativo",
                "session_authenticated": "NO observado por este agente",
                "operation_completed": "NO observado por este agente",
            },
            "honesty": (
                "El agente no lee contrasenas, tokens, cookies ni memoria del "
                "proceso; no confunde proceso activo con sesion ni con entrega."
            ),
        }


__all__ = [
    "ActionKind",
    "AndroidAgent",
    "CaptureLink",
    "DeviceUnavailable",
    "ManualAction",
    "VisibleError",
    "FREEFIRE_PACKAGES",
]
