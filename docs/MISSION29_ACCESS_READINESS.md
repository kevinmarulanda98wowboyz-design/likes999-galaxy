# Misión 29 — Verificación de acceso y criterios de producción

> **CORRECCIÓN (M29B, 2026-10-28).** La sección 2.2 y la §3 de este informe
> afirmaban que no existía ningún UID personal en la conversación. **Eso es
> incorrecto.** El usuario **sí** aportó su propio UID (`449151906`) y su prueba
> en el Playground, en el mensaje de la Misión 29B, posterior a este informe. Ver
> `docs/MISSION29B_PLAYGROUND_RECONCILIATION.md`. La decisión de fondo no cambia
> (sigue **bloqueado**), pero el antecedente personal **existe y se conserva**.
> Lo que sigue sin existir es **evidencia técnica** de esa prueba (captura, JSON
> o registro), y por eso su autenticidad de producción **sigue sin verificarse**.

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence` (HEAD `07105b0`)
**Entregable único de la misión.** Investigación documental: **no** se compraron
planes, **no** se crearon cuentas, **no** se solicitó ni imprimió ninguna clave,
**no** se realizaron peticiones nuevas al proveedor, **no** se modificó código ni
base de datos, y **no** se hizo commit, push, merge ni deploy.

> **Decisión recomendada (adelanto):** **BLOQUEADO para una prueba real.**
> Motivo: no existe una clave de producción autorizada ni un UID real con
> consentimiento, y el plan gratuito del proveedor (Playground) prohíbe
> explícitamente el uso en producción y **no emite clave**. La integración está
> lista; lo que falta es una credencial y un UID consentido.

---

## 1. Qué se leyó y qué NO se hizo

**Leído (fuentes internas):** `docs/MISSION28_REAL_PROFILE_SOURCE.md` (entregable
de M28), `docs/MISSION27_GALAXY_PROFILE_INTELLIGENCE.md`, `docs/TEST-PROCEDURE.md`,
`docs/PROVIDER-AUTHORIZATION.md`, `docs/LIMITATIONS.md`, `docs/PROVIDERS.md`,
`docs/evidence/hyperlikesff-public-probe.md`, `docs/evidence/resolve-matrix.md`, y
el código de `backend/app/profile_source.py`, `backend/app/providers/__init__.py`,
`backend/app/config.py`.

**Fuentes externas del proveedor:** las citadas y capturadas en M28
(`developers.freefirecommunity.com`, páginas `/docs` y `/es/pricing`, sonda sin
clave). **En esta misión no se lanzó ninguna petición nueva al proveedor**, tal
como exige la restricción. Todo hallazgo externo se apoya en la captura de M28
(fecha 2026-10-28) y se marca con su nivel de confianza.

---

## 2. Diferencia entre pruebas simuladas y pruebas reales

El repositorio separa con cuidado cuatro categorías. Confundirlas es el error que
la misión pide evitar.

| Categoría | Qué es | Dónde aparece | ¿Es dato real del proveedor? |
|---|---|---|---|
| **UID sintético** | Inventado por el proyecto para pruebas deterministas | `docs/TEST-PROCEDURE.md`, `docs/ANDROID-TEST-CHECKLIST.md` | No |
| **UID real en Playground** | UID que el usuario usó a mano en el Playground del proveedor | Solo citado en la misión M27 | Parcialmente (respuesta de muestra del Playground) |
| **Respuesta de ejemplo** | Bloque de documentación del proveedor | Página `/docs` del proveedor | No (es un ejemplo) |
| **Respuesta real obtenida** | Respuesta auténtica de `GET /api/v1/info` con clave | — | **Ninguna existe** |

### 2.1 UID sintéticos (evidencia: el repositorio los declara sintéticos)

- `docs/TEST-PROCEDURE.md` los tabula explícitamente: "Los UID del catálogo
  offline del proyecto (`100000001`, `200000002`, `999999999`, etc.) son
  **sintéticos**: existen solo dentro del repositorio para que las pruebas sean
  deterministas."
- `docs/ANDROID-TEST-CHECKLIST.md` usa `910000001` y ordena: "Usa **solo UID
  sintéticos** de prueba... Nunca el UID [de un tercero]".
- `docs/evidence/resolve-matrix.md` registra `100000001` como UID de la matriz de
  resolución, con la fuente `offline-catalog`.

No se declara sintético ningún UID sin esta evidencia documental.

### 2.2 UID real en el Playground

> **Corregido en M29B.** Al redactar M29 no existía aún el mensaje de M29B, donde
> el usuario aporta su UID personal `449151906` y los datos que observó en el
> Playground. Ese mensaje es **posterior** a este informe. Lo correcto es:
> **sí existe un UID personal registrado** (`449151906`), aportado por su titular.
> Lo que sigue faltando es **evidencia técnica** de la consulta. Ver
> `docs/MISSION29B_PLAYGROUND_RECONCILIATION.md`.

- **UID personal aportado por el usuario:** `449151906`, identificado por él como
  **su propio UID** (no sintético).
- **Datos observados por el usuario:** nickname `ᴋᴇᴠɪɴ⁹⁹⁹ꫝ`, nivel `75`, likes
  `23705`, región devuelta `US` (habiendo seleccionado `BR`), clan `ᴏɴᴇᴛᴀᴘ⁹⁹⁹☂︎`.
- **Evidencia técnica guardada:** **ninguna** (ver §2.4 y M29B). No hay captura,
  JSON, exportación ni registro de red.
- **Autenticidad de producción:** **no verificada.**

Aparte de ese UID, el otro número que aparece en mensajes de usuario es
`999000001`, que el propio usuario etiqueta como **sintético** ("registró el UID
sintético `999000001`"). Ninguno de los dos se declara real sin evidencia.

### 2.3 Respuesta de ejemplo (documentación del proveedor)

La página `/docs` del proveedor muestra un ejemplo con `accountId: "10000001"`,
`nickname: "Harold"`, `region: "SG"`, etc. Es el **ejemplo de la documentación**,
no una respuesta obtenida. El parser del proyecto lo trata como esquema, no como
dato: las pruebas usan fixtures anonimizadas, nunca ese ejemplo como si fuera real.

### 2.4 Respuestas reales obtenidas del proveedor

**Ninguna.** La única interacción real con el proveedor hasta la fecha es la
sonda **sin clave** de M28, que devolvió un rechazo (`403` / `AUTH_001`), no un
perfil. Por tanto **no existe ninguna respuesta auténtica de perfil** en el
proyecto, y este informe no afirma que exista.

---

## 3. La discrepancia del UID anterior — explicación honesta

> **Corregido en M29B.** Sí existe un UID personal: `449151906`. Lo que sigue
> siendo cierto es que **no hay evidencia técnica** de esa consulta. El detalle
> completo está en `docs/MISSION29B_PLAYGROUND_RECONCILIATION.md`.

1. **Sí hay un UID personal previo: `449151906`**, aportado por su titular en el
   mensaje de M29B. **No** es sintético y **no** se clasifica como tal.
2. **La "discrepancia de región" está documentada como observación del usuario:**
   pidió `BR` en el Playground y la respuesta mostró `region: US`. Esa frase es la
   única fuente, y **no viene acompañada de captura ni del cuerpo de la respuesta**.
3. **Interpretación correcta:** esa observación prueba que **la región solicitada
   y la región devuelta son hechos distintos**; **no** prueba que "BR = US", ni
   que el UID sea de una región concreta. Cualquier conclusión más fuerte sería
   inventada.
4. **Cómo se resolvió en el sistema:** M27 hizo que ambas regiones viajen
   separadas (`requested_region` vs `region`) y que una discrepancia se muestre
   con aviso (`region_mismatch`), sin sustituir una por otra. Eso ya está
   implementado y probado.

Conclusión de la discrepancia: **el UID existe** (`449151906`, aportado por su
titular), pero **la consulta no se puede confirmar técnicamente** porque no hay
captura, JSON ni registro. Queda marcado como **pendiente de validación**, no
como inexistente.

---

## 4. Playground vs. endpoint de producción

Ambos apuntan al mismo host, pero **no son la misma cosa**:

| | **Playground** | **Producción** (`GET /api/v1/info`) |
|---|---|---|
| Autenticación | **No emite clave** ("❌ No API key") | Requiere clave de un plan de pago (`x-api-key`) |
| Datos | "**Sample responses**" | Datos reales del UID |
| Uso | "Testing playground only" | Uso en tu aplicación |
| Producción | "❌ **No production usage**" | Es el uso previsto |
| Cuota | "10 test calls per day" | Según plan |

Fuente: página `/es/pricing` del proveedor, capturada en M28 (confianza: alta,
texto literal).

### 4.1 Puntos que la documentación vigente permite confirmar

| Pregunta de la misión | Respuesta | Confianza |
|---|---|---|
| ¿Qué tipo de clave permite producción? | Una clave **de pago**, emitida por un plan con suscripción. El Playground no emite clave. | Alta (texto de `/es/pricing`) |
| ¿Qué plan habilita producción? | Cualquiera **de pago** con clave: *Beginner*, *Developer*, *Pro*, *Enterprise*, o el *Trial Pass* de pago (500 peticiones). El único que **no** sirve es el Playground gratuito. | Alta para el hecho; el detalle exacto de cada plan debe reconfirmarse al contratar |
| ¿Cuotas y límites? | Ver §4.2 (extraído literalmente de `/es/pricing`). | Alta (capturado) |
| ¿Regiones oficialmente compatibles? | **Solo `sg`, `ind`, `br`** están documentadas para `/info`. `US`/`NA`/LATAM **no** figuran. | Alta (página `/docs`) |
| ¿Se permite integrarlo en una aplicación propia? | **No confirmado.** No se ha leído un ToS del proveedor que autorice explícitamente la integración por terceros ni el uso comercial. **Pendiente.** | Baja — **pendiente** |

### 4.2 Cuotas documentadas (texto literal de `/es/pricing`, capturado en M28)

| Plan | Peticiones/mes | Límite | APIs |
|---|---|---|---|
| Playground | N/A | 10 llamadas de prueba/día | Solo playground, respuestas de muestra, **sin clave, sin producción** |
| Trial Pass | 500 (total, no mensual) | 20/min, 100/hora | Todas las básicas; termina al agotar 500 |
| Beginner | 5.000 | 30/min, 500/hora | Player Info & Stats, Ban Check, Playground |
| Developer | 15.000 | 60/min, 2.000/hora | Todas las de Beginner + Assets/Images + Craftland Map |
| Pro | 50.000 | 120/min, 6.000/hora | Acceso completo |
| Enterprise | 100.000+ | Personalizado | Todas + endpoints personalizados |

Precios: se muestran en **INR/USD** ("Pay in INR/USD"); el Trial de 500
peticiones cuesta **"$1 / ₹99"**. **No se contrató nada** y **no** se fijan aquí
precios de los planes de suscripción (varían y no se capturaron con exactitud).

### 4.3 Puntos que quedan PENDIENTES (no confirmados)

1. **ToS del proveedor para integración de terceros.** No se localizó un ToS que
   autorice explícitamente usar la API dentro de una aplicación propia y para
   fines comerciales. Sin esto, no se puede afirmar que la integración esté
   permitida por contrato.
2. **Precio exacto de cada plan de pago.** Solo se capturó el Trial ($1/₹99).
3. **Si una región no documentada (p. ej. `US`) es aceptable.** El proveedor solo
   documenta `sg`/`ind`/`br`; el comportamiento con `US` no está documentado.
4. **Compatibilidad LATAM real.** No hay evidencia documental; **no se afirma**.

> Recordatorio transversal: el proveedor **no está afiliado a Garena** (lo dice
> en su propio pie de página). Eso es independiente del ToS de Garena que ya
> documenta `docs/PROVIDER-AUTHORIZATION.md`.

---

## 5. Requisitos mínimos para una prueba autorizada

Lista cerrada; sin **todos** los puntos, la prueba no se ejecuta.

1. **`BASE_URL` correcta:** `https://developers.freefirecommunity.com/api/v1`
   (para que el adaptador forme `…/api/v1/info`).
