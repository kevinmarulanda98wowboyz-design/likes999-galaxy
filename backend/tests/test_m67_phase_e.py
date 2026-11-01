"""M67 (Fase E) — migraciones Alembic y unificacion de rutas bajo ``/api/v1``.

Todo offline: base SQLite en un archivo temporal y ``TestClient`` en proceso.
**Ningun** proveedor real, ninguna llamada de red, ningun envio de likes: las
invariantes (``dry_run``, proveedor simulado, ``webhooks_enabled``) se comprueban
al final del modulo para que una regresion no pase desapercibida.

Las pruebas de migracion ejecutan Alembic de verdad (``upgrade``/``downgrade``)
sobre una base desechable y comparan el esquema resultante con el ``metadata``
de los modelos: si alguien edita un modelo sin generar la revision, la
comparacion deja de estar vacia y el test falla.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from app import api_versioning as v1
from app import main as main_module
from app.config import settings
from app.db import Base
from app.integration_readiness import assess_readiness
from app.main import app

BACKEND = Path(__file__).resolve().parents[1]
ALEMBIC_INI = BACKEND / "alembic.ini"
ALEMBIC_DIR = BACKEND / "alembic"


def _sqlite_url(path: Path) -> str:
    return f"sqlite:///{path}"


def _alembic_config(url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_DIR))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


@pytest.fixture()
def migration_db(tmp_path):
    """A throwaway database file plus its Alembic config."""
    db_file = tmp_path / "m67_migrations.db"
    url = _sqlite_url(db_file)
    return db_file, url, _alembic_config(url)


# --------------------------------------------------------------------------- #
# 1. Configuracion de Alembic
# --------------------------------------------------------------------------- #
class TestAlembicConfiguration:
    def test_ini_has_no_committed_dsn(self):
        """``alembic.ini`` must not carry a real DSN (or a secret in one)."""
        text = ALEMBIC_INI.read_text(encoding="utf-8")
        assert "sqlalchemy.url = driver://unset" in text
        assert "user:pass@" not in text
        assert "password" not in text.lower()

    def test_env_resolves_url_dynamically(self):
        """The DSN comes from settings, not from a hardcoded string."""
        text = (ALEMBIC_DIR / "env.py").read_text(encoding="utf-8")
        assert "settings.database_url" in text
        assert "target_metadata = Base.metadata" in text

    def test_env_supports_batch_mode_for_sqlite(self):
        text = (ALEMBIC_DIR / "env.py").read_text(encoding="utf-8")
        assert "render_as_batch" in text

    def test_env_keeps_existing_loggers(self):
        """fileConfig must not switch off the application's loggers."""
        text = (ALEMBIC_DIR / "env.py").read_text(encoding="utf-8")
        assert "disable_existing_loggers=False" in text

    def test_single_head_and_initial_revision_is_root(self):
        script = ScriptDirectory.from_config(
            _alembic_config(_sqlite_url(Path("/tmp/unused-m67.db")))
        )
        heads = script.get_heads()
        assert len(heads) == 1, f"se esperaba una sola cabeza, hay {heads}"
        # M94 y posteriores encadenan revisiones encima de la inicial, asi que la
        # cabeza ya no es la raiz. Lo que sigue siendo invariante es que la
        # cadena tenga un unico origen y que ese origen sea el esquema inicial.
        revision = script.get_revision(heads[0])
        while revision.down_revision is not None:
            revision = script.get_revision(revision.down_revision)
        assert "initial_schema_m67" in Path(revision.path).name

    def test_env_prefers_explicit_url_argument(self):
        """An explicit ``-x url=`` wins over the ini value."""
        from app.migration_support import resolve_database_url

        assert (
            resolve_database_url(
                override="sqlite:///explicit.db",
                configured="sqlite:///ignored.db",
                default="sqlite:///settings.db",
            )
            == "sqlite:///explicit.db"
        )

    def test_env_falls_back_to_ini_then_settings(self):
        """With no override, a real ini DSN wins; the marker falls back."""
        from app.migration_support import resolve_database_url

        assert (
            resolve_database_url(
                override=None,
                configured="postgresql://host/db",
                default="sqlite:///settings.db",
            )
            == "postgresql://host/db"
        )
        # ``alembic.ini`` ships the "unset" marker, so resolution must reach the
        # application setting instead of trying to dial the marker.
        assert (
            resolve_database_url(
                override=None, configured="driver://unset", default=settings.database_url
            )
            == settings.database_url
        )

    def test_batch_mode_is_sqlite_only(self):
        from app.migration_support import needs_batch_mode

        assert needs_batch_mode("sqlite:///x.db") is True
        assert needs_batch_mode("postgresql://host/db") is False


