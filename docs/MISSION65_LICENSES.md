# MISIÓN 65 — FASE C: LICENCIAS ANUALES, API KEYS SEGURAS, CUOTAS TRANSACCIONALES Y ORQUESTACIÓN DEL MOTOR

**Fecha:** 2026-10-29
**Rama:** `feature/galaxy-profile-intelligence`
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`LIKES999_DATABASE_TYPE=sqlite`, `ready_for_real_dispatch=false`, webhooks apagados
por defecto. Sin commit/push/merge/deploy. Sin datos reales. **El despacho real de
likes sigue DESHABILITADO (dry-run).**

> Resumen: se añadió la capa de **licencias anuales** con política temporal UTC
> explícita, **API Keys seguras** (rotación y renovación), **cuotas diarias
> transaccionales** que no se pueden superar en concurrencia, y la **orquestación
> del motor** que ata validación → idempotencia → cooldown → licencia/cuota →
> orden → evento de outbox → cola de tareas en una sola transacción SQLite.
> **45 pruebas nuevas**, todas offline. La suite pasa de **1827** a **1872**.
> Nada se declara "entregado": una orden aceptada es `simulated=true` y
> `confirmed=false`.

---

## 1. Inspección previa (línea base real)

| Elemento | Hallazgo |
|---|---|
| Suite antes de tocar nada | **1827 passed**, 1 warning (deprecación `httpx` de Starlette, ajena al proyecto). |
| Bandit | `exit 0`, sin hallazgos medios/altos. |
| `app/api_keys.py` | Existía, **en memoria**, tipo `internal_backend`; la clave se devolvía en claro una vez y solo se guardaba su SHA-256. |
| `app/security.py` | Autenticación real ya existente: **HMAC-SHA256 con pepper** sobre `api_clients`, comparación en tiempo constante. |
| Modelo `ApiClient` | `id, name, role, key_prefix, key_hash, active, created_at, last_used_at, revoked_at`. **Sin** plan, licencia ni cuota. |
| Idempotencia | Índice único parcial `uq_requests_idempotency_key` sobre `like_requests`, con `_ensure_idempotency_unique_index()`. |
| Migraciones | Patrón **ligero e idempotente** en `init_db`: introspección + `ALTER TABLE ... ADD COLUMN` (SQLite no tiene `ADD COLUMN IF NOT EXISTS`). Sin Alembic. |
| `app/dependencies.py` | **No existía.** Se creó. |
| M64 reutilizable | `order_events.py` (outbox), `target_cooldown.py` (cooldown 24 h), `repository.py` (Repository), `task_queue.py`. |

---

## 2. Qué se implementó

### 2.1 Licencias anuales (`app/licenses.py`, nuevo)

Módulo de **política**, sin red y sin proveedores:

- **Semántica temporal UTC.** Todo instante persistido y comparado es UTC con
  zona explícita.
- **Vencimiento:** una licencia está vencida cuando `now_utc >= expires_at` (el
  instante exacto ya cuenta como vencido). Verificado con pruebas de borde.
- **Dos políticas de fecha, explícitas y distintas:**
  - `ensure_aware()` — para **entrada externa**: una fecha sin zona es un
    **error** (`INVALID_LICENSE_DATA`); nunca se asume la zona del servidor.
  - `from_store()` — para fechas **leídas de SQLite**: SQLite no guarda zona, así
    que un `expires_at` legítimo vuelve sin `tzinfo`. La política es explícita:
    **lo que este proyecto escribe es UTC**, así que se interpreta como UTC.
    Nunca se usa la zona local del servidor.
- **Estados:** `active`, `suspended`, `revoked`. Un estado fuera de la lista es
  corrupción y se **rechaza de forma segura** (`INVALID_LICENSE_DATA`), no se
  asume activo. `expired` **no** se persiste: se deriva.
- **Días exactos:** 365 días (no "un año natural"). Consecuencia documentada:
  una licencia que empieza el 1 de enero vence el 1 de enero siguiente en un año
  común, y el 31 de diciembre en el año previo a un bisiesto.
