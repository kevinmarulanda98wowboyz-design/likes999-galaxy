# Misión 50 — Client trace lab & protocol discovery

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-27 · **Estado:** completada · **Entregable único de la misión**

---

## 0. Veredicto en una frase

Se halló y corrigió una **discrepancia real de causalidad** (D50-1): el motor de
verificación declaraba `causal=True` —"Aumento medido de N likes sobre lecturas
independientes"— **aunque no hubiera habido ningún envío**. Un contador que sube
por un evento ajeno (otro jugador, cambio de la fuente autoritativa) se reportaba
como si fuera una entrega nuestra. Ahora la causalidad exige **evidencia de un
envío propio** (`dispatch_ref`); sin ella el resultado es `cambio_observado` con
`causal=False`. Además se construyó un **laboratorio de traza de cliente** con
procedencia explícita (`sample`/`cache`/`sandbox`/`real`) y 8 estados de
comportamiento reproducibles, y se corrigió una **fuga de redacción** (un token
`Bearer` de 30 caracteres sobrevivía al redactor).

---

## 1. Preservación (hecho antes de tocar código)

| Comprobación | Resultado |
|---|---|
| Copia recuperable | `/tmp/likes999_recovery/m50_worktree_20261029T025315Z.tgz` |
| Rama | `feature/galaxy-profile-intelligence` |
| HEAD | `07105b031f39864ac35f7e5e2ae19b0bdbfd545d` (también `origin/main`) |
| Informes leídos | M45, M46, M47, M48, M49 |
| Sin commits / push / deploy | sí (restricción de la misión) |

---

## 2. Parte A — Auditoría del código existente

Se revisaron los informes M45–M49 y los componentes relevantes para no repetir
pruebas y localizar huecos:

| Componente | Estado | Hallazgo |
|---|---|---|
| `app/verification.py` (motor `compare`) | correcto en identidad/región/orden/frescura | **no** exigía evidencia de envío para confirmar |
| `app/operation_verification.py` (clasificador M48) | distinguía cambio de confirmación | **promovía a `confirmado`** un aumento sin despacho |
| `app/counter_source.py` (puente read-only) | fail-closed por identidad/emisor | correcto; reutilizado por el laboratorio |
| `app/profile_sandbox.py` (sandbox loopback) | existía, no cableado a la app | le faltaban estados de laboratorio |
| `app/galaxy.py` (caché TTL) | reporta `hit`/edad/TTL | correcto; base para el estado "cache" |
| Redacción (`app/validation.redact*`) | oculta por clave y por longitud ≥32 | **dejaba pasar** un token tras `Bearer` |

Huecos identificados: (a) no había regla de causalidad ligada a un envío; (b) no
existía un trazador de eventos con procedencia; (c) el sandbox no cubría
"perfil inexistente" ni "identidad/región discrepante".

---

## 3. Parte B — Trazador de cliente (`app/event_trace.py`)

Módulo nuevo, puro y sin red. Registra eventos ordenados con:

- `kind` (profile_read, cache_lookup, identity_check, dispatch, counter_read,
  verification, error);
- `correlation_id` (agrupa los eventos de una operación);
- transición `from_state → to_state`;
- `result`, `duration_ms`, `labels`;
- **`provenance`**: `sample` | `cache` | `sandbox` | `real`.

Reglas de honestidad implementadas:

1. **Procedencia obligatoria** en cada evento: una corrida de sandbox nunca se
   lee como real.
2. **`provenance_of_run()` = eslabón más débil**: si una traza mezcla `sandbox` y
   `real`, el run se reporta `sandbox`.
3. **Sin secretos**: el `detail` y los `labels` pasan por el redactor; una clave
   de etiqueta llamada `api_key`/`token` enmascara su valor.
4. Traza **acotada** en memoria (`max_events`); persistirla es decisión del
   llamador.

---

## 4. Parte C — Descubrimiento de protocolo (lo verificado, sin inventar)

