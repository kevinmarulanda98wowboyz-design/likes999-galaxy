# Misión 34 — GALAXY PROVIDER DISCOVERY & LEGAL CLEARANCE

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence`
**Fecha de investigación (UTC):** 2026-10-28 (consultas entre 22:23Z y 22:45Z)
**Entregable único de la misión.** Solo documentación. **No** se hizo ninguna
consulta autenticada, **no** se solicitó ni imprimió ninguna clave, **no** se
cambió código, pruebas, configuración operativa ni base de datos, y **no** hubo
commit, push, merge ni despliegue.

> **Veredicto (adelanto):** **NO APTO — ninguna fuente cumple hoy los cinco
> requisitos a la vez.** Se encontró **una candidata nueva y prometedora**
> (`freefirecommunity`) que sí tiene ToS de API, spec OpenAPI y soporte
> regional BR/US/NA/LATAM, pero **no ofrece tier gratuito de producción** (su
> plan gratuito es solo *playground* con respuestas de muestra). Se clasifica
> como **REQUIERE AUTORIZACIÓN/PAGO**. GamesKinbo y HL Gaming mantienen sus
> objeciones de la Misión 33. **No se activa ninguna fuente.**

---

## 0. Las cuatro evidencias, separadas y sin confundir

Esta misión exige distinguir cuatro cosas que **no** son lo mismo. Se aplican a
cada candidato:

| Nivel de evidencia | Qué significa | Cómo se obtuvo aquí |
|---|---|---|
| **E1 · Documentación encontrada** | El proveedor publica docs/endpoints | Lectura de páginas públicas |
| **E2 · Permiso legal confirmado** | Sus términos permiten integración de terceros | Lectura de ToS/API Terms |
| **E3 · Endpoint técnicamente accesible** | El endpoint responde (p. ej. 401/400) | Sonda **sin credenciales** con `uid=0` |
| **E4 · Datos reales autenticados** | Se obtuvo un perfil real con clave válida | **NO REALIZADO** (prohibido en esta misión) |

**Ningún candidato alcanza E4.** Ninguno alcanza tampoco E1+E2+E3 simultáneos con
tier gratuito de producción. Esa es la conclusión central.

---

## 1. Método y límites

- **Herramienta agotada:** el buscador Tavily devuelve `432` (límite de plan). Se
  usó **Brave Search** y la **API de GitHub** como fuentes primarias reproducibles.
  Los buscadores DuckDuckGo, Mojeek, Startpage y SearxNG bloquearon las consultas
  (202/403/captcha). **La ausencia de más candidatas es una limitación del
  entorno, no prueba de que no existan.**
- **Sondas:** solo `GET` sin credenciales y con `uid=0` (no es un UID real). Nunca
  se envió una solicitud autenticada, ni se generó cuenta, ni se compró plan, ni
  se rotaron claves.
- **Regla de honestidad:** documentación, repo o demo **no** se toman como prueba
  de que el servicio devuelva datos reales.

---

## 2. Tabla comparativa final

| Criterio | **freefirecommunity** | **GamesKinbo** | **HL Gaming** | **RapidAPI garenafreefire** | **lkteam-gm** | **jinix6/0xMe** |
|---|---|---|---|---|---|---|
| URL oficial | `developers.freefirecommunity.com` | `api.gameskinbo.com` | `proapis.hlgamingofficial.com` | `rapidapi.com/jjiam251/...` | `freefireinfo-zy9l.onrender.com` | `github.com/0xMe` |
| Endpoint documentado | ✅ `/api/v1/info` | ✅ `/ff-info/get` | ✅ `/main/games/freefire/account/api` | ⚠️ no extraído | ✅ `/api/v1/search-players` | ✅ `/api/v1/account` |
| Auth | `x-api-key` o `?key=` | `x-api-key` | `useruid` + `api` | `x-rapidapi-key` | ninguna (pública) | internals Garena |
| Regiones BR | ✅ | ✅ | ✅ `br` | ❓ | ✅ | ✅ |
| Regiones US/NA/LATAM | ✅ **BR, US, NA, LATAM** | ✅ US, SAC, NA | ⚠️ US sí; SAC/NA no | ❓ | ⚠️ US sí | ✅ |
| **Tier gratuito de producción** | ❌ **solo playground** (muestras) | ✅ 50/mes | ⚠️ 25-50/día (contradictorio) | ❓ (planes BASIC/PRO/ULTRA/MEGA) | ✅ sin clave | n/a |
| Términos de API | ✅ ToS 10/21/2026 (permisivos) | ❌ **404** | ✅ restrictivos (permiso escrito) | ⚠️ ToS de RapidAPI genéricos | ✅ con disclaimer | ❌ |
| Permite integración 3.º | ⚠️ implícito (no lo prohíbe) | ❌ no declarado | ❌ **exige permiso escrito** | ⚠️ genérico | ✅ (pero "SUSPENDED") | ❌ |
| Spec OpenAPI | ✅ 3.0.3 (tras auth) | ⚠️ docs HTML | ⚠️ docs HTML | ✅ (RapidAPI) | ❌ | ❌ |
| Firewall anti-bot documentado | ✅ (bloquea `curl`, `python`, `bot`…) | ❌ | ❌ | n/a | ❌ | ❌ |
| Sonda viva (sin clave) | ✅ **401** `AUTH_001` | ✅ 401 | ✅ 400 | — | ❌ **404 (muerto)** | ❌ |
| Código auditable | ❌ SaaS | ⚠️ cliente 3.º | ❌ | ❌ | ✅ MIT (pero muerto) | ❌ internals |
| **Clasificación** | **REQUIERE AUTORIZACIÓN/PAGO** | **EVIDENCIA INSUFICIENTE** | **REQUIERE AUTORIZACIÓN** | **EVIDENCIA INSUFICIENTE** | **NO APTO** | **NO APTO** |

---

## 3. Candidata destacada — freefirecommunity (`developers.freefirecommunity.com`)

**Por qué es la mejor encontrada.** Es el único candidato con **las tres primeras
evidencias** alineadas: documentación formal, **ToS de API publicados** y endpoint
vivo que exige clave.

### E1 · Documentación (verificada)

- **Base URL:** `https://developers.freefirecommunity.com/api/v1`
- **Spec:** OpenAPI **3.0.3** (accesible tras autenticación).
- **Endpoints:** `GET /info`, `/stats`, `/craftland`, `/wishlist`, `/bancheck`, `/image`.
- **Parámetros de `/info`:** `region` (requerido) y `uid` (requerido, 5-15 dígitos).
- **Regiones declaradas (3 endpoints regionales):**
  - **SG**: SG, ID, ME, VN, TH, CIS, EU, TW, MY, PK, BD
  - **IND**: solo India
  - **BR**: **BR, US, NA, LATAM** ← cubre exactamente nuestra allowlist
