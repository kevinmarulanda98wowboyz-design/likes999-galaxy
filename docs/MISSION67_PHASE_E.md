# MISIÓN 67 — FASE E: ALEMBIC Y UNIFICACIÓN DE RUTAS BAJO `/api/v1`

**Fecha:** 2026-10-29
**Rama:** `feature/galaxy-profile-intelligence`
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`LIKES999_DATABASE_TYPE=sqlite`, `ready_for_real_dispatch=false`,
`webhooks_enabled=false`. Sin commit/push/merge/deploy. Sin datos reales.
**El despacho real de likes sigue DESHABILITADO (dry-run).**

> Resumen: se incorporó (1) **Alembic** como herramienta oficial de migración de
> esquema, con la URL resuelta **en tiempo de ejecución** desde `app/config.py`
> (nunca escrita en `alembic.ini`) y una **revisión inicial** que reproduce
> exactamente los modelos; y (2) la **unificación de rutas**: `/api/v1/...` pasa a
> ser el prefijo canónico mientras `/api/...` sigue funcionando, pero con la
> cabecera `Warning: 299 - "Endpoint legacy obsoleto, migre a /api/v1/"` y una
> traza de auditoría en el log. **44 pruebas nuevas**, todas offline. La
> unificación **no añade ni cambia ningún endpoint**: solo decide qué URL llega al
> manejador y qué cabecera recibe quien usa la antigua.

---

## 1. Inspección previa (línea base real)

| Elemento | Hallazgo |
|---|---|
| HEAD / rama | `07105b0`, rama `feature/galaxy-profile-intelligence`. |
| Python | 3.13.15; SQLAlchemy 2.1.6; FastAPI 0.162.0; Starlette 1.10.0; Alembic **no instalado** al empezar. |
| Suite antes de tocar nada | **1914 passed**, 0 fallos (línea base que dejó M66). |
| `app/db.py` | `Base` declarativo con **13 tablas**; `init_db()` = `create_all` + `_apply_lightweight_migrations()` (migración casera idempotente). Sin Alembic. |
| Índices clave | Dos índices **únicos parciales**: `uq_requests_idempotency_key` y `uq_followers_active_uid_region`, declarados para SQLite **y** PostgreSQL. |
| `app/config.py` | `database_url` (env `LIKES999_DATABASE_URL`), `database_type` (solo `sqlite` implementado), `state_home`. |
| Rutas | **69 rutas**; 60 decoradores `/api/...` y superficies HTML (`/portal`, `/admin`) sin versión. |
| Middlewares | Dos `BaseHTTPMiddleware` (guardia de modo test, cabeceras de seguridad) + `webhook_router` (M63). |
| `tests/` | 60+ archivos; ninguno enumera rutas ni compara el conjunto exacto de cabeceras. |

Conclusión: la migración casera funcionaba, pero no había historial de versiones de
esquema; y las rutas no tenían prefijo versionado. Ambos huecos se cierran aquí sin
tocar el comportamiento de ningún endpoint.

---

## 2. Qué se implementó

### 2.1 Alembic con URL dinámica (`backend/alembic/`, `alembic.ini`)

- `alembic init alembic` creó `alembic/{env.py,script.py.mako,versions/}` y
  `alembic.ini`.
- **`alembic.ini` no contiene ningún DSN.** Lleva el marcador
  `sqlalchemy.url = driver://unset`, que `env.py` reconoce como "sin configurar".
- **`alembic/env.py`** resuelve la URL en este orden:
  1. `-x url=<dsn>` en la línea de comandos (lo usan las pruebas);
  2. `sqlalchemy.url` del ini **si tiene un valor real**;
  3. `app.config.settings.database_url` (misma fuente que la aplicación).
- `target_metadata = Base.metadata`, con `render_as_batch=True` **solo** para SQLite
  (PostgreSQL no lo necesita) y `compare_type=True`.
