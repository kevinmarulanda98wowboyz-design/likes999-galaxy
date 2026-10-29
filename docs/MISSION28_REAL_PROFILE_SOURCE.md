# Misión 28 — Integración real de perfiles: Free Fire Community API

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence` (HEAD `07105b0`)
**Estado:** integración **preparada y verificada de extremo a extremo**, **prueba real bloqueada por falta de credencial autorizada**.
**Fecha de evidencia de red:** 2026-10-28 (marca de tiempo devuelta por el propio proveedor).

> Conclusión inequívoca al final del documento. Aquí adelanto la clasificación:
> **integración preparada pero sin credenciales.** No existe clave autorizada en
> este entorno y el "Playground" del proveedor **no entrega clave y prohíbe el uso
> en producción**. Por tanto **no se ejecutó ninguna consulta real** y **no se
> simula que haya ocurrido**.

---

## 1. Punto de partida (M27) y alcance de M28

Antes de tocar nada se releyó `docs/MISSION27_GALAXY_PROFILE_INTELLIGENCE.md` y se
verificaron los hashes de los siete archivos que M27 dejó modificados
(`player_profile.py`, `profile_source.py`, `schemas.py`, `main.py`, `galaxy_page.py`,
`test_profile_source.py`, `test_public_profile.py`). Todos coincidían: la base de
M28 es exactamente el estado de M27.

M28 se limitó a lo pedido: **conectar el sistema de perfiles con Free Fire
Community API mediante el adaptador de solo lectura ya existente (`remote-http`)**,
si la implementación y las condiciones del proveedor lo permiten. No se duplicó
ningún adaptador, no se sustituyó código funcional y no se tocó `main`.

---

## 2. Proveedor identificado y su contrato documentado

El proveedor real auditado es **Free Fire API Hub** (`developers.freefirecommunity.com`),
el mismo endpoint que M27 ya había localizado. No se asumió ningún dato: todo lo
de abajo sale de su documentación pública (`/docs`) y de sondas **no destructivas**
ejecutadas hoy.

### 2.1 Endpoint

| Campo | Valor documentado |
|---|---|
| Servidor | `https://developers.freefirecommunity.com/api/v1` |
| Endpoint | `GET /info` |
| URL completa | `https://developers.freefirecommunity.com/api/v1/info` |
| Parámetros | `region` (requerido), `uid` (requerido, 5–15 dígitos) |
| Autenticación | header `x-api-key` (recomendado) o `key` en query string |
| Regiones documentadas | `sg`, `ind`, `br` |
| Otros endpoints | `stats`, assets/imágenes, mapa de Craftland, wishlist, ban check |

El adaptador `HttpProfileSource` ya construye exactamente esa petición:
`GET {base}/info?uid=…&region=…` con la clave en `x-api-key`. La base URL debe
configurarse como `…/api/v1` para que el sufijo `/info` sea el documentado.

### 2.2 Firewall del proveedor (hallazgo nuevo y relevante)

La documentación pública describe un **firewall** con códigos propios:

| Código | HTTP | Causa |
|---|---|---|
| `FW_001` | 403 | Bloqueo genérico de firewall |
| `FW_002` | 403 | **User-Agent** que parece librería/bot (`axios`, `node-fetch`, `bot`…) |
| `FW_003` | 403 | Faltan cabeceras esperadas |
| `FW_004` | 429 | Límite de peticiones |

Consecuencia de diseño: un `403` de este proveedor **no siempre significa "sin
clave"**; puede significar "tu User-Agent está prohibido". El adaptador ya enviaba
un User-Agent de aplicación (`LIKES999/0.4 (+https://…)`), que es del tipo que el
firewall acepta; aun así, M28 lo hizo **configurable** (§4) para que un operador
pueda apuntarlo a su propio dominio sin tocar código.

### 2.3 Evidencia de sonda (sin clave, no destructiva)

```
$ curl -s -o /dev/null -w "http=%{http_code}\n" \
    "https://developers.freefirecommunity.com/api/v1/info?region=br&uid=10000001"
http=403

$ curl -s -A "LIKES999/0.4 (+https://likesgalaxy.ianai.blitz.cloud)" \
    "https://developers.freefirecommunity.com/api/v1/info?region=br&uid=10000001"
{"success":false,
 "error":"Authentication Required",
 "message":"API key is missing from request. Please include your API key in the \"x-api-key\" header or as a \"key\" query parameter.",
 "code":"AUTH_001",
 "documentation":"https://developers.freefirecommunity.com/docs/authentication",
 "timestamp":"2026-10-28T21:03:00.732Z"}
```

