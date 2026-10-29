# Misión 38 — EMON AXC VALIDATION

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence` (sin cambios)
**Fecha (UTC):** 2026-10-28 · consultas entre 23:40Z y 00:05Z
**Entregable único de la misión.**

> **Veredicto (adelanto):** EMON AXC pasa de `CANDIDATO PARA PRUEBA AUTORIZADA`
> a **`INVESTIGAR MÁS`**. La razón es concluyente y **desfavorable para LATAM**:
> el proveedor **publica su lista de regiones soportadas y NO incluye BR, US, NA
> ni SAC/LATAM**. Se resuelven términos y permisos (existen), pero la
> **compatibilidad regional queda descartada**, que era condición obligatoria
> para la prueba autorizada. **No se envía ningún like.**

---

## 0. Fase 1 — Protección del estado actual

**Estado de Git al inicio:** rama `feature/galaxy-profile-intelligence`, HEAD
`07105b0`. `git status` mostraba **18 archivos modificados y 22 sin trackear**,
todos **preexistentes** y ajenos a esta misión.

**Los cuatro archivos preexistentes de `app/providers/`** (no revertidos, no
sobrescritos, no reformateados, no reorganizados):

| Archivo | Cambio preexistente (de una misión anterior) |
|---|---|
| `providers/base.py` | Añade `StatusQueryResult`, campos `provider_request_id`/`reported_likes` y `query_status()` fail-closed |
| `providers/__init__.py` | Exporta `StatusQueryResult` |
| `providers/simulated.py` | Registra operaciones y responde `query_status` |
| `providers/template.py` | Surfacea request id y *claim* del proveedor |

**Verificación de no-interferencia** — hashes SHA-256 idénticos antes y después:

```
__init__.py  9b237fab…   OK
base.py      5e5c8873…   OK
simulated.py 6bdf4aa5…   OK
template.py  167346a3…   OK
```

Los mtime (2026-10-28 19:03–19:04 UTC) confirman que son **anteriores** a esta
sesión. **No se tocó ninguno.** La rama y la versión estable se conservan.

---

## 1. Evidencias y fecha de consulta

| Recurso | URL | HTTP | Fecha (UTC) |
|---|---|---|---|
| Panel API | `https://api.freefirelike.com/` | 200 | 2026-10-28 |
| Referencia API | `https://api.freefirelike.com/docs` | 200 | 2026-10-28 |
| Novedades | `https://api.freefirelike.com/whats-new` | 200 | 2026-10-28 |
| Admin login | `https://api.freefirelike.com/admin/login` | 200 | 2026-10-28 |
| **Sitio principal** | `https://freefirelike.com/` | 200 | 2026-10-28 |
| **Términos** | `https://freefirelike.com/terms` | 200 | 2026-10-28 |
| **Privacidad** | `https://freefirelike.com/privacy-policy` | 200 | 2026-10-28 |
| Contacto | `https://freefirelike.com/contact` | 200 | 2026-10-28 |
| Página API | `https://freefirelike.com/free-fire-likes-api` | 200 | 2026-10-28 |
| **Compra de claves** | `https://buykey.freefirelike.com/` | 200 | 2026-10-28 |

**Sondas de lectura no destructivas** (sin clave real, sin consumir saldo):

| Sonda | Resultado |
|---|---|
| `GET /details` sin key | **422** `{"detail":"key query parameter is required"}` |
| `GET /like` sin key | **422** `{"detail":"key and uid query parameters are required"}` |
| `GET /like?key=INVALID_TEST&uid=0&like=100` | **200** `{"status":2,"message":"Invalid Key","LikesGivenByAPI":0,"sent":0,"used_backup":false}` |
| `GET /like?key=INVALID_TEST&uid=0&region=BR&like=100` | **200** idéntico → **`region` se ignora** |

**Nota metodológica:** la ausencia de un parámetro `region` **no** se interpretó
como compatibilidad LATAM (regla explícita de la misión). Al contrario: la lista
publicada de regiones la **excluye**.

---

## 2. Términos y permisos

**Confirmado — el proveedor SÍ tiene términos y privacidad** (en el dominio
principal, no en el subdominio del API):

- **Términos de servicio** (`/terms`, 2026): servicio de likes usando **solo el
  UID público**; paquetes de 1.000 a 24.000 likes; entrega en lotes diarios
  seguros (100, 200 o 1500/día según paquete); reembolso si no se puede entregar
  por UID inválido (contacto en 24 h); servicio «as is».
- **Privacidad** (`/privacy-policy`, 2026): **«We never ask for your password,
  OTP, or login details»**; el UID se usa solo para entregar; no venden ni
  comparten datos; usan Google Analytics y cookies de anuncios.