- `fileConfig(..., disable_existing_loggers=False)`: la configuración de logging del
  ini es para la CLI; sin este flag apagaría los loggers de la aplicación.
- La lógica pura de resolución vive en **`app/migration_support.py`**
  (`resolve_database_url`, `needs_batch_mode`) porque `alembic/env.py` es un *script*
  que Alembic ejecuta: importarlo dispararía una migración. Así se puede probar sin
  efectos secundarios.

### 2.2 Revisión inicial (`alembic/versions/fe59321a2cf2_initial_schema_m67.py`)

Generada con `alembic revision --autogenerate -m "initial_schema_m67"` contra una
base vacía. Crea las **13 tablas** (`api_clients`, `like_requests`, `followers`,
`order_events`, `audit_events`, `follower_events`, `counter_observations`,
`public_submissions`, `revoked_sessions`, `rate_limit_counters`,
`whatsapp_identities`, `whatsapp_events`) con sus índices, incluidas las dos
restricciones únicas **parciales**. `downgrade()` las elimina.

**Verificación de equivalencia:** tras `upgrade head`, una nueva
`--autogenerate` **no detecta ninguna diferencia** contra `Base.metadata`
(`compare_metadata` devuelve `[]`). Si alguien edita un modelo sin crear la
revisión correspondiente, esa comparación deja de estar vacía y la prueba falla.

### 2.3 Unificación de rutas (`app/api_versioning.py`, nuevo)

Sin reescribir 60 decoradores y sin romper a los llamadores actuales:

- **`/api/v1/<resto>`** se reescribe a `/api/<resto>` **antes del enrutado** y se
  sirve con el manejador existente. Es la forma canónica y **no** lleva aviso.
- **`/api/<resto>`** sigue funcionando, pero la respuesta lleva
  `Warning: 299 - "Endpoint legacy obsoleto, migre a /api/v1/"` y el acceso se
  registra en el log como traza de auditoría.
- Se implementa como **middleware ASGI puro** (`ApiV1AliasMiddleware`), no como
  `BaseHTTPMiddleware`: necesita reescribir `scope["path"]` antes del enrutado y
  correr barato en cada petición.
- Las rutas **no API** (`/portal`, `/admin`, `/health`) nunca se tocan: son
  superficies HTML, no API versionada.
- `add_v1_paths()` **espeja** las rutas en el esquema OpenAPI bajo `/api/v1`, marca
  las antiguas como `deprecated: true` y mantiene `operationId` únicos.
- `install(app)` es **idempotente** en sus dos mitades. Doble envoltura del
  middleware sería un bug real: la segunda instancia vería la ruta ya reescrita y
  etiquetaría como legacy una llamada canónica.

> Matiz deliberado: el prefijo canónico es un **alias en tiempo de ejecución**, no
> un `APIRouter` con `prefix="/api/v1"`. Montar un segundo router duplicaría cada
> ruta (y sus dependencias) en la tabla de enrutado; el alias consigue lo mismo sin
> duplicar superficie ni arriesgar divergencias entre las dos copias.

### 2.4 Traza de auditoría

El log registra `method`, `path`, `reemplazo`, `status` y el **peer del socket**.
Nunca la cabecera ni el cuerpo: ninguna API Key puede acabar en el log (hay una
prueba que lo verifica con una clave centinela). La IP se toma del socket, no de
`X-Forwarded-For`, que es falsificable.

---

## 3. Pruebas (`tests/test_m67_phase_e.py`, 44 pruebas nuevas)

