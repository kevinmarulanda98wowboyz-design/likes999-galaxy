# MISIÓN 66 — FASE D: RATE LIMITING, UNIFICACIÓN DE ÓRDENES Y FACHADA COMERCIAL DE WHATSAPP

**Fecha:** 2026-10-27
**Rama:** `feature/galaxy-profile-intelligence`
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`LIKES999_DATABASE_TYPE=sqlite`, `ready_for_real_dispatch=false`, webhooks apagados
por defecto. Sin commit/push/merge/deploy. Sin datos reales. **El despacho real de
likes sigue DESHABILITADO (dry-run).**

> Resumen: se añadieron (1) **rate limiting por IP** para las operaciones que crean
> efectos o son caras de procesar, reutilizando el contador **atómico y persistente**
> ya existente; (2) la **unificación de órdenes**, de modo que el comando del bot y
> `POST /api/orders` usan **un único** servicio canónico; y (3) la **fachada
> comercial de WhatsApp**, que **solo recibe** mensajes (webhook GET/POST con
> verificación de token y firma), identifica al cliente por vinculación explícita y
> responde a `STATUS` y `LIKE` **sin enviar nada real**. **42 pruebas nuevas**, todas
> offline. Nada se declara "entregado": una orden aceptada sigue siendo
> `simulated=true` y `confirmed=false`.

---

## 1. Inspección previa (línea base real)

| Elemento | Hallazgo |
|---|---|
| HEAD / rama | `07105b0`, rama `feature/galaxy-profile-intelligence`. |
| Python | 3.13.15; SQLAlchemy 2.0 sobre SQLite; FastAPI/uvicorn; pytest; bandit. |
| Suite antes de tocar nada | **1872 passed**, 0 fallos, ~243.5 s. |
| Bandit antes de tocar nada | `exit 0`. |
| `app/shared_state.py` (M21) | `check_and_increment(bucket, limit, *, window_seconds=WINDOW_SECONDS)` atómico (`INSERT ... ON CONFLICT ... RETURNING`), persistente en SQLite, ventana alineada al epoch. **Reutilizable.** |
| `app/ratelimit.py` (M21) | Ventana fija de **1 h** para lecturas admin/público, con respaldo por proceso. |
| `app/main.py:_client_ip` | IP de origen best-effort; honra `X-Forwarded-For` **solo** si `trust_forwarded_for` (por defecto `false`). |
| `app/whatsapp.py` | Capa **pura sin efectos**: `parse_command`, `plan_command`, `render_reply`. Comando `/like UID`. **No** despacha ni toca la BD. |
| `app/repository.py:admit_order` (M65) | Orquestación canónica del motor en **una** transacción: validación → idempotencia → cooldown → licencia/cuota → orden → evento outbox → cola. |
| `app/licenses.py` (M65) | `check_license`, `license_view`, `reserve_quota`; códigos `LICENSE_EXPIRED`, `DAILY_QUOTA_EXCEEDED`, etc. |
| `app/db.py` | Modelos `LikeRequest`, `ApiClient`, `RateLimitCounter`, `OrderEventRow`…; migración ligera idempotente (sin Alembic). |
| Endpoints | `POST /api/orders`, `POST /api/requests`, `POST /api/whatsapp/simulate` (rol VIEWER), `/api/clients/{id}/rotate`, `/api/clients/{id}/license/renew`. |
| Webhooks B2B (M63) | `app/webhooks.py` con HMAC y protección SSRF; `webhooks_enabled=false` por defecto. |

Conclusión de la inspección: el proyecto ya tenía el contador atómico y el servicio
canónico de órdenes; M66 **no los reconstruye**, los reutiliza.

---

## 2. Qué se implementó

### 2.1 Rate limiting por IP (`app/rate_limiter.py`, nuevo)

- **Reutiliza** `shared_state.check_and_increment`: un solo
  `INSERT ... ON CONFLICT ... RETURNING`, atómico y **persistente en SQLite**.
  No se introduce una ventana deslizante en memoria ni un servicio nuevo.
- Ventana **configurable** (`LIKES999_RATE_LIMIT_WINDOW_SECONDS`, 60 s por
  defecto), alineada al epoch para que varios workers coincidan sin coordinarse.
- Cubos independientes por prefijo: `orders:<ip>`, `sensitive:<ip>`,
  `whatsapp-webhook:<ip>`. Prefijos distintos → cupos distintos.
- `check_ip(bucket, limit, *, now=None)`: el **reloj es inyectable**, de modo que
  las pruebas avanzan la ventana sin dormir.