Lectura: el proveedor está **activo**, es **alcanzable** y **exige credencial**.
Con User-Agent conforme el rechazo es `AUTH_001` (falta la clave), no `FW_002`
(User-Agent). Es decir, la capa de firewall acepta nuestro UA y el bloqueo es
puramente de credencial. Ninguna de estas sondas envía likes ni modifica cuentas.

### 2.4 El "Playground" no es una vía válida

Página pública de precios (`/es/pricing`), texto literal del plan *Trial*:

> "API Playground access for testing with **sample responses**"
> "Sample responses · 10 test calls per day · **No API key** · **No production usage**"

Conclusión: el Playground del proveedor **no emite clave** y **prohíbe el uso en
producción**. No es una credencial autorizada para el backend, y usarlo en
producción violaría las condiciones del proveedor. Cualquier integración real
exige un **plan de pago** (Beginner/Developer/Pro) con clave propia.

### 2.5 Cobertura regional — lo que se puede afirmar y lo que no

- El proveedor documenta **solo** `sg`, `ind`, `br`. **No documenta** `US` ni `NA`.
- Sin embargo, el propio usuario observó en el Playground que una consulta con
  `region=BR` devolvió un perfil con `region: US`. Eso es **evidencia de que la
  región devuelta y la solicitada son hechos distintos**, no de que "BR = US".
- Decisión de diseño (ya vigente desde M27 y reafirmada aquí): el adaptador
  **no impone** ninguna lista de regiones. Solo registra las documentadas en
  `HttpProfileSource.documented_regions = ("sg", "ind", "br")` como metadato, y
  **conserva separadas** región solicitada y región devuelta, con aviso de
  discrepancia.
- **No se afirma** que una API que funcione en Brasil funcione en Colombia o en
  toda LATAM. No hay evidencia documental de ello, y no se inventa.

---

## 3. Disponibilidad de credencial autorizada (el bloqueo)

| Comprobación | Resultado |
|---|---|
| `LIKES999_PROFILE_API_KEY` en entorno | **no definida** |
| `LIKES999_PROFILE_API_BASE_URL` en entorno | **no definida** |
| `.env` real en el repo | no existe (solo `.env.example`) |
| Clave de Playground utilizable | **no** (no emite clave; prohíbe producción) |
| UID de prueba aportado por el usuario | **no consta** en el historial (ver §3.1) |

### 3.1 Sobre el "UID de prueba que el usuario ya facilitó"

La misión asume que existe un UID de prueba aportado por el usuario. Se buscó de
forma exhaustiva en el historial de la conversación (`workspace/conversations/f08a13d516da42d88805f91541b396d1`):
el **único** UID presente en mensajes de usuario es el **sintético `999000001`**
(misiones anteriores, prueba de interfaz), que **no es un UID real de Free Fire**.
No aparece ningún UID real de jugador ni la respuesta real del Playground con
valores concretos (solo el **esquema** de campos). Por tanto **no se dispone de un
UID real autorizado** y **no se inventa uno**.

**Consecuencia:** la prueba real de §4 de la misión **no pudo ejecutarse**. No se
simula que se ejecutó.

---

## 4. Cambios de código (mínimos, justificados y aditivos)

Cuatro cambios, todos anclados en hallazgos de esta misión. Ninguno activa envío
de likes, ninguno activa red por defecto.

### 4.1 Honestidad de `is_real_data` — hueco real corregido

