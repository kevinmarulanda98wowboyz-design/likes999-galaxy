"""Código de un solo uso del proveedor LimiteLike.

El código no se guarda en la base ni en logs. Vive en un archivo 0600 porque
rota cada envío; el entorno queda como respaldo para pruebas y arranque.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV = "LIMITELIKE_CODE"
PATH_ENV = "LIKES999_LIMITELIKE_CODE_FILE"
DEFAULT_PATH = "/data/wire/limitelike_code"


def path() -> Path:
    return Path(os.environ.get(PATH_ENV, DEFAULT_PATH)).expanduser()


def get_code() -> str:
    value = str(os.environ.get(ENV, "") or "").strip()
    if value:
        return value
    try:
        return path().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def set_code(code: str) -> None:
    value = str(code or "").strip()
    if not value:
        raise ValueError("codigo_vacio")
    # Un enlace de pago no es un code de LimiteLike; aceptarlo deja la cola
    # sin respaldo y cobra pedidos que no se pueden entregar.
    if value.lower().startswith(("http://", "https://")) or len(value) > 128:
        raise ValueError("codigo_invalido")
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(value)
    tmp.replace(target)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass


def clear_code() -> None:
    try:
        path().unlink()
    except OSError:
        pass


__all__ = ["get_code", "set_code", "clear_code", "path"]