2. **Clave de producción** de un plan de pago, configurada **exclusivamente** como
   secreto del servidor:
   `LIKES999_PROFILE_API_KEY` (variable de entorno / gestor de secretos).
   **Nunca** en el repo, el APK, el frontend, logs ni documentación.
3. **UID real con consentimiento explícito** de su titular, para esa consulta.
4. **Región documentada** (`sg`, `ind` o `br`) como valor de entrada.
5. **Una única petición `GET` de solo lectura** a `/api/v1/info`.
6. **Evidencia redactada**: se registran UID enmascarado, región solicitada,
   región devuelta, `http_status`, latencia y los campos normalizados; **se
   redactan** la clave y cualquier dato personal innecesario.

Además, tal como exige el sistema:

- `LIKES999_PROFILE_SOURCE=remote-http` (activa el adaptador de solo lectura).
- Un `User-Agent` de aplicación conforme al firewall
  (`LIKES999_PROFILE_API_USER_AGENT`, por defecto ya válido).
- Sin `BASE_URL` **y** clave juntas, el adaptador responde `no_consultado` y **no
  abre socket**.

**Coste confirmado:** el mínimo para una clave válida es un **plan de pago**
(el Trial de 500 peticiones cuesta **$1 / ₹99**). El Playground gratuito **no
sirve**. No se compró nada.