# --------------------------------------------------------------------------- #
# 2. La migracion inicial aplica, coincide con los modelos y revierte
# --------------------------------------------------------------------------- #
class TestInitialMigration:
    def test_upgrade_head_creates_every_model_table(self, migration_db):
        db_file, url, cfg = migration_db
        command.upgrade(cfg, "head")

        engine = create_engine(url)
        try:
            created = set(inspect(engine).get_table_names())
        finally:
            engine.dispose()

        assert "alembic_version" in created
        created.discard("alembic_version")
        assert created == set(Base.metadata.tables)

    def test_upgrade_is_idempotent(self, migration_db):
        _db_file, url, cfg = migration_db
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")  # second run must be a no-op, not an error

        engine = create_engine(url)
        try:
            names = set(inspect(engine).get_table_names())
        finally:
            engine.dispose()
        assert names == set(Base.metadata.tables) | {"alembic_version"}

    def test_migrated_schema_matches_model_metadata(self, migration_db):
        """No pending diff: the revision and the models describe one schema."""
        _db_file, url, cfg = migration_db
        command.upgrade(cfg, "head")

        engine = create_engine(url)
        try:
            with engine.connect() as conn:
                context = MigrationContext.configure(
                    conn, opts={"compare_type": True}
                )
                diff = compare_metadata(context, Base.metadata)
        finally:
            engine.dispose()

        assert diff == [], f"la migracion no refleja los modelos: {diff}"

    def test_downgrade_base_removes_application_tables(self, migration_db):
        _db_file, url, cfg = migration_db
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")

        engine = create_engine(url)
        try:
            inspector = inspect(engine)
            remaining = set(inspector.get_table_names())
            version_rows = (
                inspector.get_table_names() and remaining - {"alembic_version"}
            )
        finally:
            engine.dispose()

        assert version_rows == set(), f"quedaron tablas: {version_rows}"

    def test_partial_unique_indexes_survive_the_migration(self, migration_db):
        """The two partial unique indexes are the DB-level dedup guarantees."""
        _db_file, url, cfg = migration_db
        command.upgrade(cfg, "head")

        engine = create_engine(url)
        try:
            inspector = inspect(engine)
            request_indexes = {ix["name"] for ix in inspector.get_indexes("like_requests")}
            follower_indexes = {ix["name"] for ix in inspector.get_indexes("followers")}
        finally:
            engine.dispose()

        assert "uq_requests_idempotency_key" in request_indexes
        assert "uq_followers_active_uid_region" in follower_indexes


# --------------------------------------------------------------------------- #
# 3. Unificacion de rutas: /api/v1 canonico, /api legacy con Warning
# --------------------------------------------------------------------------- #
class TestVersionedPathHelpers:
    def test_canonical_target_strips_the_version(self):
        assert v1.canonical_target("/api/v1/providers") == "/api/providers"
        assert v1.canonical_target("/api/v1/requests/7/events") == "/api/requests/7/events"

    def test_canonical_target_ignores_other_paths(self):
        assert v1.canonical_target("/api/providers") is None
        assert v1.canonical_target("/health") is None
        assert v1.canonical_target("/admin") is None

    def test_is_legacy_path(self):
        assert v1.is_legacy_path("/api/providers") is True
        assert v1.is_legacy_path("/api/v1/providers") is False
        assert v1.is_legacy_path("/health") is False
        assert v1.is_legacy_path("/apiary") is False

    def test_replacement_path(self):
        assert v1.replacement_path("/api/requests") == "/api/v1/requests"
        assert v1.replacement_path("/api") == "/api/v1"

    def test_bare_api_is_legacy_not_canonical(self):
        """``/api`` alone is the old surface; ``/api/v1`` alone is the new one."""
        assert v1.is_legacy_path("/api") is True
        assert v1.canonical_target("/api") is None
        assert v1.canonical_target("/api/v1") == "/api"


