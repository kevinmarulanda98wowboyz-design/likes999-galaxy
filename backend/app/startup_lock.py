"""Candado de arranque entre procesos.

Con varios workers ASGI (``gunicorn -k uvicorn.workers.UvicornWorker -w N``)
cada worker ejecuta ``_startup`` por su cuenta. El bootstrap crea el esquema,
sella Alembic y da de alta el cliente admin: si dos workers lo hacen a la vez,
comparten conexiones SQLite contra el mismo fichero y uno de los dos puede
perder la carrera al crear una tabla o al insertar el admin.

``init_db`` es idempotente *en secuencia*; este candado lo vuelve idempotente
*tambien en paralelo*, tomando un lock de fichero antes de tocar la base. El
segundo worker espera, encuentra el trabajo hecho y sigue.
"""

from __future__ import annotations

import fcntl
import logging
import os
import tempfile
from contextlib import contextmanager
from typing import Iterator

logger = logging.getLogger(__name__)

#: Un lock por despliegue. Cada contenedor tiene su propio ``/tmp``, que es
#: justo el alcance que se quiere: serializa los workers de *esta* instancia,
#: no instancias distintas.
LOCK_PATH = os.path.join(tempfile.gettempdir(), "likes999-startup.lock")


@contextmanager
def startup_lock() -> Iterator[None]:
    """Serializa el bootstrap de arranque entre los workers del proceso.

    Bloquea hasta obtener el lock. En un sistema donde ``fcntl`` no exista
    (Windows) o el fichero no se pueda abrir, sigue sin lock: el arranque no
    debe caerse por no poder crear un fichero temporal, y en ese caso el
    comportamiento es el de siempre (un solo worker).
    """
    try:
        handle = open(LOCK_PATH, "w")
    except OSError:  # pragma: no cover - entorno sin /tmp escribible
        logger.warning("Sin candado de arranque: no se pudo abrir %s", LOCK_PATH)
        yield
        return

    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()
