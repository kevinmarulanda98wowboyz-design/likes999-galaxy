"""Pool local de credenciales públicas de superficie.

El pool guarda claves que el navegador ya entrega en assets públicos (por
ejemplo la ``anon key`` de Supabase o la Web API key de Firebase). Nunca guarda
refresh tokens ni contraseñas. El archivo vive fuera del repositorio, por
defecto en ``~/.ff_keys.json``, con permisos ``0600`` y escritura atómica.

La API de lectura devuelve valores completos sólo para uso interno del backend.
``summary()`` y el CLI enmascaran siempre el valor: el reporte humano no debe
imprimir una credencial completa.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

DEFAULT_PATH = Path.home() / ".ff_keys.json"
PATH_ENV = "LIKES999_KEYPOOL"
PATH_ENV_ALT = "FF_KEYS"
MASKED = "***"


def _repo_root() -> Path:
    module = Path(__file__).resolve()
    for parent in module.parents:
        if (parent / "config" / "providers.yaml").exists() or (parent / ".git").exists():
            return parent
    return module.parents[3]


REPO_ROOT = _repo_root()


class KeyPoolError(RuntimeError):
    """El pool no puede usarse con la ruta pedida."""


class KeyPoolPathError(KeyPoolError):
    """La ruta cae dentro del repositorio versionado."""


def mask(value: str) -> str:
    """Devuelve una vista segura de una credencial para logs y reportes."""
    text = str(value or "")
    if not text:
        return ""
    if len(text) <= 8:
        return MASKED
    return f"{text[:4]}…{text[-4:]}"


@dataclass(frozen=True)
class KeyRecord:
    provider: str
    kind: str
    value: str
    source: str = ""
    added_at: str = ""
    last_used: str = ""
    uses: int = 0

    @property
    def id(self) -> str:
        return f"{self.provider}:{self.kind}:{mask(self.value)}"

    def masked(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "kind": self.kind,
            "value": mask(self.value),
            "source": self.source,
            "added_at": self.added_at,
            "last_used": self.last_used,
            "uses": self.uses,
        }


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _inside_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(REPO_ROOT)
    except ValueError:
        return False
    return True


class KeyPool:
    """Pool JSON con rotación simple por proveedor y tipo de clave."""

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        clock=None,
        allow_repo_path: bool = False,
    ) -> None:
        raw = Path(path or os.environ.get(PATH_ENV) or os.environ.get(PATH_ENV_ALT) or DEFAULT_PATH)
        if not allow_repo_path and _inside_repo(raw):
            raise KeyPoolPathError(
                f"El pool no puede vivir dentro del repositorio: {raw}. "
                f"Use {DEFAULT_PATH} o defina {PATH_ENV}."
            )
        self.path = raw.expanduser()
        self._clock = clock or _now
        self._lock = threading.RLock()
        self._data: dict[str, Any] = self._load()
        if self.path.exists():
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    @classmethod
    def from_env(
        cls,
        env: dict[str, str] | None = None,
        *,
        allow_repo_path: bool = False,
    ) -> "KeyPool | None":
        active = dict(os.environ if env is None else env)
        raw = str(active.get(PATH_ENV) or active.get(PATH_ENV_ALT) or "").strip()
        if not raw:
            return None
        return cls(raw, allow_repo_path=allow_repo_path)

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("version", 1)
        data.setdefault("keys", [])
        if not isinstance(data["keys"], list):
            data["keys"] = []
        return data

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self._data, ensure_ascii=False, indent=2, sort_keys=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
        finally:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        tmp.replace(self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def _items(self) -> list[dict[str, Any]]:
        return [item for item in self._data.get("keys", []) if isinstance(item, dict)]

    def put(
        self,
        provider: str,
        kind: str,
        value: str,
        *,
        source: str = "",
        meta: dict[str, Any] | None = None,
    ) -> KeyRecord:
        provider = str(provider or "").strip()
        kind = str(kind or "").strip()
        value = str(value or "").strip()
        if not provider or not kind or not value:
            raise ValueError("provider, kind y value son obligatorios")
        now = self._clock().astimezone(dt.timezone.utc).isoformat()
        with self._lock:
            for item in self._items():
                if (
                    str(item.get("provider", "")) == provider
                    and str(item.get("kind", "")) == kind
                    and str(item.get("value", "")) == value
                ):
                    if source:
                        item["source"] = source
                    if meta:
                        item.setdefault("meta", {}).update(meta)
                    self._save()
                    return self._record(item)
            item = {
                "provider": provider,
                "kind": kind,
                "value": value,
                "source": str(source or ""),
                "added_at": now,
                "last_used": "",
                "uses": 0,
            }
            if meta:
                item["meta"] = dict(meta)
            self._data.setdefault("keys", []).append(item)
            self._data["updated_at"] = now
            self._save()
            return self._record(item)

    def put_many(
        self,
        provider: str,
        kind: str,
        values: Iterable[str],
        *,
        source: str = "",
    ) -> list[KeyRecord]:
        out: list[KeyRecord] = []
        for value in values:
            if str(value or "").strip():
                out.append(self.put(provider, kind, value, source=source))
        return out

    def get(self, provider: str, kind: str) -> str:
        """Primer valor completo. Uso interno: nunca imprimir el resultado."""
        with self._lock:
            for item in self._items():
                if (
                    str(item.get("provider", "")) == provider
                    and str(item.get("kind", "")) == kind
                    and str(item.get("value", ""))
                ):
                    return str(item["value"])
        return ""

    def acquire(self, provider: str, kind: str) -> str:
        """Rotación estable: usa la clave menos usada/antigua y la marca."""
        with self._lock:
            candidates = [
                item
                for item in self._items()
                if str(item.get("provider", "")) == provider
                and str(item.get("kind", "")) == kind
                and str(item.get("value", ""))
            ]
            if not candidates:
                return ""
            candidates.sort(
                key=lambda item: (
                    int(item.get("uses", 0) or 0),
                    str(item.get("last_used", "") or ""),
                )
            )
            chosen = candidates[0]
            chosen["uses"] = int(chosen.get("uses", 0) or 0) + 1
            chosen["last_used"] = self._clock().astimezone(dt.timezone.utc).isoformat()
            self._save()
            return str(chosen["value"])

    def delete(self, provider: str, kind: str, value: str | None = None) -> int:
        provider = str(provider or "").strip()
        kind = str(kind or "").strip()
        removed = 0
        with self._lock:
            kept: list[dict[str, Any]] = []
            for item in self._items():
                same = (
                    str(item.get("provider", "")) == provider
                    and str(item.get("kind", "")) == kind
                    and (value is None or str(item.get("value", "")) == str(value))
                )
                if same:
                    removed += 1
                else:
                    kept.append(item)
            if removed:
                self._data["keys"] = kept
                self._save()
        return removed

    def _record(self, item: dict[str, Any]) -> KeyRecord:
        return KeyRecord(
            provider=str(item.get("provider", "")),
            kind=str(item.get("kind", "")),
            value=str(item.get("value", "")),
            source=str(item.get("source", "")),
            added_at=str(item.get("added_at", "")),
            last_used=str(item.get("last_used", "")),
            uses=int(item.get("uses", 0) or 0),
        )

    def records(self) -> list[KeyRecord]:
        with self._lock:
            return [self._record(item) for item in self._items()]

    def summary(self) -> dict[str, Any]:
        providers: dict[str, dict[str, Any]] = {}
        with self._lock:
            for record in self.records():
                entry = providers.setdefault(
                    record.provider, {"kinds": {}, "total": 0}
                )
                bucket = entry["kinds"].setdefault(record.kind, [])
                bucket.append(
                    {
                        "value": mask(record.value),
                        "source": record.source,
                        "uses": record.uses,
                    }
                )
                entry["total"] += 1
        return {
            "path": str(self.path),
            "permissions": self.permissions(),
            "providers": providers,
        }

    def permissions(self) -> str:
        try:
            return oct(self.path.stat().st_mode & 0o777)
        except OSError:
            return ""


__all__ = [
    "DEFAULT_PATH",
    "KeyPool",
    "KeyPoolError",
    "KeyPoolPathError",
    "KeyRecord",
    "MASKED",
    "PATH_ENV",
    "PATH_ENV_ALT",
    "mask",
]
