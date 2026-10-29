# Misión 36 — GALAXY FREE ACCESS & FIRST REAL PROFILE

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence`
**Fecha (UTC):** 2026-10-28 · consultas entre 22:50Z y 23:05Z
**Entregable único de la misión.** Solo documentación. **No** se creó ninguna
cuenta, **no** se aceptó ningún contrato, **no** se envió ningún formulario,
**no** se compró ningún plan, **no** se solicitó ni imprimió ninguna clave,
**no** se ejecutó ninguna consulta autenticada, **no** se cambió código, pruebas
ni configuración, y **no** hubo commit, push, merge ni despliegue.

> **Veredicto (adelanto):** el **procedimiento oficial de acceso gratuito está
> identificado y documentado**. La **autorización no está confirmada** y el
> **disclaimer del proveedor introduce un riesgo explícito** que el operador debe
> aceptar por escrito. **No hay acceso real** todavía. Se entrega el procedimiento,
> los permisos pendientes, los requisitos de configuración segura y el plan de
> prueba. **No se declara acceso real en ningún momento.**

---

## 1. Fase 1 — Acceso gratuito: proceso oficial

### 1.1 Dónde vive el plan gratuito (evidencia)

El plan gratuito **no** aparece como tarjeta pública en la página de precios. Vive
en el **flujo de *Support Tickets* del panel del desarrollador**. Evidencia
extraída del propio bundle i18n de
`https://developers.freefirecommunity.com/en/pricing`:

```
"planFree":"Free Plan - · Manual approval"
"badgeManual":"Manual"
"billingNoPayment":"No payment"
"planTrialpass":"One-Time Trial Pass - (₹99)"
"planBeginner":"Beginner Plan - (₹299)/mo"
"planDeveloper":"Developer Plan - (₹999)/mo ⭐ Popular"
"planPro":"Pro Plan - (₹2,499)/mo"
"planEnterprise":"Enterprise Plan - Custom Pricing"
```

### 1.2 El formulario oficial de solicitud (evidencia literal)

Del mismo bundle, sección `supportNew` (formulario «Create New Ticket»):

```
"title":"Create New Ticket"
"description":"Submit a support request or API access request…"
"warning":"You can only have one open ticket per category…"
"ticketType":"Ticket Type"
"support":"General Support"
"apiAccess":"API Access Request"          ← el tipo que corresponde
"subject":"Subject"
"descriptionField":"Description"
"yourName":"Your Name"
"city":"City"
"country":"Country"
"apiAccessInfo":"API Access Information"
"selectTier":"Select your preferred growth tier"
"howUseApi":"How will you use the API?"    ← aquí se describe el caso de uso
"preferredPlan":"Preferred Plan"           ← aquí se elige «Free Plan»
"tips":["Be specific…","For API access requests, clearly describe your use case",…]
"tip4":"Check your email for updates on your ticket"
```

### 1.3 Procedimiento oficial, paso a paso

1. **Crear una cuenta de desarrollador** en
   `https://developers.freefirecommunity.com/en/login` (Login / Register).
   → **Pendiente de autorización del usuario. No se hizo.**
2. Entrar al **Dashboard** → **Support Tickets** → **New Ticket**.
3. **Ticket Type:** `API Access Request`.
4. **Subject:** p. ej. «Solicitud de Free Plan para LIKES999 GALAXY».
5. **Description / «How will you use the API?»:** describir el uso previsto
   **sin inventar datos** (ver §1.4).
6. **Preferred Plan:** `Free Plan` (badge *Manual*, *No payment*).
7. **Your Name / City / Country:** datos reales del operador.
8. **Submit Ticket.** El estado queda *Awaiting team response*; la aprobación es
   **manual** y la respuesta llega **por email**.

### 1.4 Datos técnicos preparados para la solicitud (sin inventar nada)

Estos son **hechos verificables del repositorio**. **No** se añaden cifras de
usuarios, tráfico ni finalidad comercial que no existan.

| Campo del formulario | Valor honesto propuesto |
|---|---|
| **Nombre del proyecto** | LIKES999 GALAXY |
| **Tipo de aplicación** | Backend propio (FastAPI) + aplicación Android nativa |
| **Uso previsto** | Consultar el **perfil público** de un jugador por UID para **mostrarlo al propio jugador** en la app (nivel, rango, clan, región). |
| **Endpoint previsto** | `GET /api/v1/info` (perfil) |
| **Regiones** | `BR` (que en FFC cubre BR, US, NA y LATAM) |
| **Volumen previsto** | **Bajo**: consultas puntuales de perfiles, con caché propia de 300 s y límite de peticiones por IP. |
| **Uso de likes** | **No** se envían likes reales; el motor de likes está en **modo simulación** (`dry_run=true`). |
| **Atribución** | Se mostrará que los datos provienen de Free Fire Community API (proveedor no oficial). |
| **Almacenamiento** | Caché **en memoria**, TTL 300 s; no se persiste el perfil de terceros. |
| **Qué NO haremos** | Sin scraping, sin elusión de límites, sin reventa de datos, sin uso de credenciales de jugadores. |

