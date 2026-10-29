# Misión 48 — Own-account like button trace & profile verification

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-27 · **Estado:** completada · **Entregable único de la misión**

---

## 0. Veredicto en una frase

La traza del flujo del botón se reconstruyó **desde código público auditable**
(no desde un dispositivo propio, que no existe en este entorno), y esa misma
evidencia reveló **un defecto real en nuestro código**: el transporte HTTP se
autodeclaraba «lectura independiente» **de forma incondicional**, aunque leyera y
enviara contra el **mismo servicio** — justo la forma del código auditado. Es
decir, nuestro sistema podía **aceptar un autorreporte del proveedor como
verificación**. Corregido: la independencia ahora se **declara explícitamente** y
se **refuta si las rutas de lectura y envío coinciden**. Se añadieron 14 pruebas.

---

## 1. Fase 1 — Entorno y estado (sin datos inventados)

| Elemento | Estado real |
|---|---|
| Cuenta propia / perfil autorizado | **No disponible** en el entorno |
| Herramientas de RE (frida, jadx, apktool, adb, emulador) | **No instaladas** |
| Cuenta de invitado / sesión de tercero | **Prohibido** usarla (restricción) |
| Fuente de perfil autorizada | No configurada (`HttpProfileSource.configured == False`) |
| Web search (Tavily) | Cuota agotada (HTTP 432) |
| Fuente de evidencia usada | **API de GitHub** + código público + `native.py` propio |
| Respaldo previo | `/tmp/likes999_recovery/m48_worktree_20261029T022624Z.tgz` |
| HEAD | `07105b031f39864ac35f7e5e2ae19b0bdbfd545d` |

**Conclusión de fase:** no hay entorno para una captura real de dispositivo. El
experimento se ejecuta con **transporte mockeado** y **sandbox**, y la traza se
obtiene de **código fuente público**, declarado como tal. No se presentan
resultados de dispositivo.

---

## 2. Fase 2 — Traza del flujo del botón (evidencia de código)

Fuente primaria auditada: `itz-paglu/Free-Fire-Like-API` (`app.py`, obtenido vía
`raw.githubusercontent.com`). Es la implementación pública más explícita del
flujo completo. Se cita por **referencia** (URL), no se copia código.

### Diagrama de llamadas

```
[BOTÓN «Me gusta»]                       (capa UI — NO observable aquí)
        │
        ▼
[handler /like?uid=&server_name=]        (equivalente al callback)
        │
        ├─ load_tokens()  ───────────────►  token de SESIÓN de cuenta (Bearer)
        │
        ├─ server_name = ? / token.lock_region        ── región
        │
        ├─ enc(uid): protobuf{uid, region} → AES-CBC → hex   ── firma/cifrado
        │       (clave e IV EMBEBIDOS en el cliente; NO se reproducen)
        │
        ├─ make_request(enc, server_name, token)   ◄── LECTURA "ANTES"
        │       POST https://client.<reg>.freefiremobile.com/GetPlayerPersonalShow
        │       headers: Authorization: Bearer <token>, X-GA, X-GA-SV, ReleaseVersion
        │       → decodifica protobuf → AccountInfo.Likes  == antes
        │
        ├─ dispatch: send_multiple_requests(uid, region, url)  ◄── ESCRITURA
        │       url = https://client.<reg>.freefiremobile.com/LikeProfile
        │       mismo protobuf cifrado, 100 peticiones, rotando tokens
        │
        └─ make_request(...)                        ◄── LECTURA "DESPUÉS"
                mismo GetPlayerPersonalShow → AccountInfo.Likes == después
                like_given = after - before
```

### Hechos confirmados por esta evidencia

| Pregunta | Respuesta | Nivel |
|---|---|---|
| ¿Consulta el perfil antes? | **Sí**: `GetPlayerPersonalShow` como «antes». | CONFIRMADO (código) |
| ¿El botón llama a red o a algo local? | **Red**: POST a `LikeProfile`. | CONFIRMADO (código) |
| ¿Qué demuestra que la escritura es el endpoint? | El código lo usa como la operación de envío. | PARCIAL (no observado en vivo) |
| ¿Qué demuestra que el servidor acepta? | Solo el propio código; no hay ACK verificado aquí. | NO OBSERVABLE aquí |
| ¿Qué demuestra que el contador cambió? | **Su propio** re-lectura, por el **mismo servicio**. | **NO independiente** |
| Regiones en el código | `IND` → host `ind`; `BR/US/SAC/NA` → host `us`; resto → `clientbp.*`. | PARCIAL (código de terceros) |
| Autenticación | `Authorization: Bearer <token>` (token de cuenta). | CONFIRMADO (código) |
| Cifrado | AES-CBC con **clave e IV embebidos en el cliente**. | CONFIRMADO (código) |

**Nota crítica de honestidad:** el propio código de referencia calcula
`likes_given = after - before` donde **ambas lecturas provienen del mismo
servicio que envió** los likes. Eso **no es verificación independiente**: es un
autorreporte. Nuestro proyecto ya lo prohíbe (`PROVIDER_DISPATCH` no confirma),
y M48 encontró que una ruta de nuestro código podía colarse por ahí.

---

## 3. Fase 3 — Comparación antes/durante/después

| Momento | Qué se puede observar legítimamente | Resultado |
|---|---|---|
| **A. Antes** | Lectura de perfil read-only, contador y hora. | Implementado (`record_from_profile`, M46) |
| **B. Durante** | Secuencia de llamadas, errores, tiempos. | **No observable** sin dispositivo/tráfico propio |
| **C. Después** | Re-lectura por fuente **independiente**. | Implementado; exige independencia real |

