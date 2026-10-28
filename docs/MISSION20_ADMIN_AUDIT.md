# MISIÓN 20 — Auditoría profunda del backend administrativo

**Proyecto:** LIKES 999 GALAXY
**Fecha:** 2026-10-28
**Rama de trabajo:** `audit/m20-admin`
**Referencia estable preservada (sin cambios):** `b96a6d440dfe910e2ef276c86c493b2737d20ab8`
**Estado general:** APROBADO CON PENDIENTES

---

## 1. Resumen ejecutivo

Se auditó el backend completo (FastAPI) y su panel administrativo, no el portal
móvil mínimo que ya cubrió la Misión 19. Se mapearon las 55 rutas, se probó cada
control sobre la aplicación real (pila HTTP, login de cookie y CSRF reales) y se
reprodujeron tres hallazgos antes de corregirlos. Cada corrección lleva su prueba
de regresión.

No se hizo push, ni despliegue, ni túnel, ni publicación. No hay remotos. El
envío real de likes sigue desactivado (`dry_run = true`) y el proveedor sigue
siendo el simulado. No se borró ninguna base de datos ni dato de usuario. Todas
las cuentas y tokens usados en las pruebas son sintéticos.

Resultado de pruebas: **820 aprobadas, 0 fallidas** (806 de base + 14 nuevas).
Análisis estático (bandit, alcance completo `backend/app` + `backend/scripts`):
**0 hallazgos medio/alto**. Verificadores de privacidad M13 y de purga M14:
**RESULTADO OK** (rc=0).

### Hallazgos, por gravedad

| ID | Gravedad | Título | Estado |
|---|---|---|---|
| F-M20-1 | MEDIA | El backend no enviaba ninguna cabecera de seguridad (el portal M19 sí) | Corregido |
| F-M20-2 | MEDIA | El cierre de sesión no revocaba el token: una cookie capturada seguía válida | Corregido |
| F-M20-3 | BAJA | Lecturas JSON de datos personales sin el límite por cliente que sí tiene `/api/followers` | Corregido |
| F-M20-4 | BAJA (informativo) | `logger.info` de la purga registra el nombre del cliente y un informe; no registra PII | Aceptado, documentado |

---

## 2. Fase cero — preservación y mapa

- Directorio real: `/workspace/project`, backend en `/workspace/project/backend`.
- Referencia estable preservada: `b96a6d4` (rama `audit/m19-nucleo`), sin cambios.
- Rama de auditoría: `audit/m20-admin` (creada desde `b96a6d4`).
- Árbol limpio al empezar. Sin remotos (`git remote -v` vacío). No se añadieron.
- No se tocó `backend/likes999.db`. Las pruebas usan bases SQLite temporales.

### Superficie administrativa (55 rutas en `app/main.py`)

Se extrajeron todas las rutas y su dependencia de autorización. Resultado del
escaneo automático (cada bloque de ruta comprobado por la presencia de
`require_role` / `require_client` / `_panel_user` / `_require_session`):

- **Rutas sin dependencia de autenticación declarada:** `/health`, `/`, `/portal`,
  `/portal/solicitud`, `/portal/consulta`, `/privacidad`, `/admin/login` (GET/POST),
  `/admin/logout`. Todas son **públicas por diseño**: el portal de participantes es
  anónimo por token, el login debe ser alcanzable sin sesión y el logout solo actúa
  sobre la cookie propia (protegido por CSRF). No es un hueco.
- **Panel administrativo HTML** (`/admin`, `/admin/participantes`,
  `/admin/participantes/{id}`, `/admin/solicitudes`): dependencia `_panel_user`
  (cookie de sesión o HTTP Basic).
- **Acciones de panel que cambian estado** (`validate`, `state`, `revoke`,
  `logout`): dependencia `_require_session` **+** token CSRF. HTTP Basic se rechaza
  a propósito en estas rutas (un navegador reenvía Basic solo, que es justo el
  escenario que CSRF protege).
- **API JSON**: roles `VIEWER` < `OPERATOR` < `ADMIN`. Administración de clientes
  (`/api/clients*`) exige `ADMIN`; envío y cambios de estado exigen `OPERATOR`.

No existe ninguna ruta que permita marcar likes como entregados sin evidencia
(ver §10).

---

## 3. Autenticación — SIN HALLAZGOS

