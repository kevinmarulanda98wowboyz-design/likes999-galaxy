# MISIÓN 70 — INTERFAZ WEB PREMIUM Y PANEL DE VENDEDORES

**Fecha:** 2026-10-27
**Rama:** `feature/galaxy-profile-intelligence`
**Rol:** Diseñador UI/UX frontend + Fullstack Senior FastAPI.
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`ready_for_real_dispatch=false`, `webhooks_enabled=false`. Sin commit/push/merge/deploy.
Sin datos reales de jugadores. Sin credenciales de terceros.
**El despacho real de likes sigue DESHABILITADO (dry-run / simulado).**

> Resumen en una frase: se construyó una **interfaz web pública premium** (`/galaxy`)
> que integra el **escáner de UID de solo lectura de M69** (`POST /api/public/scan`),
> con presentación tipo *gaming* (tarjeta de jugador, medidores, cajas de
> equipamiento y modal de detalle), más un **panel de control para revendedores**
> (`/vendedores`) que muestra el estado de la licencia anual, la cuota diaria
> reservada/restante y las API Keys del cliente autenticado. Todo es **HTML puro
> servido por FastAPI** (`HTMLResponse`), sin frameworks SPA ni dependencias nuevas.
> Se añadieron **34 pruebas** y pasan **2026 pruebas** de backend en total; el
> *gate* de Bandit sigue en verde.

---

## 1. Reconocimiento previo (línea base real)

| Elemento | Hallazgo |
|---|---|
| HEAD / rama | `07105b0`, rama `feature/galaxy-profile-intelligence`. |
| Plantillas | **No hay Jinja2 instalado**: el proyecto genera HTML en Python puro, en módulos dedicados (`app/views.py`, `app/public_portal.py`, `app/galaxy_page.py`). |
| `app/galaxy_page.py` | Página de perfil *galaxy* ya existente (858 líneas): patrón de `_SCRIPT` con `fetch`, `esc()` en todo valor dinámico, badges de región. |
| CSP | `_csp_header(nonce)` por respuesta: `script-src 'nonce-...'`, `connect-src 'self'`, `img-src 'self' data: https://cdn.jsdelivr.net`, `default-src 'none'`, `form-action 'self'`. Nonce en `request.state.csp_nonce`. |
| Rutas existentes | `/` (landing), `/consulta`, `/portal` (muy testado, **intacto**), `/api/public/profile`, `/api/scan`, `/api/orders`, `/api/requests`, `/api/providers`, `/health`. |
| Versionado API | Middleware `api_versioning`: `/api/v1/<rest>` reescribe a `/api/<rest>`; las llamadas legacy se auditan con `Warning: 299`. |
| Licencias | `app/licenses.py`: `LicenseView` (`client_id`, `client_name`, `plan_tier`, `status`, `expires_at`, `daily_limit`, `reserved_today`, `remaining_today`, `quota_day`), `license_view()`, `annual_expiry()`. |
| API Keys | `app/api_keys.py`: `generate_api_key()` → `(full, prefix, hash)`; `_digest()` = HMAC-SHA256 con pepper. `app/security.py`: `verify_api_key`. |
| Sesiones | `app/sessions.py`: `create_session`, `verify_session`, `csrf_token`, `verify_csrf`, `revoke_session`; cookie `likes999_session` (SameSite=Lax, HttpOnly, Secure según config). |
| Repositorio de órdenes | `make_repository(...).admit_order(client, uid, region, amount, idempotency_key)` → cooldown 24 h por UID, licencia y reserva atómica de cuota. |
| Límites públicos | `check_public_read` / `check_public_write` por IP; `check_login_attempt` para el login. |
| Región | `settings.allowed_regions` = `["BR", "SAC", "US", "NA"]`. |

**Decisión de arquitectura:** seguir el patrón existente (módulo Python dedicado que
compone cadenas HTML con `esc()`), y **una sola** etiqueta `<script nonce=...>` por
página. La alternativa SPA se descartó: añadiría un paso de build y un framework para
una página que es *un fetch y un render*, y rompería la restricción dura de no añadir
dependencias front.

---

## 2. Entregables de código

### 2.1 `backend/app/galaxy_web.py` (nuevo, 950 líneas, CSS incluido)

Módulo de presentación premium, autocontenido. No importa Jinja2 ni ninguna plantilla
externa. Expone:

| Función | Salida |
|---|---|
| `portal_page(...)` | Consola pública `/galaxy`: hero, buscador de UID, sección de envío con aviso de cooldown, panel de procedencia y enlace al panel de vendedores. |
| `submission_page(...)` | Resultado de una solicitud del portal (`/galaxy/solicitud`), con el token mostrado **una sola vez** y el aviso de "sin confirmación". |
| `vendors_login(...)` | Formulario de acceso del revendedor (API Key). |
| `vendors_panel(...)` | Dashboard B2B: licencia anual, medidores de cuota, tabla de API Keys y formulario de orden simulada. |