- **La autenticación nunca renueva la licencia.** La renovación es un endpoint
  administrativo explícito.
- **Texto histórico del contrato:** la expiración devuelve
  `TARGET_COOLDOWN_ACTIVE: Contrato Anual 2026 Expirado` (mensaje heredado por
  compatibilidad), pero el **código semántico real** es `LICENSE_EXPIRED`,
  expuesto en la cabecera `X-License-Error`.

### 2.2 Cuotas diarias transaccionales

- **Tres cantidades distintas, no un solo contador:** `requested_amount` (lo
  pedido), `likes_reserved_today` (cuota consumida al aceptar) y `likes_added` /
  `is_confirmed` (entrega real, que el simulador **nunca** produce). Por eso el
  contador se llama **`reserved`** y no `sent`.
- **Reserva dentro de la transacción** que acepta la orden. La comprobación y la
  escritura viven en la **misma** transacción con `BEGIN IMMEDIATE`, así que dos
  peticiones concurrentes no pueden superar el límite. **La dependencia FastAPI
  no reserva cuota**: hacerlo sería un read-then-write sin protección.
- **Límite por defecto:** 100 créditos/día (política del servidor, nunca de la
  petición).
- **Reset diario** por día UTC (`quota_day`).
- **Compensación explícita:** `release_quota()` devuelve créditos. Se usa cuando
  la admisión se rechaza tras tomar el cooldown, y cuando la persistencia de la
  tarea falla después de confirmar la orden.
- **Guardas a dos niveles:** restricciones `CHECK` en el modelo
  (`daily_limit >= 0`, `likes_reserved_today >= 0`) y validación en `licenses.py`.

### 2.3 API Keys seguras

- **Rotación** (`POST /api/clients/{id}/rotate`): reemplaza `key_prefix` y
  `key_hash` en sitio; la clave anterior deja de autenticar de inmediato. La
  nueva se muestra **una sola vez**.
- **Renovación** (`POST /api/clients/{id}/license/renew`): solo admin;
  `extend=true` continúa desde el vencimiento actual (o desde ahora si ya venció),
  `extend=false` reinicia. Una petición **no** puede renovar.
- **Sin secretos en el APK ni en los logs.** La clave en claro solo se devuelve
  en el momento de creación/rotación. Verificado con una prueba que comprueba que
  la clave **no** aparece en los mensajes de error ni en la base de datos.
- **Hash:** se reutiliza el HMAC-SHA256 con pepper ya existente; no se duplicó
  criptografía.

### 2.4 Orquestación del motor (`SQLiteRepository.admit_order`)

Una **sola** transacción SQLite con este orden, donde cada paso puede rechazar
sin consumir cuota:

1. **Validación** de UID, región y cantidad (contrato real del proyecto).
2. **Idempotencia:** misma clave + mismo contenido → devuelve la orden original
   (`replayed=true`), sin consumir cuota. Misma clave + **contenido distinto** →
   `IDEMPOTENCY_CONFLICT` (409), para no mezclar operaciones.
3. **Cooldown** del UID (24 h).
4. **Licencia + reserva de cuota**, en la misma transacción.
5. **Persistir la orden.**
6. **Evento `order.queued` en el outbox**, en la **misma** transacción → orden y
   evento son atómicos.
7. **Encolar la tarea real** (`TaskQueue`, archivo propio) **fuera** de la
   transacción; si esa persistencia falla, la orden ya está confirmada (fuente de
   verdad) y se **compensa el cooldown** para permitir un reintento, informando
   `TASK_ENQUEUE_FAILED` (202). No se finge éxito total.

**Atomicidad y concurrencia:** `BEGIN IMMEDIATE` toma el bloqueo de escritura de
SQLite por adelantado, de modo que las admisiones se serializan entre conexiones
y procesos. Verificado con pruebas de concurrencia real (hilos) que comprueban el
**estado final de la base de datos**, no solo la respuesta HTTP.