---

## 6. Región solicitada vs. devuelta — cómo se registran sin alterar los datos

El sistema **ya** implementa esto (M27) y no requiere cambios:

- `ProfileFetch.requested_region` guarda **lo que pidió el llamador**.
- `ProfileFetch.region` guarda **lo que devolvió el proveedor** (dentro del
  payload, `basicInfo.region`).
- `ProfileFetch.region_mismatch` es `True` **solo** cuando ambas se conocen y
  difieren (comparación en mayúsculas, sin espacios).
- La respuesta pública expone ambas (`requested_region` y `region`) y añade una
  `region_note` explicando la discrepancia; **nunca** sustituye una por otra.
- El adaptador **no impone** ninguna lista de regiones (registra las documentadas
  en `documented_regions` como metadato). Si el proveedor contesta con `US` a una
  consulta `BR`, se muestran ambas.

Verificado en M28 por prueba unitaria y por E2E contra un socket real (BR
solicitada → US devuelta, `mismatch=True`). En esta misión **no** se ejecutó nada
nuevo; se cita la evidencia ya existente.

---

## 7. Verificación de invariantes (tarea 6)

Comprobado **sin modificar nada**:

```
LIKES999_DRY_RUN   -> True
LIKES999_PROVIDER  -> simulated
profile_source     -> offline-sample   (por defecto: sin red)
```