- **Campos de respuesta:** `basicInfo` (incluye `nickname`, `level`, `rank`,
  `region`, `seasonId`), `clanBasicInfo`, `creditScoreInfo`, `petInfo`,
  `profileInfo`, `socialInfo`. **Nota:** el ejemplo de `/info` **no** expone
  `liked`; los likes aparecen en `/stats` según el resto de la documentación.

### E2 · Términos (verificados) — *permisivos, con matices*

ToS con fecha **10/21/2026**. Texto clave:

> «This service is an unofficial API and is **not affiliated with, endorsed,
> sponsored, or specifically approved by Garena**.»
> «You agree to use the API in a manner that is **fair and reasonable**.»
> «The Company reserves the right to suspend or terminate your access… for
> conduct that it believes violates these Terms…»

**Lectura:** los ToS **no prohíben** la integración en aplicaciones de terceros
(a diferencia de HL Gaming). Exigen uso «justo y razonable» y respetar límites.
Es el único candidato cuya legalidad de integración es **compatible sin permiso
escrito**, aunque con dos incógnitas: (a) no hay cláusula explícita de
**redistribución/caché**; (b) el proveedor es un tercero no oficial.

### E3 · Endpoint accesible (verificado, sin credenciales)

```
GET https://developers.freefirecommunity.com/api/v1/info?uid=0&region=br
HTTP 401
{"success":false,"error":"Authentication Required","code":"AUTH_001",
 "message":"API key is missing from request. Please include your API key in the
 \"x-api-key\" header or as a \"key\" query parameter.", "timestamp":"2026-10-28T22:40:08.258Z"}
```