Sin dispositivo propio no hay captura en vivo. Se documenta la **forma** del
flujo y se prueba con transporte mockeado; **no se afirma** haber visto tráfico
real del juego.

---

## 4. Fase 4 — Mecanismo demostrado (clasificación)

1. ¿Consulta primero el perfil? **Sí — CONFIRMADO** (código).
2. ¿El botón llama a red o local? **Red — CONFIRMADO** (código).
3. ¿Evidencia de que la solicitud llega al servidor? **PARCIAL** (código; sin captura propia).
4. ¿El servidor acepta? **NO OBSERVABLE** aquí.
5. ¿El contador cambió? **NO OBSERVABLE** aquí; y en el código es **autorreporte**.
6. ¿Reproducible por interfaz autorizada? **Solo la mitad de lectura** (perfil read-only).
7. ¿Requiere permisos que no tenemos? **Sí**: token de sesión + secreto de cliente embebido + dispositivo.

**Hipótesis descartadas:** que el botón escriba localmente y luego sincronice
(la escritura es una petición de red); que la región se detecte del perfil en el
código auditado (se toma del token o del parámetro).

---

## 5. Fase 5 — Hallazgo accionable y funciones propias

### Defecto D48-1 (real, corregido)

`HttpJsonTransport` fijaba `independent_reads = True` **siempre**. Con un servicio
que sirve lectura y envío en el mismo host —exactamente el caso auditado— el
proveedor **declaraba `INDEPENDENT_VERIFICATION`** y `can_confirm()` devolvía
`allowed=True`. Un autorreporte podía pasar como verificación.

**Corrección (`app/providers/native.py`):**
- `independent_reads` pasa a ser **parámetro explícito** (por defecto `False`).
- Es una **propiedad** que devuelve `True` solo si el operador lo afirmó **y**
  las rutas de lectura y envío son **distintas**; si coinciden, se **refuta**.

**Funciones propias (Fase 5, adaptadas a la arquitectura existente):**

| Propuesta en la misión | Dónde vive ya | Nota |
|---|---|---|
| `verify_profile_before_action()` | `counter_source.observe_counter` + `record_from_profile` | valida identidad, región y frescura |
| `capture_counter_before()` / `capture_counter_after()` | `verification_service.record_observation` | sellado con `fetched_at` (M47) |
| `record_operation_observation()` | `record_from_profile` | rechaza lo no elegible |
| `compare_counter_observations()` | `verification.LikeVerificationEngine.compare` | uid+región+orden |
| `classify_operation_result()` | **`operation_verification.classify_operation_result` (NUEVO)** | 4 categorías + `confirmado` |

`classify_operation_result()` es la única pieza nueva: compone el motor (no
duplica reglas) y expone `sin_cambio`, `cambio_observado`, `inconcluso`, `error`
y `confirmado`, con `causal=False` para todo lo que no cumple el contrato.

---

## 6. Fase 6 — Entregable y pruebas

| Suite | Resultado |
|---|---|
| `tests/test_m48_like_button_trace.py` | **14 passed** |
| `tests/test_m44_native_provider.py` + `test_m45_conformance.py` | passed (con `independent_reads=True` explícito en el sandbox) |
| Suite completa | **1159 passed** (M47 dejó 1145; **+14**) |
| `scripts/bandit_gate.py` | **0 medio/alto** (29 bajos) |
| `scripts/smoke.sh` | **SMOKE OK** |
| Invariantes | `dry_run=True`, `provider=simulated`, `performs_real_side_effects=False` |

### Hashes SHA-256 (archivos de M48)

```
f7cbe24149ca345b2a7e4ff3691852b6b72feac770362474cf42ae6d63212cc9  backend/app/operation_verification.py
ed3f2c544b17fd26a64ca7cbc1c68f95b07c2c40634b5c488e3e1bea49e368c3  backend/app/providers/native.py
08334551e4143e3bd32d22ca7dff8719d92a32709a691c6aaf89854067744b18  backend/tests/test_m48_like_button_trace.py
1277c4297a846bf6c148a0588e0df66857d46d6ad715fa0c7b383c01e3a5c966  backend/tests/test_m45_conformance.py
```

---

## 7. Hipótesis abiertas y siguiente experimento

**Abiertas:**
- ¿El servidor devuelve un contador **incrementado** tras `LikeProfile`, o un
  acuse que no implica cambio? No observable sin dispositivo/cuenta propia.
- ¿`GetPlayerPersonalShow` de un host **distinto** al de envío daría un contador
  independiente? Es la única vía legítima hacia la confirmación real; requiere
  una fuente autorizada.

**Siguiente experimento (M49), mayor valor:**
1. Exigir, en fuentes que declaren datos reales, que el perfil reporte
   `accountId` **presente**; si falta, clasificar como `inconcluso`
   (no confirmable) — cierra la hipótesis dejada en M47.
2. Formalizar la **independencia estructural** como contrato: el host de lectura
   de contador debe ser **distinto** del host de envío; probarlo con el sandbox
   de conformance (dos servicios separados) y una prueba negativa (mismo host →
   `no_independiente`).

**Riesgos y límites vigentes:** sin dispositivo ni fuente autorizada no hay
confirmación real posible; toda confirmación depende de una fuente de lectura
independiente que aún no existe. El envío real permanece **deshabilitado**.
