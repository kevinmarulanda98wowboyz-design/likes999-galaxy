# Misión 30 — Free Profile API Discovery

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence` (HEAD `07105b0`)
**Entregable único de la misión.** Solo documentación. **No** se implementó ni
envió ningún like, **no** se solicitó ni imprimió ningún secreto, **no** se
compró ningún plan, **no** se modificó código ni base de datos, y **no** se hizo
commit, push, merge ni deploy.

> **Decisión recomendada (adelanto):** **B — candidata prometedora que requiere
> verificación.** `GamesKinbo` (`api.gameskinbo.com`) es la única candidata con
> documentación pública completa, endpoint de consulta por UID, plan **gratuito
> real** y regiones que cubren nuestra allowlist (BR, SAC, US, NA). **No se
> declara funcional**: no se ha ejecutado ninguna consulta autenticada, y hay
> puntos sin confirmar (licencia, autorización de integración por terceros y
> evidencia de datos reales). Clasificación final: **pendiente de verificación**.

---

## 1. Método y límites

- **Fuentes consultadas:** páginas públicas de documentación (lectura `GET`, sin
  credenciales), metadatos y READMEs vía **API de GitHub**, y auditoría de código
  fuente público.
- **Sonda diagnóstica:** se hizo **una única** petición sin clave al endpoint
  documentado de GamesKinbo, con `uid=0` (no es un UID real), solo para leer el
  código HTTP. No se usó ninguna clave, ninguna cuenta y ningún UID de terceros.
- **No se probó** ningún envío de likes, ni se usaron credenciales ajenas, ni se
  ejecutó ningún repositorio con secretos incrustados.
- La búsqueda web general (Tavily) estaba **agotada**; se usó la **API de GitHub**
  como fuente primaria reproducible. Se indica cuando una ausencia es limitación
  del entorno y no prueba de inexistencia.

---

## 2. Tabla comparativa de candidatas

| # | Candidata | URL | Consulta por UID | Datos reales vs. ejemplo | Regiones | Gratis | Clave/registro | Licencia / integración | Evidencia reproducible | Veredicto |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **GamesKinbo API** | `api.gameskinbo.com` | **Sí** — `GET /ff-info/get?uid=&region=` | Documenta ejemplo; **no probado con datos reales** | BD, IND, **BR, US, SAC, NA**, TH, ID, SG, PK (16+ declaradas) | **Sí, plan Free $0** (50 llamadas/mes, 5/min) | **Sí**: `x-api-key`; registro por login (sin tarjeta) | **No declarada**; sitio principal afirma ser «Garena authorized seller» | **Sí parcial**: cliente de terceros auditable (`lwprfs`) + sonda 401 | **B — prometedora, pendiente de verificación** |
| 2 | **siambhau/FreeFireApi** | `siambhau.eu.cc` | Sí — `/freefireinfo/bhau?uid=&region=&key=` | Documenta ejemplo; no probado | BD, IND, BR, US, SAC, NA… | Parcial: «Player Info group is FREE»; clave gratis vía Telegram | Sí: `key` (Telegram) | **Sin licencia** (todos los derechos reservados) | Repositorio **solo frontend** (TypeScript); el backend no es auditable | **B/C — requiere verificación; backend opaco** |
| 3 | **lwprfs/freefire-player-info** | GitHub | Sí — cliente de GamesKinbo | **Cliente real** de la API #1 | Hereda las de GamesKinbo | El del proveedor | Hereda | **Sin licencia** declarada | Código real auditable (llama a `/ff-info/get`) | **No es proveedor**: es evidencia de que #1 existe |
| 4 | **LokayaFx/FreeFire-Idinfo** | `freefire-idinfo.vercel.app` | Sí — `/player-info?uid=` | Devuelve datos de perfil | `BD IND SG VN TH BR US NA SAC ID RU TW ME PK CIS EUROPE` | El repositorio es libre, pero… | Ninguna para el cliente; usa **credenciales invitado en servidor** | **Sin licencia** | Código auditable | **DESCARTE** — usa `ffmconnect...garenanow.com/oauth/guest/token/grant` con `client_secret` incrustado (internals de Garena) |
| 5 | **Nepcoder-coder/freefireinfo** | `freefireinfo.ct.ws` | Sí — PHP + Worker | No probado | SG, BR, IN, etc. | Sitio gratuito | Ninguna aparente | **Sin licencia** | Código PHP auditable; llama a un **Worker de terceros** (`nepcoderapis.workers.dev`) | **B/C** — depende de un worker opaco, sin ToS |
| 6 | **ravi252/Freefireapi** | `api2.nftoken.info` | Sí — `/player-info?uid=` | Documenta ejemplo | Auto-detecta | Sí, «no API key required» | Ninguna | **Sin licencia** | Código no visible | **DESCARTE** — el README admite «internal Garena endpoints and protobuf decoding» |
| 7 | **xpowner99090/FreeFire-UID-API** | Vercel | Sí — `/xp-opu?uid=` | Solo **nickname** | No documentadas | Sí | Ninguna | **Sin licencia** | Código mínimo | **Insuficiente** — solo devuelve el apodo, sin likes/nivel/clan |

**Nota de honestidad:** ninguna candidata ha sido probada con una consulta
autenticada real en esta misión. La columna «datos reales vs. ejemplo» refleja lo
que **documenta** cada fuente, no lo que hemos verificado.

---

## 3. La candidata destacada: GamesKinbo API

### 3.1 URL y documentación (verificado: HTTP 200)

| Recurso | URL | Estado |
|---|---|---|
| Landing de la API | `https://api.gameskinbo.com/` | **200** |
| Documentación | `https://api.gameskinbo.com/documentation` | **200** (pública, sin login) |
| Política de privacidad | `https://api.gameskinbo.com/privacy-policy` | **200** |
| Sitio principal | `https://gameskinbo.com/` | **200** |
| Términos del sitio | `https://gameskinbo.com/terms` | **200** |