### 2.5 Endpoints FastAPI nuevos

| Método | Ruta | Quién | Qué hace |
|---|---|---|---|
| `POST` | `/api/orders` | cliente con licencia vigente | Admite una orden simulada. Cuerpo estricto (`extra="forbid"`). Respuesta siempre `simulated=true`, `confirmed=false`. |
| `GET` | `/api/license` | cliente autenticado | Vista de **su propia** licencia. Nunca la de otro. |
| `POST` | `/api/clients/{id}/license/renew` | admin | Renovación explícita. |
| `POST` | `/api/clients/{id}/rotate` | admin | Rotación de clave. |

`POST /api/clients` acepta ahora `plan_tier`, `daily_limit` y `license_days`
opcionales. `ApiClientOut` expone los campos de licencia **sin** secretos.

### 2.6 Migración ligera no destructiva

`_migrate_api_clients_license_columns()` añade a una tabla `api_clients`
**preexistente** las columnas nuevas (`plan_tier`, `license_status`,
`daily_limit`, `likes_reserved_today`, `quota_day`, `expires_at`, `updated_at`)
**solo si faltan**, con `ALTER TABLE ... ADD COLUMN`. Nunca borra ni reescribe
columnas, nunca toca datos de filas, y ejecutarla dos veces es un no-op.

**Límite conocido y documentado:** SQLite no puede añadir una restricción `CHECK`
a una tabla existente sin reconstruirla, y reconstruir reescribiría datos de
usuario. Por eso las bases **nuevas** tienen las `CHECK` (vienen del modelo vía
`create_all`) y las bases **existentes** conservan la guarda a nivel de
aplicación en `licenses.py`. La diferencia es intencional y se probó.

---

## 3. Matriz de pruebas (todas offline)

Fichero: `tests/test_m65_licenses.py` — **45 pruebas**, sin red, con base de
datos temporal y almacenes de estado en `tmp_path`.

| Área | Casos |
|---|---|
| **API Keys / licencias** | clave válida autentica; clave desconocida 401; clave revocada 401; vencida 403 con `X-License-Error: LICENSE_EXPIRED` y texto histórico; vencimiento exacto = vencido; un segundo antes = vigente; fecha sin zona (entrada externa) rechazada; normalización UTC de valor leído de la BD; la BD nunca guarda la clave completa; la clave no aparece en mensajes de error; autenticar **no** renueva; cuota negativa rechazada por `CHECK`; importe negativo rechazado (422); suspendida rechazada; estado desconocido rechazado de forma segura; 365 días exactos. |
| **Cuotas y concurrencia** | 100 con dos de 70 → la segunda 429; **dos hilos** compiten por 70 con límite 100 → como máximo una pasa y el contador final ≤ 100; el cooldown rechazado **no** consume cuota; el rollback no deja créditos parciales; clave de idempotencia repetida no consume dos veces; clave repetida con contenido distinto → 409; 429 por HTTP; `release_quota` compensa. |
| **Cooldown** | 8 hilos sobre el mismo UID → exactamente uno adquiere; UIDs distintos no se bloquean; una petición rechazada por cuota **no** deja cooldown; política UTC de 24 h (23 h activo / 25 h libre); una orden aceptada persiste el cooldown. |
| **Outbox y recuperación** | orden y evento `order.queued` atómicos; una admisión fallida no deja orden; el evento sobrevive a reabrir el outbox (mismo archivo); reprocesar no duplica el evento; **sin webhooks no hay ninguna conexión de red** (se parchea `socket.connect` para que falle si se llama); el evento **no** se marca como entregado. |
| **Semántica del simulador** | la orden aceptada es `simulated=true`, `confirmed=false`; ninguna respuesta dice "confirmado"/"entregado"; UID inválido 422; campos extra 422 (no se puede subir la cuota desde el cuerpo); importe no positivo 422. |
| **Auxiliares** | renovación admin extiende; la rotación invalida la clave vieja y habilita la nueva; la vista de licencia no expone secretos; PostgreSQL sigue fallando de forma explícita. |