- Rechazo uniforme: `429 {code:"rate_limit_excedido"}` con cabecera
  `Retry-After` (helper `main._enforce_rate_limit`).
- **Respaldo por proceso** si la base no responde (ventana deslizante acotada).
  Es un debilitamiento real y está documentado en el módulo y en `AGENTS.md`.

**Alcance honesto.** El cupo es compartido entre los workers de **un mismo host**
que apunten a la misma base SQLite y sobrevive a un reinicio. **No** es un límite
distribuido entre hosts y **no** sustituye una protección perimetral (WAF/CDN).

### 2.2 Unificación de órdenes

- El comando `LIKE` del bot llama a **`SQLiteRepository.admit_order`**, el **mismo**
  servicio que `POST /api/orders`. No hay una segunda lógica de creación de órdenes.
- `POST /api/orders` pasa a estar **limitado por IP**. Una petición rechazada por el
  limitador **no** reserva cuota, **no** crea orden y **no** toca el cooldown
  (comprobado en pruebas).
- Operaciones sensibles (`rotate`, `license/renew`) también limitadas por IP.

### 2.3 Fachada comercial de WhatsApp (`app/whatsapp/`, nuevo paquete)

El antiguo `app/whatsapp.py` se movió a `app/whatsapp/commands.py` **sin cambiar su
comportamiento**; `app/whatsapp/__init__.py` reexporta la interfaz histórica, así que
`app/discord_bot.py` y `app/main.py` no necesitan cambios (verificado: 108 pruebas de
WhatsApp/Discord siguen pasando).

Nuevos módulos:

| Módulo | Responsabilidad |
|---|---|
| `commands.py` | Parser/planificador histórico (movido, intacto). |
| `schemas.py` | Modelos Pydantic del evento entrante (`extra="ignore"`, valida la forma). |
| `handler.py` | Verificación GET (`hub.verify_token`) y firma POST; topes de tamaño y `Content-Type`. |
| `signing.py` | HMAC-SHA256 sobre el **cuerpo crudo**; comparación en tiempo constante. |
| `identity.py` | Vinculación número → cliente; normaliza a solo dígitos. |
| `idempotency.py` | Reserva del `event_id` (id de mensaje) antes de ejecutar. |
| `client.py` | `RecordingReplySender`: **registra** la respuesta, no envía nada. |
| `service.py` | Comandos `STATUS` y `LIKE`; `process_webhook`. |

**Rutas nuevas** (`app/main.py`):

- `GET /api/whatsapp/webhook` — handshake de suscripción. Sin token configurado
  **falla en cerrado (403)**. Limitado por IP para no permitir fuerza bruta del token.
- `POST /api/whatsapp/webhook` — recepción de eventos. Orden de controles:
  1. límite por IP; 2. tope de tamaño (`whatsapp_max_body_bytes`); 3. `Content-Type`
  `application/json`; 4. `X-Hub-Signature-256` sobre el cuerpo crudo; 5. validación
  Pydantic. Devuelve `{received, processed, duplicated, rejected, simulated:true,
  confirmed:false}`.
- `POST /api/whatsapp/identities` (admin), `DELETE /api/whatsapp/identities/{num}`,
  `GET /api/whatsapp/identities` — gestión de vinculaciones.

**Semántica de los comandos:** `STATUS` devuelve la licencia del cliente vinculado
(plan, estado real, expiración, cuota reservada) y **nunca** declara ACTIVA una
licencia vencida. `LIKE <uid> <region> [cantidad]` admite una orden a través del
servicio canónico y responde con lenguaje **explícito** de simulación.

### 2.4 Modelos y migración (`app/db.py`)

- `WhatsappIdentity` (`whatsapp_identities`): `wa_number` único, `client_id` (FK),
  `active`, `revoked_at`.
- `WhatsappEvent` (`whatsapp_events`): clave primaria = `event_id` del proveedor;
  guarda `outcome`, `result_code` y `created_at`. **No** guarda texto ni número.
- Se crean con `create_all` (bases nuevas) — no requieren `ALTER TABLE`.

---

## 3. Pruebas (`tests/test_m66_phase_d.py`, 42 pruebas nuevas)

Cubren, todas offline y sin proveedor real:

- **Limitador:** permite hasta el cupo, rechaza al superarlo, ventana que se
  restablece, `limit<=0` desactiva, cubos independientes, los rechazos **no**
  reinician el cupo, respaldo por proceso si la BD falla, y uso de la ventana
  configurable.
- **Endpoints:** `POST /api/orders` limitado por IP; una orden rechazada **no**
  consume cuota; `rotate` limitado con `429` estructurado.