class TestLegacyDeprecationHeader:
    def test_legacy_path_carries_the_warning_header(self, client):
        r = client.get("/api/providers")
        assert r.headers.get("Warning") == v1.LEGACY_WARNING
        assert r.headers["Warning"] == '299 - "Endpoint legacy obsoleto, migre a /api/v1/"'

    def test_warning_is_emitted_once(self, client):
        r = client.get("/api/providers")
        raw = r.headers.get_list("Warning")
        assert raw == [v1.LEGACY_WARNING]

    def test_canonical_path_has_no_warning(self, client):
        r = client.get("/api/v1/providers")
        assert "Warning" not in r.headers

    def test_non_api_path_has_no_warning(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert "Warning" not in r.headers

    def test_admin_html_surface_has_no_warning(self, client):
        r = client.get("/admin/login")
        assert "Warning" not in r.headers

    def test_legacy_404_still_warns(self, client):
        """A legacy path that does not exist is still a legacy call."""
        r = client.get("/api/definitely-not-a-route")
        assert r.status_code == 404
        assert r.headers.get("Warning") == v1.LEGACY_WARNING

    def test_canonical_404_does_not_warn(self, client):
        r = client.get("/api/v1/definitely-not-a-route")
        assert r.status_code == 404
        assert "Warning" not in r.headers


class TestCanonicalAliasBehaviour:
    def test_alias_returns_the_same_status_and_body(self, client, api_keys):
        keys = api_keys()
        headers = {"X-API-Key": keys["viewer"]}
        legacy = client.get("/api/providers", headers=headers)
        canonical = client.get("/api/v1/providers", headers=headers)

        assert legacy.status_code == canonical.status_code == 200
        assert legacy.json() == canonical.json()

    def test_alias_forwards_authentication(self, client):
        """The alias must not bypass auth: no key means 401 either way."""
        assert client.get("/api/providers").status_code == 401
        assert client.get("/api/v1/providers").status_code == 401

    def test_alias_works_for_post(self, client):
        legacy = client.post("/api/resolve", json={})
        canonical = client.post("/api/v1/resolve", json={})
        assert legacy.status_code == canonical.status_code
        assert legacy.json() == canonical.json()

    def test_alias_works_for_path_parameters(self, client, api_keys):
        keys = api_keys()
        headers = {"X-API-Key": keys["viewer"]}
        legacy = client.get("/api/requests/1", headers=headers)
        canonical = client.get("/api/v1/requests/1", headers=headers)
        assert legacy.status_code == canonical.status_code == 404
        assert legacy.json() == canonical.json()

    def test_alias_preserves_the_query_string(self, client):
        legacy = client.get("/api/catalog/search?q=zzz")
        canonical = client.get("/api/v1/catalog/search?q=zzz")
        assert legacy.status_code == canonical.status_code
        assert legacy.json() == canonical.json()

    def test_security_headers_survive_the_alias(self, client):
        r = client.get("/api/v1/providers")
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert "Content-Security-Policy" in r.headers

    def test_v1_does_not_shadow_a_real_legacy_route(self, client, api_keys):
        """``/api/v1`` is resolved by rewrite, so no real route is shadowed."""
        paths = {getattr(r, "path", "") for r in app.routes}
        assert "/api/v1/providers" not in paths
        assert "/api/providers" in paths


# --------------------------------------------------------------------------- #
# 4. Traza de auditoria
# --------------------------------------------------------------------------- #
class TestLegacyAuditTrace:
    def test_legacy_call_is_logged_with_its_replacement(self, client, caplog):
        with caplog.at_level(logging.WARNING, logger="likes999.api_versioning"):
            client.get("/api/providers")

        records = [r for r in caplog.records if r.name == "likes999.api_versioning"]
        assert records, "no se registro la traza de auditoria"
        message = records[-1].getMessage()
        assert "/api/providers" in message
        assert "/api/v1/providers" in message
        assert "status=401" in message

    def test_canonical_call_is_not_logged(self, client, caplog):
        with caplog.at_level(logging.WARNING, logger="likes999.api_versioning"):
            client.get("/api/v1/providers")
        assert [r for r in caplog.records if r.name == "likes999.api_versioning"] == []

    def test_the_trace_never_records_credentials(self, client, caplog):
        """The audit line is metadata only: no header, no key, no body."""
        secret = "sk-m67-must-never-be-logged"
        with caplog.at_level(logging.WARNING, logger="likes999.api_versioning"):
            client.get("/api/requests", headers={"X-API-Key": secret})

        text = "\n".join(r.getMessage() for r in caplog.records)
        assert secret not in text
        assert "X-API-Key" not in text


# --------------------------------------------------------------------------- #
# 5. Espejo de OpenAPI
# --------------------------------------------------------------------------- #
class TestOpenApiMirror:
    def test_v1_paths_are_added_and_legacy_marked_deprecated(self):
        schema = {
            "paths": {
                "/api/providers": {"get": {"operationId": "list_providers"}},
                "/health": {"get": {"operationId": "health"}},
            }
        }
        result = v1.add_v1_paths(schema)

        assert "/api/v1/providers" in result["paths"]
        assert "/health" in result["paths"]
        assert "/api/v1/health" not in result["paths"]
        assert result["paths"]["/api/providers"]["get"]["deprecated"] is True
        assert "deprecated" not in result["paths"]["/api/v1/providers"]["get"]

    def test_operation_ids_stay_unique(self):
        schema = {
            "paths": {"/api/providers": {"get": {"operationId": "list_providers"}}}
        }
        result = v1.add_v1_paths(schema)
        ids = [
            op["operationId"]
            for item in result["paths"].values()
            for op in item.values()
            if isinstance(op, dict) and "operationId" in op
        ]
        assert len(ids) == len(set(ids))

    def test_mirror_is_idempotent(self):
        schema = {"paths": {"/api/providers": {"get": {"operationId": "x"}}}}
        once = v1.add_v1_paths(schema)
        twice = v1.add_v1_paths(once)
        assert set(once["paths"]) == set(twice["paths"])

    def test_live_schema_exposes_the_canonical_prefix(self):
        schema = app.openapi()
        assert "/api/v1/providers" in schema["paths"]
        assert schema["paths"]["/api/providers"]["get"]["deprecated"] is True

    def test_install_is_idempotent(self):
        before = app.openapi
        v1.install(app)
        assert app.openapi is before  # not wrapped a second time


# --------------------------------------------------------------------------- #
# 6. Invariantes del proyecto intactas
# --------------------------------------------------------------------------- #
class TestInvariantsUnchanged:
    def test_dispatch_stays_disabled(self):
        assert settings.dry_run is True
        assert settings.active_provider == "simulated"
        assert settings.database_type == "sqlite"
        assert settings.webhooks_enabled is False

    def test_readiness_still_reports_not_ready(self):
        assert assess_readiness().ready_for_real_dispatch is False

    def test_health_reports_dry_run(self, client):
        body = client.get("/health").json()
        assert body["dry_run"] is True

    def test_alias_does_not_add_a_dispatch_route(self):
        """The versioning layer only rewrites URLs; it adds no endpoint."""
        paths = {getattr(r, "path", "") for r in app.routes}
        assert not any(p.startswith("/api/v1/") for p in paths)
        assert main_module.app is app