**Pendiente / no confirmado:**

- **No hay una cláusula explícita de permiso de integración para una web de
  terceros.** Los términos describen el servicio al usuario final, no un
  contrato de reventa. La página `/free-fire-likes-api` menciona un **programa
  de *reseller*** (clave vía WhatsApp/Telégram), pero **sin términos de
  reseller** publicados.
- **No hay entidad legal, empresa, dirección ni correo.** Contacto = WhatsApp
  `+880…` y Telegram `@axcdevs` (el sitio declara 500+ resellers y «1.2M+ UIDs»,
  cifra **no verificada**).
- **`api.freefirelike.com` no publica términos ni privacidad** (sus `/terms`,
  `/privacy`, etc. → **404**); solo el dominio principal los tiene.

---

## 3. Compatibilidad regional — **BLOQUEO CONFIRMADO**

El proveedor publica su lista de regiones soportadas en **tres lugares
independientes** (pie de página, sección «Supported Regions & Servers» y selector
del formulario de pedido):

> **Supported Regions: BD, Nepal, SG, MENA, PK, TH, VN, TW, ID, EU & CIS.**

| Región pedida por LIKES999 | ¿Soportada por EMON AXC? |
|---|---|
| **BR (Brasil)** | ❌ **NO** |
| **US / NA (Norteamérica)** | ❌ **NO** |
| **SAC / LATAM (Sudamérica)** | ❌ **NO** |

Además, el endpoint `/like` **no acepta ni usa** el parámetro `region` (la sonda
con `region=BR` dio la misma respuesta que sin él). Es decir: **no hay forma de
declarar la región**, y la cobertura publicada **no incluye LATAM**.

**Conclusión:** la compatibilidad regional con BR/US/NA/SAC está
**descartada por evidencia publicada del propio proveedor**. Esto es condición
eliminatoria para la prueba autorizada.

---

## 4. Costos, cuotas y límites conocidos

De `buykey.freefirelike.com` (panel de compra de claves):

| Concepto | Valor documentado |
|---|---|
| Unidad de medida | **1 limit = 100 likes** |
| Rango de compra | mínimo **25 limit** (2.500 likes); máximo **200.000 limit** (20.000.000 likes) |
| Paquetes populares | 1.000 / 3.000 / 5.000 / 10.000 / 20.000 / 30.000 / 50.000 / 100.000 likes |
| Precio | **en BDT** (taka bangladesí); importe exacto **no renderizado** sin JS |
| Métodos de pago | **Binance, bKash, Nagad** |
| Límite diario | **~220 likes/día** (FAQ: «সাধারণত ২২০ টা লাইক»); premium «1500+» |
| Cuota gratuita | **No existe** (compra de clave) |
| Reembolso | Solo por UID inválido, en 24 h (Términos §4) |

---

## 5. Resultado de las pruebas técnicas (Fase 4)

**Auditoría de la interfaz y las capacidades fail-closed:** completas.

| Caso pedido por la misión | ¿Cubierto? | Prueba existente |
|---|---|---|
| Éxito / rechazo / estado desconocido | ✅ | `test_template_2xx_is_accepted_not_confirmed`, `test_status_query_for_unknown_id_is_honest` |
| Idempotencia / duplicados | ✅ | `test_safe_retry_requires_idempotency`, `test_dispatch_result_carries_request_id…` |
| Timeout sin reintentar incierto | ✅ (a nivel gateway) | `test_timeout_is_uncertain`, `test_uncertain_result_is_never_retried_automatically` |
| Auth / límites / malformadas | ✅ | `test_template_401_is_error`, `test_template_429_is_rejected`, `test_m32…respuesta_malformada` |
| Validación de UID y región | ✅ | `test_scenario_01_invalid_uid`, `test_scenario_02b_unsupported_region_code_is_rejected` |
| Ausencia de secretos | ✅ | `test_template_api_key_never_appears_in_raw_response` |
| Bloqueo de operaciones reales | ✅ | `test_real_dispatch_is_refused_when_provider_unauthorized`, `test_dry_run_bypasses_gate…` |

**HUECO REAL ENCONTRADO (nuevo, M38):** `TemplateLikeProvider.request_likes`
**no captura errores de transporte** (`httpx.TimeoutException`, `ConnectError`).
Cuando el transporte falla durante un dispatch real, la excepción **se propaga
sin clasificar** en lugar de devolver un `DispatchResult` con error `INCIERTO`.
Consecuencia: el gateway nunca lo marca como incierto y, sin manejador global, el
endpoint `/api/requests` podría devolver **HTTP 500** dejando el resultado en
duda — justo lo que la política prohíbe (un resultado incierto debe registrarse
como incierto, nunca reintentarse ni confundirse con fallo limpio).