### 3.2 Endpoint, método, parámetros y auth (documentado)

```
Base URL : https://api.gameskinbo.com
Endpoint : GET /ff-info/get
Params   : uid (requerido), region (opcional: BD, IND, BR, US, TH, ID, SG, PK, …)
Auth     : header x-api-key
Uso      : GET /api/usage  → {used, limit, remaining, plan}
```

### 3.3 Campos documentados (ejemplo de la propia documentación)

```
AccountInfo        : AccountName, AccountLevel, AccountEXP, AccountRegion,
                     AccountLikes, AccountLastLogin, AccountCreateTime, AccountSeasonId
AccountProfileInfo : BrMaxRank, BrRankPoint, CsMaxRank, CsRankPoint
```

Cubre lo que pide la misión: **nickname, nivel, likes, rango BR, rango CS, puntos
de ranking y temporada**. La documentación muestra `…` tras esos bloques, así que
**no se afirma** que incluya clan, apariencia o pet (no están en el ejemplo
visible). **Pendiente de confirmar.**

### 3.4 Regiones (documentado, con matiz importante)

La documentación lista: `BD, IND, BR, US, SAC, NA, TH, ID, SG, PK`.

> «If Region is not BD, than use region string for faster response.»
> «If not provided, it tries BD region first. If the primary region fails, it
> automatically tries all other regions in parallel.»

**Intersección con nuestra allowlist (`BR, SAC, US, NA`): las cuatro aparecen
documentadas.** Esto es lo mejor que hemos visto en todo el proyecto. **Pero** el
comportamiento real de esas cuatro regiones **no está probado** — el proveedor
dice que reintenta en paralelo, lo que puede devolver un perfil de otra región.
Nuestra regla de "región solicitada vs. devuelta" ya cubre ese caso.

### 3.5 Gratuidad y límites (documentado)

| Plan | Precio | Límite | Velocidad |
|---|---|---|---|
| **Free** | **$0/mes** | **50 llamadas/mes** | 5 req/min |
| Basic | $1.9/mes | 3.000/mes | 30 req/min |
| Pro | $4.9/mes | 10.000/mes | sin límite |
| Enterprise | personalizado | ilimitado | dedicado |

Requiere **registro** (login) para obtener la clave; **no requiere tarjeta** para
el plan Free. Errores documentados: `401` sin clave, `429` por límite de
velocidad, `429` por cuota agotada, `402` por UID inválido.

### 3.6 Sonda diagnóstica ejecutada (sin clave, sin UID real)