**Problema encontrado:** `is_real_data` se calculaba como
`bool(source.returns_real_data)`, es decir, describía la *capacidad* del adaptador,
no el *resultado*. Con `remote-http` activo, un `403`, un `timeout` o un `404`
habrían devuelto `is_real_data = true` **sin ningún perfil**: justo lo que la
misión prohíbe ("marcar `is_real_data=true` exclusivamente cuando la respuesta
provenga de una consulta válida").

**Corrección:** nuevo `ProfileFetch.has_real_profile` (verdadero solo si
`status ∈ {completa, parcial}` **y** hay `profile`) y en el shaper
`is_real_data = source.returns_real_data and fetch.has_real_profile`.

- `backend/app/player_profile.py`: propiedad `has_real_profile`.
- `backend/app/main.py`: shaper de respuesta usa la nueva condición.

### 4.2 HTTP 400 documentado

El adaptador trataba 401/403, 404, 429 y 5xx, pero **no 400**. Añadido: `400` →
`ERROR` con `http_status=400` y detalle explícito (no se confunde con "no
encontrado"). `backend/app/profile_source.py`.

### 4.3 Regiones documentadas como metadato

`HttpProfileSource.documented_regions = ("sg", "ind", "br")`, sin imponerlas.
Documenta el contrato del proveedor y deja constancia de por qué no se restringe
(la discrepancia BR→US). `backend/app/profile_source.py`.

### 4.4 User-Agent configurable

`LIKES999_PROFILE_API_USER_AGENT` (por defecto un UA de aplicación conforme al
firewall), propagado desde `settings` → `build_source` → `HttpProfileSource`.
`backend/app/config.py`, `backend/app/galaxy.py`, `.env.example`.

> No se modificó `schemas.py` ni `galaxy_page.py`: el contrato público no cambió,
> solo su honestidad. No se duplicó ningún adaptador.

---

## 5. Verificación ejecutada (números reales)

### 5.1 Suite completa

```
$ python -m pytest
939 passed, 1 warning in 102.36s
```

- Línea base al empezar M28: **916 passed**.
- Ahora: **939 passed** → **+23 pruebas nuevas**, **0 fallos**, **0 regresiones**.
- La única advertencia es la ya conocida `StarletteDeprecationWarning` (httpx2), no
  relacionada con este trabajo.

### 5.2 Pruebas nuevas (23)

`backend/tests/test_profile_source.py` — 19 casos:

- `has_real_profile` verdadero solo con perfil real; **falso** para 400/401/403/429/500/503/404,
  fallo de red y JSON inválido.
- 400 → `error` (no `no_encontrado`); timeout → `error` (nunca "UID inexistente");
  503 → `error`.
- Sin región **no se llama** al proveedor.
- La petición usa la ruta documentada, `x-api-key` y el User-Agent configurado.
- La clave **nunca** aparece en el resultado serializado.
- `documented_regions == {sg, ind, br}` y una región no documentada (`US`) **no se
  rechaza localmente**; la discrepancia se reporta.

`backend/tests/test_public_profile.py` — 4 casos (API real vía `TestClient`):

- Fetch real correcto → `is_real_data=true`, nickname/likes presentes, `BR`→`US`
  con `region_mismatch=true`.
- `403` → `is_real_data=false`, `status=error`, `profile=null`.
- `timeout` → `is_real_data=false`, `status=error`.
- La clave **no** aparece en la respuesta pública.

### 5.3 E2E contra socket real (contrato documentado, fixture anonimizado)

Se ejecutó el `HttpProfileSource` **real** contra un servidor HTTP local que habla
el contrato documentado (`GET /info`, `x-api-key`, `?uid=&region=`), con una
fixture anonimizada. **No se contactó a ningún tercero.**

```
path      : /api/v1/info?uid=10000001&region=br
x-api-key : unit-test-key-not-real
user-agent: LIKES999/0.4 (+https://likesgalaxy.ianai.blitz.cloud)
--- resultado normalizado ---
status          : parcial
has_real_profile: True
region returned : US | requested: BR | mismatch: True
nickname        : JugadorDemo
likes           : 61695
level           : 65
clan            : DemoClan  (40 miembros)
credit          : 100
prime           : Prime_Level_2
```

Esto demuestra, sobre código real y un socket real: construcción de la petición,
autenticación por cabecera, parsing de `basicInfo`/`clanBasicInfo`/`creditScoreInfo`/
`socialInfo`, separación región solicitada vs devuelta y detección de discrepancia.

### 5.4 Controles de seguridad

```
$ python backend/scripts/bandit_gate.py
OK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.

$ bash backend/scripts/smoke.sh
SMOKE OK
```

### 5.5 Invariantes de seguridad (confirmados tras los cambios)

```
dry_run          = True
active_provider  = simulated
profile_source   = offline-sample   (por defecto: sin red)
profile_api_key  = ""               (no configurada)
```

La fuente de perfiles es **independiente** del proveedor de likes. Ninguna ruta de
esta misión envía likes ni escribe en servicios externos.

---

## 6. Configuración requerida (sin secretos)

```bash
# Activar el adaptador real (solo lectura). Sin URL+clave NO hace ninguna petición.
LIKES999_PROFILE_SOURCE=remote-http
LIKES999_PROFILE_API_BASE_URL=https://<proveedor-autorizado>/api/v1
LIKES999_PROFILE_API_KEY=<clave-de-plan-de-pago-del-proveedor>
LIKES999_PROFILE_API_TIMEOUT=15
LIKES999_PROFILE_API_USER_AGENT=LIKES999/0.4 (+https://<tu-dominio-real>)
```

- La clave se lee **solo** del entorno del backend; nunca se registra, ni viaja al
  frontend, ni aparece en respuestas, fixtures, documentación o errores.
- No se pide al usuario que publique su clave.
- Sin `BASE_URL` **y** `API_KEY` juntas, el adaptador responde `no_consultado` y
  **no abre socket**.

---

## 7. Mapa de errores verificado

| Situación | `status` | `http_status` | ¿`is_real_data`? |
|---|---|---|---|
| Perfil válido | `completa` / `parcial` | 200 | **sí** |
| Solicitud inválida | `error` | 400 | no |
| Sin clave / clave inválida | `error` | 401/403 | no |
| UID no encontrado | `no_encontrado` | 404 | no |
| Límite de peticiones | `error` | 429 | no |
| Error del servidor | `error` | 5xx | no |
| Timeout / fallo de red | `error` | — | no |
| JSON inválido | `error` | 200 | no |
| Región no informada | `no_consultado` | — | no (no se llama) |

Regla: **un timeout no equivale a perfil inexistente**, y una respuesta construida
para pruebas **no** se presenta como dato real.

---

## 8. Archivos modificados y hashes SHA-256

| Archivo | SHA-256 |
|---|---|
| `backend/app/profile_source.py` | `b35d4bc09aa1ddc6452a34848077564770b363f544f2b1264dbfa14327caddd8` |
| `backend/app/player_profile.py` | `2304e5364b724de8a8f8f621313356c537e8f33bb80a585e5ddd0035cfc372c8` |
| `backend/app/config.py` | `d9bc416620ba37dd97a3bf03cec9f5430ce59ddadc46a29b03c70fc9333aedcf` |
| `backend/app/galaxy.py` | `d07c4be7d7be763bbe262f34fc4819612bf1e7e6c34254e6f8981f9b1aa9cedb` |
| `backend/app/main.py` | `f614afbcfc0c233319f1d8770886cc409368e7cfa673287913911000d51d55ed` |
| `backend/tests/test_profile_source.py` | `219bf904fd80a6a865543ba57b300017f025f11b52aad816afabf1af7393943a` |
| `backend/tests/test_public_profile.py` | `84c277b2acb472c2400386637a096482998da19a603795377c7ffc9e29e0c437` |
| `.env.example` | `7ac19290bea736b6180c3c4d0d6b826ca5ddfb22ce6705cb90ea4747dda024b6` |
| `AGENTS.md` | `a2009c82fee61fcd83447615776ce403e374e902a2e3fb624cc38f359af5f284` |

`docs/MISSION28_REAL_PROFILE_SOURCE.md` es este informe; su propio hash sería
autorreferencial (cambia al editar el archivo), así que se omite.

Sin commit, sin push, sin merge, sin despliegue. `main` intacta.

---

## 9. Limitaciones, riesgos y tareas pendientes

**Limitaciones verificadas**

1. **No hay clave autorizada** en este entorno → la prueba real no se ejecutó.
2. El Playground del proveedor **no emite clave** y **prohíbe producción**: no es
   una vía de integración válida.
3. No se dispone de un **UID real autorizado**; el único del historial es el
   sintético `999000001`, no válido para una consulta real.
4. El proveedor documenta **solo** `sg`/`ind`/`br`; la cobertura LATAM/US/NA **no
   está documentada** y no se afirma.
5. El endpoint de perfil **no expone partidas/victorias/eliminaciones**: se marcan
   `no_consultado` (nadie preguntó), no `ausente`.
6. En el E2E, `ranks` salió `ausente` por la semántica "peor campo" de la sección
   (`seasonId` faltaba en la fixture): es comportamiento preexistente de M27, no un
   defecto nuevo.

**Riesgos**

- Los **nombres de campo** del proveedor son de terceros y pueden cambiar; el
  parser ya es tolerante (camelCase/snake_case) y marca lo que no encuentra.
- El **firewall por User-Agent** puede endurecerse; el UA ya es configurable.
- Usar una clave de un plan que no autorice el uso previsto violaría las
  condiciones del proveedor. **Solo** debe usarse un plan que lo permita.

**Tareas pendientes (para desbloquear la prueba real)**

1. Contratar un plan del proveedor que emita clave y permita uso en producción.
2. Definir el `BASE_URL` y la clave **solo** en el entorno del backend.
3. Obtener un **UID real con consentimiento explícito** de su titular.
4. Ejecutar **una** consulta de solo lectura y comparar contra la respuesta del
   Playground; verificar UID, nickname, likes, nivel, clan y región.
5. Registrar en este informe la evidencia real (con secretos redactados).

---

## 10. Conclusión inequívoca

**Integración preparada pero sin credenciales.**

- El adaptador de solo lectura está **conectado y verificado de extremo a extremo**
  contra el contrato documentado del proveedor, sobre sockets y código reales.
- La **consulta real no se ejecutó** por ausencia de clave autorizada y de UID real
  consentido; el Playground **no** sirve como credencial.
- Se corrigió un hueco real de honestidad (`is_real_data` ya no puede ser `true`
  sin un perfil realmente devuelto).
- **No se activó** ningún envío de likes: `dry_run=True`, `provider=simulated`.

**Siguiente paso recomendado:** obtener un plan de pago con clave y un UID real
consentido; con eso, la prueba real es inmediata y no requiere más código.
