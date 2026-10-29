# MISIÓN 59 — LIKES999 GALAXY AUTOMATION ENGINE

**Proyecto:** LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M40–M58

Objetivo: convertir el proyecto en un **motor de terminal pequeño, ejecutable y
comprobable**, reutilizando lo que ya existía. No se reconstruyó nada: se
añadieron cuatro piezas y se cablearon con el observador (M52), el informe de
preparación (M58) y el proveedor (M55). Sigue **sin enviar likes**.

---

## 1. Auditoría (Fase 1)

| Comprobado | Resultado |
|---|---|
| Rama / HEAD | `feature/galaxy-profile-intelligence` (sin commits nuevos) |
| Cambios locales | 35 modificados + 98 untracked **preexistentes**, intactos |
| Suite inicial | 1445 passed |
| Invariantes | `dry_run=True`, `provider=simulated`, URLs vacías |
| Reutilizable | observador M52, cola de evidencias (`forensic_store`), `integration_readiness` M58, transporte HTTP, sandbox de laboratorio |

No se sobrescribió ningún archivo del usuario. `backend/scripts/__init__.py` no
existía y se añadió (necesario para `python -m scripts.galaxy_engine`); es un
archivo nuevo, no una modificación.

---

## 2. CLI ejecutable (Fase 2)

`backend/scripts/galaxy_engine.py`. Se ejecuta desde `backend/` o como
`python -m backend.scripts.galaxy_engine`. Estado en `~/.likes999` (o
`$LIKES999_HOME`). **No guarda secretos.**

| Comando | Qué hace realmente |
|---|---|
| `status` | modo (`dry_run`, proveedor, resolver), preparación del proveedor, sesión y cola. Veredicto `bloqueado`/`operativo`. |
| `doctor` | comprueba Python, módulos, escritura de estado, registro, cola, observador, Android y proveedor. **No modifica datos** (solo una sonda de escritura/borrado). |
| `accounts list\|add\|remove` | alias → UID/región. Rechaza cualquier campo tipo credencial. |
| `observe --uid U --region R --mode lab\|real` | observación permitida, registrada en la cola. En `real` sin fuente configurada **se bloquea** (exit 3). |
| `report --latest` | informe JSON + Markdown de la última sesión. |
| `tasks list\|recover` | cola persistente y recuperación tras reinicio. |

Ejemplos reales ejecutados (ver §6). Un comando bloqueado imprime `bloqueado` y
sale con código 3: nunca muestra éxito que no ha logrado.

---

## 3. Gestor de tareas (Fase 3)

`backend/app/task_queue.py` — cola persistente en SQLite propio (sin tocar
`db.py`). Campos: id único, tipo, estado, creado/iniciado/fin, timeout,
cancelación, resultado, error, reintentos e idempotencia.

Reglas que importan:

* **Idempotencia:** una `idempotency_key` repetida devuelve la tarea original.
* **Reintento seguro:** una tarea `fallida` (fallo limpio) se reintenta hasta
  `max_attempts`. Una tarea `incierta` (efecto externo desconocido) **nunca** se
  reintenta automáticamente.
* **Reinicio:** al arrancar, una tarea `en_curso` pasada de timeout pasa a
  `incierta` (no se reencola). Las `pendiente` siguen pendientes.

Estados: `pendiente`, `en_curso`, `completada`, `fallida`, `cancelada`,
`incierta`.

---

## 4. Agente Android (Fase 4)

`backend/app/android_agent.py` + `backend/scripts/android_agent.py`. Termux,
**sin root ni Shizuku**. Runner inyectable → la lógica se prueba en cualquier
máquina; en un host no-Android todo reporta `no_disponible` en vez de adivinar.

* Detección de paquete Free Fire (`com.dts.freefireth` / `…freefiremax`) y su
  versión (`dumpsys package`).
* Estado del proceso (`ps -A`).
* Acciones manuales del operador (autoinformadas).
* Comunicación autenticada con el backend (`/health` + `/api/*`, cabecera
  `X-API-Key`), sin imprimir la clave.

**No confunde** proceso activo con sesión autenticada ni con operación
completada: los tres hechos se reportan por separado. **No lee** contraseñas,
tokens, cookies ni memoria del proceso (hay una prueba que lo verifica sobre el
código).

**No se generó ningún APK** y no se afirma lo contrario: el entorno disponible no
tiene Android SDK. Se entrega el agente Python funcional, que es lo que sí se
puede compilar y probar.

---

## 5. Proveedor modular (Fase 5) y evidencias (Fase 7)

Cuatro fuentes, separadas y etiquetadas:

1. **Lectura autorizada** — `RemoteProfileResolver` / `HttpProfileSource`; sin
   configurar reporta `INDETERMINADA`, no llama a la red.
2. **Laboratorio local** — `ProfileSandbox` (loopback), inequívocamente
   sintético (`synthetic: true`).
3. **Simulado** — `SimulatedProvider` (no-op, `performs_real_side_effects=False`).
4. **Real no configurado** — `TemplateLikeProvider`; el gate
   `dispatch_allowed` lo rechaza por falta de autorización.

Los seis estados de M57 siguen intactos y se ejercitan bajo el motor:
`sin_datos`, `cambio_observado`, `correlacion_temporal`, `discrepancia`,
`inconcluso`, `error`. Una lectura sintética da `inconcluso`, nunca
`correlacion_temporal`.

---

## 6. Comandos ejecutados y resultados reales

