> SUPERADO 2026-12-11: "DESCARTAR" aplica solo a la vía de pago con autorización escrita. La vía por observación queda abierta (ADR-0007).

# Misión 37 — LIKES PROVIDER AUDIT

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence`
**Fecha (UTC):** 2026-10-28 · consultas entre 23:10Z y 23:35Z
**Entregable único de la misión.** Solo documentación. **No** se compró ningún
plan, **no** se generó ningún pedido, **no** se envió ningún like, **no** se usó
ningún UID ajeno, **no** se solicitó ni entregó ningún archivo de cuenta
invitada, contraseña, cookie ni token, **no** se hizo ingeniería inversa, **no**
se modificó código ni configuración, y **no** hubo commit, push, merge ni deploy.

> **Veredicto (adelanto):** de los tres candidatos, **uno es `CANDIDATO PARA
> PRUEBA AUTORIZADA`** (EMON AXC, por su contrato de idempotencia y su endpoint
> `GET /like`), **uno es `INVESTIGAR MÁS`** (THORYXFF, con antes/después
> verificable pero **sin regiones BR/US/NA/SAC** y sin precios publicados) y
> **uno es `DESCARTAR`** (HL Gaming, porque su vía gratuita exige **entregar
> archivos de cuentas invitadas de terceros**, prohibido por política).
> **Ningún proveedor tiene funcionamiento real verificado** — solo hay
> documentación y sondas no destructivas.

---

## 1. Enlaces y fecha de consulta

| # | Proveedor | URL consultada | HTTP | Fecha (UTC) |
|---|---|---|---|---|
| 1 | **THORYXFF** | `https://fflike.in/api-docs` | 200 | 2026-10-28 |
| 1b | THORYXFF (home) | `https://fflike.in/` | 200 | 2026-10-28 |
| 1c | THORYXFF (regiones) | `https://fflike.in/api/regions` | 200 | 2026-10-28 |
| 1d | THORYXFF (términos) | `https://fflike.in/terms` | 200 | 2026-10-28 |
| 1e | THORYXFF (privacidad) | `https://fflike.in/privacy-policy` | 200 | 2026-10-28 |
| 2 | **HL Gaming** | `https://www.hlgamingofficial.com/p/free-fire-likes-generator-api.html` | 200 | 2026-10-28 |
| 3 | **EMON AXC** | `https://api.freefirelike.com/` | 200 | 2026-10-28 |
| 3b | EMON AXC (docs) | `https://api.freefirelike.com/docs` | 200 | 2026-10-28 |
| 3c | EMON AXC (novedades) | `https://api.freefirelike.com/whats-new` | 200 | 2026-10-28 |

---

## 2. Tabla comparativa

| Criterio | **THORYXFF** | **HL Gaming** | **EMON AXC** |
|---|---|---|---|
| Dominio activo | ✅ `fflike.in` | ✅ `hlgamingofficial.com` | ✅ `api.freefirelike.com` |
| Documentación de likes | ✅ `/api-docs` | ✅ página dedicada | ✅ `/docs` |
| Endpoint de envío | ✅ `POST /api/send` | ✅ `/main/games/freefire/likes/api` | ✅ `GET /like` |
| Auth | **coupon** (código) | **useruid + api** (clave) | **key** (API key) |
| Región requerida | ✅ (`region`, obligatorio) | ✅ (`region`, obligatorio) | ❌ **no existe región** |
| **Regiones BR/US/NA/SAC** | ❌ **NO** (`/api/regions`: IND, BD, ID, ME, VN, TH, PK, SG, EU, TW) | ⚠️ ejemplo usa `PK`; no enumera; se deduce amplia | ❌ **no aplica** |
| Antes/después en respuesta | ✅ `LikesbeforeCommand`/`LikesafterCommand` | ✅ `LikesBeforeCommand`/`LikesAfterCommand` | ❌ no documentado |
| Idempotencia declarada | ⚠️ no documentada | ⚠️ `status:2 = already claimed` (anti-doble) | ✅ **explícita** (request IDs, resend, dedup) |
| Límites | 220 likes/día por cupón | 100 likes/UID/24h | ✅ `/details` (daily/monthly) |
| Precio | ⚠️ no publicado en las páginas | ⚠️ no publicado; "solo planes pagos" | ❌ **no publicado** |
| Cuota gratuita | ❌ no documentada | ❌ likes API solo en planes pagos | ❌ no documentada |
| Términos de uso | ✅ `/terms` (27/10/2026) | ✅ (restrictivos) | ❌ **404 en todas las rutas** |
| Privacidad | ✅ **nunca pide contraseña** | ⚠️ avisa de no exponer clave | ❌ **404** |
| Permite integración 3.º | ⚠️ no lo prohíbe (coupon por código) | ⚠️ con dominio en whitelist | ⚠️ no declarado |
| Depende de cuentas invitadas | ❌ no | ✅ **SÍ** (vía gratuita: 50+ archivos) | ❌ no |
| Riesgo para cuentas | ⚠️ bajo (solo UID) | ⚠️ medio | ⚠️ desconocido |
| **Funcionamiento real verificado** | ❌ **no** | ❌ **no** | ❌ **no** |
| **Recomendación** | **INVESTIGAR MÁS** | **DESCARTAR** | **CANDIDATO PARA PRUEBA AUTORIZADA** |