**Pruebas añadidas** (`tests/test_m38_transport_failures.py`, archivo **nuevo**;
no se tocaron los preexistentes): dos pruebas `xfail(strict=True)` que **fijan
este comportamiento esperado** y quedarán verdes al corregir `template.py`. No
duplican cobertura: no había ninguna prueba de fallo de transporte en dispatch.

**Resultado de la suite:**

```
976 passed, 2 xfailed, 1 warning
```

---

## 6. Afirmaciones del proveedor vs. hechos verificados

| Afirmación del proveedor | Estado |
|---|---|
| «We never ask for your password, OTP, or login details» | ✅ **Verificado** (términos + privacidad) |
| «Likes delivered using only your public UID» | ⚠️ Documentado, **no probado** (no se enviaron likes) |
| «500+ resellers, 1.2M+ UIDs served, 50M+ likes delivered» | ❌ **No verificado** (marketing) |
| «Instant delivery, safe daily batches» | ⚠️ Documentado, **no probado** |
| Soporta LATAM/BR | ❌ **Refutado** por su propia lista de regiones |
| Tiene términos/privacidad | ✅ **Verificado** (dominio principal) |
| Tiene términos para integradores/resellers | ❌ **No publicado** |
| El parámetro `region` funciona | ❌ **Refutado** (se ignora) |
| HTTP 200 / `success` prueba entrega | ❌ **Falso** (regla del proyecto) |

---

## 7. Decisión final

> ### EMON AXC → **INVESTIGAR MÁS** (retirado de «candidato para prueba autorizada»)

**Motivo:** la condición obligatoria de **compatibilidad regional con
BR/US/NA/SAC no se cumple** y está **confirmada como no soportada** por la
documentación del propio proveedor. Sin cobertura LATAM, una prueba autorizada no
aportaría valor al proyecto.

**Matices honestos:**

- Sus **términos y privacidad existen** y son favorables en lo esencial (solo UID,
  nunca contraseña).
- **Falta** permiso explícito de integración para una web de terceros y términos
  de reseller.
- **Idempotencia** y modelo de paquetes técnicamente sólidos.
- **Coste** en BDT (billeteras de Bangladesh), no publicado en cifras exactas.

**Requisitos concretos para reconsiderar (M39+):** que el proveedor **publique o
confirme por escrito soporte para las regiones BR / US / NA / SAC**, y que emita
**términos de integración de terceros**. Hasta entonces, permanece en
INVESTIGAR MÁS.

---

## 8. Plan técnico para la siguiente misión (M39)

1. **Corregir el hueco de transporte** en `TemplateLikeProvider.request_likes`:
   envolver la llamada HTTP y mapear `httpx.TimeoutException`/`ConnectError` a
   `DispatchResult` con `error_code="timeout"`/`"conexion_interrumpida"`
   (clase `INCIERTO`). Esto pondrá verdes las dos pruebas `xfail` añadidas.
   *(Requiere autorización para editar `template.py`, hoy preexistente ajeno.)*
2. **Reevaluar candidatos con cobertura LATAM**: retomar THORYXFF (tiene
   antes/después pero sin BR) y buscar proveedores que **declaren BR/US/NA/SAC**.
3. **Mantener** `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated`.
4. **No** solicitar claves, **no** comprar, **no** enviar likes.

---

## 9. Restricciones respetadas

- `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
  `profile_source=offline-sample` — **intactos**.
- **Sin** compras, pedidos, cupones ni consumo de saldo.
- **Sin** envío de likes; **sin** claves reales (sondas con `INVALID_TEST`/`uid=0`).
- **Sin** archivos de cuentas invitadas, contraseñas, cookies ni tokens.
- **Sin** ingeniería inversa ni elusión de controles.
- **Sin** secretos en frontend, repositorio, logs ni documentación.
- **Sin** modificar los cuatro archivos preexistentes de `providers/` (hashes OK).
- **Sin** cambios en `main`; **sin** commit, push, merge ni deploy.

---

## 10. Confirmación de invariantes y archivos

**Archivos producidos en M38:**

| Archivo | Tipo | SHA-256 |
|---|---|---|
| `docs/MISSION38_EMON_AXC_VALIDATION.md` | nuevo (entregable) | `09ea5666…` |
| `backend/tests/test_m38_transport_failures.py` | nuevo (pruebas) | `5ef6a6d1…` |

**Archivos preexistentes modificados por esta misión:** **ninguno** (los cuatro
de `providers/` conservan su hash).

```
dry_run                = True
active_provider        = simulated
profile_source         = offline-sample
suite de pruebas       = 976 passed, 2 xfailed, 1 warning
```