- **Webhook GET:** falla en cerrado sin token; devuelve el challenge con token
  correcto; rechaza token incorrecto.
- **Webhook POST:** rechaza sin secreto (401), firma inválida (401), `Content-Type`
  incorrecto (415), cuerpo sobredimensionado (413), JSON inválido tras firma válida
  (422); número no autorizado no ejecuta nada; `STATUS` y `LIKE` funcionan para
  número vinculado; **idempotencia** por id de mensaje (reenvío → `duplicated`);
  mensaje no-texto rechazado.
- **Identidad:** vincular requiere admin; normalización de número; cliente
  inexistente → 404; desvincular revoca; el número opera **solo** como su cliente.
- **Servicio:** `STATUS` reporta licencia; licencia vencida **nunca** dice ACTIVA;
  `LIKE` acepta orden simulada; formato/región/licencia/cuota malos se rechazan con
  el código correcto; enrutado de mensajes.
- **Invariantes:** `dry_run=true`, proveedor `simulated`, BD `sqlite`; el adaptador
  de respuestas **no** tiene métodos de red; la respuesta del webhook **no** filtra
  secretos.

---

## 4. Resultados de verificación

| Comprobación | Resultado |
|---|---|
| Suite M66 | **42 passed**, 0 fallos. |
| Suite completa | **1914 passed**, 0 fallos, 0 errores (1872 + 42). |
| Pruebas WhatsApp/Discord tras el traslado a paquete | **108 passed** (sin regresión). |
| Bandit | `exit 0` (ver sección 8). |
| Invariantes | `dry_run True`, `provider simulated`, `db sqlite`. |
| Despacho real | **deshabilitado** (no se abrió ninguna ruta de envío real). |

---

## 5. Seguridad

- **Sin secretos en el APK ni en el repositorio.** `verify_token` y `app_secret`
  viven en el backend (`config.py`), nunca en la app ni en una respuesta HTTP.
- **Falla en cerrado:** sin secreto configurado, el GET responde 403 y el POST 401.
- **Firma sobre cuerpo crudo** (no reserializado) y comparación en tiempo constante.
- **Un número no hereda permisos:** requiere vinculación explícita por un admin y
  **nunca** puede elegir su `client_id` ni enviar una API Key por chat.
- **Idempotencia** por id de mensaje del proveedor; un evento sin id fiable se
  rechaza (no se deduce identidad del texto).
- **No hay egress:** las respuestas van a un adaptador de grabación. No se
  implementa ningún mecanismo de evasión de autenticación, límites ni antiabuso.

---

## 6. Limitaciones y riesgos (pendientes)

1. **Envío real de WhatsApp NO implementado.** Es intencional: no hay credenciales
   ni autorización. El adaptador real debería construir la petición contra un origen
   **fijo** de Meta (nunca una URL recibida por mensaje), con reintentos acotados.
2. **Rate limit no distribuido.** En varios hosts con bases separadas los contadores
   son independientes. Requiere almacén compartido (Redis/Postgres) para ser global.
3. **Respaldo por proceso** del limitador cuando la BD falla: debilitamiento real.
4. **Sin panel de administración** dedicado para las vinculaciones (solo API). La UI
   de `STATUS`/`LIKE` del bot está cubierta por pruebas, no por un panel visual.
5. **`X-Forwarded-For` desactivado por defecto.** Tras un proxy hay que activar
   `LIKES999_TRUST_FORWARDED_FOR=true` para que el cupo se aplique por IP real.
6. **Un evento sin id de mensaje se rechaza:** no se puede garantizar idempotencia
   en ese caso (decisión conservadora, documentada).
7. **Migración ligera, sin Alembic.** Suficiente para SQLite; insuficiente si se
   habilita Postgres.

---

## 7. Archivos producidos / modificados

Nuevos:
`backend/app/rate_limiter.py`,
`backend/app/whatsapp/__init__.py`,
`backend/app/whatsapp/commands.py` (movido desde `app/whatsapp.py`),
`backend/app/whatsapp/schemas.py`,
`backend/app/whatsapp/handler.py`,
`backend/app/whatsapp/signing.py`,
`backend/app/whatsapp/identity.py`,
`backend/app/whatsapp/idempotency.py`,
`backend/app/whatsapp/client.py`,
`backend/app/whatsapp/service.py`,
`backend/tests/test_m66_phase_d.py`,
`docs/MISSION66_PHASE_D.md` (este documento).

