# MISIÓN 64 — FASE B: ORQUESTACIÓN, REPOSITORIOS Y EVENTOS

**Fecha:** 2026-10-29
**Rama:** `feature/galaxy-profile-intelligence`
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`ready_for_real_dispatch=false`, `webhooks_enabled=false` por defecto.
Sin commit/push/merge/deploy. Sin tocar datos ni esquema existente.

> Resumen: se conectó el ciclo de vida de `task_queue.py` con el despachador de
> eventos y el módulo de webhooks de M63, mediante un **transactional outbox real**
> en SQLite; se añadió una **capa Repository** con adaptador SQLite y un **hueco
> PostgreSQL que falla explícitamente**; y un **cooldown de 24 h por UID atómico**.
> 44 pruebas nuevas, todas offline.

---

## 1. Inspección previa (línea base real)

| Elemento | Hallazgo |
|---|---|
| Suite antes de tocar nada | **1783 passed** |
| `task_queue.py` | Cola SQLite propia (WAL, `BEGIN IMMEDIATE`). Estados: `pendiente`, `en_curso`, `completada`, `fallida`, `cancelada`, `incierta`. `INCIERTA` **nunca** se reintenta sola. |
| Qué significa `COMPLETADA` | Que **el trabajo corrió dentro del simulador**; **no** que una operación externa esté confirmada. |
| Webhooks (M63) | `app/webhooks.py`: eventos, firmas HMAC, SSRF, reintentos, idempotencia. Apagados por defecto. |
| Capa `db` | **No existe `app/db/`** como paquete; es `app/db.py` (SQLAlchemy + SQLite, `create_all` + migraciones ligeras, sin Alembic). |
| Cooldown | Existía `dedup_cooldown_seconds` (900 s) contando filas de `like_requests`; **no** existía tabla `target_cooldowns` de 24 h. |
| Protocolo binario | `app/guest_protocol.py` ya tenía un lector/escritor protobuf **puro-stdlib** con esquemas de laboratorio. Se **reutilizó**. |
| `ResponseResult` | **No existía.** Se creó. |
| `DATABASE_TYPE` | **No existía.** Se creó `LIKES999_DATABASE_TYPE`. |

---

## 2. Plan y riesgos (declarados antes de implementar)

1. `app/order_events.py` — sobre de evento + outbox + despachador.
2. `app/repository.py` — `BaseRepository`, `SQLiteRepository`, `PostgresRepository`, factory.
3. `app/target_cooldown.py` — cooldown 24 h atómico.
4. `ResponseResult` + `lab_response` binario.
5. Config, pruebas, docs.

**Riesgos identificados y cómo se trataron:**

| Riesgo | Tratamiento |
|---|---|
| `AuditEvent` tiene FK a `like_requests` → un evento de orden sin `like_request` rompería | El outbox es una **tabla propia** (`order_events`), no se reutiliza `audit_events`. |
| `create_all` no recrea tablas con columnas nuevas | **No** se añadieron columnas a tablas existentes. |
| Los almacenes usan SQLite por hilo | Cada conexión es nueva y cerrada; `WAL` + `busy_timeout`. |
| El fallo de webhook podría re-ejecutar la tarea | El despachador **captura toda excepción** y la devuelve como estado; nunca propaga. |
| `settings` se congela al importar y conftest tiene snapshot acotado | Las nuevas settings se prueban con `monkeypatch.setenv` + `Settings()` nueva. |

---

## 3. Qué se implementó

### 3.1 `app/order_events.py` — eventos y outbox

- **`OrderEvent`**: `event`, `event_id`, `correlation_id`, `order_id`, `at` (UTC), `payload`.
- **`OutboxStore`** (SQLite WAL): un **transactional outbox**. El evento se
  **persiste antes** de intentar entregarlo; `pending()` lo recupera tras un
  reinicio. Persistencia **real**, no en memoria.
- **`derive_event_id`**: identidad estable `sha256(correlation_id:order_id:event)`
  → emitir el mismo estado dos veces **no** duplica nada.
- **`OrderEventDispatcher`**:
  - Con `webhooks_enabled=False` → log estructurado + fila sin entregar. **Sin red.**
  - Con webhooks → puente a M63 (firmas, SSRF, reintentos, idempotencia).
  - **Cualquier excepción de entrega se captura** y se registra; nunca propaga.
- Mapeo `EVENT_BY_TASK_STATE` reutiliza los nombres de M63 (`order.queued`,
  `order.started`, `order.completed`, `order.failed`, `order.inconclusive`).
  Un estado sin evento (`cancelada`) devuelve `None` en vez de inventar uno.