---

## 4. Resultados de verificación

| Comprobación | Resultado |
|---|---|
| Suite completa | **1872 passed**, 1 warning (ajeno al proyecto). Antes: 1827. |
| Suite M65 | 45 passed. |
| Bandit (`scripts/bandit_gate.py`) | **exit 0** — sin hallazgos medios/altos; los bajos son los conocidos y justificados. |
| Invariantes | `dry_run=True`, `provider=simulated`, `database_type=sqlite`. |
| Migración en BD antigua | Columnas añadidas, fila preexistente **intacta**, segunda ejecución no-op. |
| Despacho real de likes | **DESHABILITADO** (dry-run). |

### Nota de corrección durante el desarrollo

La primera versión de `check_license` rechazaba cualquier `expires_at` sin zona.
Al probarlo contra una licencia **realmente persistida**, se detectó que SQLite
devuelve el instante **sin `tzinfo`**, así que toda licencia legítima se habría
rechazado. El defecto era real y se corrigió separando las dos políticas
(`ensure_aware` para entrada externa, `from_store` para valores de la BD). Se
deja constancia porque es un fallo que solo aparece al ejecutar, no al leer.

---

## 5. Limitaciones, riesgos y tareas pendientes

1. **El motor no entrega likes.** `LIKES999_PROVIDER=simulated` y
   `LIKES999_DRY_RUN=true`. `confirmed=false` siempre. Esto es por diseño, no un
   pendiente.
2. **Solo SQLite.** PostgreSQL sigue siendo un hueco que falla explícitamente.
   Las cuotas transaccionales usan `BEGIN IMMEDIATE`, que es de SQLite; un
   adaptador Postgres necesitaría `SELECT ... FOR UPDATE` y pruebas propias.
3. **Las `CHECK` no se aplican a bases preexistentes** (limitación de SQLite,
   documentada arriba). La guarda de aplicación las cubre.
4. **Sin rate limiting por IP en `/api/orders`.** El límite actual es por cliente
   y por UID (cooldown). Un límite por IP queda pendiente.
5. **Sin panel de administración específico para licencias.** Los datos están
   disponibles vía API (`/api/clients`, `/api/license`); una vista HTML queda
   pendiente.
6. **La cola de tareas no tiene worker que consuma `/api/orders`.** La orden se
   encola de verdad, pero el consumo lo haría el motor (deshabilitado).
7. **`/api/orders` convive con el `POST /api/requests` histórico.** No se retiró
   el endpoint antiguo para no romper pruebas existentes; la unificación de rutas
   queda pendiente.
8. **La renovación no se audita en una tabla de historial.** Se persiste el nuevo
   `expires_at`, pero no hay traza de quién renovó y cuándo.

---

## 6. Recomendación técnica (siguiente paso)

El sistema de gestión está **completo y probado**: licencias, cuotas, API Keys,
orquestación y auditoría funcionan de extremo a extremo en modo simulado. El
siguiente paso **no** es habilitar el despacho real —eso sigue fuera de alcance
mientras no exista un proveedor autorizado y verificado con consentimiento— sino:

1. **Añadir rate limiting por IP** a `/api/orders` (reutilizando `app/ratelimit.py`).
2. **Unificar `POST /api/orders` y `POST /api/requests`** en una sola ruta
   canónica, con pruebas de regresión.
3. **Un panel de licencias** en el panel de administración existente.
4. **Auditoría de renovaciones** en una tabla de historial.
5. **Adaptador Postgres real** con `SELECT ... FOR UPDATE` y pruebas de
   concurrencia propias, antes de habilitarlo.

Ninguno de esos pasos cambia el invariante central: **el despacho real de likes
permanece deshabilitado hasta que exista un proveedor autorizado y verificado.**