### El obstáculo decisivo: **no hay tier gratuito de producción**

| Plan | Peticiones | Límite | ¿Producción? |
|---|---|---|---|
| **Trial** | **Playground only** | 10 llamadas/día de prueba | ❌ **solo respuestas de muestra, sin clave** |
| Trial Pass | 500 totales (pago único) | 20/min, 100/h | ✅ (pero de pago) |
| Beginner | 5.000/mes | 30/min | ✅ (de pago) |
| Developer | 15.000/mes | 60/min | ✅ (de pago) |
| Pro | 50.000/mes | 120/min | ✅ (de pago) |
| Enterprise | 100.000+/mes | custom | ✅ (de pago) |

**Conclusión:** el plan gratuito **no entrega datos reales**; solo respuestas de
ejemplo en el *playground*. Para datos reales hace falta un **plan de pago**
(Trial Pass de pago único, o suscripción). Esto incumple el requisito nº 1 de la
misión («plan gratuito o coste muy bajo»).

### Firewall anti-bot (relevante para el diseño)

La API bloquea con **403** cualquier `User-Agent` que contenga nombres de
librerías o bots: `python, requests, aiohttp, httpx, urllib, node-fetch, axios,
got, undici, okhttp, java, curl, wget, bot, crawl, spider, scrapy, puppeteer,
playwright, selenium, postman, insomnia, httpie`. Un `curl` o `requests` por
defecto **es bloqueado**. Requiere `User-Agent` propio descriptivo (≥10
caracteres) — importante si algún día se integra, pero **no** es una elusión:
es cumplir su requisito.

### Clasificación: **REQUIERE AUTORIZACIÓN/PAGO**
Legalmente es la más integrable; económicamente **no** cumple el requisito de
gratuidad. Queda a decisión del operador si paga un plan.

---

## 4. Candidatas ya conocidas (re-evaluadas)

### 4.1 GamesKinbo — **EVIDENCIA INSUFICIENTE**

- Documentación **confirmada hoy** (`api.gameskinbo.com/documentation`, HTTP 200):
  `GET /ff-info/get?uid=…&region=…`, auth `x-api-key`, base `api.gameskinbo.com`.
- **Tier gratuito real:** `used/limit/remaining/plan`, ejemplo `limit: 50`, `plan: "free"`.
  «No credit card required for the free plan.» → **sí** hay free tier de producción.
- **Regiones:** BD (primaria por defecto), IND, **BR, US, SAC, NA**, TH, ID, SG, PK.
  Reintenta regiones en paralelo si falla la primaria.
- **Objeción:** **sin términos de API** (`api.gameskinbo.com/terms` → **404**;
  `gameskinbo.com/privacy-policy` → 404). Solo existe `gameskinbo.com/terms`
  (términos del sitio), que **no** autoriza explícitamente la integración por API.
- **Sonda (2026-10-28T22:23:55Z):** `HTTP 401 {"error":"API key required…"}`.
- **Clasificación:** **EVIDENCIA INSUFICIENTE** — E1 y E3 ✅, E2 ❌ (falta permiso
  explícito), E4 ❌. No cumple el requisito nº 3.

### 4.2 HL Gaming Official — **REQUIERE AUTORIZACIÓN**

- Sus términos (verificados en Misión 33) **exigen permiso escrito previo**:
  «Developers may only work with HL Gaming Official services, APIs, or
  integrations **if explicitly authorized**.»
- Cuota gratuita **contradictoria** en su propia documentación (25/día vs 50/día).
- **Sonda:** `HTTP 400 {"error":"Invalid request. Required: sectionName, useruid, api, PlayerUid."}`
- **Clasificación:** **REQUIERE AUTORIZACIÓN** (y su cuota gratuita no es fiable).

---

## 5. Candidatos descartados, con motivo