Se mantiene la conclusión de M45–M49, confirmada contra los artefactos públicos
auditados (no se inventan endpoints, claves ni regiones):

| Aspecto | Estado verificable |
|---|---|
| Endpoint de lectura de perfil | `GET {base}/info?uid=&region=` con `x-api-key` (contrato del adaptador; sandbox lo implementa) |
| Contador del perfil | campo `liked`/`Likes` en `basicInfo` |
| Identidad | `accountId`/`uid` con **emisor** `free_fire` (M49) |
| Región | declarada por el llamador; el servicio no la detecta sola |
| Envío real | **deshabilitado** en este proyecto (`LIKES999_DRY_RUN=true`, proveedor `simulated`) |
| Proveedor externo autorizado y operativo | **ninguno** (ver `docs/PROVIDER-AUTHORIZATION.md`) |

No hay, en el material público auditado, un mecanismo de envío por UID que sea a
la vez documentado, autorizado y verificable. Por eso el sistema de gestión es
real y el **envío** permanece simulado: no se finge una entrega.

---

## 5. Parte D — Laboratorio de comportamiento (8 estados)

`scripts/m50_behavior_lab.py` ejerce el camino de lectura **real**
(`HttpProfileSource → parser → counter_source → motor → clasificador`) contra un
sandbox de loopback, sin host externo, sin clave real y sin cuenta:

| # | Estado | Resultado observado |
|---|---|---|
| 1 | perfil válido | elegible; likes=1000 |
| 2 | perfil inexistente | `no_encontrado`; **no** se lee como contador 0 |
| 3a | identidad discrepante | rechazada ("pertenece a otro UID") |
| 3b | región discrepante (mismo UID) | elegible; región **mostrada**, no ocultada |
| 4 | contador desactualizado | `cambio_observado` (fuera de frescura) |
| 5 | solicitud rechazada | no elegible |
| 6 | resultado incierto (cuerpo de error 200) | no elegible |
| 7 | éxito aparente sin incremento | `sin_cambio`, `causal=False` |
| 8 | incremento por evento ajeno (sin envío propio) | `cambio_observado`, `causal=False` |
| 8b | el mismo incremento **con** envío evidenciado | `confirmado`, `causal=True` |

El contraste 8 vs 8b es la prueba directa de la corrección D50-1.

---

## 6. Discrepancia D50-1 (nueva) — detalle

**Antes**

```
lecturas: (uid=1, BR, 1000) → (uid=1, BR, 1100), independientes, sin despacho
clasificación: confirmado | causal=True
motivo: "Aumento medido de 100 likes (1000 -> 1100) sobre lecturas
         independientes del canal de envio."
```

**Problema.** El motivo atribuía el aumento al "canal de envío" sin que existiera
un envío. La independencia de la lectura es necesaria pero **no suficiente** para
la causalidad: prueba *de dónde vino el dato*, no *quién provocó el cambio*.

**Después.** Se añade `dispatch_ref` (id de solicitud/operación). Con el mismo
par de lecturas y sin `dispatch_ref`: `cambio_observado`, `causal=False`, motivo
"…no hay evidencia de un envio propio que lo explique". Con `dispatch_ref="op-42"`:
`confirmado`, `causal=True`.

**Impacto.** Compatible hacia atrás: las ramas `sin_cambio`, `descenso`,
`inconcluso` y `error` no cambian. Solo cambia `confirmado`, que ahora requiere
evidencia de envío. Actualizados los tests M48 (2) y añadidos los de M50.

---

## 7. Discrepancia D50-2 (nueva) — fuga de redacción

**Antes.** `redact_text('Authorization: Bearer <30 chars>')` enmascaraba la
palabra `Bearer` (coincide con la clave sensible `authorization`) pero **dejaba
el token**, porque su longitud (30) es menor que el umbral de `_LONG_SECRET_RE`
(32). **Después.** Se añade `_AUTH_SCHEME_RE`, que enmascara el valor que sigue a
un esquema de autenticación (`bearer|basic|token|apikey`), y se aplica **antes**
del pase clave/valor (que, si no, consumía el esquema y dejaba el token). Probado
con un token de 30 caracteres y con una clave en `labels`.

