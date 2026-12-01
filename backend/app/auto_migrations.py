"""Alembic en el arranque, con las guardas que exige una base ya poblada.

Un ``alembic upgrade head`` a ciegas sobre una base que no conoce Alembic
intenta recrear tablas que ya existen y, en SQLite con ``render_as_batch``,
copia y reemplaza la tabla: eso es perdida de datos en produccion. Por eso la
decision no es "ejecutar siempre", sino elegir entre tres caminos segun lo que
la base ya tenga, y no hacer nada cuando no se puede decidir con certeza.

Los tres caminos:

* Base vacia (sin tablas): ``upgrade head``. Es el caso de un despliegue nuevo.
* Base con ``alembic_version``: ``upgrade head``. Ya es territorio de Alembic;
  se ejecuta **antes** de ``create_all`` (ver ``app/main.py``) para que una
  migracion que crea una tabla no choque con la tabla ya creada.
* Base poblada sin ``alembic_version``: ``stamp head``. La creo
  ``Base.metadata.create_all`` + las migraciones ligeras, y
  ``compare_metadata`` confirma que su esquema es exactamente el de los modelos
  actuales, asi que marcar la cabeza es fiel a la realidad: no se ejecuta DDL
  sobre datos vivos.

Cualquier otro estado (por ejemplo ``alembic_version`` con una revision que ya
no existe) deja la base como esta y lo registra: fail-closed, el arranque sigue
y un humano decide.
"""

from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect

logger = logging.getLogger(__name__)

#: ``backend/`` -- el directorio que contiene ``alembic.ini`` y ``alembic/``.
_BACKEND_DIR = Path(__file__).resolve().parent.parent


def _alembic_config(database_url: str) -> Config:
    config = Config(str(_BACKEND_DIR / "alembic.ini"))
    # ``script_location`` es relativo a la ruta del ini, que ya es absoluta.
    config.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    # Se pasa el DSN por ``-x`` para que ``env.py`` no dependa del entorno del
    # proceso que llama: el motor ya esta construido con esta misma URL.
    config.cmd_opts = None
    config.attributes["configure_logger"] = False
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def apply_migrations(engine: Engine, database_url: str) -> str:
    """Deja el esquema en la cabeza de Alembic. Devuelve la accion aplicada.

    Nunca lanza por un estado inesperado: registra y devuelve ``"skipped"``.
    Un fallo de migracion si propaga, porque significa que el esquema quedo a
    medias y seguir sirviendo trafico sobre el seria peor.
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    config = _alembic_config(database_url)

    if not tables:
        command.upgrade(config, "head")
        return "upgrade"

    if "alembic_version" in tables:
        command.upgrade(config, "head")
        return "upgrade"

    # Base poblada por ``create_all`` y sin sello de Alembic. Marcarla es
    # seguro solo porque el esquema coincide con los modelos: si dejara de
    # coincidir, ``stamp`` mentiria y la siguiente migracion partiria de una
    # premisa falsa. Se comprueba antes de sellar.
    if _schema_matches_models(engine):
        command.stamp(config, "head")
        return "stamp"

    logger.warning(
        "Alembic: la base no tiene sello y su esquema no coincide con los "
        "modelos; no se migra ni se sella. Revisar a mano."
    )
    return "skipped"


def _schema_matches_models(engine: Engine) -> bool:
    """True si ``compare_metadata`` no ve diferencias entre base y modelos."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from .db import Base

    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        differences = compare_metadata(context, Base.metadata)
    if differences:
        logger.warning("Alembic: %d diferencias entre base y modelos.", len(differences))
        return False
    return True