| Comprobación | Evidencia (código / prueba) | Estado |
|---|---|---|
| Contraseña admin nunca en texto plano por defecto | `security.hash_password` = PBKDF2-SHA256, 240 000 iteraciones, sal de 16 bytes; formato `pbkdf2_sha256$rounds$salt$hash` | OK |
| Verificación en tiempo constante | `hmac.compare_digest` en `verify_password` y en el usuario del panel | OK |
| Respuesta ante credenciales incorrectas genérica | Login devuelve `401` con "Credenciales invalidas."; no distingue usuario inexistente de contraseña errónea ni refleja lo enviado | OK (reproducido) |
| Límite de intentos | `check_login_attempt` por IP; 20/h por defecto (`admin_login_attempts_per_hour`); al exceder → `429` con segundos de espera | OK |
| Recuperación de acceso | No existe endpoint de recuperación (no aplica) | OK |
| Claves de API no almacenadas en claro | Solo `HMAC-SHA256(pepper, clave)`; `verify_api_key` compara en tiempo constante y rechaza clientes revocados/inactivos | OK |

**Reproducción (comando real):** se enviaron 3 intentos fallidos; las tres
respuestas fueron `401` idénticas. El mensaje no incluye el usuario ni la
contraseña enviados.

---

## 4. Autorización — SIN HALLAZGOS

- La separación de roles se aplica **en el servidor** por dependencia
  (`require_role`), no en la plantilla. `viewer` y `operator` reciben `403` al
  intentar crear clientes (ya cubierto por `test_security_phase3`).
- El acceso directo a las rutas administrativas está cubierto: sin sesión, un
  navegador (`Accept: text/html`) recibe `303` a `/admin/login`; un cliente de API
  recibe `401` con `WWW-Authenticate`. Reproducido en vivo.
- No hay comprobación de permiso que viva solo en el HTML: todas las acciones de
  panel pasan por `_require_session` en el servidor.

---

## 5. Sesiones — HALLAZGO F-M20-2 (MEDIA, corregido)

### Diseño (correcto)

La sesión es un token firmado `base64(payload).hmac`, con `payload =
usuario|expiración|nonce`. Sin almacén de sesiones en servidor. Firma comparada
en tiempo constante. Sin secreto configurado se usa uno efímero por proceso
(las sesiones no sobreviven a un reinicio), y producción **se niega a arrancar**
sin `LIKES999_SESSION_SECRET` de ≥ 32 caracteres y sin cookie `Secure`.

### Hallazgo F-M20-2

**Descripción:** el cierre de sesión borraba la cookie del navegador pero no
revocaba el token en el servidor. Como el token es válido por firma y expiración,
un token capturado (registro de proxy, copia de la cookie, historial) seguía
aceptándose hasta su expiración, incluso después de que el usuario cerrara sesión.

**Evidencia (antes de corregir), reproducida:**

```
login: 303, token capturado
POST /admin/logout con CSRF correcto -> 303
GET /admin con el token capturado (cliente limpio) -> 200   <-- sesión viva
```

**Impacto:** un atacante con la cookie no pierde el acceso cuando la víctima
cierra sesión. Gravedad MEDIA (requiere captura previa de la cookie; el
`samesite=lax` y `httponly` dificultan la explotación web, pero no un token
filtrado por otras vías).

**Corrección aplicada:** se añadió un registro de revocación en `app/sessions.py`
(`revoke_session` + comprobación en `verify_session`). El logout llama a
`revoke_session(token)`. El registro guarda `sha256(token) -> expiración` y se
poda cuando el token habría expirado, así que no crece sin límite. Es el mismo
backstop en memoria que el limitador de tasa, con la misma limitación declarada
(no se comparte entre workers ni sobrevive a un reinicio); ver §11.

**Evidencia (después):**

```
GET /admin con el token tras logout -> 401   (revocado)
POST /admin/logout sin CSRF -> 403 y el token sigue válido  (un logout forjado no invalida)
```

### Cookie

`HttpOnly`, `SameSite=Lax`, `Path=/admin`, `Max-Age` = TTL, `Secure` según
entorno (obligatorio en producción). Reproducido: en producción la cookie sale
con `Secure`. La cookie de sesión no se reutiliza entre logins (cada token lleva
un `nonce`), lo que evita fijación de sesión: una cookie impuesta antes del login
no se convierte en sesión autenticada.