---

## 3. Evidencia confirmada frente a afirmaciones no verificadas

### 3.1 THORYXFF (`fflike.in`)

**Confirmado (sonda y documentación):**

- `POST /api/send` documentado con cuerpo `{uid, coupon, region}`.
- Respuesta de éxito documentada con **`LikesbeforeCommand` / `LikesafterCommand` /
  `LikesUsed` / `CouponRemaining`** → permite verificación antes/después **si el
  proveedor devuelve datos reales**.
- `GET /api/check-coupon?code=…` documentado (validar cupón y saldo).
- **Sonda `GET /api/regions` (sin credenciales) → 200.** Lista real de regiones
  activas: **IND, BD, ID, ME, VN, TH, PK, SG, EU, TW**. **NO incluye BR, US, NA
  ni SAC.**
- **Sonda `POST /api/send` con cuerpo vacío → 200 `{"success":false,"msg":"Missing fields"}`**
  (no se envió nada; el servidor rechaza por campos ausentes).
- Términos (27/10/2026): **cupón tipo efectivo**, **máx 220 likes/día por cupón**,
  pago por UPI (IND) o Binance Pay (USDT, no-IND), entrega 6:30–10:00 IST.
- Privacidad: **«We never ask for your Free Fire password, game login, OTP, bank
  login, card number or UPI PIN»** → **no** depende de cuentas invitadas.

**No verificado / ausente:**

- **Precio no publicado** en las páginas legales; hay `/buy-coupon` y `/pricing`
  pero el contenido de precios no se renderiza sin JS.
- **Sin cuota gratuita** documentada.
- **`region` obligatorio y sin BR** → incompatible con nuestra allowlist actual.
- No hay evidencia de un envío real (no se enviaron likes).

**Conclusión:** técnicamente sólido (antes/después + cupones), **pero no cubre
LATAM/BR** y **no publica precios**. → **INVESTIGAR MÁS.**

### 3.2 HL Gaming Official

**Confirmado:**

- Endpoint `/main/games/freefire/likes/api` documentado (GET y POST).
- Auth por **`useruid` + `api`** (clave secreta), región obligatoria.
- Respuesta con **`LikesBeforeCommand`/`LikesAfterCommand`/`LikesGivenByAPI`** y
  `usage.remainingToday`; `status:1` éxito, `status:2` ya reclamado.
- Cuota: **100 likes/UID/24 h**; **25 requests/día en el plan free** (que **no**
  incluye likes).
- **Aviso de seguridad explícito:** no exponer `useruid`/`api` en código cliente.

**Hallazgo que obliga al descarte:**

> «The Free Fire Likes Generator API is normally available only on paid plans…
> However, you can receive **5 months of free access by providing us with 50+
> valid Free Fire guest accounts files**.»

Es decir, su vía gratuita **exige entregar archivos de cuentas invitadas de
terceros** — exactamente lo que la misión **prohíbe** recopilar o entregar.
Además, sus términos generales **exigen permiso escrito previo** (verificado en
Misiones 33/34).

**Conclusión:** **DESCARTAR.** La vía gratuita es inadmisible por política, y la
vía legítima (plan de pago) no tiene precio publicado.

### 3.3 EMON AXC (`api.freefirelike.com`)

**Confirmado (documentación + sondas):**

- `GET /like?key=&uid=&like=` (paquete de likes, por defecto 100; `day` opcional
  para programación 1–365 días).
- Endpoints de operación: `/track`, `/details`, `/states`, `/statesraw`,
  `/api/stats/time_series`, `POST /api/logs/{id}/resend`.
- **Idempotencia declarada explícitamente:** «Request IDs can replay an existing
  response without sending or charging twice», «Same-key requests are
  serialized», «scheduled days are claimed safely».