| Grupo | Qué cubre |
|---|---|
| `TestAlembicConfiguration` (8) | El ini no lleva DSN real; `env.py` resuelve por settings y usa batch en SQLite; conserva loggers; **una sola cabeza** de revisión y raíz correcta; orden de resolución `override → ini → settings`. |
| `TestInitialMigration` (5) | `upgrade head` crea exactamente las tablas del modelo; es idempotente; el esquema migrado **coincide** con `Base.metadata` (`compare_metadata == []`); `downgrade base` no deja tablas; los dos índices únicos parciales sobreviven. |
| `TestVersionedPathHelpers` (5) | `canonical_target`, `is_legacy_path`, `replacement_path`; `/api` y `/api/v1` sueltos se clasifican bien. |
| `TestLegacyDeprecationHeader` (7) | `/api/...` lleva la cabecera exacta y **una sola vez**; `/api/v1/...`, `/health` y `/admin/login` no la llevan; un 404 legacy también avisa y uno canónico no. |
| `TestCanonicalAliasBehaviour` (6) | Mismo estado y cuerpo legacy vs canónico (GET, POST, parámetros de ruta, query string); el alias **no salta la autenticación**; las cabeceras de seguridad sobreviven; no se ensombrece ninguna ruta real. |
| `TestLegacyAuditTrace` (3) | La llamada legacy se registra con su reemplazo y el status; la canónica no se registra; **ninguna credencial aparece en la traza**. |
| `TestOpenApiMirror` (5) | Se añaden las rutas `/api/v1`, las legacy quedan `deprecated`; `operationId` únicos; el espejo es idempotente; el esquema vivo expone el prefijo; `install` no re-envuelve. |
| `TestInvariantsUnchanged` (5) | `dry_run`, `simulated`, `sqlite`, `webhooks_enabled=false`; `ready_for_real_dispatch=false`; `/health` informa `dry_run`; la capa de versionado **no añade ninguna ruta**. |

---

## 4. Resultados de verificación

| Verificación | Resultado |
|---|---|
| Suite completa (backend) | **1958 passed, 0 fallos, 0 errores** (1914 → 1958; +44 de M67). |
| Suite M67 | **44 passed**. |
| Migración aplicada a base nueva | 13 tablas + `alembic_version`; `downgrade base` limpia. |
| Equivalencia migración ↔ modelos | `compare_metadata` = `[]` (sin diferencias pendientes). |
| Bandit (`app/`) | `exit 0`; **3 hallazgos LOW preexistentes** (`android_agent.py` B404/B603, `simulated.py` B311). **Ninguno** de los archivos M67. |
| Puerta Bandit (`scripts/bandit_gate.py`) | `OK`, `exit 0` (33 LOW, 0 medio/alto; los conocidos). |
| Rutas | 69 rutas; **ninguna** empieza por `/api/v1` (el alias no añade rutas). |

---

## 5. Seguridad

- **Ningún secreto en el APK ni en el repositorio.** La URL de la base se resuelve
  desde el entorno; `alembic.ini` no lleva DSN ni contraseña.
- **Sin evasión de controles.** El alias de versión reescribe una ruta y añade una
  cabecera: no toca autenticación, autorización, rate limiting ni firma.
- **Log sin datos sensibles.** La traza registra solo metadatos y el peer del
  socket; hay una prueba que confirma que una API Key centinela no aparece.
- **Compatibilidad de cabeceras.** El `Warning` se añade con semántica
  `setdefault`: nunca pisa una cabecera que el manejador ponga a propósito.

---

## 6. Limitaciones y riesgos (pendientes)

1. **Doble fuente de migración.** Conviven Alembic y `_apply_lightweight_migrations()`.
   Alembic aún **no** está conectado al arranque: `init_db()` sigue usando
   `create_all` + la migración casera. Unificar eso (arrancar con `alembic upgrade
   head` y retirar la migración casera) es trabajo de una misión posterior, y solo
   con las bases existentes ya marcadas en `alembic_version`.
2. **PostgreSQL sigue sin implementar.** `database_type` rechaza cualquier valor
   distinto de `sqlite`; el `env.py` y los modelos están **preparados** (batch solo
   en SQLite, índices parciales para ambos dialectos) pero no hay adaptador ni
   pruebas contra un Postgres real.
3. **`/api/v1` es un alias, no un router.** No aparece en `app.routes`; sí en el
   esquema OpenAPI. Es intencional, pero conviene documentarlo para quien inspeccione
   la tabla de rutas.