```
$ curl -A "<UA de navegador>" "https://api.gameskinbo.com/ff-info/get?uid=0"
HTTP 401
{"error":"API key required. Please provide x-api-key header."}
```

Lectura: el servicio está **vivo**, el endpoint **existe** y **exige clave**,
exactamente como documenta. **No** es prueba de que devuelva datos reales: sin
clave no hay perfil.

### 3.7 Evidencia de funcionamiento (indirecta, reproducible)

`lwprfs/freefire-player-info` (GitHub, Python) es un **cliente real** que llama
literalmente a:

```python
requests.get("https://api.gameskinbo.com/ff-info/get", headers={"x-api-key": …},
             params={"uid": uid, "region": region})
```

Es decir: existe **código de terceros auditable** que usa el endpoint documentado.
**No** es prueba de que los datos sean reales, pero sí de que el contrato existe y
es consumido. (El repositorio **no tiene licencia declarada**.)

### 3.8 Términos y autorización (el punto débil)

- La **política de privacidad** de la API afirma que solo sirve datos públicos y
  que «fully comply with Garena's terms of service». Es una **afirmación del
  proveedor**, no una verificación nuestra.
- El **sitio principal** se presenta como «an official Garena authorized seller»
  (top-up de diamantes). Es una afirmación comercial; **no se ha verificado** ni
  se toma como autorización para integrar la API de perfiles en una aplicación
  propia.
- **No existe** una página de términos **de la API** (`/terms` de la API → 404).
  Solo hay términos del **sitio de top-up**, que **no** mencionan integración de
  la API por terceros.
- **Conclusión:** la autorización para **integrar la API en LIKES999** es
  **PENDIENTE**. No se inventa permiso.

### 3.9 Riesgos

| # | Riesgo | Detalle |
|---|---|---|
| R1 | **Dependencia de un proveedor no oficial** | El propio ecosistema no está afiliado a Garena de forma verificada por nosotros. |
| R2 | **Cuota gratuita mínima** | 50 llamadas/mes no permiten pruebas continuas; agotarla bloquea el mes. |
| R3 | **Región resuelta ≠ región solicitada** | El reintento en paralelo puede devolver otra región; el sistema ya lo registra, pero hay que vigilarlo. |
| R4 | **Licencia/ToS sin declarar para integración** | No hay permiso escrito; integrarlo sin más sería una decisión del operador, no una autorización. |
| R5 | **Datos reales no verificados** | No hay ninguna consulta autenticada que demuestre datos de perfil auténticos. |
| R6 | **Sin cláusula de disponibilidad/SLA** | «99.9% uptime» es texto de marketing, no un compromiso. |
| R7 | **Privacidad** | Aunque solo sirva datos públicos, se transmite un UID de terceros a un servicio externo; exige base legal (ya tratado en `docs/RESEARCH.md`). |

---

## 4. Fuentes consultadas

| Fuente | Tipo | Fecha de consulta | Resultado |
|---|---|---|---|
| `https://api.gameskinbo.com/` | Documentación pública | 2026-10-28 | 200 — plan Free $0, 16+ regiones |
| `https://api.gameskinbo.com/documentation` | Documentación pública | 2026-10-28 | 200 — endpoint, params, auth, errores, regiones |
| `https://api.gameskinbo.com/privacy-policy` | Política | 2026-10-28 | 200 — «solo datos públicos», afirma cumplir ToS de Garena |
| `https://api.gameskinbo.com/ff-info/get?uid=0` | Sonda sin clave | 2026-10-28 | **401** `API key required` |
| `https://gameskinbo.com/` | Sitio principal | 2026-10-28 | 200 — top-up; «Garena authorized seller» |
| `https://gameskinbo.com/terms` | Términos del sitio | 2026-10-28 | 200 — no mencionan integración de la API |
| API de GitHub (búsqueda + READMEs) | Repositorios | 2026-10-28 | Candidatas #2–#7 |
| `lwprfs/freefire-player-info` (`core/api.py`, `main.py`) | Código auditable | 2026-10-28 | Cliente real de `api.gameskinbo.com` |
| `LokayaFx/FreeFire-Idinfo` (`app.py`) | Código auditable | 2026-10-28 | **Usa internals de Garena + `client_secret`** |
| `docs/LATAM-PROVIDER-RESEARCH.md`, `docs/RESEARCH.md` | Investigación previa del proyecto | — | Contexto de candidatas anteriores |