Modificados:
`backend/app/config.py` (10 campos nuevos),
`backend/app/db.py` (`WhatsappIdentity`, `WhatsappEvent`),
`backend/app/shared_state.py` (reloj inyectable + poda consistente),
`backend/app/main.py` (imports, helper de 429, rate limiting, rutas de webhook e
identidades),
`backend/tests/conftest.py` (restauración de los ajustes nuevos; limpieza del
respaldo del limitador),
`.env.example` (bloque M66),
`AGENTS.md` (reglas 41–45).

---

## 8. Hash SHA-256 de los archivos finales

Código nuevo de M66:

```
476e152a50e530c4a2a048e2519abc69ddc80a971fcfd13f4a34d3ce06b1e967  backend/app/rate_limiter.py
f29454b9c73abcc620d27289967078ddbbc45b2d92a492d9af2721513d0b5c16  backend/app/whatsapp/__init__.py
ef9d5fa9c25f1f7da2fc8117cb3255db65ea936976c4a4a7d2f7b03ba41f680f  backend/app/whatsapp/commands.py
b413bcbf330f24c99a95b1e3edf9b21f9e7fb2cc8fed55e96e474037d8c3b8a3  backend/app/whatsapp/schemas.py
b87e85d601eca69bef9e74ace9f48bc67035ba57d4b2d3f6d5a7c57ffe742bd5  backend/app/whatsapp/handler.py
dc4d6fc8e5fd34bb23c1ef6f4113a961877d7d56dca40598615ca7ee7f48d501  backend/app/whatsapp/signing.py
a29e38c787ed93fa478f8ceacef5a8e230045768accb83c49f386c57e3a88b9d  backend/app/whatsapp/identity.py
02a331cf40434662195f79549840c4da871066a8138236044dec50f3e1386cb3  backend/app/whatsapp/idempotency.py
b9f69ed3b835ccbd8ddee1023694e0780d7b493eacbbe57acb0ada73ee4dffdb  backend/app/whatsapp/client.py
64a4f15f08b7999ecea4c476d9f0b3704734ca10624aa9e42004413f43b44b1f  backend/app/whatsapp/service.py
2e6223c3881bcc0ee374966d870287e91fc1003f2c47cf9dda6fc269f850cd0c  backend/tests/test_m66_phase_d.py
```

Archivos modificados:

```
35f6c4cef887d4916451ffb449c82c4bb6e58ea9a18a91c1fff31bc396e34b7c  backend/app/config.py
38865f28abcc89ab122f89d743e6abecc1b94f10d53c99dfca6492ca5448e205  backend/app/db.py
f9588db349cb5555c668c46e32f45ab75d3fe4e1ac7d570759c66b8521cc01b5  backend/app/shared_state.py
9ea3fa9c41e2752075da8c6ccd3e5c6a2f239644c74b8b62630254792ccee485  backend/app/main.py
e843efe87f2db6f4e73b6692b52183a5092a1673f3f527af1f5a71f8b6d53f2b  backend/tests/conftest.py
968345f690ac28759ffff5af39b41c4acb5a73cc1246d6647111ab0f9fcd25c9  .env.example
efd9206b2ef0ffa5d81a74804721488fec5e02cf4560415b4cb6b200f8ec0ab4  AGENTS.md
```

Nota: el hash de este propio documento (`docs/MISSION66_PHASE_D.md`) es inestable
(ver sección 10): se calcula con `sha256sum` cuando el documento está cerrado.

---

## 9. Recomendación técnica (siguiente paso)

Mantener el despacho real **deshabilitado**. El siguiente paso de mayor valor y
menor riesgo es **cerrar la superficie de la fachada antes de abrir cualquier
canal real**:

1. **Panel de administración de vinculaciones** (reutilizando el panel existente),
   para operar `POST/DELETE/GET /api/whatsapp/identities` sin llamadas manuales.
2. **Almacén compartido para el rate limiter** solo si el despliegue pasa a varios
   hosts; hoy no es necesario.
3. **Adaptador de envío real** únicamente cuando existan credenciales de Meta
   autorizadas, con origen fijo, reintentos acotados y pruebas de integración contra
   un receptor de prueba consentido.

Hasta entonces, el sistema es un **motor de gestión, auditoría y simulación**
verificable y seguro; **no** entrega likes reales y no finge lo contrario.

---

## 10. Hash de este documento

Un hash auto-referenciado es inestable (editar el propio documento cambia su
hash). El hash definitivo se obtiene con:

```
sha256sum docs/MISSION66_PHASE_D.md
```

Estado de cierre de M66: **COMPLETADA** (código, pruebas, verificación e informe).
Sin commit/push/merge/deploy, conforme a la restricción vigente.