> **Honestidad:** si el operador no conoce el tráfico real, debe decir «aún no
> medido / bajo» en lugar de inventar una cifra.

---

## 2. Fase 2 — Autorización: estado y bloqueos

### 2.1 ¿Se permite consultar perfiles desde una web pública de terceros?

**Parcialmente confirmado, con una advertencia grave.**

- **A favor:** los *Terms of Service* (10/21/2026) **no prohíben** la integración
  por parte de aplicaciones de terceros. Solo exigen uso «fair and reasonable» y
  permiten al proveedor suspender el acceso. La página *About* se presenta como
  «fan-made, independent site» que da servicio a desarrolladores.
- **En contra (hallazgo crítico de esta misión):** el **Disclaimer**
  (10/21/2026) contiene una **advertencia de riesgo explícita**:

  > «⚠️ Risk Warning: • **Using third-party APIs may violate Garena's Terms of
  > Service** • **Your game account may be banned or restricted** • Applications
  > using this API may be removed from app stores • Data accuracy is not
  > guaranteed and may be outdated.»
  >
  > «This is an unofficial service. Use at your own risk.»
  >
  > «Our API provides access to publicly available data… We do not have access to
  > Garena's official servers or databases. All data is sourced through publicly
  > available means and community contributions.»

**Conclusión:** el **proveedor** permite la integración, pero **advierte** que
ello puede **violar los Términos de Garena**. La decisión de asumir ese riesgo es
**del operador**, no del agente. **No está confirmada la autorización de Garena**
(no existe API oficial de Garena; se verificó en misiones previas).

### 2.2 ¿Qué campos están incluidos y `liked` requiere otro endpoint?

- **Campos confirmados en el ejemplo de `/info`:** `basicInfo` (`accountId`,
  `nickname`, `level`, `rank`, `region`, `seasonId`), `captainBasicInfo`,
  `clanBasicInfo`, `creditScoreInfo`, `petInfo`, `profileInfo`, `socialInfo`,
  `diamondCostRes`.
- **`liked`: NO aparece** en el ejemplo documentado de `/info`, ni en ningún
  lugar del payload de la documentación (búsqueda literal: `'liked' NO aparece en
  la doc`).
- **Endpoint `/stats`:** existe y está documentado en el índice de la API
  (`GET /stats`), pero su **ejemplo de respuesta no es visible sin clave**.
- **Incógnita honesta:** la metadata SEO del sitio menciona «likes received» y
  «Account Likes», lo que **sugiere** que el dato existe en algún endpoint, pero
  **no se puede afirmar** que `/info` lo devuelva ni que `/stats` sea el correcto
  **hasta ver una respuesta real**.

> **No se declara `liked` disponible.** Solo se confirmará tras una respuesta real
> que lo contenga.

### 2.3 Límites, caché y atribución

| Aspecto | Estado |
|---|---|
| **Límites del Free Plan** | **No publicados** en la tarjeta (badge *Manual*). Habrá que **preguntarlos en el ticket**. |
| **Política de caché** | **No publicada** por el proveedor (búsqueda de «cache»: sin resultados). Se aplicaría **nuestra** TTL de 300 s. |
| **Atribución** | No hay cláusula explícita de atribución obligatoria; el proveedor se declara «unofficial». **Recomendable** atribuir por prudencia. |
| **Redistribución** | No regulada explícitamente. Riesgo abierto. |

### 2.4 Regiones admitidas y restricciones

- **Regiones documentadas:** tres endpoints regionales — **SG** (SG, ID, ME, VN,
  TH, CIS, EU, TW, MY, PK, BD), **IND** (India) y **BR** (BR, US, NA, LATAM).
- El parámetro `region` es **passthrough** y «never affects authorization».
- **Restricción técnica:** firewall anti-bot — `User-Agent` ≥10 caracteres y sin
  tokens de librerías/bots (`python`, `requests`, `curl`, `bot`, `axios`…). El UA
  por defecto de LIKES999 **ya cumple**.

### 2.5 Bloqueo concreto de la Fase 2

**La autorización no está confirmada.** Faltan dos cosas que **no puede resolver
el agente**:

1. **Decisión del operador** sobre el riesgo del disclaimer (§2.1).
2. **Clave emitida** tras aprobación manual del ticket.

**Conforme a la misión: se documenta el bloqueo y se detiene aquí.** No se avanza
a la Fase 4.

---

## 3. Fase 3 — Preparación segura (auditoría de secretos)

Auditoría del manejo de la clave del proveedor. **Resultado: correcto.**

| Comprobación | Resultado | Evidencia |
|---|---|---|
| ¿Hay `.env` real versionado? | ❌ **No** | `git ls-files` → solo `.env.example` |
| ¿`.env`/`secrets/` en `.gitignore`? | ✅ Sí | `.gitignore`: `.env`, `*.env`, `secrets/`, `*.key`, `*.keystore` |
| ¿La clave se escribe en logs? | ❌ **No** | `grep profile_api_key app/*.py` → solo `config.py` (definición) y `galaxy.py` (uso) |
| ¿Algún endpoint devuelve la clave? | ❌ **No** | `/health` revela `provider`/`dry_run`/`database` (oculto); `describe()` **no** incluye la clave |
| ¿`describe()` expone el secreto? | ❌ **No** | Devuelve `key`, `display_name`, `version`, flags… nunca la credencial |
| ¿La clave va al frontend/APK? | ❌ **No** | Solo el backend la lee; el APK llama a nuestro backend |
| ¿Se pide/imprime en el chat? | ❌ **No** | Regla respetada en todas las misiones |

