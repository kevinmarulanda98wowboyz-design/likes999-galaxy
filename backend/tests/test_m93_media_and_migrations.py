"""M93: media subida, migraciones en el arranque y candado entre workers."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import auto_migrations, uploads

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
from app.main import app


# --------------------------------------------------------------------------- #
# uploads.detect_image_type: el tipo lo deciden los bytes, no el nombre
# --------------------------------------------------------------------------- #

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 40
GIF = b"GIF89a" + b"\x00" * 40
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"\x00" * 20
OGG = b"OggS" + b"\x00" * 40
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 40
M4A = b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 28
WAV = b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"\x00" * 20


@pytest.mark.parametrize(
    "data,expected",
    [(PNG, "png"), (JPG, "jpg"), (GIF, "gif"), (WEBP, "webp")],
)
def test_detect_image_type_por_firma(data, expected):
    assert uploads.detect_image_type(data) == expected


def test_html_disfrazado_de_png_se_rechaza():
    """Un fichero llamado .png con HTML dentro no es una imagen."""
    assert uploads.detect_image_type(b"<html><script>alert(1)</script>") is None


def test_riff_que_no_es_webp_se_rechaza():
    """RIFF tambien es WAV/AVI: sin la marca WEBP no es una imagen aceptable."""
    wav = b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"\x00" * 20
    assert uploads.detect_image_type(wav) is None


@pytest.mark.parametrize(
    "data,expected",
    [(OGG, "ogg"), (WEBM, "webm"), (M4A, "m4a"), (WAV, "wav")],
)
def test_detect_audio_type_por_firma(data, expected):
    assert uploads.detect_audio_type(data) == expected


def test_audio_disfrazado_de_ogg_se_rechaza():
    assert uploads.detect_audio_type(b"no soy audio") is None


def test_store_audio_rechaza_no_audio(tmp_path):
    with pytest.raises(uploads.UploadError) as exc:
        uploads.store_audio(b"<script>x</script>", raw_name="nota.ogg", upload_dir=tmp_path)
    assert exc.value.code == "formato_no_soportado"


def test_store_audio_nombra_el_servidor_y_guarda(tmp_path):
    url = uploads.store_audio(OGG, raw_name="Mi Nota!.ogg", upload_dir=tmp_path)
    assert url.startswith("/static/uploads/")
    assert url.endswith(".ogg")
    assert "Mi Nota!" not in url
    assert (tmp_path / url.rsplit("/", 1)[-1]).read_bytes() == OGG


def test_safe_stem_no_deja_travesia_de_rutas():
    assert "/" not in uploads.safe_stem("../../etc/passwd")
    assert ".." not in uploads.safe_stem("../../etc/passwd")


def test_store_image_rechaza_no_imagen(tmp_path):
    with pytest.raises(uploads.UploadError) as exc:
        uploads.store_image(b"<script>x</script>", raw_name="a.png", upload_dir=tmp_path)
    assert exc.value.code == "formato_no_soportado"


def test_store_image_rechaza_vacio(tmp_path):
    with pytest.raises(uploads.UploadError) as exc:
        uploads.store_image(b"", raw_name="a.png", upload_dir=tmp_path)
    assert exc.value.code == "vacio"


def test_store_image_rechaza_demasiado_grande(tmp_path):
    grande = PNG + b"\x00" * (uploads.MAX_UPLOAD_BYTES + 1)
    with pytest.raises(uploads.UploadError) as exc:
        uploads.store_image(grande, raw_name="a.png", upload_dir=tmp_path)
    assert exc.value.code == "demasiado_grande"


def test_store_image_nombra_el_servidor_y_guarda(tmp_path):
    url = uploads.store_image(PNG, raw_name="Mi Foto!.PNG", upload_dir=tmp_path)
    assert url.startswith("/static/uploads/")
    assert url.endswith(".png")
    # El nombre lo genera el servidor: el original no aparece entero.
    assert "Mi Foto!" not in url
    guardado = tmp_path / url.rsplit("/", 1)[-1]
    assert guardado.read_bytes() == PNG


def test_store_image_dos_subidas_no_colisionan(tmp_path):
    a = uploads.store_image(PNG, raw_name="x.png", upload_dir=tmp_path)
    b = uploads.store_image(PNG, raw_name="x.png", upload_dir=tmp_path)
    assert a != b


# --------------------------------------------------------------------------- #
# Endpoint /cuenta/feed/subir
# --------------------------------------------------------------------------- #

def test_subir_sin_sesion_devuelve_401(temp_db):
    with TestClient(app) as client:
        r = client.post(
            "/cuenta/feed/subir",
            files={"file": ("a.png", PNG, "image/png")},
            follow_redirects=False,
        )
    assert r.status_code in (401, 403, 429)


# --------------------------------------------------------------------------- #
# auto_migrations: elegir el camino correcto segun el estado de la base
# --------------------------------------------------------------------------- #

def test_apply_migrations_base_vacia_hace_upgrade(tmp_path):
    from sqlalchemy import create_engine

    url = f"sqlite:///{tmp_path / 'vacia.db'}"
    engine = create_engine(url)
    assert auto_migrations.apply_migrations(engine, url) == "upgrade"
    with sqlite3.connect(tmp_path / "vacia.db") as c:
        assert c.execute("select count(*) from alembic_version").fetchone()[0] == 1


def test_apply_migrations_base_poblada_sin_sello_hace_stamp(tmp_path, temp_db):
    """Una base creada con create_all y sin sello se marca, no se re-migra."""
    from app import db as db_module

    db_module.init_db()
    url = f"sqlite:///{temp_db}"
    assert auto_migrations.apply_migrations(db_module._engine, url) == "stamp"


def test_apply_migrations_con_sello_hace_upgrade(tmp_path):
    from sqlalchemy import create_engine

    url = f"sqlite:///{tmp_path / 'sellada.db'}"
    engine = create_engine(url)
    auto_migrations.apply_migrations(engine, url)
    # Ya tiene sello: el segundo paso vuelve por ``upgrade`` (no-op).
    assert auto_migrations.apply_migrations(engine, url) == "upgrade"


def test_apply_migrations_recupera_una_base_sellada_atrasada(tmp_path):
    """Regresion F-M120-1: la tabla nueva se crea una vez, no dos.

    La base de produccion esta sellada en la revision anterior. Si la migracion
    no corre antes de ``create_all``, el DDL choca con la tabla ya creada y el
    arranque muere en bucle.
    """
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    url = f"sqlite:///{tmp_path / 'atrasada.db'}"
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "8edbbc3225dd")

    engine = create_engine(url)
    assert auto_migrations.apply_migrations(engine, url) == "upgrade"
    with engine.connect() as connection:
        tables = {
            row[0]
            for row in connection.exec_driver_sql(
                "select name from sqlite_master where type='table'"
            )
        }
        version = connection.exec_driver_sql(
            "select version_num from alembic_version"
        ).fetchone()[0]
        columns = {
            row[1] for row in connection.exec_driver_sql("pragma table_info(stories)")
        }
        chat_columns = {
            row[1] for row in connection.exec_driver_sql("pragma table_info(chat_messages)")
        }
        space_columns = {
            row[1] for row in connection.exec_driver_sql("pragma table_info(space_messages)")
        }
    assert "story_music" in tables
    assert "story_reactions" in tables
    assert "media_kind" in columns
    assert {"poster_url", "layers", "audio", "visibility", "views"} <= columns
    assert {"audio_url", "audio_duration_ms", "reply_to_id"} <= chat_columns
    assert {"audio_url", "audio_duration_ms", "reply_to_id"} <= space_columns
    # La cabeza se calcula del grafo de revisiones: anadir una migracion nueva
    # no debe romper esta prueba (antes fijaba el SHA de M123 a mano).
    from alembic.script import ScriptDirectory

    assert version == ScriptDirectory.from_config(cfg).get_current_head()


def test_migrar_antes_de_create_all_no_choca(tmp_path):
    """El orden del arranque: migrar y despues crear lo que falte."""
    from sqlalchemy import create_engine

    from app import db as db_module

    url = f"sqlite:///{tmp_path / 'orden.db'}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    assert auto_migrations.apply_migrations(engine, url) == "upgrade"
    db_module.Base.metadata.create_all(engine)
    with engine.connect() as connection:
        names = {
            row[0]
            for row in connection.exec_driver_sql(
                "select name from sqlite_master where type='table'"
            )
        }
    assert {"post_media", "post_music", "social_posts"} <= names


# --------------------------------------------------------------------------- #
# startup_lock: serializa el bootstrap entre workers
# --------------------------------------------------------------------------- #

def test_startup_lock_es_reentrante_tras_salir():
    """El lock se libera al salir del contexto; se puede volver a tomar."""
    from app.startup_lock import startup_lock

    with startup_lock():
        pass
    with startup_lock():
        pass


# --------------------------------------------------------------------------- #
# Carreras: la reaccion y el seguimiento van bajo BEGIN IMMEDIATE
# --------------------------------------------------------------------------- #

def test_toggle_like_y_follow_liberan_el_lock_de_escritura(session):
    """Tras alternar, otra conexion puede tomar el lock de escritura.

    Es la invariante que importa: la seccion tomaba ``BEGIN IMMEDIATE``, asi
    que si no lo soltara, la siguiente escritura se quedaria esperando hasta
    agotar ``busy_timeout``. No se comprueba ``in_transaction()`` porque un
    SELECT posterior al ``commit`` (el recuento de likes) reabre una
    transaccion de lectura, que en SQLite no toma lock.
    """
    from app import seed, social_graph
    from app.db import SocialPost, SessionLocal, User

    seed.seed(session)
    autor = session.query(User).first()
    post = SocialPost(user_id=autor.id, body="hola")
    session.add(post)
    session.commit()

    otro = User(email="otro@ejemplo.com", password_hash="x")
    session.add(otro)
    session.commit()

    social_graph.toggle_like(session, user=otro, post_id=post.id)
    social_graph.follow(session, follower=otro, followee_id=autor.id)

    # Otra conexion debe poder escribir de inmediato: si el lock siguiera
    # tomado, este BEGIN IMMEDIATE no volveria hasta agotar el timeout.
    otra = SessionLocal()
    try:
        otra.execute(__import__("sqlalchemy").text("BEGIN IMMEDIATE"))
        otra.rollback()
    finally:
        otra.close()