| Candidato | Estado | Motivo del descarte | Clasificación |
|---|---|---|---|
| **0xMe/FreeFire-Api** (★202) y espejo **jinix6/free-ff-api** (MIT, ★113) | Vivo | README: «interacts with **internal Free Fire APIs** using compiled Protocol Buffers» + credenciales de cuenta. **Internals de Garena → excluido por política.** | **NO APTO** |
| **lkteam-gm/Free-Fire-API----FREE** (MIT, ★2) y espejo **PRINCE-lki** (★18) | **Muerto** | README: «**API SUSPENDED**». Demo `freefireinfo-zy9l.onrender.com` → **HTTP 404** en raíz y endpoints. | **NO APTO** |
| **90xExe/FREE-FIRE-FREE-LIKE-API** (★25) | Vivo | Es un **bot de Telegram que envía likes**; sin licencia; `ffibd.shop`. Envío de likes, no consulta. Fuera de alcance y de riesgo. | **NO APTO** |
| **@samir.oe70/freefire-api** (npm, MIT) | Activo | «**Session-based authentication** flow» / `AuthService.loginForRegion` → login de cuenta → internals de Garena. | **NO APTO** |
| **@pure0cd/freefire-api** (npm, GPL-3.0) | Deprecado | README: «**Deprecated**». Sucesor `spinzaf/freefire-api` → **GitHub 404**. Usa protobuf/login. | **NO APTO** |
| **ashishyadav210/FF-UID-TO-INFO-API** (★12) | Vivo | «**AES Encryption + Protobuf**», «Auto token refresh» → internals de Garena. Sin licencia. | **NO APTO** |
| **siambhau/FreeFireApi** (★489) | Vivo | Solo **frontend** (Vite/TS); backend **no auditable**; clave vía Telegram; sin licencia. | **EVIDENCIA INSUFICIENTE** |
| **LokayaFx/FreeFire-Idinfo**, **Boubarad**, **mrjackff**, **ravi252** | Varios | Usan **internals de Garena** o `client_secret`/tokens de invitado incrustados. | **NO APTO** |
| **Nepcoder-coder/freefireinfo** | Vivo | Depende de un **Worker de terceros** opaco (`nepcoderapis.workers.dev`), sin ToS. | **EVIDENCIA INSUFICIENTE** |
| **haroonbrokha1**, **tanya-agrawal27**, **nayem4311**, **d0f9ab221** (MIT) | — | Solo **README/LICENSE**, o documentan **HL Gaming**; **sin código propio ni servicio propio**. | **NO APTO** |
| **RapidAPI `jjiam251/api/garenafreefire`** | Vivo | Página existe, pero **no expone endpoints ni cuota pública** sin login; descripción pobre («Free fire and we needed for news»). Planes genéricos BASIC/PRO/ULTRA/MEGA. No verificable sin registrarse. | **EVIDENCIA INSUFICIENTE** |
| **zylalabs.com** (mercado de APIs) | Vivo | Página protegida por Cloudflare (403). No verificable por HTTP simple. | **EVIDENCIA INSUFICIENTE** |
| **ff-garena.run.place** | Muerto | `HTTP 000` (no resuelve). | **NO APTO** |
| **nencer.com**, **knowledgesense.in** | Varios | Artículos de marketing / 403. Sin API propia verificable. | **NO APTO** |
| **API oficial de Garena** | — | **No existe** portal público de desarrolladores (Misión previa: `developer.garena.com` y `developers.garena.com` → NXDOMAIN). | **NO APTO** |

---

## 6. Respuesta expresa a la pregunta de la misión

> ¿Existe una fuente de perfiles de Free Fire utilizable legítimamente desde una
> web pública, con plan gratuito o coste muy bajo, documentación oficial,
> términos que permitan integración de terceros, regiones/campos adecuados y
> políticas de caché claras?

**No, hoy no existe ninguna que cumpla los cinco requisitos a la vez.** En
detalle:

- **Legalmente integrable sin permiso escrito:** solo **freefirecommunity** lo
  es de forma clara… pero **su plan gratuito no da datos reales** (solo
  playground). Para datos reales hay que **pagar**.
- **Con tier gratuito de producción:** **GamesKinbo** (50/mes) y **HL Gaming**
  (25-50/día)… pero **GamesKinbo no tiene términos de API** y **HL Gaming exige
  permiso escrito**.
- **Sin credenciales ni internals:** los candidatos que sí funcionan «gratis» y
  sin clave (lkteam) están **muertos**; los que usan internals de Garena
  (0xMe/jinix6, ashishyadav, npm `samir`) están **excluidos por política**.
- **Políticas de caché claras:** **ningún** candidato publica una política de
  caché explícita.