---

## 6. CSRF y navegador — HALLAZGO F-M20-1 (MEDIA, corregido)

### CSRF — SIN HALLAZGOS

- Toda operación que cambia estado exige token CSRF derivado de la sesión
  (`csrf_token` = HMAC del token). Reproducido: `POST /admin/logout` sin token →
  `403`; `POST /admin/participantes/{id}/revoke` sin sesión → `401`.
- El token CSRF está ligado a la sesión, así que no sirve entre sesiones.

### CORS — SIN HALLAZGOS

No hay middleware CORS. Reproducido: un preflight `OPTIONS` con
`Origin: https://evil.example` no devuelve `Access-Control-Allow-Origin`, y el
navegador bloquea el acceso cruzado. No hay comodín `*`.

### Hallazgo F-M20-1: faltaban cabeceras de seguridad

**Descripción:** el backend FastAPI no enviaba **ninguna** cabecera de seguridad
en sus respuestas (`X-Frame-Options`, `Content-Security-Policy`,
`X-Content-Type-Options`, `Referrer-Policy`). La Misión 19 endureció el portal
móvil independiente (`portal_server.py`), pero el backend administrativo —el que
sirve el panel de login— quedó sin proteger.

**Evidencia (antes), reproducida en vivo:**

```
/            -> XFO: None  CSP: (vacio)  XCTO: None  RP: None
/admin/login -> XFO: None  CSP: (vacio)  XCTO: None  RP: None
```

**Impacto:** el formulario de login del panel podía incrustarse en un iframe de
terceros (clickjacking) y no había defensa en profundidad frente a inyección de
contenido. Gravedad MEDIA.

**Corrección aplicada:** middleware `_security_headers` en `app/main.py` que
añade, con semántica de `setdefault` (no sobrescribe una cabecera que un handler
haya fijado a propósito):

```
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline';
  img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'
```

La política es estricta porque el panel y el portal se renderizan en servidor sin
`<script>` y sin recursos externos (el estilo es un bloque inline). Se registra
después del guardián de modo de prueba, de modo que envuelve toda la aplicación:
páginas, redirecciones, `401`/`403` y respuestas JSON.

**Evidencia (después):**

```
/            -> XFO: DENY  XCTO: nosniff  RP: no-referrer  CSP: si
/admin/login -> XFO: DENY  XCTO: nosniff  RP: no-referrer  CSP: si
/health      -> XFO: DENY  XCTO: nosniff  RP: no-referrer  CSP: si
```

---

## 7. Datos y privacidad — HALLAZGO F-M20-3 (BAJA, corregido)

- **Acceso a solicitudes:** `GET /api/requests*` requiere rol `VIEWER`; devuelve
  UID, región, contadores y resultados. No hay endpoint de exportación masiva ni
  de descarga CSV.
- **Borrado/retiro:** el panel retira el consentimiento y borra datos
  (`withdraw_consent`, `revoke`). La purga por retención (`POST /api/followers/purge`,
  rol `ADMIN`) devuelve **solo recuentos** por categoría, nunca UIDs ni IPs. El
  informe de purga (`PurgeReport`) no expone identificadores.
- **Logs:** los `logger.info`/`logger.warning` del backend registran nombre de
  cliente, recuentos e IP en el límite de login. No registran contraseñas, claves
  ni UID en claro. F-M20-4 se acepta y documenta (ver §11).
- **Backups:** no hay rutina de backup en el repositorio; la política está en
  `docs/BACKUP-POLICY.md`. No se ejecutó ninguna copia en esta misión.

### Hallazgo F-M20-3

**Descripción:** los endpoints JSON que exponen datos de participantes y
solicitudes (`/api/requests`, `/api/requests/{id}`, `/api/requests/{id}/events`,
`/api/metrics`, `/api/verification/observations`) exigían rol `VIEWER` pero **no**
pasaban por el limitador de lecturas administrativas (`admin_read_guard`) que sí
protege `/api/followers` y `/api/followers/stats`. Una clave `viewer` podía
recorrer la tabla de solicitudes página a página sin tope, que es exactamente la
enumeración que ese guardián existe para frenar.

**Impacto:** enumeración de datos personales con una clave de bajo privilegio.
Gravedad BAJA (requiere una clave válida; el guardián es un backstop, no el
control primario).