### 3.2 Semántica de estados (honestidad)

| Cola | Evento | `simulated` | `confirmed` |
|---|---|---|---|
| `pendiente` | `order.queued` | true | false |
| `en_curso` | `order.started` | true | false |
| `completada` | `order.completed` | **true** | **false** |
| `fallida` | `order.failed` | true | false |
| `incierta` | `order.inconclusive` | true | false |

Un `order.completed` de una tarea simulada **nunca** lleva `confirmed=true` y
**no** incluye cantidad de likes acreditados.

### 3.3 `app/repository.py` — capa Repository

- **`BaseRepository`**: `get_client`, `set_client_active`, `record_task`,
  `get_task`, `check_and_apply_cooldown`, `record_audit_event`.
- **`SQLiteRepository`**: delega en SQLAlchemy y en `TaskQueue`/`TargetCooldown`.
  **No reescribe** nada.
- **`PostgresRepository`**: hueco explícito; el constructor y **todos** los métodos
  lanzan `RepositoryNotImplemented`. No se declara que funciona.
- **`make_repository`**: selección explícita. `postgres` → error; backend
  desconocido → error; **nunca** cae en silencio a SQLite.
- `Settings.validate_for_environment` también rechaza `DATABASE_TYPE` no
  implementado: el fallo ocurre **en el arranque**.

### 3.4 `app/target_cooldown.py` — cooldown 24 h

- Tabla `target_cooldowns(target_uid PRIMARY KEY, last_interaction TEXT NOT NULL)`.
- SQLite no tiene `TIMESTAMP WITH TIME ZONE`: se guarda **ISO-8601 UTC con
  `+00:00`**, que ordena igual que el tiempo. Una fecha **sin zona se rechaza**.
- `acquire()` es **atómico**: `BEGIN IMMEDIATE` antes de leer, `ROLLBACK` si está
  activo, `COMMIT` si adquiere. `SQLITE_BUSY` tras el `busy_timeout` →
  `CooldownBusyError` (error explícito, no resultado ambiguo).
- Cooldown activo → código estable `TARGET_COOLDOWN_ACTIVE` + segundos restantes,
  con el mensaje dejando claro que **no es garantía** sobre sanciones de terceros.

### 3.5 `ResponseResult` y adaptador binario

- `ResponseResult(status, http_status, provider_code, message, confirmed,
  simulated, retryable, raw)`.
- `__post_init__` **rechaza** `simulated=True` con `confirmed=True`: una simulación
  no puede declarar confirmada una entrega real.
- `SimulatedProvider.lab_response()` codifica un mensaje **binario sintético** con
  el esquema de laboratorio de `guest_protocol`, lo **decodifica** y devuelve el
  `ResponseResult`. Un binario ilegible → `INVALID_RESPONSE` (no se interpreta
  como éxito). **Nunca** contacta con el juego.

### 3.6 Backoff y concurrencia

Se **reutiliza** la política existente (`profile_observer.next_interval`,
`WebhookDispatcher._backoff`). En M63 el jitter ya usa `secrets.randbelow`; aquí
no se añadió jitter nuevo ni se afirma que mejore la seguridad por sí mismo. La
concurrencia se prueba con hilos reales (no simulados).

---

## 4. Resultados reales de las pruebas

| Prueba | Comando | Resultado |
|---|---|---|
| Línea base (antes) | `pytest` | **1783 passed** |
| Suite M64 | `pytest tests/test_m64_orchestration.py` | **44 passed** |
| Suite completa (después) | `pytest` | **1827 passed**, 1 warning |
| Bandit | `scripts/bandit_gate.py` | **exit 0** (0 medio/alto, sin hallazgos nuevos) |
| Smoke | `bash scripts/smoke.sh` | **SMOKE OK** |
| Motor | `scripts/galaxy_engine.py status` | `verdict: bloqueado` |

**Cobertura de los 12 grupos exigidos** (44 casos): encolar→`order.queued`;
`order.started`; `order.completed` con `simulated=true`/`confirmed=false`;
`order.failed` definitivo y `order.inconclusive` para el incierto; **cero** HTTP con
webhooks off; fallo del despachador **no** propaga ni re-ejecuta; idempotencia de
eventos y trabajos; **8 hilos** → un solo evento; **10 hilos** → un solo cooldown;
rollback ante `SQLITE_BUSY`; formato de `ResponseResult` y sus invariantes;
repositorios y selección de backend; log estructurado; validación de config.