- **Sonda `GET /details` sin key → 422** `{"detail":"key query parameter is required"}`.
- **Sonda `GET /like` sin key → 422** `{"detail":"key and uid query parameters are required"}`.
- **Sonda `GET /like?key=INVALID_TEST_KEY&uid=0&like=100` → 200
  `{"status":2,"message":"Invalid Key","LikesGivenByAPI":0,"sent":0,"used_backup":false}`**
  → **rechazó la clave y no envió nada** (uid=0, clave inválida).
- Límites visibles vía `/details` (daily/monthly/remaining/expiry).

**No verificado / ausente:**

- **Sin `region`** en su API → no hay control regional; la región la resolvería el
  upstream del proveedor, fuera de nuestro control.
- **Sin términos, privacidad ni precios** (`/terms`, `/privacy`, `/pricing` → 404).
- **Sin cuota gratuita** documentada.
- No devuelve antes/después en `/like` (solo `sent`, `LikesGivenByAPI`).
- No hay evidencia de un envío real.

**Conclusión:** el contrato de idempotencia y el modelo de paquetes encajan bien
con nuestro *gateway*, **pero** falta lo legal (sin ToS/privacidad) y la región.
→ **CANDIDATO PARA PRUEBA AUTORIZADA**, *condicionado* a resolver esos dos puntos.

---

## 4. Costos y requisitos conocidos

| Proveedor | Coste documentado | Requisitos | Reembolso |
|---|---|---|---|
| **THORYXFF** | **No publicado** (cupones por UPI/Binance) | Cupón + UID + región (sin BR) | No localizado |
| **HL Gaming** | Likes **solo en planes pagos**; precio no publicado | `useruid`+`api`+región+UID; whitelist de dominio | No localizado |
| **EMON AXC** | **No publicado** | `key` + `uid` (+ `like`/`day`) | No localizado |

**Ningún proveedor publica una cuota gratuita legítima.** Los tres operan por
crédito prepago o suscripción.

---

## 5. Riesgos, condiciones y datos que faltan

| # | Riesgo / dato faltante | Afecta a |
|---|---|---|
| R1 | **Sin funcionamiento real verificado** (solo docs + sondas) | Todos |
| R2 | **Sin precios publicados** | Todos |
| R3 | **Sin términos de uso / privacidad** | EMON AXC |
| R4 | **Sin regiones BR/US/NA/SAC** | THORYXFF (confirmado); EMON (no aplica) |
| R5 | **Vía gratuita exige archivos de cuentas invitadas** | HL Gaming → descarte |
| R6 | **Riesgo para cuentas de jugadores** (ToS de Garena) | Todos |
| R7 | **Permiso de integración por web de terceros no declarado** | EMON AXC, THORYXFF |
| R8 | **Sin antes/después en `/like`** (dificulta verificación independiente) | EMON AXC |
| R9 | **Antes/después es una *afirmación* del proveedor**, no una medición | THORYX, HL |

**Ningún proveedor demuestra funcionamiento real.** Un HTTP 200 o un
`success: true` no prueban que se hayan añadido likes (regla de misiones previas).

---

## 6. Revisión técnica del proyecto (adaptador y pruebas existentes)

Auditoría del pipeline de likes (`backend/app/providers/`):

| Requisito de la misión | Estado en el código | Evidencia |
|---|---|---|
| **Interfaz del proveedor** | ✅ `LikeProvider` (ABC) con `read_counter` + `request_likes` | `providers/base.py` |
| **Capacidades explícitas** | ✅ `Capability` + `ProviderCapabilities`; **silencio = no** | `providers/capabilities.py` |
| **Validación de UID y región** | ✅ `check_region`; región no declarada → rechazo | `providers/gateway.py:130` |
| **Idempotencia / duplicados** | ✅ `check_retry` exige `IDEMPOTENCY`; `status:2`/`already claimed` contemplado | `gateway.py:210,255` |
| **Límites, timeout, reintentos seguros** | ✅ `ErrorClass`; **resultado incierto nunca se reintenta** | `gateway.py:71` |
| **Auditoría sin secretos** | ✅ La clave nunca entra en `raw_response` | `test_provider_integration.py:201` |
| **Éxito / rechazo / desconocido** | ✅ `ACEPTADO` ≠ confirmado; `INCIERTO` nunca se vuelve éxito | `base.py:34`, `gateway.py:22` |
| **Protección contra abuso** | ✅ Registro rechaza proveedor con contraseña o autorización sin referencia | `providers/__init__.py:38` |
| **Verificación independiente** | ✅ Solo `INDEPENDENT_VERIFICATION` permite confirmar | `gateway.py:272` |
| **Pruebas con mocks** | ✅ `test_gateway.py` + `test_provider_integration.py` | 976 passed |
| **Sin proveedor real activo** | ✅ Registro por defecto: **solo `simulated`** | `providers/__init__.py:108` |

