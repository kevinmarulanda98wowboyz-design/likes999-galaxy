> SUPERADO: credenciales incrustadas de invitado ya se usan.

# MISIÓN 55 — LIKES999 MASTER RESEARCH, BUTTON TRACE & CONTROLLED EXPERIMENT

**Proyecto:** LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M52, M53, M54 · **Entregable único de la misión**

---

## 1. Estado real del proyecto

Auditado antes de tocar nada. No se asumió ningún despliegue.

| Elemento | Estado real |
|---|---|
| Rama | `feature/galaxy-profile-intelligence`, sin commits/push |
| Daemon del observador | **no hay ninguno corriendo** (0 procesos) |
| M52/M53/M54 | presentes, **no** desplegados |
| `dry_run` / `active_provider` | `True` / `simulated` |
| `provider_base_url` / `profile_api_base_url` | `''` / `''` |
| Regiones aceptadas | `BR, SAC, US, NA` |
| Fuente de lectura real | existe (`HttpProfileSource`, solo-lectura), **no configurada** |
| Interfaz de escritura | **no existe** ninguna autorizada |

Componentes por madurez:

| Componente | ¿Funciona? | ¿Probado? |
|---|---|---|
| Motor de experimentos (M54/M55) | Sí | Sí (suite completa) |
| Laboratorio de persistencia (M55) | Sí | Sí (escritura local real) |
| Button trace (M55) | Sí | Sí (sintético) |
| Observador M52 | Sí | Sí (lab) |
| Lectura real de perfil | Código sí | **Nunca ejecutada** (sin fuente) |
| Escritura de likes | **No existe** | — |

---

## 2. Hallazgo técnico nuevo

**Dos hallazgos concretos, ambos verificables:**

1. **El laboratorio demuestra la distinción animación vs. persistencia.** Una
   escritura local real (SQLite) sobrevive a una **relectura en conexión nueva**;
   una «animación» (delta 0), un error y un duplicado **no** dejan rastro en disco.
   Esto valida la instrumentación: si reporta «persistido», es porque una lectura
   independiente lo vio.

2. **Los proyectos públicos que sí envían likes usan credenciales incrustadas y el
   protocolo interno del juego.** `Boubarad/free-api-like-freefire` y
   `mrjackff/FreeFire-Like-API` (el segundo es fork del primero) implementan el
   envío con protobuf propio, AES y **cuentas de invitado con contraseñas
   incrustadas** en `config/*.json`. Sus regiones configuradas son `BR, EUROPE,
   IND, PAK` — **sin `SAC`, `US` ni `NA`**: no hay cobertura LATAM demostrada. Es
   la vía que los ToS de Garena prohíben (elusión de autenticación). **No** se copió
   ni ejecutó su código.

---

## 3. Fuentes de lectura evaluadas y su autorización

| Fuente | ¿Lee el contador? | ¿Autorizada? | Veredicto |
|---|---|---|---|
| `HttpProfileSource` (propia) | Sí (contrato `basicInfo.liked`) | Pendiente de endpoint autorizado | Única vía de diseño legítima; **no configurada** |
| Landing de revendedor (`likesff`, `freefirelike`) | No documentado | No | Landing, no API |
| Mirrors no oficiales de perfil | A veces | **No** | Sin autorización |
| Proyectos con cuentas de invitado | Sí (vía interna) | **No** | Elusión de autenticación |

Detalle en `docs/M55_READ_BLOCKER.md`.

---

## 4. Interfaces de escritura: encontradas o ausencia documentada

**Ausencia documentada.** No existe interfaz **autorizada y documentada** para
modificar likes por UID:

* `developer(s).garena.com` → **NXDOMAIN** (sin portal de desarrolladores).
* Los repos que envían lo hacen por el protocolo interno del cliente con
  credenciales de invitado incrustadas → prohibido.
* Los repos que no envían son solo README (`nyckson52/likesff-v2` → MIT, sin
  código; `freefire-dev/FF_Likes` → solo README+imágenes).

Detalle y fechas en `docs/M55_WRITE_INTERFACES.md`.

---

## 5. Evidencia del caso +86