```
$ cd backend && python -m scripts.galaxy_engine status
  → dry_run=true, active_provider=simulated, verdict="bloqueado"

$ python -m scripts.galaxy_engine doctor
  → blocking_failures=["proveedor_autorizado"]  (exit 3)
     android: ok=false en PC (esperado), blocking=false

$ python -m scripts.galaxy_engine accounts add ana --uid 100000001 --region BR
  → {"ok": true, "account": {...}}          (exit 0)

$ python -m scripts.galaxy_engine observe --uid 100000001 --region BR --mode lab --ticks 2
  → ok=true, synthetic=true, readings=2      (exit 0)

$ python -m scripts.galaxy_engine observe --uid 100000001 --region BR --mode real
  → code="fuente_real_no_configurada"        (exit 3, bloqueado)

$ python -m scripts.galaxy_engine report --latest
  → files={json, markdown}                   (exit 0)

$ python -m scripts.galaxy_engine tasks list
  → count=1, stats={completada: 1}

$ python -m scripts.android_agent diag
  → ok=true, is_android=false (host de prueba)

$ python -m scripts.android_agent heartbeat        # sin credencial
  → code="sin_credencial"                    (exit 1, no toca la red)
```

### Paquete Termux probado sin fastapi

Se construyó `dist/LIKES999-termux-engine.zip` (36 archivos, determinista) y se
extrajo en `/tmp` para ejecutarlo con el **Python del sistema, que no tiene
fastapi/httpx**:

```
$ bash install.sh
  Python 3.13.15 OK · sqlite3 OK · Motor OK
$ python -m scripts.galaxy_engine status   → dry_run=True, verdict=bloqueado
$ python -m scripts.galaxy_engine observe --uid 100000001 --mode lab --ticks 2
  → ok=True, synthetic=True, readings=2
```

Esto demuestra que el motor es **autosuficiente** (solo stdlib) y portable al
teléfono.

---

## 7. Pruebas (Fase 8)

| Fichero | Pruebas | Tipo |
|---|---|---|
| `test_m59_task_queue.py` | 14 | unitaria |
| `test_m59_agent_and_accounts.py` | 15 | unitaria |
| `test_m59_galaxy_engine_cli.py` | 12 | integración (CLI real) |
| `test_m59_provider_evidence.py` | 10 | integración (proveedor + evidencia M57) |
| `test_m59_agent_backend_integration.py` | 4 | integración (HTTP real, TestClient) |

**Suite completa: 1500 passed** (+55 vs M58) · **Bandit: OK** (0 medio/alto; se
justificaron 2 bajos nuevos del agente, con su motivo, en `bandit_gate.py`) ·
**SMOKE: OK** · **Daemons: 0**.

Cubren proveedor ausente, credencial faltante, respuestas inválidas, tareas
duplicadas, cancelación, reinicio, integridad de evidencias e invariantes. No hay
prueba de dispositivo real ni de despliegue (no existen en este entorno), y no se
presentan como si las hubiera.

---

## 8. Servidor y dispositivo (Fase 6)

Arquitectura **híbrida** soportada:

* **Backend actual** (FastAPI) en un PC/servidor: expone `/health` y `/api/*`.
* **Motor** en el teléfono (Termux, stdlib): gestiona, observa e informa.
* **Agente** en el teléfono: reporta diagnóstico al backend por `X-API-Key`.

No se añadió infraestructura de pago ni un VPS: no se ha demostrado su
necesidad. Variables: `LIKES999_HOME`, `LIKES999_BACKEND_URL`,
`LIKES999_API_KEY`. El backend debe escucharse solo en loopback o en una red de
confianza (`scripts/run_test_server.sh`). Recuperación: `tasks recover` y
`report --latest` tras un reinicio.

---

## 9. Archivos

**Nuevos**

| Archivo | Qué es |
|---|---|
| `backend/app/task_queue.py` | cola persistente (Fase 3) |
| `backend/app/account_registry.py` | alias sin credenciales |
| `backend/app/android_agent.py` | agente de dispositivo |
| `backend/scripts/galaxy_engine.py` | CLI del motor |
| `backend/scripts/android_agent.py` | CLI del agente |
| `backend/scripts/__init__.py` | paquete de scripts |
| `backend/tests/test_m59_*.py` (5) | 55 pruebas |
| `scripts/build-termux-engine.py` | empaquetado Termux determinista |
| `packaging/termux/engine/{README.txt,install.sh}` | kit para el teléfono |
| `docs/MISSION59_GALAXY_ENGINE.md` | este documento |

**Modificados:** `backend/scripts/bandit_gate.py` (2 bajos justificados),
`AGENTS.md`, `docs/SHA256SUMS.txt`.

Sin commits/push/merge/deploy. Invariantes intactas; los 35 archivos del usuario,
sin tocar; ningún secreto en el zip, en los ejemplos ni en Git.

---

## 10. Limitaciones, riesgos y siguiente tarea

**Limitaciones**

* No hay envío real: sigue faltando proveedor autorizado (bloqueo M58).
* No hay APK: no hay Android SDK en el entorno.
* En Android moderno `ps -A` puede ocultar procesos ajenos; el agente lo reporta
  como no disponible, no adivina.
* El heartbeat confirma conectividad y credencial, no una entrega.

**Riesgos**

* Ninguno de escritura externa: el motor no tiene ruta de dispatch habilitada.
* El estado en `~/.likes999` no contiene secretos; la clave de API se lee del
  entorno y nunca se imprime.

**Siguiente tarea concreta:** conseguir la clave y la referencia de autorización
de un proveedor (M58 §7), rellenar las 4 variables técnicas y ejecutar el arnés
de contrato. Hasta entonces, el motor permanece en modo gestión/observación.

---

## 11. Criterio de éxito

**Cumplido sin fingir.** Existe un motor pequeño y ejecutable (probado sin
dependencias externas), con cola persistente, agente de dispositivo honesto,
proveedor modular y evidencias M52–M58 intactas. Donde no hay proveedor
autorizado, el motor lo dice con la palabra `bloqueado`.