**Corrección aplicada:** se aplicó `admin_read_guard` (rol `VIEWER` + tope por
cliente) a esos cinco endpoints, igual que en participantes.

**Evidencia (después):** con `admin_reads_per_hour=3`, las primeras tres lecturas
de `/api/requests` devuelven `200` y las dos siguientes `429`; `/api/metrics`,
`/api/requests/{id}` y `/api/verification/observations` comparten el mismo
presupuesto y devuelven `429` con `detail.code = "limite_lecturas"`.

---

## 8. Base de datos — SIN HALLAZGOS

| Comprobación | Evidencia | Estado |
|---|---|---|
| Consultas parametrizadas | El ORM usa expresiones SQLAlchemy; los `text()` con interpolación son `PRAGMA busy_timeout = {constante}` y DDL de migración con nombre de columna interno (`ALTER TABLE ... ADD COLUMN {columna} {ddl}`), sin entrada de usuario | OK |
| Idempotencia | Índice único parcial `uq_requests_idempotency_key` a nivel de BD (no un candado en proceso), válido en SQLite y PostgreSQL | OK |
| Migraciones no destructivas | `_apply_lightweight_migrations` solo **añade** columnas/índices ausentes; es idempotente; si hay claves de idempotencia duplicadas **se niega** y reporta huellas SHA-256, sin borrar ni reescribir filas | OK |
| Concurrencia | `busy_timeout` de 5 s en SQLite; índice único como árbitro de duplicados entre conexiones y workers | OK |
| Transacciones | `session.commit()` en las transiciones de estado; el índice único garantiza el resultado aunque dos peticiones compitan | OK |

Ninguna corrección de esta misión implicó migración ni riesgo de pérdida de
datos, por lo que no fue necesario detenerse a documentar un plan previo.

---

## 9. Red y configuración — SIN HALLAZGOS

| Comprobación | Evidencia | Estado |
|---|---|---|
| Documentación interactiva | `/docs`, `/redoc`, `/openapi.json` **desactivados** por defecto fuera de `dev`; producción los apaga (`enable_api_docs`) | OK |
| Modo de prueba | `LIKES999_TEST_MODE` restringe `/admin`, `/api`, `/docs` a loopback; **producción se niega a arrancar** con él activo | OK |
| `X-Forwarded-For` | Solo se honra si `trust_forwarded_for` está activo; por defecto **off** (evita falsificar cubos de límite) | OK |
| Depuración | No se usa `uvicorn --reload` ni `debug=True` en el arranque de prueba (`scripts/run_test_server.sh`) | OK |
| Secretos | Sin valores por defecto inseguros; producción exige pepper, credenciales admin, secreto de sesión y cookie `Secure` (`validate_for_environment`) | OK |
| Exposición de topología | `/health` oculta el DSN salvo `expose_database_dsn` (off por defecto) | OK |
| No exponer en Internet | El backend no se ha desplegado; sigue en local. No se abrió ningún túnel | OK |

---

## 10. Operaciones sensibles — SIN HALLAZGOS

- **Confirmar una entrega exige evidencia.** `LikeRequest.is_confirmed` solo es
  verdadero si `status == "confirmado"` **y** existen `likes_before`, `likes_after`
  y `likes_after > likes_before`. Nunca se infiere del resultado del proveedor.
- **Una lectura del propio canal de envío no confirma.** El servicio calcula
  `can_confirm(provider.declared_capabilities())`; si la única lectura proviene del
  adaptador que despachó, el estado es `no_confirmado` con `verification_outcome =
  no_independiente`, aunque el contador haya subido. El motor de verificación exige
  fuentes independientes (`profile_read`, `manual`) para `confirmado`.
- **El proveedor simulado modela la independencia a propósito.** Su
  `ProviderCapabilities` declara `INDEPENDENT_VERIFICATION` porque
  `read_counter` y `request_likes` son operaciones separadas en el doble de
  prueba: es una *simulación* de independencia, no evidencia real. Por eso, si en
  un entorno `dev` se pusiera `dry_run = false` con el proveedor simulado, el
  flujo podría alcanzar el estado `confirmado` **sobre datos simulados**. Dos
  salvaguardas lo evitan: (a) `dry_run` es `true` por defecto y no se cambió en
  esta misión; (b) `validate_for_environment` **impide arrancar en producción**
  con `dry_run = false` y `active_provider = "simulated"`. Comprobado en vivo: con
  `dry_run = true`, una solicitud devuelve `is_confirmed = false`.