### 4.1 Un defecto real encontrado por las pruebas

`provider_code` devolvía `'None'` en lugar de `'0'`: el codificador protobuf
sigue semántica proto3 y **omite los escalares de valor cero**, así que el campo
no viajaba y la decodificación devolvía `None`. Se corrigió el valor por defecto
en la decodificación. Es exactamente el tipo de fallo que una prueba de
serialización debe atrapar.

---

## 5. Riesgos de concurrencia identificados

| Riesgo | Estado |
|---|---|
| Doble adquisición del cooldown | **Cerrado**: `BEGIN IMMEDIATE` + `ROLLBACK`; probado con 10 hilos → 1 adquisición. |
| Evento duplicado | **Cerrado**: `event_id` determinista + `PRIMARY KEY`; probado con 8 hilos → 1 evento. |
| Escritor bloqueado | `busy_timeout` 10 s + `CooldownBusyError` explícito; probado. |
| Re-ejecución por fallo de webhook | **Cerrado**: el despachador no propaga; probado. |
| Reintento de tarea incierta | Ya cubierto por `task_queue` (`INCIERTA` no se reintenta). |
| SQLite no es concurrencia distribuida | **Limitación honesta**: WAL + `BEGIN IMMEDIATE` serializan en un host; no se finge lo contrario. |

## 6. Compatibilidad de SQLite

- Esquema **sin cambios** en tablas existentes: solo tablas **nuevas** en archivos
  **nuevos** (`order_events.db`, `cooldowns.db`, `tasks.db`).
- Fechas UTC ISO-8601 con `+00:00`; se rechaza una fecha sin zona.
- `WAL` + `busy_timeout` en cada almacén nuevo.

## 7. Qué falta para PostgreSQL

1. Una implementación real de `PostgresRepository` (hoy lanza `RepositoryNotImplemented`).
2. Dependencia de driver (`asyncpg`/`psycopg`) — **no añadida**.
3. Migración de esquema (Alembic) — **no existe** en el proyecto.
4. Pruebas propias contra un Postgres real.
5. Cambiar `TIMESTAMP WITH TIME ZONE` nativo en lugar del ISO-8601 de SQLite.

Mientras falte cualquiera de esos puntos, `LIKES999_DATABASE_TYPE=postgres`
**falla en el arranque**, a propósito.

## 8. Cómo revertir

Aditivo y sin despliegue:

```bash
rm backend/app/order_events.py backend/app/repository.py backend/app/target_cooldown.py \
   backend/tests/test_m64_orchestration.py docs/MISSION64_PHASE_B.md
# Deshacer en backend/app/config.py: el bloque "Fase B" y la validacion de DATABASE_TYPE
# Deshacer en backend/app/providers/base.py: ResponseResult y los STATUS_*
# Deshacer en backend/app/providers/simulated.py: lab_response y sus imports
```

No hay migración de datos que revertir: los archivos de estado solo se crean si se
usan.

## 9. Archivos producidos

| Archivo | Qué es |
|---|---|
| `backend/app/order_events.py` | Eventos, outbox, despachador |
| `backend/app/repository.py` | Capa Repository + hueco PostgreSQL |
| `backend/app/target_cooldown.py` | Cooldown 24 h atómico |
| `backend/tests/test_m64_orchestration.py` | 44 pruebas |
| `docs/MISSION64_PHASE_B.md` | Este documento |
| `backend/app/providers/base.py` | +`ResponseResult` y estados |
| `backend/app/providers/simulated.py` | +`lab_response` binario |
| `backend/app/config.py` | +3 ajustes y validación de backend |
| `AGENTS.md`, `.env.example` | Reglas y variables |

## 10. Próximo paso recomendado

1. **Conectar el emisor a la ruta real de trabajos** (`galaxy_engine` /
   `guided_session`) para que cada transición de `task_queue` emita su evento, en
   una misión futura, sin cambiar la semántica ya probada.
2. **Mantener** `webhooks_enabled=false` hasta tener un receptor propio.
3. Si se desea PostgreSQL: implementar el adaptador **con pruebas** antes de
   habilitar `DATABASE_TYPE=postgres`.
4. **No** cambiar los tres invariantes.

> Conclusión: Fase B implementada de forma incremental sobre el código existente,
> con 44 pruebas que pasan, un defecto real corregido, y una separación explícita
> entre lo que funciona hoy (SQLite) y lo que es solo un hueco (PostgreSQL).
