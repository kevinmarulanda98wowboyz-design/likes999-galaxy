# Misión 7 — Integridad transaccional, admisión atómica y seguridad en CI

**Fecha:** 2026-10-28
**Commit base:** `82ad98b` (Misión 6)
**Alcance:** cerrar las debilidades que la Misión 6 solo mitigó, y automatizar la
seguridad en integración continua.

---

## Resumen

La Misión 6 cerró la carrera de idempotencia con un candado en memoria
(`threading.Lock`). Ese candado es correcto **dentro de un proceso** y falso en
cuanto exista un segundo proceso, que es el caso normal en producción
(`uvicorn --workers 2`, dos contenedores, dos réplicas). La Misión 7 mueve la
garantía a la base de datos y la demuestra entre procesos reales.

| Defecto | Estado previo (M6) | Estado ahora (M7) |
|---|---|---|
| `idempotency_key` sin restricción única | Mitigado por candado en memoria | **Índice único parcial en BD** |
| Carrera de admisión entre procesos | **No cubierta** | **`BEGIN IMMEDIATE` + índice único** |
| `bandit` no se ejecuta en CI | Pendiente | **Gate propio en el workflow** |

---

## D-M7-1 — La garantía de idempotencia era de proceso, no de sistema

### El defecto

`submit_request` comprobaba la clave de idempotencia con un `SELECT` y luego
insertaba. En la Misión 6 se envolvió ese tramo en `_DISPATCH_LOCK`, un
`threading.Lock`. Ese candado **no cruza procesos**: dos workers de uvicorn (o
dos réplicas del contenedor) tienen cada uno su propio candado y ambos pueden
leer "no existe" y luego insertar.

Reproducción (procesos reales, `multiprocessing` con `spawn`, una sola BD):

```
antes del arreglo: 6 procesos -> 6 filas con la misma clave
```

Además, `idempotency_key` tenía un índice **no único**, así que la base de datos
tampoco lo impedía. El candado era la única defensa y solo valía para un
proceso.

### El arreglo

Dos capas, la segunda es la autoridad:

1. **`begin_immediate(session)`** — antes del tramo comprobar-e-insertar se
   toma el bloqueo de escritura de SQLite por adelantado (`BEGIN IMMEDIATE`).
   Así dos admisiones se serializan aunque estén en procesos distintos. Es un
   `no-op` en motores que no son SQLite.
2. **Índice único parcial** `uq_requests_idempotency_key` sobre
   `idempotency_key`, con predicado `WHERE idempotency_key != ''`. La clave
   vacía es el centinela "sin clave" y hay muchas solicitudes sin clave, así que
   quedan fuera del índice. Si algo se colara, el `INSERT` falla con
   `IntegrityError` y `submit_request` devuelve la solicitud original, igual que
   un duplicado secuencial.

El candado en memoria **se mantiene**, pero ahora solo como optimización para
que un proceso no compita consigo mismo. La corrección no depende de él.

### Evidencia

```
test_concurrent_admission_across_processes_creates_one_row
  4 procesos reales (spawn), una BD
  -> 1 fila con la clave, 1 aceptada, 3 rechazadas por idempotencia
```

Y el experimento manual equivalente con 6 procesos: 1 fila, 1 aceptada, 5
duplicadas, 0 excepciones. Ver `tests/test_m7_integrity.py`.

---

## D-M7-2 — Migración del índice sin destruir datos

Crear un índice único sobre una tabla con duplicados históricos falla. La
migración ligera (`_apply_lightweight_migrations`) ahora:

* es **idempotente** (reejecutarla no hace nada);
* si detecta claves duplicadas, **se detiene con un error explícito** y no
  toca los datos;
* informa los duplicados como **huella SHA-256 truncada**, nunca el valor de la
  clave, para que un informe de conflicto no filtre lo que el llamante envió.

Cuatro escenarios verificados (`tests/test_m7_integrity.py`):

| Escenario | Resultado |
|---|---|
| Base vacía | Índice creado |
| Base histórica válida | Índice creado, `actor` añadido, **filas conservadas** |
| Base con duplicados | **Se detiene**, 0 filas borradas, índice no creado |
| Reejecución | Sin error |

---

## D-M7-3 — Por qué **no** se puso `BEGIN IMMEDIATE` global ni WAL

Se probaron tres configuraciones antes de elegir. Documento el descarte porque
es la parte contraintuitiva:

1. **`BEGIN IMMEDIATE` en todas las transacciones** (hook `begin` del motor):
   rompe el arranque de la aplicación. El camino de autenticación por clave API
   hace una lectura seguida de una escritura (`UPDATE api_clients.last_used_at`);
   con `IMMEDIATE` esa lectura toma el bloqueo de escritura y aparecen
   `database is locked` en pruebas que antes pasaban. **Descartado.**

2. **WAL + `BEGIN IMMEDIATE` global**: WAL permite leer mientras se escribe,
   pero un lector que luego quiere escribir sobre su propia instantánea recibe
   `SQLITE_BUSY_SNAPSHOT`. Volvió a fallar el camino de autenticación.
   **Descartado.**

3. **Aislamiento por defecto de pysqlite + `BEGIN IMMEDIATE` solo en la
   admisión** (lo implementado): los `SELECT` sueltos van en autocommit y no
   retienen bloqueo, así que la autenticación no se bloquea; la admisión sí
   toma el bloqueo de escritura para su tramo crítico. `busy_timeout = 5000 ms`
   hace que un escritor bloqueado espere en vez de fallar al instante.

La lección: la atomicidad debe pedirse en el punto que la necesita, no en el
motor entero.

---

## D-M7-4 — Seguridad automatizada en CI

Antes, `bandit` se ejecutaba a mano. Ahora hay un **gate** con política
explícita (`backend/scripts/bandit_gate.py`):

* cualquier hallazgo **MEDIUM/HIGH** falla la compilación;
* un hallazgo **LOW nuevo** también falla, para que una regresión no se esconda
  detrás del LOW ya conocido;
* el único LOW actual (B311, PRNG sembrado del proveedor simulado, no usado para
  seguridad) está declarado como conocido y justificado, **sin** `# nosec`, para
  que siga visible;
* **nunca** se usa `--exit-zero`.

El workflow `.github/workflows/ci.yml` gana un job `security` que instala
`requirements-dev.txt` y ejecuta el gate. Además el workflow declara
`permissions: contents: read` (privilegio mínimo: solo lee el repositorio).

Verificado: el gate devuelve `exit 0` con el estado actual y `exit 1` al
introducir un hallazgo de prueba (MD5, B324 HIGH).

> Nota de honestidad: el workflow se validó como YAML y ejecutando el gate en
> local. **No** se ha visto correr en GitHub Actions: este clon no tiene remoto
> (`git remote -v` vacío), así que no hay forma de lanzarlo desde aquí.

---

## Fase de verificación (regresión completa)

| Comprobación | Resultado |
|---|---|
| Suite completa | **667 passed** (651 base + 16 nuevas) |
| Smoke test (auth + dry-run por HTTP real) | `SMOKE OK` |
| E2E | 27 ok, 0 fallos |
| Gate de Bandit | 0 medio/alto, 1 bajo conocido |
| Idempotencia entre procesos | 1 fila / 1 aceptada |
| Migración en 4 escenarios | Todos correctos |

---

## Archivos tocados

| Archivo | Cambio |
|---|---|
| `backend/app/db.py` | Índice único parcial; `_build_engine`/`_harden_sqlite`; `begin_immediate`; migración idempotente con detección de duplicados |
| `backend/app/service.py` | `begin_immediate` en la admisión; manejo de `IntegrityError`; comentario del candado actualizado |
| `backend/tests/test_m7_integrity.py` | **Nuevo.** 16 pruebas, incluidas las de procesos reales y migración |
| `backend/scripts/bandit_gate.py` | **Nuevo.** Gate de seguridad con política explícita |
| `backend/requirements-dev.txt` | `bandit` acotado a `>=1.7,<2.0` |
| `.github/workflows/ci.yml` | Job `security` + `permissions: contents: read` |

---

## Riesgos residuales

* **`busy_timeout` es de 5 s.** Bajo carga extrema sostenida, una admisión
  podría agotarlo y devolver error. Es un límite honesto de SQLite; la solución
  real es PostgreSQL.
* **SQLite sigue siendo el cuello de botella.** `BEGIN IMMEDIATE` serializa
  *todas* las admisiones del sistema. Es correcto y suficiente para el
  prototipo; para producción, PostgreSQL con `SELECT ... FOR UPDATE` o una
  restricción única (ya declarada en el modelo con `postgresql_where`).
* **El índice único es global, no por cliente.** Es la semántica que ya tenía el
  código (una clave identifica una operación). Si se quisiera ámbito por
  cliente habría que cambiar el índice a `(actor, idempotency_key)`.
* **El job de CI no se ha ejecutado en GitHub** (sin remoto en este clon).