Clasificación estricta (`docs/evidence/hyperlike-case-86.md`):

| Tipo | Contenido | Naturaleza |
|---|---|---|
| A. Declarado por Hyperlikes | antes 23.705, +86, después 23.791, hora 01:06 | Afirmación del proveedor |
| B. Capturas del usuario | mensaje del bot + transición del contador | **Referenciadas, no procesadas** → sin SHA-256 (no se inventa) |
| C. Confirmación del usuario | «mi contador llegó a 23.791» | **Observación manual**, no lectura independiente |
| D. Lecturas del backend | **ninguna** | `fuente_real_no_configurada` |

Comprobación aritmética local: `23705 + 86 = 23791` → **coherente**. El «después»
del bot es `antes + enviados` (valor **derivado**). Eso **no prueba** que el
contador del juego cambiara. La observación del usuario es evidencia relevante,
pero **no** se presenta como medición independiente.

---

## 6. Resultado del laboratorio local (separado del resultado real)

**SINTÉTICO — nunca mezclar con Free Fire:**

| Escenario | Resultado | Lectura final |
|---|---|---|
| Escritura real (+86) | `ok=True, persisted=True`, 1000 → 1086 | 1086 |
| Animación (delta 0) | `persisted=False` | 1000 |
| Error | `ok=False, persisted=False` | 1000 |
| Duplicado (mismo `request_id`) | segunda vez `persisted=False` | 1010 (no 1020) |

**REAL (sin fuente configurada):** experimento del caso +86 → `CAMBIO_OBSERVADO`
con `declared_added=86, measured_delta=86` **usando lecturas de prueba**; con la
fuente real ausente, el mismo caso da `FUENTE_NO_CONFIGURADA`.

---

## 7. Pruebas ejecutadas

* `tests/test_m55_labs.py` — **16 pruebas**: persistencia real vs. animación/error/
  duplicado, relectura independiente, idempotencia, retraso, etiqueta sintética,
  button trace sintético + digest + procedencia + límites, y los estados nuevos
  del motor (`SIN_CAMBIO`, `FUENTE_NO_CONFIGURADA`, `CAMBIO_OBSERVADO`,
  `DISCREPANCIA`, `INCONCLUSO`).
* `tests/test_m54_experiment.py` — **26 pruebas** (actualizadas a los estados nuevos).
* **Suite completa: 1386 passed** (antes 1370; +16). Bandit gate: **OK**. SMOKE: **OK**.

---

## 8. Archivos creados y modificados

| Archivo | Cambio |
|---|---|
| `backend/app/persistence_lab.py` | **nuevo** — laboratorio de persistencia (SQLite local) |
| `backend/app/button_trace.py` | **nuevo** — instrumentación de eventos observables |
| `backend/app/experiment.py` | **modificado** — estados `SIN_CAMBIO` y `FUENTE_NO_CONFIGURADA` |
| `backend/tests/test_m55_labs.py` | **nuevo** — 16 pruebas |
| `backend/tests/test_m54_experiment.py` | **modificado** — estados nuevos |
| `docs/M55_READ_BLOCKER.md` | **nuevo** — requisitos exactos de lectura |
| `docs/M55_WRITE_INTERFACES.md` | **nuevo** — interfaces de escritura |
| `docs/M55_CONTROLLED_TEST_AND_EMITTER.md` | **nuevo** — prueba controlada + emisor |
| `docs/evidence/hyperlike-case-86.md` | **nuevo** — expediente +86 |
| `docs/MISSION55_MASTER_RESEARCH.md` | **este entregable** |
| `AGENTS.md`, `docs/SHA256SUMS.txt` | actualizados |

Hashes SHA-256 (finales):