- **El modo simulado no se puede eludir desde el panel.** El panel no tiene ningún
  control para forzar `dry_run = false` ni para inyectar un contador. La única
  lectura de contador en el flujo de envío ocurre `if provider.supports_reading
  and not dry_run`; con `dry_run` no se contacta a ningún proveedor.
- **El panel no declara entregas.** `views.admin_requests` y las tarjetas de
  resultado etiquetan `CONFIRMADO` solo cuando `is_confirmed` es verdadero; en caso
  contrario dicen explícitamente "no confirmado".

---

## 11. Riesgos residuales y limitaciones

1. **Registro de revocación y limitador en memoria (F-M20-2, F-M20-3).** No se
   comparten entre workers ni sobreviven a un reinicio. Con varios procesos, el
   tope efectivo es por worker y una revocación no se propaga. Es el mismo
   compromiso ya documentado en `ratelimit.py`; el siguiente paso sería un almacén
   compartido (Redis). No se implementó aquí para no añadir dependencias.
2. **Cookie `Secure` según entorno.** En `dev` la cookie viaja por HTTP sin
   cifrado. Producción lo impide, pero un despliegue mal etiquetado como `dev`
   sobre HTTP sería vulnerable. Mitigado por `validate_for_environment` en
   producción.
3. **HTTP Basic en el panel.** Se mantiene para automatización y pruebas. No
   acepta CSRF ni revocación; por eso las acciones de estado exigen sesión. Un
   cliente que use Basic solo puede leer, no cambiar estado.
4. **F-M20-4 (informativo, aceptado).** El log de purga registra el nombre del
   cliente y el informe de recuentos. No contiene PII (ni UID ni IP ni token). Se
   mantiene por trazabilidad; si se endurece, conviene rotar logs.
5. **Backups.** No hay rutina en el repositorio; `docs/BACKUP-POLICY.md` describe
   la política pero no se ejecutó ninguna copia. Fuera del alcance de esta misión.

---

## 12. Lo que se comprobó frente a lo que solo se inspeccionó

**Comprobado en ejecución (reproducible):**

- Cabeceras de seguridad antes/después (F-M20-1).
- Revocación de sesión en logout, replay del token, logout sin CSRF (F-M20-2).
- Límite de lecturas en los cinco endpoints JSON (F-M20-3).
- Login: límite de intentos, respuestas `401` genéricas, cookie con flags.
- Autorización: `303`/`401` sin sesión, `403` sin CSRF, `401` sin sesión en revoke.
- CORS: preflight sin `Access-Control-Allow-Origin`.
- Idempotencia y migración: cubiertas por la suite existente (820 pruebas).
- Confirmación de entregas: exige evidencia; simulado no confirma.

**Solo inspeccionado (no ejecutado en esta misión):**

- Política de backups (`docs/BACKUP-POLICY.md`): documento revisado, no ejecutado.
- Comportamiento con varios workers o con Redis: razonado desde el código, no
  desplegado (no hay infraestructura externa permitida).
- Rutas de recuperación de contraseña: confirmado que no existen; no hay nada que
  ejecutar.

---

## 13. Recomendación de la siguiente misión (M21)

Llevar el estado de revocación de sesión y los contadores de tasa a un almacén
compartido (Redis o la propia base de datos) para que sean coherentes entre
workers, y añadir una cabecera `Strict-Transport-Security` cuando el panel se sirva
por HTTPS en un despliegue real. Alternativa de menor alcance: documentar y probar
el despliegue de un solo worker como configuración soportada, dejando el escalado
horizontal explícitamente fuera de garantía.

---

## 14. Archivos tocados

| Archivo | Cambio |
|---|---|
| `backend/app/sessions.py` | Registro de revocación (`revoke_session`, poda, `reset_revocations_for_tests`) y comprobación en `verify_session` |
| `backend/app/main.py` | Middleware `_security_headers`; `revoke_session` en el logout; `admin_read_guard` en 5 endpoints JSON |
| `backend/tests/test_m20_admin_audit.py` | 14 pruebas de regresión nuevas |
| `docs/MISSION20_ADMIN_AUDIT.md` | Este informe |
| `docs/MISSION20_TEST_REPORT.md` | Evidencia de ejecución |