4. **Cabecera `Warning` en cada llamada legacy.** Es informativa; un cliente que no
   la lea no cambia de comportamiento. La retirada del prefijo antiguo requiere un
   plan de deprecación con fecha, que no se decide en esta misión.
5. **La migración inicial asume base vacía.** Aplicarla sobre una base ya poblada
   creada por `create_all` requeriría `alembic stamp head` primero; no se hace
   automáticamente para no marcar como migrado un esquema no verificado.

---

## 7. Archivos producidos / modificados

**Nuevos**
- `backend/app/api_versioning.py` — alias `/api/v1`, cabecera de deprecación, traza, espejo OpenAPI.
- `backend/app/migration_support.py` — resolución pura de URL y modo batch.
- `backend/alembic/env.py`, `backend/alembic/script.py.mako`, `backend/alembic/README`.
- `backend/alembic/versions/fe59321a2cf2_initial_schema_m67.py` — revisión inicial.
- `backend/tests/test_m67_phase_e.py` — 44 pruebas.

**Modificados**
- `backend/app/main.py` — `import api_versioning` + `api_versioning.install(app)`.
- `backend/alembic.ini` — marcador de URL sin DSN.
- `backend/requirements.txt` — `alembic>=1.13,<2.0`.
- `AGENTS.md` — reglas M67.

---

## 8. Hash SHA-256 de los archivos finales

```
d345f8743eb21499aeb4f501a52093e0a56ea1bd76864dc4c31876b0ae2d83fb  backend/app/api_versioning.py
29e420d4e7612089efb14f9e9f921ff4af5a3277622ee619868be0f3be6ff5c5  backend/app/migration_support.py
5ac75113a02ee842e2390c4bffb78966aae74d5534c8ed1121f4d22d55f04a0e  backend/alembic/env.py
a332d7115cc9ae10fb837a5c61fc48cf5d22230bcbd5380b92ef4630d0077c9b  backend/alembic.ini
a15fe3d863cc1222e5cded5e83cd81c4161e32f744d416d37b1fc2f3c6faba0e  backend/alembic/versions/fe59321a2cf2_initial_schema_m67.py
ba60897728f60ee2be896539fe672f72ab1209cae1f232893bddb34d24133067  backend/tests/test_m67_phase_e.py
```

Comando reproducible:

```
cd /workspace/project && sha256sum \
  backend/app/api_versioning.py \
  backend/app/migration_support.py \
  backend/app/main.py \
  backend/alembic/env.py \
  backend/alembic.ini \
  backend/alembic/versions/fe59321a2cf2_initial_schema_m67.py \
  backend/tests/test_m67_phase_e.py \
  backend/requirements.txt \
  AGENTS.md
```

---

## 9. Recomendación técnica (siguiente paso)

1. **Conectar Alembic al arranque (M68).** Sustituir
   `create_all` + `_apply_lightweight_migrations()` por `alembic upgrade head`,
   con `alembic stamp head` para las bases existentes ya verificadas. Así hay **una
   sola** fuente de verdad del esquema.
2. **Plan de deprecación del prefijo antiguo.** Definir fecha de retirada de
   `/api/...`, con telemetría de uso (ya se registra) para medir a quién afecta.
3. **Adaptador PostgreSQL.** Implementar `database_type=postgres` con pruebas
   contra un Postgres real (contenedor) antes de ofrecerlo.
4. **Panel de auditoría de uso legacy.** Exponer el conteo de llamadas legacy para
   decidir cuándo se puede retirar el prefijo.

---

## 10. Hash de este documento

Un hash auto-referenciado es inestable (editar el propio documento cambia su
hash). El hash definitivo se obtiene con:

```
sha256sum docs/MISSION67_PHASE_E.md
```

Estado de cierre de M67: **COMPLETADA** (código, migración, pruebas, verificación e
informe). Sin commit/push/merge/deploy, conforme a la restricción vigente.
