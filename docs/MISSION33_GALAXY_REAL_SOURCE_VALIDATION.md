# Misión 33 — GALAXY REAL SOURCE VALIDATION

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence`
**Fecha de la investigación (UTC):** 2026-10-28
**Entregable único de la misión.** Solo documentación. **No** se envió ningún like,
**no** se compró ningún plan, **no** se solicitó ni imprimió ninguna clave, **no**
se modificó código, pruebas ni base de datos, y **no** se hizo commit, push, merge
ni despliegue.

> **Veredicto (adelanto):** **NO APTO — no verificable en esta misión.** Ninguna
> fuente candidata puede clasificarse como `REAL_VERIFICADO` porque **no existe una
> clave de proveedor configurada** y la misión prohíbe eludir la autenticación.
> Las dos candidatas serias (GamesKinbo y HL Gaming) están **vivas y exigen
> credencial**, pero su idoneidad de datos sigue **sin verificar**. Se documenta
> exactamente qué falta para cerrar la validación.

---

## 1. Método y límites de esta misión

- **Qué se hizo:** lectura de documentación pública y páginas legales (`GET`, sin
  credenciales), auditoría de repositorios vía **API de GitHub**, y **sondas
  diagnósticas sin clave** con `uid=0` (que **no** es un UID real) para leer el
  código HTTP y el contrato de error.
- **Qué NO se hizo:** ninguna consulta autenticada (no hay clave), ningún envío de
  likes, ningún cambio en cuenta alguna, ninguna prueba de carga, ningún intento de
  eludir autenticación, CAPTCHA o límites.
- **Herramienta agotada:** el buscador web general (Tavily) devuelve `432` (límite
  de plan agotado). Por eso la búsqueda de alternativas se hizo con la **API de
  GitHub** como fuente primaria reproducible. **La ausencia de más candidatas es
  una limitación del entorno, no una prueba de que no existan.**
- **Regla de honestidad aplicada:** que exista documentación **no** se toma como
  prueba de que el servicio entregue perfiles reales. Un `HTTP 200` o un ejemplo
  en la documentación **no** son evidencia de datos auténticos.

---

## 2. Disponibilidad de credencial (determina toda la misión)

Se comprobó, **sin imprimir ningún valor**, si había una clave utilizable:

| Comprobación | Resultado |
|---|---|
| `LIKES999_PROFILE_API_KEY` | **(vacío/ausente)** |
| `LIKES999_PROFILE_API_BASE_URL` | **(vacío/ausente)** |
| `GAMESKINBO_API_KEY` | **(vacío/ausente)** |
| `HLGAMING_API_KEY` | **(vacío/ausente)** |
| `settings.profile_api_key` en runtime | `False` (sin valor) |
| `settings.profile_api_base_url` en runtime | `False` (sin valor) |
| Ficheros de secretos en el repo | solo `.env.example` (plantilla, sin valores) |

**Conclusión:** **no hay ninguna clave de proveedor configurada.** La Fase 2
(prueba autenticada con el UID propio `449151906`) **no puede ejecutarse**. La
misión prohíbe expresamente eludir la autenticación, así que la prueba se detiene
aquí y se documenta **exactamente qué falta**: una clave gratuita legítima del
proveedor, cargada en el gestor de secretos o variable de entorno del backend,
junto con la autorización de uso del titular.

**Esto no es un fallo del sistema ni un bloqueo evitable:** es la condición que la
propia misión impone (no eludir autenticación, no copiar la clave al chat).

---

## 3. Fase 1 — Auditoría documental

### 3.1 Candidata A — GamesKinbo (`api.gameskinbo.com`)

| Punto | Hallazgo | Fuente | Confianza |
|---|---|---|---|
| Endpoint | `GET /ff-info/get` | Documentación oficial | Alta |
| Parámetros | `uid` (requerido), `region` (opcional) | Documentación | Alta |
| Autenticación | header `x-api-key` | Documentación + sonda 401 | Alta |
| Uso/cuota | `GET /api/usage` → `{used, limit, remaining, plan}` | Documentación | Alta |
| Regiones | BD, IND, **BR, US, SAC, NA**, TH, ID, SG, PK | Documentación | Alta |
| Plan Free | **$0/mes, 50 llamadas/mes, 5/min**, sin tarjeta | Landing + documentación | Alta |
| Planes de pago | Basic $1.9/mes (3.000/mes, 30/min); Pro $4.9/mes (10.000/mes) | Landing | Alta |
| Errores | 401 sin clave; 429 rate-limit; 429 cuota; 402 UID inválido | Documentación | Alta |
| Términos de la API | **`/terms` de la API → 404** (no existen) | Sonda | Alta |
| Sitio principal | Se declara «official Garena authorized seller» | Página de términos del sitio | Media (afirmación propia) |

**Comportamiento de región documentado (matiz crítico):** si no se envía `region`,
intenta **BD** primero y, si falla, **reintenta todas las demás regiones en
paralelo**. Esto puede devolver un perfil de **otra** región distinta de la
solicitada. Nuestro sistema ya distingue *región solicitada* de *región devuelta*.

**Autorización para integración por terceros: NO declarada.** No hay términos de la
API y los términos del sitio **no** mencionan integración de la API en
aplicaciones de terceros.

**Sonda diagnóstica ejecutada (2026-10-28T22:23:55Z, sin clave, uid=0):**

```
GET https://api.gameskinbo.com/ff-info/get?uid=0
HTTP 401
{"error":"API key required. Please provide x-api-key header."}
```

Lectura: el servicio está **vivo**, el endpoint **existe** y **exige clave**,
exactamente como documenta. **No** es prueba de datos reales.

**Evidencia indirecta reproducible:** el cliente de terceros auditable
`lwprfs/freefire-player-info` (`main.py`, líneas 58-69) llama literalmente a
`requests.get("https://api.gameskinbo.com/ff-info/get", headers={"x-api-key": …},
params={"uid": uid, "region": region}, timeout=15)`. Confirma que el **contrato**
existe y es consumido; **no** confirma que los datos sean reales. Ese repositorio
**no declara licencia**.

### 3.2 Candidata B — HL Gaming Official (`proapis.hlgamingofficial.com`)

| Punto | Hallazgo | Fuente | Confianza |
|---|---|---|---|
| Endpoint | `GET /main/games/freefire/account/api` | README (MIT) + documentación | Alta |
| Parámetros | `sectionName=AllData`, `PlayerUid`, `region`, `useruid`, `api` | Documentación | Alta |
| Autenticación | **dos** parámetros: `useruid` (developer UID) + `api` (clave) | Documentación | Alta |
| Servidores | Server 1 `apis.hlgamingofficial.com`; Server 2 `proapis…` | Página de gestión de clave | Alta |
| Regiones | ind, **br**, sg, ru, id, tw, **us**, vn, th, me, pk, cis, bd | Documentación | Alta |
| Cuota gratuita | **25/día** (página de clave); ejemplos de documentación muestran `dailyLimit: 50` → **contradicción interna del proveedor** | Ambas páginas | Media |
| Datos | `AccountLikes`, nivel, rangos BR/CS, guild, pet, social, ban check | Documentación + README | Media (no probado) |
| Términos | **Existen** y son **restrictivos** (ver abajo) | `/p/terms-conditions.html` | Alta |

**Términos y condiciones (hallazgo decisivo).** La política de desarrolladores
exige **permiso escrito previo** y prohíbe integrar sus APIs en sitios,
aplicaciones o bots de terceros sin consentimiento explícito:

> «Integrating HL Gaming Official's APIs, services, or internal tools into external
> websites, applications, or bots **without prior written consent**.»
> «Developers may only work with HL Gaming Official services, APIs, or integrations
> **if explicitly authorized**.»
> «Developers must obtain **written permission** before integrating, modifying, or
> deploying any custom code that interacts with HL Gaming Official services.»

Además, HL Gaming ofrece una **«FF Likes Generator API»** y servicios de «Buy Free
Fire Likes». Es decir, el propio proveedor participa en el envío de likes, lo que
refuerza la necesidad de autorización explícita antes de integrarlo en LIKES999.

**Sonda diagnóstica ejecutada (2026-10-28T22:23:55Z, sin credenciales, uid=0):**

```
GET https://proapis.hlgamingofficial.com/main/games/freefire/account/api?sectionName=AllData&PlayerUid=0&region=br
HTTP 400
{"error":"Invalid request. Required: sectionName, useruid, api, PlayerUid."}
```

Lectura: el endpoint está **vivo** y **exige credenciales**. **No** es prueba de
datos reales.

### 3.3 Candidatas descartadas o de menor valor

| Candidata | Por qué no es válida como fuente | Licencia |
|---|---|---|
| `siambhau/FreeFireApi` (`siambhau.eu.cc`) | 489★, pero el repo es **solo frontend** (Vite/TS); el backend **no es auditable**. El sitio es una SPA sin términos visibles. Clave vía Telegram. | Sin licencia |
| `LokayaFx/FreeFire-Idinfo` | Usa **internals de Garena** + `client_secret` incrustado (token de invitado). **Rechazado por política de seguridad.** | Sin licencia |
| `nayem4311/FreeFire-API` (MIT) | README con **clave pública incrustada** (`@leakstudiobd`) y dependencia de un servicio opaco. No es un proveedor verificable. | MIT |
| `haroonbrokha1/…` (MIT) | Es **solo README + LICENSE**: documenta HL Gaming, no aporta código ni servicio propio. | MIT |
| `Nepcoder-coder/freefireinfo` | Depende de un **Worker de terceros** (`nepcoderapis.workers.dev`) opaco, sin ToS. | Sin licencia |
| `ravi252/Freefireapi` | El README admite «internal Garena endpoints and protobuf decoding». **Rechazado.** | Sin licencia |
| `xpowner99090/FreeFire-UID-API` | Solo devuelve **nickname**, sin likes/nivel/clan. Insuficiente. | Sin licencia |
| `STRIKERxYASH/yashckregion`, `refatbd/*` | Proyectos minúsculos (0-1★), sin garantía ni ToS. No fiables. | Sin licencia |

**¿API oficial de Garena?** No existe una API pública oficial de Garena para
consultar perfiles de Free Fire por UID. La búsqueda en GitHub devuelve solo
proyectos no oficiales. **No se inventa** un endpoint oficial.

---

## 4. Tabla comparativa final

| Criterio | GamesKinbo | HL Gaming Official | siambhau | Resto |
|---|---|---|---|---|
| Endpoint documentado | ✅ `/ff-info/get` | ✅ `/main/games/freefire/account/api` | ⚠️ (frontend) | ❌ |
| Auth | `x-api-key` | `useruid` + `api` | `key` (Telegram) | ❌ |
| Regiones cubren BR | ✅ | ✅ | ✅ (declarado) | parcial |
| Regiones cubren US/SAC/NA | ✅ | US ✅; SAC/NA ❌ | declarado | ❌ |
| Plan gratuito | ✅ $0, 50/mes, 5/min | ⚠️ 25/día (doc dice 50) | parcial | ❌ |
| Términos de API públicos | ❌ (404) | ✅ (restrictivos) | ❌ | ❌ |
| Permiso de integración por terceros | ❌ no declarado | ⚠️ **exige permiso escrito** | ❌ | ❌ |
| Backend auditable | ⚠️ cliente 3.º | ❌ | ❌ | ❌ |
| Sonda viva hoy (sin clave) | ✅ 401 | ✅ 400 | SPA | — |
| Datos reales probados | ❌ | ❌ | ❌ | ❌ |
| **Veredicto** | **NO APTO (no verificado)** | **NO APTO (permiso escrito + cuota dudosa)** | **NO APTO** | **NO APTO** |

---

## 5. Fase 3 — Evaluación de la evidencia

| Proveedor | Endpoint | Fecha UTC | HTTP | Región solic./dev. | Campos | Error (redactado) | Método de validación | **Clasificación** |
|---|---|---|---|---|---|---|---|---|
| GamesKinbo | `GET /ff-info/get` | 2026-10-28T22:23:55Z | **401** | `uid=0` (no real) / — | ninguno | `API key required…` | sonda sin clave | **NO_DISPONIBLE** |
| HL Gaming | `GET /main/games/freefire/account/api` | 2026-10-28T22:23:55Z | **400** | `region=br` / — | ninguno | `Invalid request. Required: …` | sonda sin credenciales | **NO_DISPONIBLE** |

**Ninguna candidata alcanza `REAL_VERIFICADO`.** No hay `SIMULADO` que reportar
tampoco: no se ejecutó ninguna consulta con datos de ejemplo ni fixtures. La
clasificación uniforme es **`NO_DISPONIBLE`** porque falta la clave y la misión
prohíbe eludir la autenticación.

**No se registran claves ni cabeceras de autenticación** en ningún punto de esta
evidencia, conforme a la misión.

---

## 6. Campos verificados y no verificados

| Campo | Estado | Base |
|---|---|---|
| Existe el endpoint de consulta | **Verificado** | Sondas 401/400 + documentación |
| Exige autenticación | **Verificado** | Sondas + documentación |
| Cuota gratuita GamesKinbo (50/mes) | **Verificado (documental)** | Landing + doc |
| Cuota gratuita HL Gaming | **No verificado (contradictorio)** | 25/día vs 50/día |
| Regiones declaradas | **Verificado (documental)** | Documentación |
| Que devuelva **datos reales** | **NO verificado** | Sin consulta autenticada |
| Forma real de `AccountLikes`/nivel/rangos | **NO verificado** | Solo ejemplos de doc |
| Permiso de integración por terceros | **NO verificado** | GamesKinbo sin ToS de API; HL exige permiso escrito |
| Estabilidad / SLA | **NO verificado** | Texto de marketing |

---

## 7. Coste y cuota gratuitos confirmados

| Proveedor | Plan gratuito | Confirmado | Nota |
|---|---|---|---|
| GamesKinbo | $0 · 50 llamadas/mes · 5/min | **Sí (documental)** | Sin tarjeta; 50/mes es **muy limitado** para pruebas continuas |
| HL Gaming | 25/día (o 50/día según la doc) | **Parcial** | **Contradicción interna**: 25 en la página de clave, 50 en los ejemplos |

Ningún plan de pago se contrató ni se activó. Los precios de pago se citan solo
como información documental.

---

## 8. Riesgos

| # | Riesgo | Detalle |
|---|---|---|
| R1 | **Sin clave → sin validación** | Es el bloqueo raíz. Sin clave no hay evidencia posible. |
| R2 | **Proveedores no oficiales** | Ninguno está afiliado a Garena de forma verificada por nosotros. |
| R3 | **HL Gaming exige permiso escrito** | Integrarlo sin consentimiento violaría sus términos. |
| R4 | **GamesKinbo sin ToS de API** | No hay permiso de integración por terceros declarado. |
| R5 | **Cuota gratuita mínima** | 50/mes (o 25/día) impide pruebas continuas; agotarla bloquea el periodo. |
| R6 | **Región devuelta ≠ solicitada** | El reintento en paralelo de GamesKinbo puede devolver otra región. |
| R7 | **Datos reales sin verificar** | Ninguna consulta autenticada demuestra perfiles auténticos. |
| R8 | **Privacidad** | Se transmitiría un UID de tercero a un servicio externo; requiere base legal. |
| R9 | **Candidatas con internals de Garena** | Varias usan credenciales invitado/endpoints internos: **rechazadas por política**. |

---

## 9. Recomendación

### **NO APTO** — para las dos candidatas, por motivos distintos y concretos.

- **GamesKinbo: NO APTO (no verificado).** Técnicamente la más prometedora
  (endpoint, regiones que cubren nuestra allowlist, plan gratuito sin tarjeta),
  **pero**: (a) sin clave no hay evidencia de datos reales; (b) **no tiene términos
  de la API** que autoricen la integración por terceros; (c) 50/mes es una cuota
  muy justa.
- **HL Gaming: NO APTO (permiso escrito + cuota dudosa).** Tiene términos, pero
  **exigen permiso escrito previo** para integrar sus APIs en aplicaciones de
  terceros, y su cuota gratuita es contradictoria en su propia documentación.
  Además opera su propio generador de likes, lo que agrava la necesidad de
  autorización explícita.

**Ninguna fuente puede declararse `REAL_VERIFICADO`** y por tanto **ninguna se
activa**. La fuente activa permanece `offline-sample` y el envío real de likes
sigue **desactivado**.

---

## 10. Próximo paso propuesto

El siguiente paso **no** es código: es **conseguir una clave y una autorización**,
y luego ejecutar **una** consulta con el UID propio `449151906` para cerrar la
clasificación. Propuesta concreta, en orden:

1. **Decisión del operador sobre autorización.** Elegir **un** proveedor y obtener
   por escrito (correo o términos aceptados) que se permite integrar su API de
   **perfil** (no de likes) en una aplicación de terceros.
   - Si se elige **HL Gaming**: solicitar el **permiso escrito** que sus términos
     exigen. Sin ese permiso, la candidata queda descartada.
   - Si se elige **GamesKinbo**: aceptar que **no hay ToS de API** y asumir el
     riesgo como decisión consciente del operador.
2. **Registrar una clave gratuita legítima** (login con Google en GamesKinbo; OTP en
   HL Gaming) y **cargarla en el backend** como `LIKES999_PROFILE_API_KEY` +
   `LIKES999_PROFILE_API_BASE_URL`, **sin** copiarla al chat.
3. **Ejecutar una sola consulta** de diagnóstico con el UID `449151906` y
   `region=BR`, registrando **región devuelta por separado**, HTTP, campos presentes
   y error redactado. Clasificar como `REAL_VERIFICADO` solo si hay evidencia
   suficiente de que no es una muestra.
4. **Solo entonces**, y tras revisión, preparar la propuesta de integración que
   reutilice el núcleo de la Misión 32 (`HttpProfileSource`, parser, caché,
   `data_status`, `ProfileErrorCode`, *single-flight* y concurrencia acotada). El
   `HttpProfileSource` ya mapea 401/403→`autenticacion`, 429→`limite_alcanzado`,
   5xx→`error_temporal` y JSON roto→`respuesta_malformada`, así que los códigos de
   error de la Misión 32 ya cubren este proveedor sin cambios.

**Alternativa si no se obtiene clave ni permiso:** mantener `offline-sample` y
declarar la consulta de perfiles en vivo como **no disponible**, sin fingir que hay
fuente real. El sistema de gestión (Misión 32) ya es funcional y honesto en ese
escenario.

---

## 11. Restricciones respetadas

- `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` **intactos**.
- **Ningún** envío real de likes; ninguna compra de plan.
- **Ningún** secreto impreso, guardado ni documentado.
- **Ninguna** prueba autenticada (no hay clave); **ningún** intento de eludir
  autenticación.
- **Ninguna** prueba destructiva ni cambio en base de datos.
- **Ninguna** modificación de código ni de pruebas (suite **976 passed**, sin
  cambios).
- Rama `feature/galaxy-profile-intelligence`; **sin** commit, push, merge ni deploy.
- **Un solo** entregable escrito: este documento.

---

## 12. Confirmación de invariantes (tras esta misión)

```
dry_run                = True
active_provider        = simulated
profile_source         = offline-sample
profile_api_key        = (vacío)
profile_api_base_url   = (vacío)
suite de pruebas       = 976 passed, 1 warning
```

`git status`: sin cambios nuevos respecto al inicio de la misión (solo el
entregable de esta misión se añade como archivo nuevo).