- El único proveedor registrado por defecto es `simulated`
  (`backend/app/providers/__init__.py`: `register(SimulatedProvider())`).
- La puerta de envío real (`dispatch_allowed`) es **fail-closed**: exige
  `performs_real_side_effects` **y** `authorized` **y** `authorization_reference`.
  Ningún adaptador real está registrado, así que **no hay envío real posible**.
- La fuente de perfiles es **independiente** del proveedor de likes.
- Hashes de los archivos de M28 re-verificados: **sin cambios** (mismos valores
  que en `docs/MISSION28_REAL_PROFILE_SOURCE.md` §8).

**No se cambió ninguno de estos valores.**

---

## 8. Lista de pendientes

| # | Pendiente | Bloquea | Se resuelve con |
|---|---|---|---|
| 1 | Clave de producción autorizada | La prueba real | Contratar un plan de pago (o Trial de pago) |
| 2 | UID real con consentimiento | La prueba real | El titular ya aportó su UID `449151906`; falta que consienta la consulta de producción |
| 3 | ToS del proveedor que permita integración de terceros | La legalidad de integrar | Leer/aceptar el ToS del plan contratado |
| 4 | Confirmar si una región no documentada (`US`) es aceptable | El selector definitivo | Documentación del proveedor o prueba controlada |
| 5 | Evidencia real antes/después | El criterio de aceptación 9 | Una vez existan 1 y 2 |
| 6 | Precios exactos de los planes de pago | Solo presupuesto | Página de precios al contratar |

---

## 9. Decisión recomendada

**BLOQUEADO para una prueba real.**

**Por qué:**

1. **No hay clave de producción autorizada** en el entorno, y el Playground
   **no emite clave** y **prohíbe el uso en producción** (texto literal del
   proveedor). Usarlo en producción violaría sus condiciones.
2. **Falta el consentimiento explícito para una consulta de producción.** El
   usuario ya aportó su UID personal (`449151906`), pero lo que existe es su
   prueba en el Playground, **sin evidencia técnica guardada**; no hay una
   autorización registrada para ejecutar la consulta de producción.
3. **No se ha confirmado** que el ToS del proveedor permita la integración por
   terceros.

**Qué sí está listo (no bloqueado):**

- El adaptador de solo lectura está **implementado y verificado** de extremo a
  extremo contra el contrato documentado (M28: 939 pruebas, E2E sobre socket real).
- La honestidad de `is_real_data` es correcta: un `403`/timeout/`404` **no** se
  marca como dato real.
- Región solicitada vs. devuelta se registran sin alterar los datos.
- El envío real de likes sigue **deshabilitado** (`dry_run=True`,
  `provider=simulated`).

**Conclusión:** el sistema está **listo para ejecutar la prueba real en cuanto
exista (1) una clave de un plan que autorice producción y (2) un UID consentido**.
Mientras no existan, la postura correcta es **no** ejecutar y **no** simular que
se ejecutó. Este informe **no** afirma que la integración funcione con datos
reales, porque no hay ninguna respuesta auténtica del proveedor.