Detalles de diseño:

- **CSS `_STYLE`** con tema oscuro premium (`radial-gradient` de fondo, acento
  dorado/violeta, vidrio esmerilado), tipografía de sistema (sin CDN), y reglas
  responsivas (`@media`) para móvil.
- **`_EMBLEM`**: emblema SVG en línea (escudo + estrella) con degradado. Sin assets
  externos.
- **`_SCRIPT`**: un único `<script nonce>`. Toda escritura dinámica usa
  `textContent`/`setAttribute` (nunca `innerHTML` con datos del backend), por lo que
  un UID hostil no puede inyectar marcado.
- **Cajas y medidores**: el componente `gallery()` monta "cajas" de equipamiento con
  filtro por *slot* y un **modal** de detalle (`openModal`). Los medidores
  (`gauges()`) son **anillos SVG/CSS** derivados de conteos reales del backend
  (secciones con dato, objetos equipados, fiabilidad de región); **no se inventa
  ninguna escala**.
- **Honestidad visual**: si `region_status` es `ambigua`/`desconocida` se pinta el
  badge correspondiente y **nunca** un código plausible; si `is_real_data=false` se
  muestra el banner "Datos de demostración"; los valores ausentes se pintan como
  "no disponible".

### 2.2 Rutas nuevas en `backend/app/main.py`

| Método | Ruta | Función |
|---|---|---|
| `POST` | `/api/public/scan` | Escaneo de UID **de solo lectura** para la consola. `ProfileScanOut`. Límite público de lectura por IP. |
| `GET` | `/galaxy` | Consola premium (HTML). |
| `POST` | `/galaxy/solicitud` | Registra una solicitud reutilizando `public_portal.create_submission` (cooldown 24 h, cuotas y *gate* de despacho idénticos al portal). |
| `GET` | `/vendedores` | Panel del revendedor (HTML). Requiere sesión de vendedor. |
| `POST` | `/vendedores/login` | Verifica la API Key (HMAC, comparación de tiempo constante) e inicia sesión. |
| `POST` | `/vendedores/logout` | Cierra la sesión (protegido por CSRF). |
| `POST` | `/vendedores/orden` | Registra una orden simulada usando el ciclo de vida real (`admit_order`). |

---

## 3. Seguridad (lo que se hizo y lo que se evitó)

1. **CSP con nonce por respuesta.** La única etiqueta `<script>` lleva el nonce de
   `request.state.csp_nonce`; `default-src 'none'`. Verificado en vivo:
   `content-security-policy: default-src 'none'; script-src 'nonce-…'; …`.
2. **Escape obligatorio.** Todo valor dinámico pasa por `esc()`; en el cliente, todo
   va a `textContent`. Nada de `innerHTML` con datos del servidor.
3. **La clave NUNCA entra en la cookie.** El payload de sesión del vendedor es
   `vendor:<prefijo>` — **solo el prefijo público** de la clave, no el secreto. La
   firma HMAC de la cookie prueba que la emitimos tras verificar la clave real; el
   servidor re-resuelve la fila por prefijo (`client_by_prefix`). Hay una prueba que
   decodifica la cookie y **verifica que el texto plano de la clave no aparece**.
4. **Cookies HttpOnly, SameSite=Lax y con `Path=/vendedores`** (alcance mínimo: no se
   envía a las páginas públicas).
5. **CSRF** en `/vendedores/orden` y `/vendedores/logout` mediante `verify_csrf`.
6. **Límite de intentos de login** por IP (`check_login_attempt`) contra fuerza bruta;
   el mensaje de fallo es genérico y **nunca refleja la clave**.
7. **Fail-closed.** Si no hay sesión de vendedor válida, `/vendedores` responde `401`
   con el formulario. Si el proveedor no está autorizado, la consola lo dice
   explícitamente y **no** hay ninguna vía que envíe likes.
8. **Sin secretos en el APK ni en el HTML.** Las claves del proveedor permanecen en el
   backend; la interfaz web no incrusta ninguna.

---

## 4. Pruebas (evidencia reproducible)

Archivo nuevo: `backend/tests/test_m70_web_interface.py` — **34 pruebas**.

| Grupo | Qué comprueba |
|---|---|
| `TestGalaxyConsole` | `200`, HTML, buscador + `/api/public/scan`, enlace a vendedores, aviso de prueba, sin campo de contraseña, nonce presente, sin promesa de entrega confirmada. |
| `TestGalaxySubmission` | Exige consentimiento; rechaza UID malformado; registra con token; **respeta el cooldown de 24 h por UID** (la segunda vez no emite token). |
| `TestPublicScan` | Vista plana; **nunca adivina región** (si es `ambigua`/`desconocida`, `region=null`); UID malformado devuelve `found=false` con `error_code`; etiqueta datos de muestra; sin credenciales en la respuesta. |
| `TestVendorPanelAccess` | `401` sin sesión; login rechaza clave inválida; acepta clave válida; cookie HttpOnly y `Path=/vendedores`; **la cookie no embebe el secreto**. |
| `TestVendorPanelContent` | Renderiza licencia y cuota; muestra el **prefijo** (no el secreto); explica que "reservado" no es "entregado". |
| `TestVendorPanelOrder` | Exige CSRF; **reserva cuota** y marca sin confirmación; respeta el cooldown de 24 h por UID; rechaza UID malformado; logout con CSRF revoca la sesión. |
| `TestMission70Invariants` | `dry_run=True`, proveedor `simulated`, y la consola no filtra secretos. |