**Limitación:** Tavily agotado y sin buscador web general; la ausencia de más
candidatas es una limitación del entorno, no una prueba de que no existan.

---

## 5. Costes y límites confirmados

| Punto | Confirmado | Base |
|---|---|---|
| Plan gratuito de GamesKinbo: $0, 50 llamadas/mes, 5/min | **Sí** | Documentación + landing |
| Requiere clave (`x-api-key`) y registro | **Sí** | Documentación + sonda 401 |
| Regiones documentadas incluyen BR, US, SAC, NA | **Sí** | Documentación |
| Precios de pago ($1.9 / $4.9) | **Sí, publicados** | Landing |
| Que devuelva **datos reales** | **No confirmado** | No hay consulta autenticada |
| Que los términos **autoricen** la integración | **No confirmado** | No hay términos de API |
| Licencia del cliente `lwprfs` | **No declarada** | Metadatos de GitHub |

---

## 6. Recomendación

### B — Candidata prometedora que requiere verificación

**`GamesKinbo` (`api.gameskinbo.com`)** es la mejor opción encontrada y la única
que cumple simultáneamente:

- documentación pública **completa** (endpoint, params, auth, errores, regiones);
- **plan gratuito real** ($0, 50 llamadas/mes) que no exige tarjeta;
- regiones que **cubren nuestra allowlist** (BR, US, SAC, NA);
- un **cliente de terceros auditable** que usa el contrato documentado.

**Pero no se puede clasificar como A (lista para prueba autorizada)** porque
faltan tres cosas que **no se pueden dar por hechas**:

1. **Evidencia de datos reales** — no hay ninguna consulta autenticada. Sin eso,
   no se afirma que devuelva perfiles reales.
2. **Autorización de integración** — no hay términos de API que permitan
   integrarla en una aplicación propia; la afirmación «Garena authorized seller»
   es del sitio de top-up y **no** se ha verificado.
3. **Licencia del cliente** — `lwprfs` no declara licencia; no se puede reutilizar
   su código.

### Qué haría falta para pasar a A

1. Obtener una clave del **plan Free** (registro propio, sin coste) — **acción del
   operador**, no de esta misión.
2. Ejecutar **una** consulta de solo lectura con un UID **propio y consentido**
   (p. ej. el `449151906` de M29B) y **una** región documentada (`BR`).
3. Guardar la evidencia redactada (código HTTP, campos, región solicitada vs.
   devuelta) y compararla con lo observado en el Playground.
4. Confirmar por escrito, con el proveedor, si **autoriza** el uso desde una
   aplicación de terceros.
5. Solo entonces, y **con el envío de likes siempre desactivado**, evaluar
   integrar el adaptador `remote-http` (que ya está preparado).

### Descartadas (resumen de por qué)

- **LokayaFx / ravi252**: usan **internals de Garena** con `client_secret` o
  protobuf reverso → viola las reglas del proyecto. **Descarte duro.**
- **siambhau / Nepcoder**: dependen de un backend **opaco** no auditable, sin
  licencia; el «gratis» pasa por Telegram o por un worker de terceros.
- **xpowner99090**: solo devuelve el nickname; insuficiente.

---

## 7. Estado de invariantes (verificado, sin cambios)

```
LIKES999_DRY_RUN        -> True
LIKES999_PROVIDER       -> simulated
profile_source          -> offline-sample   (sin red por defecto)
LIKES999_PROFILE_API_KEY-> ''               (no configurada)
```

- **No** se implementó ni envió ningún like.
- **No** se modificó código, configuración ni base de datos.
- **No** se hizo commit, push, merge ni deploy; `main` intacta.

---

## 8. Conclusión

Existe **una candidata gratuita prometedora** —`GamesKinbo`— con documentación
pública, endpoint por UID, plan Free y cobertura de nuestra allowlist. **No se
presenta como funcional**: no hay consulta autenticada, no hay datos reales
verificados y no hay autorización de integración confirmada. La clasificación
correcta es **B (pendiente de verificación)**, con un camino corto y concreto
para pasar a A cuando el operador obtenga una clave gratuita y consienta la prueba
con su propio UID.