**No se inventa una alternativa ni se presenta la ausencia de resultados como
prueba de que no existan.** Se documenta la limitación real: Tavily agotado y
varios buscadores bloqueados reducen la superficie de descubrimiento.

---

## 7. Riesgos e incertidumbres

| # | Riesgo | Detalle |
|---|---|---|
| R1 | **Gratuidad vs datos reales** | El único candidato legalmente limpio cobra por datos reales. |
| R2 | **Proveedores no oficiales** | Ninguno está afiliado a Garena de forma verificada. |
| R3 | **Sin política de caché** | Ningún candidato la publica; habría que negociarla. |
| R4 | **Firewall anti-bot (FFC)** | Bloquea `curl`/`requests` por defecto; requiere `User-Agent` propio. |
| R5 | **Región devuelta ≠ solicitada** | GamesKinbo reintenta regiones en paralelo; FFC dice que `region` «nunca afecta a la autorización». |
| R6 | **`liked` no en `/info` de FFC** | El ejemplo de `/info` no incluye `liked`; habría que usar `/stats`. |
| R7 | **Cuota gratuita mínima** | 50/mes (GamesKinbo) o 25-50/día (HL) impide pruebas continuas. |
| R8 | **Privacidad** | Se transmitiría un UID de tercero a un servicio externo; requiere base legal. |
| R9 | **Descubrimiento limitado** | Tavily agotado + buscadores bloqueados: pueden existir candidatas no vistas. |

---

## 8. Recomendación

**NO APTO para integración automática hoy.** Se recomienda, en orden:

1. **Decisión del operador (coste):** si acepta pagar, la opción **legalmente más
   limpia es `freefirecommunity`** (ToS permisivos, OpenAPI, regiones BR/US/NA/
   LATAM). Empezar por su **Trial Pass de pago único** (500 peticiones) para
   validar con el UID propio `449151906` antes de cualquier suscripción.
2. **Si se prioriza coste cero:** **GamesKinbo** (50/mes gratis) es la única con
   free tier de producción… pero **exigiría** que el operador asuma
   conscientemente la **ausencia de términos de API** (riesgo legal no resuelto).
3. **Descartar de plano:** HL Gaming sin permiso escrito; y todo lo que use
   **internals de Garena** o **login de cuenta** (0xMe/jinix6, ashishyadav, npm
   `samir`, LokayaFx, Boubarad, mrjackff, ravi252).
4. **Solo tras (1) o (2):** cargar la clave en el backend
   (`LIKES999_PROFILE_API_KEY` + `LIKES999_PROFILE_API_BASE_URL`), **sin** copiarla
   al chat, y ejecutar **una** consulta de diagnóstico con el UID `449151906`,
   registrando **región devuelta por separado** y clasificando como
   `REAL_VERIFICADO` solo con evidencia suficiente. El núcleo de la Misión 32
   (`HttpProfileSource`, parser, caché, `data_status`, `ProfileErrorCode`,
   *single-flight*) ya cubre los códigos de error observados (401/403→
   `autenticacion`, 429→`limite_alcanzado`, 5xx→`error_temporal`) sin cambios.

**Alternativa si no se paga ni se obtiene permiso:** mantener `offline-sample` y
declarar la consulta de perfiles en vivo como **no disponible**, sin fingir que
hay fuente real.

---

## 9. Restricciones respetadas

- `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` **intactos**;
  `profile_source=offline-sample`.
- **Ninguna** consulta autenticada; **ningún** envío de likes; **ninguna** compra
  de plan; **ninguna** generación de cuenta ni rotación de claves.
- **Ningún** secreto impreso, guardado ni documentado.
- **Ninguna** modificación de código, pruebas, configuración operativa ni base de
  datos (suite **976 passed**, sin cambios).
- Rama `feature/galaxy-profile-intelligence`; **sin** commit, push, merge ni deploy.
- **Un solo** entregable escrito: este documento.

---

## 10. Confirmación de invariantes (tras esta misión)

```
dry_run                = True
active_provider        = simulated
profile_source         = offline-sample
profile_api_key        = (vacío)
profile_api_base_url   = (vacío)
suite de pruebas       = 976 passed, 1 warning
```

`git status`: sin cambios nuevos respecto al inicio de la misión, salvo el
entregable de esta misión como archivo nuevo.