---

## 8. Cambios (archivos)

| Archivo | Cambio |
|---|---|
| `backend/app/operation_verification.py` | `dispatch_ref` en la firma y en `OperationClassification`; rama `confirmado` exige evidencia de envío, si no degrada a `cambio_observado` |
| `backend/app/event_trace.py` | **nuevo**: trazador con procedencia, redacción y traza acotada |
| `backend/app/profile_sandbox.py` | modos `not_found`, `wrong_account`, `wrong_region` |
| `backend/app/validation.py` | `_AUTH_SCHEME_RE` y su aplicación en `redact`/`redact_text` |
| `backend/scripts/m50_behavior_lab.py` | **nuevo**: laboratorio de 8 estados |
| `backend/tests/test_m50_client_trace_lab.py` | **nuevo**: 15 pruebas |
| `backend/tests/test_m48_like_button_trace.py` | 2 pruebas actualizadas a la regla de evidencia |
| `AGENTS.md` | reglas 16 (evidencia de envío) y 17 (procedencia de trazas) |
| `docs/MISSION50_CLIENT_TRACE_LAB.md` | este informe |

---

## 9. Verificación (evidencia)

| Gate | Resultado |
|---|---|
| Suite completa | **1186 passed, 0 failed** (antes 1170) |
| `tests/test_m50_client_trace_lab.py` | 15 passed |
| `tests/test_m48_like_button_trace.py` | 14 passed |
| `scripts/m50_behavior_lab.py` | 8 estados OK |
| `scripts/bandit_gate.py` | 38 bajos / **0 medio-alto**; bajos conocidos y justificados |
| `scripts/smoke.sh` | SMOKE OK |
| Invariantes | `dry_run=True` · `active_provider=simulated` · `performs_real_side_effects=False` |

Salida representativa del laboratorio:

```
8. incremento por evento independiente (sin envio propio)
   outcome=cambio_observado causal=False delta=100
8b. mismo incremento CON envio evidenciado
   outcome=confirmado causal=True delta=100
   procedencia del run = sandbox
```

---

## 10. Limitaciones, riesgos y pendientes

- **Sin envío real**: no hay proveedor autorizado/operativo; el envío sigue
  simulado por diseño. El sistema gestiona, valida y **distingue** lo confirmado
  de lo observado; no entrega likes.
- **`dispatch_ref` lo aporta el llamador**: la evidencia de envío es un
  identificador, no una prueba criptográfica de que el proveedor ejecutó. Para un
  proveedor real habría que ligarlo a la respuesta firmada del proveedor.
- **Sandbox ≠ servicio real**: los 8 estados usan un doble local; validan la
  lógica, no la disponibilidad de un tercero.
- **Redacción heurística**: mejora la cobertura de esquemas de auth, pero sigue
  siendo basada en patrones; no sustituye la disciplina de no registrar secretos.
- Pendiente: cablear el trazador al endpoint de operaciones para exponer la traza
  al panel (hoy es una utilidad de biblioteca/script).

---

## 11. Recomendación técnica

1. Mantener `LIKES999_DRY_RUN=true` y proveedor `simulated` hasta que exista un
   proveedor con autorización y contrato documentados (ver
   `docs/PROVIDER-AUTHORIZATION.md`).
2. Antes de cualquier envío real, ligar `dispatch_ref` a la **respuesta firmada**
   del proveedor para que la evidencia de envío no dependa del llamador.
3. Cablear `EventTracer` al endpoint de operaciones y mostrar la procedencia en
   la app Android ("dato de sandbox", "dato de caché de hace Xs").
4. No promover a `confirmado` sin (a) dos lecturas independientes, frescas, en
   orden, misma región, y (b) un envío evidenciado.