**Trabajo necesario para integrar un proveedor aprobado** (no ejecutado en esta
misión):

1. Rellenar en `TemplateLikeProvider` **solo tres cosas**: `base_url`,
   `authorized`, `authorization_reference`, y los dos caminos HTTP
   (`read_path`, `dispatch_path`).
2. Declarar `ProviderCapabilities` reales (regiones, paquetes, `IDEMPOTENCY`,
   `STATUS_QUERY`, `INDEPENDENT_VERIFICATION` si aplica).
3. Añadir pruebas con **mock HTTP** (nunca red real) para el nuevo adaptador.
4. Registrar el proveedor y **seguir en `dry_run`** hasta una prueba autorizada.

Todo lo demás (validación, dedup, límites, verificación antes/después, auditoría,
redacción, roles) **ya existe** y no debe duplicarse.

---

## 7. Recomendación final

| Proveedor | Recomendación | Motivo |
|---|---|---|
| **EMON AXC** | **CANDIDATO PARA PRUEBA AUTORIZADA** *(condicionado)* | Mejor contrato técnico (idempotencia explícita, `/like` simple, tracking). **Condición previa:** obtener sus **términos/privacidad** y aclarar **región** antes de cualquier prueba. |
| **THORYXFF** | **INVESTIGAR MÁS** | Antes/después verificable y privacidad clara, **pero sin regiones BR/US/NA/SAC** y **sin precios**. Requiere confirmar si añadirá LATAM. |
| **HL Gaming** | **DESCARTAR** | Su vía gratuita exige **entregar archivos de cuentas invitadas** (prohibido); su vía legítima es de pago sin precio publicado y con permiso escrito previo. |

**Ninguno se declara funcional.** Ninguno se activa.

---

## 8. Plan técnico para la siguiente misión (M38)

**Objetivo:** convertir el candidato condicionado en un adaptador listo y probado
con mocks, **sin activar nada**.

1. **Cerrar los huecos legales de EMON AXC:** localizar términos/privacidad
   (quizá vía `Admin`/contacto) y documentar si permite integración por web de
   terceros. Si no aparece → **rebajar a INVESTIGAR MÁS**.
2. **Aclarar la región:** preguntar al proveedor cómo se resuelve el servidor de
   un UID, o exigir que la respuesta lo incluya.
3. **Implementar `EmonLikeProvider`** (o rellenar `TemplateLikeProvider`) con:
   `base_url`, `read_path=/details`, `dispatch_path=/like`, capacidades
   declaradas (`DISPATCH`, `IDEMPOTENCY`, `STATUS_QUERY`), `authorized=False`.
4. **Pruebas con mock HTTP** para: clave inválida (`status:2`), 422 sin `key`,
   límite excedido, timeout (`INCIERTO`, sin reintento), y **ausencia de la clave
   en `raw_response`**.
5. **Mantener** `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated`.
6. **No** solicitar clave real, **no** comprar, **no** enviar likes.
7. Si en M38 aparece autorización explícita del operador **y** una clave legítima
   de prueba: planificar **una sola** prueba con **UID propio** y verificación
   antes/después.

---

## 9. Restricciones respetadas

- `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` — **intactos**.
- **Sin** compras, pedidos, cupones ni suscripciones.
- **Sin** envío de likes; **sin** UID ajenos (sondas con `uid=0`/vacío y clave
  inválida, que el servidor rechazó).
- **Sin** archivos de cuentas invitadas, contraseñas, cookies ni tokens.
- **Sin** ingeniería inversa ni elusión de autenticación.
- **Sin** claves en frontend, repositorio, logs ni documentación.
- **Ninguna** modificación de código, pruebas ni configuración de envío.
- **Sin** cambios en `main`; **sin** commit, push, merge ni deploy.
- **Un solo** entregable: este documento.

---

## 10. Confirmación de invariantes (tras esta misión)

```
dry_run                = True
active_provider        = simulated
profile_source         = offline-sample
suite de pruebas       = 976 passed, 1 warning
```

**Nota de transparencia sobre `git status`:** `backend/app/providers/__init__.py`,
`base.py`, `simulated.py` y `template.py` figuran como **modificados respecto a
`HEAD`**, pero **no por esta misión**: su fecha de modificación es
**2026-10-28 19:03–19:04 UTC**, ~4 h antes del inicio de esta sesión (~22:23 UTC).
Son cambios **preexistentes** de una misión anterior (la que introdujo
`Capability.STATUS_QUERY`, `query_status()` y el gate de autorización), no
commiteados. **Esta misión no tocó ningún archivo de código**: el único archivo
nuevo es este documento.
