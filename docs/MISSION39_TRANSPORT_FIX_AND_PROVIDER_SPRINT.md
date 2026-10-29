# Misión 39 — TRANSPORT FIX & PROVIDER DISCOVERY SPRINT

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence` (HEAD `07105b0`, sin cambios)
**Fecha (UTC):** 2026-10-29
**Entregable único de la misión.**

> **Resultado en dos líneas:** (A) el fallo de transporte está **corregido y
> probado** — 6 pruebas verdes, suite completa **982 passed**; (B) la búsqueda de
> proveedores LATAM encontró **un candidato con cobertura declarada BR/SAC/US/NA
> pero dependiente de cuentas invitadas** (descartado) y **ninguno** con API de
> likes por clave que cubra LATAM. **No se enviaron likes, no se compró nada.**

---

## 1. Causa raíz y corrección del fallo de transporte

### 1.1 Causa raíz

`TemplateLikeProvider.request_likes` llamaba a `self._dispatch_http(...)` **sin
protección**. Cuando el transporte fallaba (`httpx.TimeoutException`,
`ConnectError`), la excepción **se propagaba sin clasificar**:

- el gateway nunca la veía como `INCIERTO`;
- `submit_request` no la capturaba (solo captura `ProviderError`);
- sin manejador global en `main.py`, el endpoint podía devolver **HTTP 500**
  dejando el resultado de la operación **en duda**.

Reproducido con un cliente falso que lanza `httpx.TimeoutException` (M38) y
confirmado de nuevo en esta misión.

### 1.2 Corrección (mínima y focalizada)

Dos cambios en `backend/app/providers/template.py`, sin tocar contratos públicos:

1. **`classify_transport_error(exc)`** — mapea el fallo a un código de error
   caminando el MRO por **nombre de clase** (no importa `httpx`, no fija versión):

   | Excepción (por nombre) | Código | Clase del gateway |
   |---|---|---|
   | `TimeoutException`, `ConnectTimeout`, `ReadTimeout`, `WriteTimeout`, `PoolTimeout` | `timeout` | **INCIERTO** |
   | `ConnectError`, `ReadError`, `WriteError`, `RemoteProtocolError`, `TransportError` | `conexion_interrumpida` | **INCIERTO** |
   | cualquier otra | `conexion_interrumpida` | **INCIERTO** (fail-safe) |

2. **Envoltura del dispatch**: la llamada HTTP se envuelve; un fallo de
   transporte devuelve un `DispatchResult(outcome=ERROR, error_code=timeout|conexion_interrumpida,
   http_status=None)` — **nunca** un éxito, **nunca** un rechazo confirmado,
   **sin** `reported_likes` ni `provider_request_id` (no se inventa una entrega),
   y con la auditoría sin la clave.

3. **Envoltura de la lectura** (`read_counter`): un fallo de transporte en una
   lectura se convierte en `ProviderError` clasificado (no un 500). Un `ProviderError`
   legítimo (p. ej. `respuesta_no_interpretable`) **se re-lanza sin reetiquetar**.

**Por qué `ERROR` y no `RECHAZADO`:** `RECHAZADO` implica que el proveedor
rechazó y nada ocurrió; aquí **no se puede demostrar** que la operación no llegó,
así que el resultado es incierto. La política exige no convertirlo en éxito ni en
rechazo confirmado.

**Sin reintentos automáticos:** el código no reintenta nada. Además el gateway ya
clasifica `timeout`/`conexion_interrumpida` como `INCIERTO` y `check_retry`
**rechaza** reintentar un incierto.

**Contratos públicos intactos:** `DispatchResult`, `ProviderError`,
`LikeProvider`, `ProviderOutcome` sin cambios; `classify_transport_error` es una
adición nueva.

---

## 2. Resultado de las pruebas

**Archivo:** `backend/tests/test_m38_transport_failures.py` — se **retiraron los
`xfail`** (ambas pruebas pasan de verdad) y se añadieron 4 pruebas de regresión.
Todas usan **mocks** (cliente HTTP falso); **ninguna** hace red real.

| Prueba | Qué fija |
|---|---|
| `test_dispatch_transport_timeout_is_uncertain_not_success` | timeout → `ERROR`/`timeout`, `http_status=None`, gateway = `INCIERTO` |
| `test_dispatch_transport_connect_error_is_uncertain_not_success` | conexión caída → `ERROR`/`conexion_interrumpida`, `INCIERTO` |
| `test_dispatch_transport_error_never_claims_likes` | sin `reported_likes`, sin `provider_request_id` |
| `test_dispatch_transport_error_keeps_secrets_out_of_the_audit` | la clave **no** aparece en `raw_response` |
| `test_read_counter_transport_error_raises_a_classified_provider_error` | lectura fallida → `ProviderError` clasificado (`timeout`) |
| `test_dispatch_malformed_json_is_not_a_confirmed_success` | 2xx con cuerpo no-JSON → aceptado **sin** claim |

**Ejecución:**

```
tests/test_m38_transport_failures.py   ......   6 passed
suite completa                         982 passed, 1 warning (109 s)
```

(976 antes + 6 nuevas = 982; los `xfail` dejaron de serlo.)

---

## 3. Proveedores nuevos evaluados y evidencia regional

Búsqueda por **API de GitHub** (Tavily agotado —432—; Brave —429—; DDG/Mojeek
bloqueados). Se inspeccionaron **12+ repositorios**; se descartaron los que no
tienen endpoint de likes por clave. Resumen de los relevantes:

| Candidato | Cobertura LATAM declarada | Endpoint likes | Auth | ¿Cuentas invitadas? | Veredicto |
|---|---|---|---|---|---|
| **freefirefwx** (`freefirefwx-beta.squareweb.app`) | ✅ **`br, sac, us, na, latam`** (declarado) | ❌ **No hay endpoint de likes** | guest `uid`+`password` / JWT | ✅ **SÍ** (uid+password) | **DESCARTAR** (prohibido + sin likes) |
| **astafofo/free-api-like-freefire** (y forks `greatthug`, `Black4445e`) | ✅ **BR, US, SAC, NA** documentado | ✅ `GET /like` | **guest accounts** (`br_config.json` con uid+password) | ✅ **SÍ** | **DESCARTAR** (prohibido) |
| **mohitsindhu1/like-api** | ✅ menciona BR/US | ✅ | **JWT de guests** | ✅ **SÍ** (además con archivos de credenciales commiteados) | **DESCARTAR** (prohibido) |
| **refatbd/FreeFireInfoSite** | BR/VN investigados | ✅ (cuentas) | guest OAuth + `accounts.txt` | ✅ **SÍ** | **DESCARTAR** (prohibido) |
| **90xExe/FREE-FIRE-FREE-LIKE-API** | ✅ **IND, BR, SG, RU, ID, TW, US, VN, TH, ME, PK, CIS, BD** | ⚠️ solo **bot de Telegram** (sin HTTP) | "no login" | ❌ | **INVESTIGAR MÁS** (sin API propia) |
| **ashqking/Free-Fire-API** | docs por país (BR, MX) | ❌ | — | — | Es el **FFC** ya conocido (`developers.freefirecommunity.com`), sin likes |
| **zerox-store** | MXN/COP/ARS/BRL (precios) | ❌ | — | — | Tienda de diamantes, no API de likes |

### 3.1 El hallazgo más relevante: `freefirefwx`

Es el **único servicio con cobertura regional declarada para BR/SAC/US/NA/LATAM**:

> «Padrão do repositório (`covers_regions`): `br`, `sac`, `us`, `na`, `latam`.»

**Pero** (a) **no expone endpoint de envío de likes** (solo perfil, ban, clan,
craftland, wishlist, nickname…), y (b) su autenticación es por **cuenta invitada**
(`/api/login?uid=<guest_uid>&password=<guest_password>`), exactamente lo que el
proyecto **prohíbe**. **Descartado.**

### 3.2 Patrón detectado (conclusión de la búsqueda)

**Todos** los proyectos con cobertura LATAM real y envío de likes funcionan con
**granjas de cuentas invitadas** (uid+contraseña o JWT). Ninguno ofrece una API
de likes **por clave y UID** que cubra BR/US/NA/SAC. Esto confirma, con más
evidencia, el bloqueo estructural ya visto en M34–M38: **el ecosistema de likes
de Free Fire es de cuentas invitadas, no de API por clave.**

**No se aceptó la ausencia del parámetro `region` como prueba de compatibilidad**
en ningún caso; solo se contó la cobertura **declarada explícitamente**.

---

## 4. Costes y condiciones pendientes

| Proveedor | Coste | Condición bloqueante |
|---|---|---|
| freefirefwx | No publicado | Requiere cuentas invitadas; sin endpoint de likes |
| astafofo y forks | No publicado (autohospedado) | Requiere cuentas invitadas con uid+password |
| mohitsindhu1 | No publicado (autohospedado) | Requiere JWT de guests |
| 90xExe | Gratis (bot Telegram) | Sin API HTTP; contacto por Telegram/Discord |
| EMON AXC (M38) | BDT, billeteras de Bangladesh | **Sin regiones BR/US/NA/SAC** |

**Pendiente y no resuelto:** no existe hoy un proveedor de likes por clave con
cobertura LATAM verificable.

---

## 5. Procedimiento propuesto para una primera prueba controlada

Pensado para **cuentas propias** del usuario, cuando exista un proveedor
regionalmente compatible y con condiciones claras. **No ejecutado en esta misión.**

**Precondiciones (todas obligatorias):**

1. Proveedor que **declare** soporte para la región del UID propio (BR/US/NA/SAC).
2. Términos de uso que permitan integración de terceros; contacto verificable.
3. Autorización **específica y escrita** del operador para esa prueba concreta.
4. Clave del proveedor **solo** en el `.env` del backend (nunca en repo/chat/APK).

**Procedimiento (una sola operación):**

1. UID **propio** del usuario (nunca ajeno) y región declarada por el usuario.
2. Lectura **antes**: `GET` del contador (si el proveedor lo ofrece).
3. **Una** solicitud de dispatch con la clave, en `dry_run=false` **solo** para
   esta prueba, con `authorized=true` y `authorization_reference` a la
   autorización escrita.
4. Lectura **después**; registrar `likes_before`, `likes_after`, delta.
5. Clasificar con la taxonomía existente:
   - `CONFIRMADO` solo si hay verificación **independiente** (`INDEPENDENT_VERIFICATION`);
   - `NO_CONFIRMADO` si solo lo dice el proveedor;
   - `FALLIDO`/`INCIERTO` si falla o el resultado es dudoso (**sin** reintento).
6. Registrar proveedor, versión, endpoint, HTTP, latencia y respuesta **con
   secretos redactados**.
7. **Volver a `LIKES999_DRY_RUN=true`** inmediatamente después.

**Controles:** sin pruebas masivas, sin evasión de límites/CAPTCHA, sin UID
ajenos, sin credenciales de juego almacenadas, sin compras. **Una** operación.

---

## 6. Archivos modificados y verificación de cambios ajenos

**Baseline registrado antes de editar** (M39): hashes de `providers/__init__.py`,
`base.py`, `simulated.py`, `template.py`, `gateway.py`, `service.py`.

| Archivo | Cambio | SHA-256 (después) |
|---|---|---|
| `backend/app/providers/template.py` | **AUTORIZADO**: clasificador + envoltura de transporte | `8e246c79…` |
| `backend/tests/test_m38_transport_failures.py` | `xfail` retirados + 4 pruebas nuevas | `c896b3f3…` |

**Verificación de cambios ajenos (hash-check):**

```
providers/__init__.py  OK        providers/gateway.py  OK
providers/base.py      OK        service.py            OK
providers/simulated.py OK        template.py           FAILED  ← única edición autorizada
```

Los **tres** archivos preexistentes ajenos (`__init__.py`, `base.py`,
`simulated.py`) conservan su hash **intacto**. `template.py` cambió **solo** en
el área autorizada. **Sin** cambios en `main`; **sin** commit, push, merge ni
deploy.

---

## 7. Confirmación de invariantes

```
LIKES999_DRY_RUN=true          →  dry_run = True
LIKES999_PROVIDER=simulated    →  active_provider = simulated
profile_source=offline-sample  →  profile_source = offline-sample
suite de pruebas               →  982 passed, 1 warning
```

**Confirmación expresa:** en esta misión **no se enviaron likes**, **no se
compraron planes ni créditos**, **no se generaron pedidos**, **no se usaron
cuentas ajenas**, **no se solicitaron ni almacenaron credenciales de juego**, **no
se activó ningún proveedor real** y **no se realizaron operaciones de Git ni
despliegues**.

---

## 8. Recomendación técnica (siguiente paso)

1. **El fix de transporte está cerrado.** No requiere más trabajo.
2. **El bloqueo de LATAM es estructural:** los proveedores de likes con cobertura
   BR/SAC/US/NA dependen de **cuentas invitadas**, que el proyecto prohíbe. **No
   recomiendo seguir buscando APIs de likes por clave**: la evidencia de M34–M39
   apunta a que no existen en el ecosistema público.
3. **Alternativas a considerar con el usuario:**
   - (a) Usar la **consulta de perfil** (FFC, ya integrada) para mostrar el
     contador de likes real del jugador, **sin enviar** likes; y
   - (b) mantener el **motor de likes en modo simulación** de forma permanente, o
     (c) si el usuario acepta el riesgo y aporta **cuentas invitadas propias**, una
     prueba de laboratorio aislada —decisión suya, no del agente—.
4. **No** solicitar claves, **no** comprar, **no** enviar likes hasta que exista
   un proveedor compatible y una autorización específica.