```
654d9c5e95986cf98c1a215e0eda417521e823cf768413b884dfeab353256448  backend/app/persistence_lab.py
6e9c1e0f2eb7325c5d2f3ad1b82080828aa700b5fdaccc0337c28a63d48dbc57  backend/app/button_trace.py
ef5cdee8beac4769e7b0c82c56e91ea98f814ec537aa5185d8a949fae32d03ab  backend/app/experiment.py
d193d6d4d5bded4a36fe36a855820bf7b7b7b434740a85c5d7e16b009ed8bbb0  backend/tests/test_m55_labs.py
c6e9f9c91cd5856cca410400b5a36cbcdb76c2a1ff1e082fd1253067fab1f117  docs/M55_READ_BLOCKER.md
27dd4362e53b8dcb8d782bbcd461f240724c853b28429a2d39232cde9e1d8003  docs/M55_WRITE_INTERFACES.md
d5b0388ba1bec15d48c666e874c1e972d7a35a1ae49da198a619e0daf7583d40  docs/M55_CONTROLLED_TEST_AND_EMITTER.md
1e3d368223dce7fd3a2b517e3994621442bd771701e154c9af96aef03c3910e4  docs/evidence/hyperlike-case-86.md
```

---

## 9. Comandos exactos de inicio y parada del observador

```bash
cd backend

# INICIO (laboratorio, sin red):
python -m scripts.profile_observer START --uid <UID> --region BR --mode lab

# ESTADO / LECTURA / MARCAS:
python -m scripts.profile_observer STATUS
python -m scripts.profile_observer SNAPSHOT
python -m scripts.profile_observer MARK_START
python -m scripts.profile_observer MARK_END

# PARADA:
python -m scripts.profile_observer STOP

# (En modo real: START falla con BLOQUEADO_SIN_FUENTE_REAL si no hay fuente autorizada.)
```

Laboratorio de persistencia (sintético, sin red):

```bash
cd backend && python -c "from app.persistence_lab import PersistenceLab; \
l=PersistenceLab('/tmp/lab.sqlite'); l.seed(1000); print(l.press_button(86).to_dict())"
```

---

## 10. Primer experimento viable y criterios de éxito

Procedimiento completo en `docs/M55_CONTROLLED_TEST_AND_EMITTER.md` §A. Resumen:

1. `experiment start --mode real` → lectura inicial (o `FUENTE_NO_CONFIGURADA`).
2. El usuario pide el like **manualmente**, con su cuenta.
3. `experiment event` → registra la tarjeta con su SHA-256.
4. `experiment close` → lectura de cierre + informe.
5. `experiment report` → releer para comprobar persistencia.

**Criterio de éxito (honesto):** el experimento vale si distingue lo **declarado**
de lo **medido**. Un `SIN_CAMBIO` o `FUENTE_NO_CONFIGURADA` es un resultado válido;
no exige que el contador suba.

---

## 11. Bloqueo concreto que impide el envío propio

> **No existe una interfaz de escritura autorizada y documentada** para modificar
> likes de Free Fire por UID. El bloqueo es de **autorización**, no de ingeniería.
> No hay portal de desarrolladores de Garena (NXDOMAIN). Los proyectos que sí
> envían usan cuentas de invitado con credenciales incrustadas y el protocolo
> interno del cliente: una vía que LIKES999 tiene prohibida.

Requisito externo a obtener: **autorización por escrito** de Garena (o de un
revendedor que la posea y la ceda) **más** el contrato de su API.

---

## 12. Decisión recomendada para el siguiente paso

1. **Conseguir la fuente de lectura autorizada** (`LIKES999_PROFILE_API_BASE_URL` +
   `_KEY`). Es lo único que desbloquea la medición real y convierte el caso +86 en
   `CAMBIO_OBSERVADO` medido de verdad. Sin ella, todo experimento real queda
   `FUENTE_NO_CONFIGURADA`.
2. **Mantener el envío desactivado.** El valor está en medir. No implementar ningún
   emisor hasta tener autorización escrita.
3. **Usar el laboratorio** para ensayar el flujo completo sin créditos ni cuentas
   reales.
4. **No conectar el motor al camino de dispatch.** El motor compara; no dispara.

**Criterio de éxito de M55:** cumplido — se obtuvo evidencia nueva verificable
(el laboratorio distingue persistencia de animación; el caso +86 queda
correctamente clasificado) y se demostró con precisión el requisito externo que
impide el envío propio, con un siguiente paso concreto y reproducible.