**Reglas de configuración segura (para cuando exista clave):**

1. La clave se carga **solo** en el `.env` del backend (o gestor de secretos),
   **nunca** en el repositorio, la documentación, el chat ni el frontend.
2. Variables:
   ```bash
   LIKES999_PROFILE_SOURCE=remote-http
   LIKES999_PROFILE_API_BASE_URL=https://developers.freefirecommunity.com/api/v1
   LIKES999_PROFILE_API_KEY=<clave del operador>          # nunca en el repo
   LIKES999_PROFILE_API_USER_AGENT=LIKES999/0.4 (+https://<dominio-real-del-operador>)
   ```
3. **No cambiar la fuente activa en esta misión** (permanece `offline-sample`).

---

## 4. Fase 4 — Prueba posterior condicionada (plan, sin ejecutar)

**Condición de disparo:** el usuario dispone de una clave legítima **y**
autoriza expresamente la prueba. **Hasta entonces, no se ejecuta.**

### Plan de la única consulta

| Paso | Acción |
|---|---|
| 1 | El operador carga la clave en el `.env` del backend (no en el chat). |
| 2 | Cambiar `LIKES999_PROFILE_SOURCE=remote-http` (fuera de esta misión). |
| 3 | **Una sola** consulta: UID `449151906`, región solicitada `BR`. |
| 4 | Registrar por separado **región solicitada** (`BR`) y **región devuelta** (la del payload). |
| 5 | Clasificar el resultado con la taxonomía existente. |

### Taxonomía de resultado (la que ya implementa el núcleo)

- **`real_verificado`** — HTTP 200 + payload parseable con datos de perfil.
- **`muestra`** — respuesta de ejemplo/playground, no de un perfil real.
- **`error`** — 401/403 → `autenticacion`; 429 → `limite_alcanzado`;
  5xx/timeout → `error_temporal`; JSON roto → `respuesta_malformada`.
- **`campo_ausente`** — se pidió el perfil y un campo concreto no vino
  (`no_consultado` = nadie preguntó; `ausente` = preguntado y vacío).

### Regla sobre `liked`

**No se declarará `liked` disponible** salvo que aparezca en una **respuesta real
verificable**. Si `/info` no lo trae, se documentará como `campo_ausente` y se
probará `/stats` **solo** con autorización.

### Qué NO se hará

Sin pruebas de carga, sin consultas repetitivas, sin más de una petición inicial,
sin enviar likes, sin usar UID ajenos.

---

## 5. Entregables de la misión y estado

| Fase | Estado |
|---|---|
| 1 · Procedimiento oficial de acceso gratuito | ✅ **Identificado y documentado** |
| 2 · Autorización | ⛔ **Bloqueada** — pendiente de decisión del operador + clave |
| 3 · Preparación segura | ✅ **Auditada, correcta** |
| 4 · Prueba real | ⏸️ **Planificada, NO ejecutada** |

**Permisos pendientes (para el operador):**

1. Aceptar o rechazar el **riesgo del disclaimer** (§2.1).
2. Autorizar la **creación de cuenta + ticket** de solicitud del Free Plan.
3. Preguntar en el ticket los **límites del Free Plan** y la **política de caché**.
4. Cuando llegue la clave, **autorizar expresamente** la prueba única.

---

## 6. Limitaciones de esta misión

- **No hay acceso real**: sin cuenta, sin clave, sin consulta autenticada.
- **`liked` sin confirmar**: no aparece en la documentación de `/info`.
- **Límites y caché del Free Plan desconocidos**: no publicados.
- **Riesgo del disclaimer no resuelto**: depende del operador.
- **Descubrimiento limitado**: Tavily agotado; Brave dejó de responder.

---

## 7. Restricciones respetadas

- `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
  `profile_source=offline-sample` — **intactos**.
- **Ninguna** cuenta creada; **ningún** contrato aceptado; **ningún** formulario
  enviado; **ninguna** compra; **ninguna** clave solicitada ni impresa.
- **Ninguna** consulta autenticada; **ningún** envío de likes.
- **Ningún** secreto en documentación ni en archivos versionados.
- **Ninguna** modificación de código, pruebas ni configuración.
- **Sin** cambios en `main`; **sin** commit, push, merge ni despliegue.
- **Un solo** entregable: este documento.

---

## 8. Confirmación de invariantes (tras esta misión)

```
dry_run                = True
active_provider        = simulated
profile_source         = offline-sample
profile_api_key        = (vacío)
profile_api_base_url   = (vacío)
suite de pruebas       = 976 passed, 1 warning
```

Hashes de código sin cambios respecto al cierre de la Misión 35
(`profile_source.py c5993a56…`, `galaxy.py eaf1ae47…`, `config.py d9bc4166…`).