Resultados:

```
$ python -m pytest tests/test_m70_web_interface.py -q
34 passed

$ python -m pytest -q           # suite completa
2026 passed, 1 warning in 259.73s

$ python scripts/bandit_gate.py
exit=0  OK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.
```

### 4.1 Verificación en vivo (servidor real, `uvicorn`, puerto 8092)

```
GET  /galaxy                → HTTP 200  (29861 bytes)
POST /api/public/scan       → HTTP 200  UID 100000001
                              region=null, region_status="ambigua",
                              candidate_regions=[BR,LATAM,NA,SAC,US],
                              data_status="simulado", is_real_data=false
GET  /vendedores (sin auth) → HTTP 401
POST /vendedores/login (clave bogus) → HTTP 401
CSP: default-src 'none'; script-src 'nonce-…'; connect-src 'self'; …
```

**Prueba clave de honestidad:** el escáner devuelve `region=null` con estado
`ambigua` y las candidatas explícitas — exactamente la corrección introducida en M69
— y la interfaz lo refleja con el badge "Región ambigua" y un aviso, **sin** inventar
un código regional.

---

## 5. Cómo ejecutar

```bash
# Backend (desde backend/)
python -m uvicorn app.main:app --port 8092
# o
bash scripts/run-local.sh        # si existe en el repo

# Interfaz web
#   http://127.0.0.1:8092/galaxy        → consola pública
#   http://127.0.0.1:8092/vendedores    → panel de revendedores
```

Compilación del APK Android: sin cambios en esta misión (no se tocó código Android);
el APK de depuración existente `dist/app-debug.apk` sigue siendo válido.

---

## 6. Limitaciones, riesgos y tareas pendientes

**Limitaciones (honestas):**

- La consola muestra **datos de demostración** mientras la fuente activa sea la
  `offline-sample` (`is_real_data=false`). La interfaz lo etiqueta como tal; **no** es
  el perfil real de ningún UID.
- **Ningún like real se envía.** No hay proveedor autorizado; toda orden es simulada y
  se marca "sin confirmar". Un `success` del motor no es prueba de entrega.
- Los "medidores" son visualizaciones de conteos devueltos por el backend, no
  métricas de producción.

**Riesgos:**

- El panel de vendedores usa una sesión firmada con el prefijo de clave. Es correcto
  (el prefijo es público por diseño), pero exige que los prefijos sean **únicos**; si
  alguna vez se permitieran colisiones de prefijo, dos clientes podrían compartir fila.
  Mitigación pendiente: índice único sobre `key_prefix` si no existe.
- La página usa `script-src 'nonce-...'` sin `'strict-dynamic'`: cualquier script
  inline futuro debe recordar recibir el nonce, o el navegador lo bloqueará (lo cual
  es el comportamiento deseado, fail-closed).

**Tareas pendientes para la siguiente misión:**

1. Índice único sobre `ApiClient.key_prefix` (evitar la colisión descrita).
2. Exportación de las solicitudes del vendedor a CSV y buscador por fecha/estado en el
   panel.
3. Integración con el bot de WhatsApp (reenvío de estados de solicitud al grupo).
4. Endurecer el `<title>`/Open Graph para compartir enlaces con previsualización.

---

## 7. Archivos producidos

| Archivo | Estado |
|---|---|
| `backend/app/galaxy_web.py` | **Nuevo** (950 líneas, CSS incluido). |
| `backend/app/main.py` | Modificado: import de `galaxy_web`, `verify_api_key`; helper `_galaxy_uid_form`; 7 rutas nuevas + `_vendor_client`/`client_by_prefix`. |
| `backend/tests/test_m70_web_interface.py` | **Nuevo** (34 pruebas). |
| `docs/MISSION70_PREMIUM_WEB_INTERFACE.md` | Este informe. |
| `docs/SHA256SUMS.txt` | Regenerado. |

---

## 8. Recomendación técnica

El siguiente paso con más valor es **cerrar la brecha de identidad del panel**: añadir
el índice único sobre `key_prefix` y un pequeño buscador/filtro en el panel de
vendedores. Sobre la operación de likes, la recomendación sigue siendo la misma que en
M69: **no activar despacho real** hasta que exista un proveedor autorizado con
regiones y límites documentados y una forma verificable de medir el contador
antes/después. La interfaz ya está preparada para presentar ese resultado —confirmado
o no— sin exagerar la entrega.
