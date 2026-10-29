# Misión 40 — REAL PROFILE LOOKUP: IMPLEMENTACIÓN, PRUEBAS Y ENTREGA

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence` (HEAD `07105b0`, sin cambios)
**Fecha (UTC):** 2026-10-28
**Entregable único de la misión.**

> **Resultado:** la consulta real de perfiles **ya existía** en la arquitectura
> (`HttpProfileSource`); en esta misión se **corrigió un fallo real** (un cuerpo
> de error del proveedor con HTTP 200 se presentaba como perfil), se añadieron
> **29 pruebas** nuevas y se ejecutó una **sonda real** contra el endpoint
> documentado (HTTP 401 → `autenticacion`, 473 ms). Suite completa: **1011
> passed**. **No se enviaron likes ni se compró nada.**

---

## 1. Punto de recuperación y protección

**Estado inicial:** rama `feature/galaxy-profile-intelligence`, HEAD `07105b0`;
19 archivos modificados y 23 sin trackear, **todos preexistentes y ajenos**.

**Punto de recuperación creado** (práctica no invasiva, siguiendo el patrón de
`backend/scripts/backup_db.py` — respaldo a ruta **nueva**, nunca sobrescribe):

```
/tmp/likes999_recovery/m40_worktree_20261028T234731Z.tgz   (backend/ + docs/, sin .venv/.git)
```

**Baseline de hashes** de los archivos que esta misión **no** debía tocar:
`galaxy.py`, `player_profile.py`, `config.py` (y `profile_source.py` como
referencia). Verificación final: los tres primeros **OK**; solo
`profile_source.py` cambió (área autorizada de esta misión).

**No** se restauró ninguna versión antigua, **no** se sobrescribió trabajo del
usuario, **no** se alteró el flujo de envío.

---

## 2. Implementación de la consulta real de perfiles

### 2.1 Qué ya existía (no duplicado)

La arquitectura ya estaba integrada; **no** se crearon módulos duplicados:

- **`app/profile_source.py` → `HttpProfileSource`**: fuente HTTP de solo lectura.
  Emite **únicamente `GET {base}/info?uid=&region=`**, nunca otro verbo.
- **`app/profile_source.py` → `parse_documented_profile`**: normaliza el esquema
  documentado (`basicInfo`/`profileInfo`/`clanBasicInfo`/`petInfo`/`socialInfo`).
- **`app/galaxy.py` → `build_source`**: selecciona la fuente desde
  configuración (`LIKES999_PROFILE_SOURCE=remote-http`).
- **`app/main.py` → `POST /api/public/profile`** (sin credenciales) y
  **`POST /api/profile`** (con clave).
- Validación de UID/región (`app/validation.py`), timeout, clasificación de
  errores HTTP y redacción de secretos.

### 2.2 Corrección real añadida en esta misión

**Fallo encontrado (reproducido):** un proveedor que responde **HTTP 200 con un
cuerpo de error** — p. ej. `{"success": false, "error": "Authentication
Required", "code": "AUTH_001"}` — era parseado como un **perfil vacío**
(`status=parcial`), es decir, se presentaba un **perfil ficticio** como real.
Esto viola directamente el requisito «ningún resultado ficticio presentado como
perfil real».

**Corrección:** nuevo helper `_provider_error_envelope(payload)` en
`app/profile_source.py`, invocado al inicio de `parse_documented_profile`. Si el
cuerpo es un **sobre de error** (sin sección de jugador), devuelve un `ProfileFetch`
con `status=ERROR` y un `error_code` preciso:

| Cuerpo del proveedor (200) | `error_code` resultante |
|---|---|
| `code` con `AUTH`/`401`/`403` | `autenticacion` |
| `code` con `429`/`LIMIT`/`RATE` | `limite_alcanzado` |
| `code` con `NOT_FOUND`/`404` | `no_encontrado` |
| cualquier otro error | `fuente_error` |
| perfil real (`basicInfo`/`accountId`/`nickname`) | *(se parsea normal)* |

La corrección vive en el **parser compartido**, así que beneficia a todas las
fuentes, y es **conservadora**: solo actúa cuando hay evidencia de error
(`success:false` o `error`) y **no** hay sección de jugador.

### 2.3 Endpoint y documentación utilizados

| Dato | Valor |
|---|---|
| Proveedor | **Free Fire Community API (Free Fire API Hub)** — no oficial |
| Base URL | `https://developers.freefirecommunity.com/api/v1` |
| Endpoint | `GET /info?uid=…&region=…` |
| URL completa | `https://developers.freefirecommunity.com/api/v1/info` |
| Autenticación | header `x-api-key` (o `key` en query) |
| Enlaces | <https://developers.freefirecommunity.com> · <https://developers.freefirecommunity.com/docs/authentication> · <https://developers.freefirecommunity.com/en/pricing> |

Fuente interna del proyecto: `docs/MISSION28_REAL_PROFILE_SOURCE.md`.

---

## 3. Regiones que se pudieron confirmar

- **Códigos documentados por el proveedor para `/info`:** `sg`, `ind`, `br`
  (declarados en `HttpProfileSource.documented_regions`).
- **No se rechaza ninguna región localmente:** el proveedor ha respondido a una
  consulta `br` con un perfil cuya región propia era `US`, así que la región
  **pedida** y la **devuelta** se registran por separado y solo la segunda es
  autoritativa.
- **Regiones del proyecto (allowlist):** `BR`, `US`, `NA`, `SAC` — presentes en
  `settings.allowed_regions`; la interfaz las muestra como `confirmada`,
  `declarada`, `ambigua` o `desconocida` sin inventar.
- **Sin confirmar sin credenciales:** la cobertura real de LATAM en `/info` no
  pudo verificarse porque el endpoint exige clave (ver §6).

---

## 4. Pruebas ejecutadas

### 4.1 Pruebas nuevas — `backend/tests/test_m40_real_profile_lookup.py` (29)

| Grupo | Qué cubre | Nº |
|---|---|---|
| `TestErrorEnvelopeWith200` | **la corrección**: auth/not-found/límite/desconocido/real, y extremo a extremo | 6 |
| `TestValidation` | UID inválidos (`""`, `abc`, espacios, full-width, `<script>`, `0x1f`), UID válido, región inválida | 8 |
| `TestDocumentedOutcomes` | esquema documentado de éxito, 404/401/403/429 → códigos distintos | 5 |
| `TestTransportFailures` | timeout, desconexión, HTTP inesperado (418), JSON malformado | 4 |
| `TestNoSecretInLogs` | la clave **no** aparece en logs ni en la respuesta | 2 |
| `TestSeparationFromDispatch` | la consulta de perfil **no** crea `LikeRequest`; la fuente no tiene verbo de envío | 2 |
| `TestInvariants` | `dry_run=True`, `active_provider=simulated`; dispatch real sigue rechazado | 2 |

Todas usan **transporte HTTP simulado** (`httpx.MockTransport`) sobre la **app
real** y el **parser real**; **ninguna** hace red real.

### 4.2 Resultados

```
tests/test_m40_real_profile_lookup.py    29 passed
tests/test_profile_source.py + test_m32 + test_public_profile   156 passed
SUITE COMPLETA                          1011 passed, 1 warning  (120 s)
```

(982 antes + 29 nuevas = 1011.)

### 4.3 Sonda de integración real (endpoint documentado)

Ejecutada con `HttpProfileSource` real y una clave **claramente falsa**
(`LIKES999-probe-no-real-key`), solo para ejercitar la ruta real de
autenticación:

```
status      : error
error_code  : autenticacion
http_status : 401
latency_ms  : 473
detail      : El servicio rechazo la credencial de consulta (HTTP 401)…
profile     : None
```

Además, sonda directa `curl` (sin credenciales):

```
GET https://developers.freefirecommunity.com/api/v1/info?uid=10000001&region=br
HTTP 401  {"success":false,"error":"Authentication Required","code":"AUTH_001", …}
```

**Interpretación honesta:** el **cliente real funciona de extremo a extremo**
(DNS, TLS, ruta, header, mapeo de estado). El `401` es **autenticación**, no un
perfil: la misión no debía inventar una clave, y no lo hizo. **No se declara
ningún perfil real obtenido**, porque sin credencial no se obtuvo ninguno.

---

## 5. Archivos modificados y verificación de cambios ajenos

| Archivo | Cambio | SHA-256 |
|---|---|---|
| `backend/app/profile_source.py` | `_provider_error_envelope` + uso en el parser | `9e2d2157…` |
| `backend/tests/test_m40_real_profile_lookup.py` | **nuevo** (29 pruebas) | `03881a2c…` |
| `docs/MISSION40_REAL_PROFILE_LOOKUP.md` | **nuevo** (entregable) | *(se calcula por separado; un archivo no puede contener su propio hash)* |

**Verificación de cambios ajenos (hash-check):**

```
galaxy.py          OK
player_profile.py  OK
config.py          OK
profile_source.py  FAILED   ← única edición de esta misión (autorizada)
```

---

## 6. Requisitos externos pendientes (y por qué bloquean)

**Bloqueo único y preciso:** la consulta **real** de un perfil exige una
**`x-api-key` del Free Fire Community API** (plan gratuito sujeto a aprobación
manual). Sin ella el endpoint responde **HTTP 401 `AUTH_001`** y no devuelve
ningún perfil.

- **Por qué bloquea:** no es un problema de código (el cliente ya funciona), sino
  de **credencial**. La misión prohíbe inventar, buscar o reutilizar claves
  ajenas, por lo que **no** se ejecutó una consulta real de perfil.
- **Qué se necesita exactamente:** una clave del *Free Plan* (o superior),
  obtenida registrándose en <https://developers.freefirecommunity.com/en/login>
  y solicitando el plan gratuito (aprobación manual).
- **Cómo se activaría (sin tocar código):**

  ```bash
  LIKES999_PROFILE_SOURCE=remote-http
  LIKES999_PROFILE_API_BASE_URL=https://developers.freefirecommunity.com/api/v1
  LIKES999_PROFILE_API_KEY=<clave del Free Plan>
  ```

  El motor de **envío de likes permanece intacto** (`simulated` + `dry_run`).

---

## 7. Confirmación de invariantes y de la no-ejecución de acciones prohibidas

```
LIKES999_DRY_RUN=true          →  dry_run = True
LIKES999_PROVIDER=simulated    →  active_provider = simulated
profile_source=offline-sample  →  profile_source = offline-sample
```

**Confirmación expresa:** en esta misión **no se enviaron likes**, **no se
compraron planes ni créditos**, **no se generaron pedidos**, **no se usaron
cuentas ajenas**, **no se inventaron ni solicitaron claves**, **no se realizaron
operaciones de Git** (commit/push/merge) **ni despliegues**, y **no se alteró el
proveedor de envío ni sus protecciones**.

---

## 8. Estado de Git y errores que permanecen

**Estado de Git (sin cambios de esta misión en el historial):**

- Rama `feature/galaxy-profile-intelligence`, HEAD `07105b0`, **sin commits nuevos**.
- Modificados por esta misión: `backend/app/profile_source.py`.
- Nuevos por esta misión: `backend/tests/test_m40_real_profile_lookup.py`,
  `docs/MISSION40_REAL_PROFILE_LOOKUP.md`.
- El resto de modificados/`??` siguen siendo **preexistentes y ajenos**.

**Errores/limitaciones que permanecen:**

1. **No hay clave del proveedor de perfiles** → no se pudo verificar un perfil
   real (bloqueo documentado en §6).
2. **Cobertura LATAM de `/info` sin confirmar** sin credencial.
3. **Aviso no bloqueante** de la suite: `StarletteDeprecationWarning` (uso de
   `httpx` con `starlette.testclient`); 1 warning, 0 fallos.
4. El motor de **envío de likes sigue sin proveedor compatible** (hallazgo de
   M39); esto **no** afecta a la consulta de perfiles, que es independiente.

**Criterio de finalización:** cumplido. La implementación y las pruebas están
realizadas y ejecutadas; el bloqueo externo (clave) está documentado con
precisión; **no se presentó ninguna simulación como éxito real**.
