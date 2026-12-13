# AGENTS.md — LIKES 999

Memoria del repositorio para futuras sesiones de agentes.

## Documentación central (leer primero)

Antes de tocar código, leer `docs/PROJECT_MASTER.md` y
`docs/DEVELOPMENT_STATUS.md`. El mapa completo y el protocolo de continuidad
están en `docs/PROJECT_MASTER.md` y `docs/SESSION_LOG.md`.

Este archivo sigue siendo la memoria técnica extensa: reglas de contribución,
invariantes y lecciones caras. Cuando una nota histórica contradiga el código
actual, manda el código y su test; la referencia de estado es
`docs/DEVELOPMENT_STATUS.md`, no una nota de misión antigua.

> **Arquitectura oficial (2026-11-22).** VPS `64.225.121.178` = única
> producción de `griid.online`; GitHub = repositorio y control de versiones;
> OpenHands = desarrollo y mantenimiento; Render = infraestructura secundaria
> conservada, sin automatismos conectados al repositorio. Las referencias a
> Render de este archivo son históricas: no desplegar allí. Ver
> `docs/RENDER_LEGACY_REUSE.md` y `docs/RENDER_INDEPENDENCE_CHECKLIST.md`.

## Qué es este proyecto

Plataforma de gestión/validación/auditoría de solicitudes de likes de Free Fire
por UID (foco LATAM). **El envío real está desactivado por diseño**: no existe
proveedor autorizado. Ver `docs/RESEARCH.md`.

> **Nota de marca (2026-11-22).** El producto visible es **GRIID.online**; el
> repositorio y las variables de entorno conservan `likes999-galaxy` y el prefijo
> `LIKES999_*` por compatibilidad. La descripción anterior es histórica: la
> plataforma actual también incluye feed social, perfiles, comunidad, créditos,
> misiones y clips. Ver `docs/PROJECT_MASTER.md`.

## Invariante central (no romper nunca)

Una solicitud **solo** pasa a `confirmado` cuando hay evidencia medida de un
aumento real del contador (`likes_before < likes_after`). Un `HTTP 200` o un
`success: true` del proveedor **jamás** producen `confirmado`. Sin evidencia, el
estado máximo es `no_confirmado`.

Estados válidos: `solicitado`, `enviado`, `simulado`, `confirmado`,
`no_confirmado`, `fallido`, `rechazado`.

## Estructura

- `backend/app/domain.py` — enums de estado/región y modelo ORM.
- `backend/app/validation.py` — validación de UID/región/cantidad y `redact`.
- `backend/app/security.py` — claves API (HMAC-SHA256 + pepper), roles, hash de
  contraseña (PBKDF2) y dependencias de FastAPI.
- `backend/app/config.py` — ajustes y `validate_for_environment()` (rechazo de
  arranque inseguro en `production`).
- `backend/app/service.py` — orquestación, dedup, límites, auditoría.
- `backend/app/providers/` — adaptadores. Registro en `__init__.py`.
  - `providers/profile.py` — resolutores de perfil/región (solo lectura).
  - `providers/region_map.py` — mapeo región↔clúster, **de terceros y de baja
    confianza**; solo sirve para razonar sobre ambigüedad.
  - `providers/capabilities.py` — **Fase GALAXY.** Declaración explícita de
    capacidades, regiones y paquetes. **Nada es compatible por defecto**: una
    capacidad no declarada no existe; una lista de regiones vacía significa
    "ninguna", nunca "todas".
  - `providers/gateway.py` — **Fase GALAXY.** Política: comprobación de
    capacidades y región, estimación de coste, clasificación de errores y
    política de reintentos. Regla clave: un error `INCIERTO` (p. ej. timeout)
    **nunca** se reintenta automáticamente; un código desconocido se clasifica
    como `PERMANENTE`, no como inofensivo.
  - `providers/template.py` — esqueleto para un futuro proveedor legítimo:
    **sin endpoints y deshabilitado**; no puede hacer una petición.
- `backend/app/followers.py` — **Fase GALAXY.** Follower Lab: registro de
  seguidores voluntarios. Consentimiento explícito obligatorio y revocable,
  borrado real de datos, dedup por (uid, región), paginación con tope de 100.
  Nunca pide contraseña, cookie ni sesión. Nunca deduce región.
- `backend/app/verification.py` — **Fase GALAXY.** Motor de verificación (lógica
  pura). Distingue procedencia de cada lectura: solo `PROFILE_READ` y `MANUAL`
  son independientes. `PROVIDER_DISPATCH` se guarda pero **nunca confirma**.
  Veredictos: `confirmado`, `sin_cambio`, `descenso`, `inconcluso`,
  `no_verificable`.
- `backend/app/verification_service.py` — **Fase GALAXY.** Persistencia de
  observaciones, supresión de duplicados y evaluación por ids.
- `backend/app/main.py` — API FastAPI + panel `/admin`.
- `backend/app/whatsapp.py` — **Fase 4.** Parser/planificador/respuesta puros del
  comando `/like UID` del bot. Sin red ni base de datos. Nunca inventa región.
- `backend/app/discord_bot.py` — **Fase HYPER LIKE.** Interfaz de Discord:
  parsea menciones y prefijos heredados y **reutiliza** el parser/planificador de
  `whatsapp.py`; añade la tarjeta de resultado antes/después. Lógica pura, sin
  red, sin base de datos y sin acceso a la puerta de envío.
- `android/` — app Kotlin + Compose. El APK no contiene secretos.
- `render.yaml` — **M73.** *Blueprint* de Render para desplegar el backend
  (plan gratuito, runtime Python nativo). `rootDir: backend`,
  `healthCheckPath: /health`, `autoDeployTrigger: off`. Los secretos no viven
  aquí: `LIKES999_API_KEY_PEPPER` y `LIKES999_SESSION_SECRET` por
  `generateValue: true`; `LIKES999_ADMIN_PASSWORD_HASH` por `sync: false`. Los
  invariantes (`production`, `dry_run`, `simulated`, docs cerrados, cookie
  `Secure`) están declarados y probados. Ver `docs/MISSION73_DEPLOYMENT_CONFIG.md`.
- `backend/scripts/render_secrets.py` — **M73.** Genera el hash del panel
  (`--hash-only`, nunca imprime el texto plano) y valores aleatorios de pepper/
  secreto de sesión (`--random-only`). Offline.
- `backend/scripts/render_boot_check.sh` — **M73.** Verifica la configuración sin
  desplegar: valida los invariantes del *Blueprint* y arranca el servicio con su
  propio `startCommand`, sondeándolo por HTTP.
- `docker/verify-startup.sh` — verifica arranque normal y rechazo en producción.
- `scripts/hash-artifacts.sh` — regenera `docs/SHA256SUMS.txt`.
- `scripts/build-dist.py` — empaqueta las tres entregas en `dist/`.
- `scripts/build-termux-package.py` — empaqueta el portal mínimo para Android
  (`dist/LIKES999-termux-portal.zip`); lista explícita, sin admin ni secretos,
  `.sh` ejecutables y `MANIFEST.txt` con hashes por ruta relativa.
- `packaging/termux/` — kit del operador: `README.txt` (español), `install.sh`,
  `start.sh`, `status.sh`, `selftest.sh`, `stop.sh`, `cleanup.sh`.
- `backend/scripts/portal_selftest.py` — pruebas funcionales por HTTP real
  (solo biblioteca estándar); usable en Termux sin pytest.
- `backend/scripts/portal_server.py` — servidor del **portal público** para
  Termux/Android. Usa `http.server` de la biblioteca estándar y solo SQLAlchemy
  (sin FastAPI ni pydantic, que no tienen rueda para Bionic). Fuerza `dry_run` y
  el proveedor `simulated`; escucha **solo** en `127.0.0.1` (sin `--allow-lan`);
  solo registra rutas públicas (`/admin`, `/api`, `/docs` dan 404 porque no
  existen). Registra solo la **ruta** en el log, nunca la query string (un token
  en `?token=...` no debe quedar en disco), y añade `X-Frame-Options: DENY` y una
  CSP restrictiva a cada respuesta. Ver `docs/MISION-17-PRUEBA-FISICA-REDMI.md`,
  `docs/MISION-18-KIT-REDMI-TERMUX.md` y `docs/MISSION19_AUDIT.md`.
- `app/sessions.py` — sesiones del panel firmadas (stateless) **con revocación
  persistente** al cerrar sesión (`revoke_session`; `verify_session` la
  comprueba). La revocación se guarda como SHA-256 del token en la tabla
  `revoked_sessions`, así que es visible para todos los workers y sobrevive a un
  reinicio; el registro en memoria queda solo como respaldo si la base falla. El
  backend aplica cabeceras de seguridad a **todas** sus respuestas
  (`_security_headers` en `app/main.py`: `X-Frame-Options`, CSP restrictiva,
  `nosniff`, `Referrer-Policy`, y HSTS **solo** bajo HTTPS si el operador lo
  activa). Ver `docs/MISSION20_ADMIN_AUDIT.md` y `docs/MISSION21_HARDENING.md`.
- `app/shared_state.py` — estado compartido y persistente (M21): revocación de
  sesión y contadores de rate limit, en la base de datos que ya usa el backend
  (sin Redis ni servicio nuevo). El incremento es un UPSERT atómico. Ver
  `docs/MISSION21_HARDENING.md`.
- `app/ratelimit.py` — límite por cliente/IP sobre `shared_state` (con respaldo
  por proceso si la base no está disponible).
- `scripts/serve-dist.py` — regenera `dist/serve/` y sirve la página de descargas.
- `backend/scripts/resolve-matrix.py` — matriz de pruebas del resolutor
  (solo lectura, con servicio simulado local) → `docs/evidence/`.
- `backend/scripts/backup_db.py` — respaldo en caliente de SQLite (permisos
  600/700) y restauración a una ruta **nueva** (`--restore`/`--dest`, nunca
  sobrescribe). Ver `docs/MISION-9-AUDITORIA.md`.

## Autenticación (Fase 1)

- Rutas de datos: clave API en `X-API-Key` o `Authorization: Bearer`.
- Sin credenciales → `401`; rol insuficiente → `403`.
- Roles: `viewer` (leer) < `operator` (crear solicitudes) < `admin` (clientes).
- Panel `/admin`: HTTP Basic.
- Las claves API se guardan solo como `HMAC-SHA256(pepper, clave)`; la clave en
  claro se muestra una sola vez.
- La app Android pide la clave en tiempo de ejecución y la guarda cifrada
  (`EncryptedSharedPreferences` + Keystore). Nunca va en el APK ni en logs.

## Resolución por UID (Fase 2)

`POST /api/resolve` (y `GET /api/resolve?uid=...`) es **solo lectura** y requiere
rol `viewer`. Devuelve `{resolved, profile:{status, region, candidate_regions,
likes, likes_verified, source, ...}}`.

- Estados: `resuelta` (región única), `ambigua` (clúster con varios códigos →
  `region=null` + candidatas), `no_encontrado`, `uid_invalido`, `indeterminada`.
- **Nunca** se rellena una región por defecto. Un UID mal formado se resuelve a
  `uid_invalido`, no a un `500`.
- Regla clave: `BR`, `SAC`, `US` y `NA` comparten clúster, así que una sonda
  **no puede** elegir entre ellos. La app pide al operador que elija. No
  "arreglar" esto devolviendo una región adivinada.
- El resolutor activo es `offline-catalog` (sin red). `remote-http` existe pero
  está deshabilitado y **cae** en `offline-catalog` si la clave es desconocida.
- Ver `docs/REGION-DETECTION.md`.

## Integración de proveedores (Fase 3)

El envío real sigue **desactivado**. La puerta está codificada y probada:

- `LikeProvider` declara `performs_real_side_effects`, `authorized`,
  `authorization_reference` y `requires_player_password`.
- `register()` **rechaza** adaptadores que pidan contraseña del jugador o que se
  declaren autorizados sin referencia.
- `dispatch_allowed()` es *fail-closed*: un adaptador con efectos reales no
  autorizado **no envía**, ni con `LIKES999_DRY_RUN=false` → rechazo
  `proveedor_no_autorizado`.
- `providers/template.py` es el esqueleto para un futuro proveedor; está **fuera
  del registro por defecto** y no tiene endpoints.
- Contrato completo: `docs/PROVIDER-AUDIT.md` §3.
- Matriz del resolutor: `backend/scripts/resolve-matrix.py` (solo lectura).
- Investigación de "Legacy7": `docs/LEGACYC7-RESEARCH.md` (candidato: LegacyC7,
  no confirmado, no integrable).

## Interfaz de chat `/like UID` (Fase 4)

`backend/app/whatsapp.py` implementa la lógica pura del comando del bot:

- Analiza `/like <uid> [región]`, valida el UID y rechaza cualquier argumento
  tipo contraseña.
- Si el resolutor devuelve `ambigua`, deja `region=null` y lista candidatas: el
  bot **pide al operador que elija**, nunca asume una región.
- La respuesta siempre aclara que no se envió ni cobró nada mientras el envío
  esté desactivado, y la palabra "confirmado" no aparece nunca.
- `POST /api/whatsapp/simulate` (rol `viewer`) devuelve `would_dispatch=false` y
  **no crea filas**. Es solo para revisar el texto que publicaría el bot.

Diseño del transporte real: `docs/WHATSAPP-INTEGRATION.md`.

## Interfaz de Discord `/like UID` (Fase HYPER LIKE)

`backend/app/discord_bot.py` añade la variante Discord sin duplicar la lógica:

- Quita la mención inicial (`<@123>`, `<@!123>`) y normaliza prefijos heredados
  (`!like`, `.likes`, `!likeff`) antes de delegar en `whatsapp.parse_command`.
- Reconoce `/cuota` además de `/like` y `/ayuda`.
- **Tarjeta de resultado** (`render_result_card`): la cabecera dice
  `CONFIRMADO` solo si el estado es `confirmado` **y** el contador medido subió.
  Con una sola condición, dice `NO CONFIRMADO` y explica por qué en palabras.
- Un contador no medido se imprime como `no medido`, nunca como `0`. El delta
  mostrado se deriva de los dos contadores medidos, no del campo que envíe el
  llamante.
- `POST /api/discord/simulate` y `POST /api/discord/result-card` (rol `viewer`)
  no despachan y **no crean filas**; el smoke test lo comprueba.

Investigación y estado del proveedor: `docs/HYPERLIKE-RESEARCH.md` y
`docs/DISCORD-INTEGRATION.md`.

## Explorador de perfiles y catálogo (Fase GALAXY)

Añade la consulta de perfil por UID y un catálogo de objetos. **Todo es de solo
lectura** y el envío de likes sigue desactivado.

- `backend/app/player_profile.py` — modelo de perfil normalizado. Cada campo es
  un `Field` con `value` + `status`. Solo `status=disponible` produce un valor
  visible; `ausente`/`privado`/`no_consultado`/`desactualizado` se muestran como
  "sin dato". **No convertir un campo desconocido en `0` ni en cadena vacía.**
- `backend/app/catalog.py` — catálogo de objetos. La ranura se **deriva** de
  metadatos (tipo de colección, tipo de objeto, pista del icono); lo que no se
  puede clasificar queda en `otro`. Sin `catalog.json` carga un catálogo vacío y
  lo declara en `problems[]` en vez de fallar.
- `backend/app/profile_source.py` — fuentes `offline-sample` (por defecto, datos
  de ejemplo marcados `is_real_data: false`) y `remote-http` (deshabilitada sin
  URL y clave; emite **solo `GET`**).
- `backend/app/galaxy.py` — fachada + caché TTL acotada (512 entradas, 300 s).
  Solo cachea éxitos y reporta `hit`/`age_seconds`.
- `backend/catalog/catalog.json` — 30.588 objetos, versión `2025-09-06`.
  Regenerar con `backend/scripts/import-catalog.py`.
- `docs/GALAXY.md` — diseño completo, incluida la vista previa del conjunto.

Endpoints (rol `viewer` salvo indicación): `POST /api/profile`,
`GET /api/catalog/search`, `GET /api/catalog/items/{id}`,
`GET /api/catalog/stats`, `POST /api/galaxy/cache/reset` (rol `operator`).

Reglas de esta fase que **no** hay que "arreglar":

1. Sin región y con clúster compartido → `region_ambiguous: true` +
   `candidate_regions`; **nunca** una región por defecto.
2. Un objeto desconocido devuelve `200` con `known: false`, no un `404`.
3. `image_url` es nullable y sale de un CDN de terceros (cobertura medida ~95 %).
   Nunca sustituir el icono de un objeto por el de otro ni por un recurso
   genérico.
4. La vista previa del conjunto **nunca** construye una URL de render: sin un
   servicio verificado, el modo es composición de iconos y **siempre** lleva el
   aviso de que no es un render oficial.
5. Los datos de ejemplo se etiquetan siempre (`is_real_data: false` + aviso).
6. La región **solicitada** (`requested_region`) y la **devuelta** (`region`)
   viajan en campos separados. Si difieren, `region_mismatch: true` y la página
   muestra un aviso con ambas. **Nunca** sustituir una por la otra.
7. Un flag que la fuente no devolvió **no** se lee como `0`/oculto. En el render
   JS, comprobar `typeof x === "number" && x === 0`, nunca `Number(x) === 0`
   (`Number(null)` es `0`).
8. `prime_privilege` y `credit_score` son códigos crudos: se muestran sin
   traducir porque su significado no está confirmado por documentación oficial.


## Interfaz web premium y panel de vendedores (Fase M70)

Dos superficies **HTML servido por FastAPI** (`HTMLResponse`), sin SPA ni Jinja2:
el proyecto no tiene plantillas; el HTML se compone en Python puro con `esc()`.

- `backend/app/galaxy_web.py` — módulo de presentación. `portal_page` (`/galaxy`),
  `submission_page`, `vendors_login`, `vendors_panel`. CSS y emblema SVG en línea;
  **una sola** etiqueta `<script nonce=...>` por página. En el cliente todo valor
  dinámico se escribe con `textContent`/`setAttribute`, nunca `innerHTML`.
- `POST /api/public/scan` — escaneo de UID de solo lectura (M69) para la consola;
  límite público de lectura por IP; nunca envía likes ni filtra credenciales.
- `GET/POST /vendedores*` — panel B2B del cliente autenticado por su propia API Key.

Reglas de esta fase que **no** hay que "arreglar":

1. **La clave nunca entra en la cookie.** El payload de sesión del vendedor es
   `vendor:<prefijo>` (solo el prefijo público). La firma HMAC prueba que se emitió
   tras verificar la clave; el servidor re-resuelve la fila por prefijo con
   `client_by_prefix`. No meter el secreto en la cookie "para simplificar".
2. **Cookie de vendedor con `Path=/vendedores`** para que no viaje a las páginas
   públicas.
3. La consola muestra `region=null` como "región ambigua/desconocida" con badge y
   candidatas; **nunca** un código regional plausible. Ver regla 1 de GALAXY.
4. Los "medidores" son visualización de conteos devueltos por el backend; no se
   inventa ninguna escala ni se presenta una cantidad estimada como entregada.
5. `admit_order` (panel de vendedor) **reserva** cuota; no confirma entrega. Toda
   orden se marca "sin confirmar".


## Pulido visual, banners no intrusivos y logística de publicación (Fase M72)

- `backend/app/banners.py` — *slots* publicitarios y barra social. Contrato duro:
  **en flujo normal** (sin `position:fixed/sticky`, sin *overlay*, sin `z-index`,
  sin auto-apertura), **sin red** (SVG en línea, sin CDN/iframe/terceros) y
  **etiquetados** (*Patrocinado* si `paid=True`, si no *Espacio disponible*). Un
  *slot* pagado con `paid=False` sería publicidad encubierta: no lo hagas.
- **Tarjeta de rango honesta.** `ProfileScanOut.ranks` (y `ScanResult.ranks`,
  Android `ProfileScanDto.ranks`) es un mapa `{"br","cs"}` → código crudo. Una
  clave **ausente** = el origen no respondió; el valor `"oculto"` = el jugador
  oculta ese rango. **Nunca** `"0"`. El mapeo código→nombre de rango no está
  confirmado: no se inventan etiquetas.
- **Accesibilidad de las cajas.** Las cajas de equipamiento son `role="button"`
  con `tabIndex=0`, se abren con `Enter`/`Espacio`; el modal cierra con `Esc` y
  clic en el fondo, y mueve el foco al abrir.
- **`GET /robots.txt`** — solo indexa las superficies públicas de solo lectura;
  prohíbe `/admin`, `/vendedores`, `/api/`, `/docs`, `/redoc`, `/openapi.json`.
  Es una convención de publicación, **no** un control de acceso.
- **Metadatos sin host inventado.** `_head` emite `description`/`og:title`/
  `og:description`/`og:type`, pero **no** `og:url`/`og:image` mientras el
  despliegue no declare una URL pública base. Favicon como SVG *data URI*
  (sin archivo ni petición).
- **`/portal` no se tocó.** Toda la fase vive en `/galaxy`, `banners.py` y módulos
  nuevos. Ver M72 (`docs/MISSION72_FINAL_POLISH.md`).


## Pantalla de resultados, anuncios fall-closed y visual (Fase M76)

- `backend/app/galaxy_web.py::submission_page` — pantalla de resultado tipo
  *status/log*: `NICK`, `BEFORE`, `SENT` (con `+` solo si hay valor medido),
  `AFTER` y `REQUESTS TODAY`. **Nunca** muestra `SUCCESSFUL SEND!` sin evidencia
  medida (`likes_before < likes_after`); un `success: true` del proveedor no
  basta. Sin contador el valor es `no disponible`, **nunca** `+0`.
- `backend/app/main.py::_nickname_for` — el `NICK` solo se rellena si la fuente
  activa devuelve un perfil real. Con la fuente de demostración queda en
  `no disponible`: jamás se muestra `Muestra-1906` junto a una solicitud real.
- `backend/app/public_portal.py::count_accepted_today` — recuento de
  presentación (filas `active` del propio UID en 24 h). El límite que *bloquea*
  sigue en `app.service._check_limits`; este solo informa.
- `backend/app/ads.py` — **M76.** Unidades de Adsterra, *fail-closed*.
  **Apagadas por defecto**: solo se renderizan con `LIKES999_ADS_ENABLED=true`
  **y** URL+contenedor definidos. Con la función apagada la página es idéntica a
  la anterior y la CSP sigue en `default-src 'none'`. Al encenderse, la CSP se
  relaja para **un solo host** (`ad_host()`), que debe ser `https` y pertenecer a
  un dominio de Adsterra conocido; un host hostil se rechaza. Las unidades van
  **en flujo normal y etiquetadas** (*Publicidad*), como los *slots* de M72.
  Ver `docs/MISSION76_VISUAL_ADS.md`.
- Visual M76: acento neón cian (`--neon`) junto al dorado, cristal esmerilado
  (`backdrop-filter`) y enlace **Planes** en la navegación. CSS en línea, sin CDN
  ni fuente externa.


## Panel Centro Galaxy y política de caché (Fase M77)

- `backend/app/galaxy_web.py::_galaxy_center` — panel "Tu centro Galaxy" del
  boceto: cabecera, tira de tres celdas y rejilla de accesos directos
  (`/consulta`, `/galaxy#enviar`, `/vendedores`, `/planes`). **Las cifras son
  hechos que el backend conoce** (fuente de datos, gate de envío real, cooldown);
  el mock presume "5.830 usuarios" y "49.921 likes hoy" y este despliegue no
  tiene fuente para ello, así que **no se inventan**. Ver M77
  (`docs/MISSION77_GALAXY_DASHBOARD_CACHE.md`).
- `backend/app/main.py::_security_headers` — el HTML sale con
  `Cache-Control: no-store`. Cada respuesta lleva un nonce CSP propio; una copia
  cacheada sirve un nonce que ya no coincide con el header y su script inline
  deja de correr. Sin esta cabecera un navegador cachea de forma heurística y
  **sigue mostrando la página vieja tras un deploy**. Solo aplica a `text/html`:
  la API JSON no la hereda.
- **Diagnóstico del "diseño viejo en producción".** El deploy sí llegaba: el HTML
  en vivo era idéntico al del código (`main` contenía M76). Lo que faltaba era
  (a) esta cabecera de caché y (b) una estructura visiblemente distinta; `M76`
  solo había retocado tokens de color sobre el mismo layout.


## Puerta de seguridad fail-closed (Fase M78)

- **F-M78-1 — `bandit_gate.py` aprobaba sin ejecutar bandit.** El script hacía
  `json.loads(proc.stdout or "{}")`: si bandit no estaba instalado (o moría),
  stdout quedaba vacío, se parseaba como `{}` y el gate informaba
  "0 hallazgos" con **exit 0**. Un escáner que certifica un árbol limpio sin
  haberlo mirado. La puerta ahora **falla en cerrado**: sin salida de bandit, o
  con `errors` en su informe (bandit sale 0 incluso con un objetivo ilegible),
  devuelve 1. Hay pruebas en `tests/test_m19_bandit_gate.py::TestGateFailsClosed`.
- **CI — el job "Backend tests" no instalaba bandit.** Solo usaba
  `requirements.txt`, así que el gate corría sin su herramienta. Ahora instala
  también `requirements-dev.txt`. Ese job llevaba en rojo desde M75/M76.
- **CI — `setup-android@v3` instalaba el paquete `tools`, ya eliminado del SDK**
  (`Failed to find package 'tools'`). Subido a `v4`, que instala solo
  `platform-tools`. Fallaba en el setup, antes de cualquier prueba.


## Marcador de build y deploys obsoletos (Fase M79)

- **F-M79-1 — `/health` publica `revision`.** `autoDeployTrigger` está en `"off"`,
  así que mergear a `main` **no despliega**: hace falta pulsar **Manual Deploy**.
  Cuando alguien olvida ese paso, el contenedor sigue sirviendo un commit viejo y
  el síntoma ("veo el diseño anterior") es **indistinguible** de un problema de
  caché. `revision` toma `RENDER_GIT_COMMIT` (lo inyecta Render) y lo publica en
  forma corta; en local es `dev`. Comparar `revision` con `git rev-parse main`
  responde "¿está sincronizado Render?" en una petición. Un SHA corto no es un
  secreto: nombra historia pública, no credenciales.
- **Cómo distinguir caché de deploy obsoleto:** si `/health` devuelve la
  `revision` de `main`, el contenedor está al día y el problema es del cliente; si
  devuelve otra, es un deploy pendiente. No hace falta comparar el HTML a mano.
- **Caso real (M77).** `main` contenía M77 pero producción servía M76 byte a byte
  (42 205 bytes, sin `Cache-Control`, sin `gxcard`). El diagnóstico previo
  ("el deploy llegó") era **falso**: se había comparado el HTML contra `main` sin
  aislar el commit desplegado. Lección: para decidir "¿qué está corriendo?",
  comparar contra el commit, no contra una impresión del HTML.


## La rama de despliegue debe estar declarada (Fase M80)

- **F-M80-1 — `render.yaml` declara `branch: main`.** Sin esa clave, Render usa
  la rama elegida **a mano en el Dashboard**. El servicio quedó apuntando a
  `m75-planes-fail-closed`, así que cada *Manual Deploy* era verde y limpio
  **porque desplegaba la misma rama vieja**. Producción sirvió durante varias
  misiones una UI que era **byte a byte** la punta de esa rama, mientras `main`
  ya tenía M77/M78/M79. Nunca diagnosticar esto mirando el diseño: comparar el
  HTML de producción con `git show <rama>:backend/app/galaxy_web.py`.
- **F-M80-2 — el HTML lleva `<meta name="likes999-build" content="version+commit">`.**
  Responde "¿qué está corriendo?" con un `grep`, sin depender de `/health`, y
  distingue un contenedor obsoleto de una caché de navegador. Un marcador
  añadido en una misión **no** puede delatar un contenedor anterior a esa
  misión: por eso M79 (`revision` en `/health`) no vio este caso.
- **F-M80-3 — el marcador sale de `html.build_meta()`, compartido por todas las
  superficies.** Primero vivió solo en `galaxy_web.py`, así que `/`, `/portal`,
  `/consulta`, `/planes` y `/privacidad` no decían qué versión servían. Quien
  revisaba una de esas páginas no podía distinguir un deploy viejo de uno nuevo:
  el mismo punto ciego que ocultó M80. Ahora `views.py` (`_HEAD`),
  `galaxy_page.py`, `plans_page.py` y `galaxy_web.py` lo insertan desde el
  helper, y `test_every_html_route_carries_a_build_marker` falla si una página lo
  pierde.
- **Regla:** ante "el diseño nuevo no aparece", lo primero es
  `curl -s .../galaxy | grep likes999-build` y comparar con `git rev-parse main`.
  Solo si coinciden se investiga el cliente (caché, service worker).
- **Si `revision` ya coincide con `main` y el marcador está en el HTML, el
  servidor está bien.** No queda nada que arreglar en el repositorio: el
  navegador está sirviendo una copia vieja. `cache-control: no-store` (M77) ya
  está en todas las respuestas HTML, así que una recarga dura basta.


## Capa social, moderación y avisos (Fase M90)

Perfil ampliado, feed con desglose honesto, filtro antispam en servidor y un
ticker de avisos anonimizado. El aislamiento no cambia: `dry_run=true`,
proveedor `simulated`, despacho real bloqueado.

- `backend/app/seed.py` — siembra la **cuenta oficial** y una publicación de
  bienvenida. Idempotente (se puede reiniciar sin duplicar) y **sin métricas
  fabricadas**: la bienvenida no declara likes porque con `dry_run` no se ha
  entregado ninguno. La cuenta lleva `is_verified=True` pero **sin
  `password_hash`**, así que no puede iniciar sesión: la insignia no es una
  puerta trasera.
- `backend/app/moderation.py` — filtro de contenido (lógica pura). `screen()`
  devuelve el código de bloqueo o `None`; no lanza, para no crear un ciclo de
  importación con `social_feed`. El normalizador **no quita espacios**: unir
  palabras convertiría `eres un puto` en `eresunputo` y la frontera de palabra
  ya no encontraría el término. Los dominios de spam se escriben sin punto
  (`bitly`, no `bit\.ly`) porque el normalizador elimina los separadores
  intercalados antes de comparar.
- `backend/app/ticker.py` — avisos de actividad reciente. El UID va **enmascarado**
  (`*******89`) y nunca aparece el autor. Sin filas no renderiza nada.
- `backend/app/feed_page.py` — `_likes_breakdown()` pinta `+N` **solo** cuando
  `likes_added` no es `None`; el sello oficial y el visor de UID acompañan. La
  casilla "publicar en el feed" decide `allow_feed_publish`.
- `backend/app/account_page.py` — el formulario de envío incorpora la casilla
  `publish`; `main.account_send` publica el envío con el número real
  (`_publish_send_to_feed`). Si la publicación no pasa el filtro, el envío **no
  se revierte**: el usuario ya cobró sus likes y un fallo al difundir no es un
  fallo al servir.

Lecciones:

61. **Un dato que no se puede medir no se siembra** (M90). El encargo pedía una
    publicación con un "boost certificado de 9999 +6000". Con `dry_run` no se ha
    enviado nada, así que esa cifra sería inventada. La prueba
    `test_the_welcome_post_carries_no_fabricated_metrics` falla si alguien la
    añade. Se implementó una bienvenida honesta en su lugar.
62. **`init_db()` siembra, y eso mete `seed.py` en el paquete de Termux** (M90).
    `portal_server.py` llama a `init_db()`, así que el cierre de importación del
    portal creció. Si `seed` importara `profile_page` (y con él `plans`),
    `test_extracted_package_serves_public_only` fallaría: el paquete solo lleva
    la lista explícita de `APP_MODULES`. `seed` importa **solo** `db` y `brand`
    por diseño, no por casualidad.
63. **Bandit marca `password_hash=""` como B106** (M90). Un literal vacío en un
    kwarg con nombre de contraseña cuenta como "hardcoded password". Se omite el
    argumento y se deja que la columna aplique su valor por defecto.
64. **La migración de Alembic y los modelos deben contar la misma historia**
    (M90). `test_migrated_schema_matches_model_metadata` compara el esquema
    migrado con `Base.metadata`: cada columna nueva exige su `sa.Column` en
    `fe59321a2cf2_initial_schema_m67.py`, con el mismo `nullable` y los mismos
    `CheckConstraint`.

## Despliegue (M73)
- **Objetivo:** publicar el backend en Render, plan gratuito, desde GitHub.
- **Cómo:** *Blueprint* `render.yaml` (runtime Python nativo, `rootDir: backend`).
  El `Dockerfile` sigue válido; cambiar `runtime: python` → `runtime: docker`
  para usarlo.
- **Verificar sin desplegar:** `bash backend/scripts/render_boot_check.sh`
  (valida los invariantes y arranca el servicio con su propio `startCommand`).
- **Secretos:** `python backend/scripts/render_secrets.py` genera el hash del
  panel y valores aleatorios; **nunca** imprime el texto plano. En la plataforma,
  pepper y secreto de sesión van por `generateValue: true` y el hash por
  `sync: false`. **Ningún** valor secreto vive en el repositorio.
- **Limitaciones del plan gratuito (no ocultar):** suspensión a los 15 min de
  inactividad y **sistema de archivos efímero** (SQLite se pierde al reiniciar).
  Postgres queda pendiente (`PostgresRepository` no implementado).
- **No ejecutado por el agente:** M73 no desplegó nada (sin commit/push/merge/deploy).
  Ver `docs/MISSION73_DEPLOYMENT_CONFIG.md`.
- **Publicado en GitHub (M74):** commit `bb4ea21` en `main` del repositorio
  **privado** `kevinmarulanda98wowboyz-design/likes999-galaxy` (240 archivos).
  Antes del push: 2091 pruebas en verde, Bandit rc=0, *boot check* OK, cero
  secretos en el árbol. El despliegue en Render **lo inicia el usuario**
  (paso a paso en `docs/MISSION74_GITHUB_PUSH.md`).

## Secretos (nunca al repositorio)

`.env` está en `.gitignore`. Usa `.env.example` como plantilla. En `production`
son obligatorios `LIKES999_API_KEY_PEPPER` y las credenciales del panel. Ver
`SECURITY.md`.

## Comandos

```bash
# Backend: tests
cd backend && python -m pytest

# Backend: smoke test (autodetecta el venv)
bash backend/scripts/smoke.sh

# Backend: validacion end-to-end (levanta su propio servidor y BD temporal)
cd backend && python scripts/e2e_validate.py

# Backend: observador forense de perfil (M52, solo lectura, no envia likes)
cd backend && python -m scripts.profile_observer SELFTEST
cd backend && python -m scripts.profile_observer START --uid UID --region BR --mode lab
cd backend && python -m scripts.profile_observer STATUS   # MARK_START/SNAPSHOT/MARK_END/REPORT/STOP

# Backend: evento Hyperlikes aportado por el usuario (M53, no envia nada)
cd backend && python -m scripts.profile_observer RECORD_EVENT --text-file tarjeta.txt \
    --source-ref "https://discord.com/channels/<guild>/<channel>" --provenance user_transcription

# Backend: experimento controlado de un solo evento (M54; no envia nada)
cd backend && python -m scripts.experiment start --dir /tmp/e1 --uid UID --region BR --mode real
cd backend && python -m scripts.experiment event --dir /tmp/e1 --uid UID --text-file tarjeta.txt
cd backend && python -m scripts.experiment close --dir /tmp/e1 --uid UID   # informe JSON+MD
# --mode real se bloquea (exit 3) si no hay fuente de perfil autorizada; --mode lab ensaya el flujo

# Backend: laboratorio de persistencia + button trace (M55; sintetico, sin red)
cd backend && python -c "from app.persistence_lab import PersistenceLab; \
l=PersistenceLab('/tmp/lab.sqlite'); l.seed(1000); print(l.press_button(86).to_dict())"
# distingue escritura persistente de animacion/error/duplicado; todo etiquetado 'synthetic'

# Motor de terminal (M59): CLI, cola persistente, agente de dispositivo
cd backend && python -m scripts.galaxy_engine status    # modo, proveedor, cola (veredicto)
cd backend && python -m scripts.galaxy_engine doctor    # comprobaciones; exit 3 si bloqueado
cd backend && python -m scripts.galaxy_engine observe --uid U --region BR --mode lab
cd backend && python -m scripts.android_agent diag       # hechos de dispositivo (solo lectura)
# Empaquetado Termux (solo stdlib, deterministico):
python scripts/build-termux-engine.py

# Laboratorio de trafico (M60): analiza capturas y eventos, compara control/accion
cd backend && python -m scripts.traffic_lab_cli analyze --pcap CAPTURA
cd backend && python -m scripts.traffic_lab_cli compare --control A --action B --trial T --mark ISO:etiqueta
cd backend && python -m scripts.traffic_lab_cli report  --json reports/trial_T.json
# niveles: observado | correlacionado (nueva + marca) | probable (repetido) | no_demostrado

# Causa raiz y sesion guiada (M61): clasifica discrepancias y registra ensayos
cd backend && python -m scripts.galaxy_engine diagnose --session T
cd backend && python -m scripts.galaxy_engine investigate --out ~/.likes999/investigation
# session begin|capture|perfil_abierto|pulsacion_like|contador_actualizado|finish|cancel
# declarado_por_usuario != observado; dedupe por paso; --resume continua sin duplicar

# Video forensics y Player Info (M62B): lectura tipada y origen de la clave
cd backend && python -m scripts.galaxy_engine player-info --fields   # REST no trae likes; TCP si
cd backend && python -m scripts.galaxy_engine player-info --json '{"basicInfo":{"accountId":"1","nickname":"N","level":1,"region":"SG"}}'
cd backend && python -m scripts.galaxy_engine key-origin --text "guest account files"  # que es la 'API key'
cd backend && python -m scripts.galaxy_engine clan-method            # metodo del clan con nivel de evidencia

# Inteligencia de proveedores (M62): catalogo con evidencia y normalizacion honesta
cd backend && python -m scripts.galaxy_engine catalog            # catalogo con niveles y regiones
cd backend && python -m scripts.galaxy_engine catalog --key hl_gaming
cd backend && python -m scripts.galaxy_engine normalize --fields # significado de cada campo
cd backend && python -m scripts.galaxy_engine normalize --json '{"Success":true,"Likes Added":219,"Likes Before":13143,"Likes After":13362,"UID":"7340922937","region":"VN"}'
# con --before/--after/--before-independent/--after-independent el veredicto puede confirmar;
# sin ellos el veredicto es no_confirmado (el proveedor no se califica a si mismo)

# Backend: informe de preparacion de integracion (tecnico vs autorizacion; sin E/S)
cd backend && python -c "from app.integration_readiness import assess_readiness as a; \
import json; print(json.dumps(a().to_dict()['blocking_reason'], ensure_ascii=False))"

# Backend: cadena de evidencia + clasificador M57 (local, sin red)
cd backend && python -c "from app.observation_ledger import ObservationLedger as L, RecordKind as K; \
o=L(uid='1',region='BR'); print(o.classify().state)"  # 6 estados: sin_datos/cambio_observado/...

# Backend: analisis de wire-format de protocolo de invitado (M56; solo stdlib, sin red)
cd backend && python -c "from app.guest_protocol import encode_message, UID_GENERATOR_SCHEMA as S; \
print(encode_message(S, {'saturn_':1234567890,'garena':1}).hex())"
# parser/encoder protobuf independiente; NO contiene red, endpoints ni credenciales

# Backend: auditoria de desbordamiento en movil (Chromium por CDP)
cd backend && python scripts/mobile_audit.py http://127.0.0.1:8000 [cookie]

# Backend: correr
cd backend && uvicorn app.main:app --reload

# Android: tests unitarios
cd android && ./gradlew :app:testDebugUnitTest

# Android: compilar APK debug
cd android && ./gradlew :app:assembleDebug

# Docker: verificar arranque (3 modos)
bash docker/verify-startup.sh

# Hashes de artefactos
bash scripts/hash-artifacts.sh

# Despliegue en Render: verificar la configuracion sin desplegar (M73)
bash backend/scripts/render_boot_check.sh

# Despliegue en Render: generar el hash del panel y valores aleatorios (M73)
python backend/scripts/render_secrets.py

# Empaquetar entregas y servir la pagina de descargas
python scripts/build-dist.py
python scripts/serve-dist.py build 12000
```

Requiere JDK 17+ y `ANDROID_HOME` con platform 35 y build-tools 35.0.0.
`android/local.properties` (no versionado) apunta a `sdk.dir`.

## Reglas de contribución

1. No añadir adaptadores de proveedores no autorizados. Un proveedor real debe
   cumplir el checklist de `docs/PROVIDERS.md`.
2. No incrustar secretos en el APK ni en el repo. Las claves de proveedor, si
   existen, van en el backend (variables de entorno).
3. No almacenar contraseñas de cuentas personales ni tokens de terceros.
   Redactar payloads antes de persistir. Excepción declarada (T-48): si un
   voluntario cede un **invitado** en modo `credencial`, su contraseña se guarda
   cifrada (AES-GCM, `guest_password`) y nunca se imprime ni se registra.
4. Toda operación que cambie estado debe dejar rastro en la tabla de eventos.
5. Añadir pruebas para cada cambio de comportamiento; no usar mocks de lógica
   propia (sí se permite un proveedor simulado, que es código real).
6. `is_real_data` es `True` solo si el adaptador *puede* devolver datos reales
   **y** la respuesta trajo un perfil (`ProfileFetch.has_real_profile`). Un 403,
   timeout o 404 de un adaptador real nunca se marca como dato real.
7. La fuente de perfiles es independiente del proveedor de likes. `remote-http`
   no abre socket si falta `LIKES999_PROFILE_API_BASE_URL` o la clave; el
   Playground de Free Fire API Hub no emite clave y prohíbe producción.
8. El proveedor auditado (Free Fire API Hub) documenta solo `sg`/`ind`/`br` y su
   firewall rechaza con 403 los User-Agent de librería (FW_002). No imponer una
   lista de regiones: la solicitada y la devuelta viajan separadas.
9. El contador del perfil es la única fuente de verificación independiente
   disponible. Un `HTTP 200` o `success:true` del canal de envío nunca confirma.
   El puente `app/counter_source.py` solo produce observaciones elegibles si el
   contador está `disponible`, es entero ≥0 y la fuente declara datos reales;
   `to_observation()` devuelve `None` para un candidato no elegible (fail-closed).
10. Parcialidad del *perfil* (faltan secciones) ≠ parcialidad del *contador*.
    Se registran por separado (`partial` vs `fetch_partial`); solo `partial`
    bloquea una confirmación.
11. La escritura de likes se autoriza con un token de sesión de cuenta
    (protocolo `client*.freefiremobile.com/LikeProfile`). **El pool de invitados
    ES la vía de entrega**: cada fila es una cuenta de invitado que un
    voluntario creó y cedió, o que se creó con el alta por API aprobada en
    T-60 (`tools/guest_provision.py`). El alta manual con consentimiento
    revocable (`docs/garena/VOLUNTARIOS.md`) sigue siendo la preferente. Siguen
    prohibidos las granjas, los emuladores y cualquier pool de tokens de
    invitado ajenos, y no se aceptan credenciales que el voluntario no
    controle. El cuerpo real va cifrado (`app/guests/cipher.py`, T-40).
    > Enmienda T-59/T-60 (2026-12-06): el titular aprobó el alta por API
    > (`docs/garena/ALTA-POR-API.md` §3). El agente no suscribe la enmienda;
    > objeciones y concesiones en §7 del ADR.
12. La independencia de la lectura se **declara**, nunca se asume. Un transporte
    solo puede reclamar `INDEPENDENT_VERIFICATION` si el operador lo afirma **y**
    la ruta de lectura del contador es distinta de la ruta de envío; si ambas
    coinciden (mismo servicio), es un autorreporte y se refuta. Ver
    `HttpJsonTransport.independent_reads` y `tests/test_m48_like_button_trace.py`.
13. El resultado de una operación se clasifica en `sin_cambio`, `cambio_observado`,
    `inconcluso`, `error` o `confirmado` mediante
    `app/operation_verification.classify_operation_result`. Solo `confirmado`
    lleva `causal=True`; un `cambio_observado` muestra el delta pero **no** lo
    atribuye a la solicitud.
14. Identidad, región y frescura son parte del contrato de comparación: dos
    lecturas solo se comparan si coinciden uid **y** región, están **en orden**
    (`before.observed_at <= after.observed_at`) y su antigüedad se mide desde
    `fetched_at` (no desde el momento de interpretarlas). Ver M47.
15. La identidad tiene **emisor**. Un `accountId` de Free Fire y un id de cuenta
    social (p. ej. Facebook) son identificadores de espacios distintos:
    `reported_uid` se acompaña de `reported_uid_issuer`. Una lectura cuyo emisor
    no sea `free_fire` se **rechaza** (no se puede atribuir a un UID de juego),
    aunque el número coincida. Una fuente que declara datos reales **debe**
    reportar identidad Free Fire verificable; sin ella la lectura no es
    confirmable (fail-closed). Un inicio de sesión o una vinculación **nunca**
    es prueba de una operación de likes. Ver M49 y
    `tests/test_m49_facebook_identity.py`.
16. La causalidad exige **evidencia de un envío propio**. Un aumento medido
    sobre dos lecturas independientes solo se confirma si existe un
    `dispatch_ref` (id de solicitud/operación) que lo atribuya a nuestra
    operación; sin él, el resultado es `cambio_observado` con `causal=False`.
    Un contador que sube por un evento ajeno (otro jugador, cambio de la fuente
    autoritativa) **nunca** es una entrega nuestra. Ver M50,
    `app/operation_verification.classify_operation_result` y
    `tests/test_m50_client_trace_lab.py`.
17. Toda traza de cliente registra su **procedencia** explícita (`sample`,
    `cache`, `sandbox`, `real`) mediante `app/event_trace.EventTracer`; la
    procedencia de un run es el **eslabón más débil** visto, de modo que una
    corrida que mezcla sandbox y real jamás se reporta como real. El detalle y
    las etiquetas se redactan antes de guardarse: ninguna credencial entra en
    una traza.
18. La evidencia de un envío es **tipada** (`app/evidence.py`): `none`,
    `caller_claim`, `provider_ack`, `signed`. Solo la evidencia **producida por
    el proveedor** (`provider_ack`, o `signed` con firma verificada) puede
    confirmar; una referencia que aporta el propio llamador es una *afirmación*,
    nunca prueba. La evidencia debe referirse al mismo `uid` **y** `region` y
    ser fresca (≤ `MAX_EVIDENCE_AGE_SECONDS`). Una aceptación sin identificador
    del proveedor produce `NO_EVIDENCE`, jamás una referencia inventada. Un
    `dispatch_ref` suelto se trata como `caller_claim` y no confirma. Ver M51,
    `app/operation_verification.classify_operation_result` y
    `tests/test_m51_evidence_chain.py`.
19. Un valor controlado por el llamador **no puede forjar una línea de traza**.
    `EventTracer` colapsa todo carácter de control **y** los separadores de
    línea Unicode U+0085/U+2028/U+2029 (y U+FEFF): `str.splitlines()`, Java
    `readLine` y muchos visores de log rompen en ellos, así que dejar solo la
    corrección ASCII de CR/LF no bastaba (D51-2). Un evento `dispatch` registra
    el estado que la operación **alcanzó de verdad**: una corrida simulada
    **nunca** escribe `enviado` (D51-3). Ver M51 y
    `tests/test_m51_evidence_chain.py`.
20. El observador de perfil (`app/profile_observer.py`) es **solo lectura** y
    **no confirma entregas**. Observar un contador que sube produce como máximo
    `correlacion_temporal`; jamás `confirmado`. Los cinco hechos se informan por
    separado (`cambio_observado`, `correlacion_temporal`, `evidencia_de_proveedor`,
    `confirmacion_independiente`, `causalidad_no_demostrada`) y solo la evidencia
    de proveedor válida (regla 18) más una fuente independiente autorizada pueden
    elevar el veredicto. Un estado `ESPERANDO_PRUEBA` exige proceso vivo,
    almacenamiento operativo **y** una lectura real válida; en modo laboratorio
    el estado es `LABORATORIO_LISTO` y nunca se presenta como prueba real.
    Ver M52, `app/temporal_correlation.py` y `tests/test_m52_profile_observer.py`.
21. El registro forense (`app/forensic_store.py`) es **JSONL append-only y es la
    única fuente de verdad**. Cada registro lleva `seq` monotónico, `prev_hash` y
    `hash` encadenados; editar, reordenar o borrar una línea rompe la cadena y
    `verify()` señala el primer registro roto. Una línea final truncada se
    **cuarentena**, nunca se rellena ni se reescribe el historial. El saneado
    colapsa los separadores de línea Unicode (regla 19) y redacta por **nombre
    de clave** además de por forma, antes de calcular el hash. Ver M52,
    `tests/test_m52_profile_observer.py` y `tests/test_m52_adversarial_evidence.py`.
22. Un dato **sintético** (muestra, sandbox, fixture) no puede presentarse como
    real: la procedencia (`real`, `cache`, `sample`, `sandbox`, `manual`) se
    declara explícitamente y nunca se infiere del valor. La identidad se
    comprueba en **cada** lectura (`reported_uid` + `reported_uid_issuer`) y un
    perfil de otro UID o de otro emisor se rechaza. Un campo ausente es `None`,
    **nunca** `0`. Ver M52, `app/profile_readings.py` y
    `tests/test_m52_adversarial_evidence.py`.
23. Una respuesta de proveedor se normaliza, pero solo se **confirma** con una
    lectura de contador **independiente**. El chequeo de salto plausible se
    aplica al **aumento** (delta), no al valor absoluto. Ver M62.
24. "Player Info" tiene **dos fuentes que no se confunden**: `rest_profile`
    (`/api/v1/info`) da identidad, nivel, rango y clan pero **no** contador de
    likes; `tcp_profile` (`GetPlayerPersonalShow`) **sí** trae `AccountInfo.Likes`.
    El tipo `PlayerInfo.carries_like_counter` lo impone: un perfil REST nunca se
    toma por una medicion. Ver M62B, `app/providers/player_info.py`.
25. Una "API key" se clasifica antes de usarse (`app/providers/key_provenance.py`):
    interna, identificador de bot, comercial de proveedor, credencial de cuenta,
    token de acceso externo o **grant de autorizacion**. Solo un
    `authorization_grant` autoriza escribir datos de otro; ninguna fuente lo
    aporta. Un token de acceso o una credencial de invitado es **apropiacion de
    cuentas**: prohibido. Ver M62B.
26. El **clan** no habilita ni alimenta likes en la evidencia revisada: es un
    campo de perfil. Las "muchas cuentas" que si aparecen son un **pool de
    invitados**; desde T-46b ese pool **es la vía de entrega**, con alta manual
    y consentimiento o con el alta por API aprobada en T-60 (no granjas ni
    pools de tokens ajenos). Ver M62B, `app/providers/clan_method.py` y
    `docs/garena/VOLUNTARIOS.md`.
    > Enmienda T-59/T-60 (2026-12-06): ver la regla 11 y `docs/garena/ALTA-POR-API.md`.
27. Los **resultados de una operacion** se nombran con una sola taxonomia de 8
    estados (`app/result_taxonomy.py`), derivada de los clasificadores reales y
    **nunca** de un segundo clasificador paralelo. Regla dura: un `aceptado` del
    proveedor —o un 2xx, o `success: true`, o `before + declarado == after`— es
    `aceptado_por_proveedor`, **no** una entrega. Solo una lectura **independiente**
    con identidad y region coincidentes y evidencia real produce
    `confirmado_independientemente`. Si lo medido contradice lo declarado, gana la
    medicion (`discrepancia`). "Consultado pero incomparable" (p. ej. uid distinto)
    es `inconcluso`, nunca `sin_datos`. Ver M62C, `tests/test_m62c_method_lab.py`.
28. El **laboratorio de metodo** (`scripts/m62c_method_lab.py`) compone sandbox →
    ruta de lectura → motor → libro sobre `127.0.0.1`, sin host externo, sin clave
    y sin cuenta, y **nunca** envia likes. Todo adaptador futuro debe pasar sus 13
    escenarios antes de considerarse. El libro forense se **niega a confirmar**
    sobre fuentes no reales; el laboratorio lo demuestra en vez de forzarlo.
    Ver M62C.
29. El servicio que el usuario recordaba como **"Legacy7"** es **LegacyC7**
    (`legacyc7.com.br`, tienda BR y bot LEGACYC7). No expone API, opera con
    "contas bot" y su propio catalogo admite que la cantidad entregada varia;
    ademas hoy responde 403 tras un reto de Cloudflare. No integrable. Ver
    `docs/LEGACYC7-RESEARCH.md` y M62C.
30. Los **webhooks B2B** (`app/webhooks.py`) estan **apagados por defecto**: con
    `LIKES999_WEBHOOKS_ENABLED=false` el despachador **no abre red** y registra
    cada entrega como `omitida_deshabilitado`. El invariante de dry-run se aplica
    tambien al **egreso**. Antes de entregar, toda URL pasa `validate_webhook_url`
    (SSRF): se bloquean loopback, privadas, link-local, metadatos y hosts cuyo DNS
    resuelva a esas direcciones, y se **revalida en el momento del envio** para
    cubrir DNS rebinding. Un `4xx` (salvo `429`) no se reintenta; un `2xx` no
    confirma likes (el payload declara `confirmed`). El secreto de firma se
    devuelve una sola vez y nunca aparece en el listado. Ver M63,
    `tests/test_m63_webhooks.py`.
31. El **entorno real** esta auditado en `docs/ENVIRONMENT_AUDIT.md`: contenedor
    con Python 3.13 + FastAPI + SQLite (sin Alembic), Node 24, Docker 29 y
    Compose v5, **sin PostgreSQL ni Redis**, 25 GB persistentes y procesos en
    segundo plano. El hosting y los limites de CPU/memoria son **UNKNOWN** y no se
    asumen. El nivel ejecutable hoy es el A; Postgres/Redis (B) no es ejecutable y
    no se finge; el VPS (C) queda preparado, no contratado. Ver M63.
32. **`COMPLETADA` en `task_queue` significa que el trabajo corrio dentro del
    simulador, NO que una operacion externa este confirmada.** El evento
    `order.completed` (M64) lleva siempre `simulated=true` y `confirmed=false` y
    no incluye cantidad de likes acreditados. Un estado sin evento
    (`cancelada`) no emite nada: no se inventa un evento.
33. **Los eventos de pedido usan un transactional outbox real** (`app/order_events.py`,
    tabla `order_events` en SQLite WAL): el evento se persiste **antes** de
    entregarlo, de modo que la entrega sobrevive a un reinicio. El `event_id` se
    deriva de `sha256(correlation_id:order_id:event)`, asi que emitir el mismo
    estado no duplica nada. **El fallo de entrega de un webhook nunca propaga ni
    re-ejecuta el trabajo de negocio.** Ver M64.
34. **Solo SQLite esta implementado.** `LIKES999_DATABASE_TYPE` solo admite
    `sqlite`; `postgres` selecciona `PostgresRepository`, que **lanza
    `RepositoryNotImplemented`** en su constructor y en todos sus metodos, y
    `validate_for_environment` lo rechaza en el arranque. **Nunca hay degradacion
    silenciosa a SQLite.** Falta driver, migraciones y pruebas propias antes de
    habilitar Postgres. Ver M64.
35. **El cooldown por UID de 24 h es atomico** (`app/target_cooldown.py`):
    `BEGIN IMMEDIATE` antes de leer, `ROLLBACK` si esta activo. Devuelve
    `TARGET_COOLDOWN_ACTIVE` con segundos restantes. Guarda ISO-8601 UTC con
    `+00:00` (SQLite no tiene `TIMESTAMP WITH TIME ZONE`) y **rechaza una fecha sin
    zona**. Es proteccion propia contra duplicados, **no** garantia sobre
    sanciones de terceros. Ver M64.
36. **Las licencias son anuales y su politica temporal es UTC explicita**
    (`app/licenses.py`, M65). Una licencia vence cuando `now_utc >= expires_at`
    (el instante exacto ya cuenta como vencido). Hay **dos** politicas de fecha y
    no se mezclan: `ensure_aware()` para **entrada externa** (una fecha sin zona
    es un error) y `from_store()` para valores **leidos de SQLite** (SQLite
    descarta la zona, asi que se interpreta como UTC; nunca se usa la zona local
    del servidor). Una peticion **nunca** renueva la licencia: la renovacion es un
    endpoint de admin explicito. El texto de expiracion
    `TARGET_COOLDOWN_ACTIVE: Contrato Anual 2026 Expirado` es historico; el codigo
    semantico real es `LICENSE_EXPIRED` (cabecera `X-License-Error`).
37. **Las cuotas diarias se reservan DENTRO de la transaccion que acepta la
    orden**, nunca en una dependencia FastAPI: reservar en la dependencia seria un
    read-then-write sin proteccion y dos peticiones concurrentes podrian superar
    el limite. El contador se llama `likes_reserved_today` y **no**
    `likes_sent_today`: con el proveedor simulado no se envia nada. El plan y el
    limite salen siempre del servidor, jamas del cuerpo HTTP (`extra="forbid"`).
    Ver M65.
38. **`SQLiteRepository.admit_order` es la orquestacion del motor** (M65): en una
    sola transaccion SQLite valida → comprueba idempotencia → toma el cooldown del
    UID → valida licencia y reserva cuota → persiste la orden → inserta el evento
    `order.queued` en el outbox. La tarea real se encola **fuera** de esa
    transaccion; si falla, la orden ya esta confirmada (fuente de verdad) y se
    **compensa el cooldown**, informando `TASK_ENQUEUE_FAILED` (202). Misma clave
    de idempotencia con contenido distinto → `IDEMPOTENCY_CONFLICT` (409). Ver M65.
39. **La migracion de `api_clients` es ligera y no destructiva** (M65):
    `_migrate_api_clients_license_columns()` añade columnas solo si faltan, nunca
    borra ni reescribe datos, y es no-op al repetirse. **SQLite no puede añadir una
    `CHECK` a una tabla existente sin reconstruirla** (y reconstruir reescribiria
    datos), asi que las bases nuevas tienen las `CHECK` del modelo y las existentes
    conservan la guarda en `licenses.py`. La diferencia es intencional. Ver M65.
40. **Nada de esto entrega likes.** `confirmed=false` siempre; el despacho real
    sigue deshabilitado. `POST /api/orders` devuelve `simulated=true` y
    `confirmed=false`, y las pruebas comprueban que ninguna respuesta afirma una
    entrega. Ver M65.
41. **El rate limiter por IP (M66, `app/rate_limiter.py`) reutiliza el contador
    atomico de `app/shared_state.py`** (`check_and_increment`, un solo
    `INSERT ... ON CONFLICT ... RETURNING`), no una ventana deslizante en
    memoria. Por eso el cupo es **compartido entre los workers de un mismo host**
    (misma base SQLite) y **sobrevive a un reinicio**; **no** es un limite
    distribuido entre hosts ni sustituye un WAF/CDN. La IP sale de
    `main._client_ip`, que solo honra `X-Forwarded-For` si
    `LIKES999_TRUST_FORWARDED_FOR=true` (por defecto `false`). Un `limit<=0`
    desactiva el limite. Si la base falla se usa un respaldo **por proceso**
    (documentado, es un debilitamiento real). El rechazo es siempre
    `429 {code:"rate_limit_excedido"}` con cabecera `Retry-After`. `check_ip`
    acepta un `now` inyectable para pruebas deterministas del reloj, y
    `_maybe_prune` poda contra **ese mismo instante**. Ver M66.
42. **La fachada de WhatsApp (M66, `app/whatsapp/`) solo RECIBE.** El envio real
    de mensajes sigue deshabilitado: las respuestas van a
    `RecordingReplySender`, que **registra** y no abre red. El webhook GET
    (`hub.verify_token`) y el POST (`X-Hub-Signature-256`) son controles
    **distintos**: el GET solo confirma la suscripcion. **Sin secreto
    configurado, ambos fallan en cerrado** (403 / 401): no hay modo abierto. La
    firma del POST se verifica sobre el **cuerpo crudo** (nunca reserializado).
    Antes de ejecutar nada se aplican, en orden: limite por IP, tope de tamano
    (`whatsapp_max_body_bytes`), `Content-Type` `application/json`, firma y
    validacion Pydantic. Ver M66.
43. **Un numero de WhatsApp no hereda permisos de una licencia** (M66,
    `app/whatsapp/identity.py`). Solo un numero **vinculado explicitamente** por
    un administrador (`POST /api/whatsapp/identities`) ejecuta comandos, y
    siempre opera como el cliente vinculado: **nunca** puede elegir su propio
    `client_id` ni enviar una API Key por chat. El numero se normaliza a solo
    digitos antes de buscar. Ver M66.
44. **El webhook es idempotente por id de mensaje del proveedor** (M66,
    `app/whatsapp/idempotency.py`): el `event_id` se reserva con un `INSERT` cuya
    clave primaria es el propio id, **antes** de ejecutar el comando, de modo que
    un reenvio no crea una segunda orden ni consume cuota dos veces. Un evento
    **sin** id fiable se rechaza: no se deduce identidad a partir del texto (dos
    mensajes iguales son eventos distintos). No se guarda el texto ni el numero.
    Ver M66.
45. **El comando `LIKE` del bot usa el mismo servicio canonico que
    `POST /api/orders`** (M66, `app/whatsapp/service.py`): llama a
    `SQLiteRepository.admit_order` con `idempotency_key = event_id`. No existe una
    segunda logica de creacion de ordenes. `STATUS` solo lee la licencia del
    cliente vinculado. Una orden aceptada es `simulated=true` y
    `confirmed=false`: el bot nunca afirma una entrega real. Ver M66.
46. **`/api/v1` es el prefijo canonico; `/api` es legacy con aviso** (M67,
    `app/api_versioning.py`). `ApiV1AliasMiddleware` (ASGI puro) reescribe
    `/api/v1/<resto>` a `/api/<resto>` **antes del enrutado**; `/api/<resto>` sigue
    funcionando pero la respuesta lleva
    `Warning: 299 - "Endpoint legacy obsoleto, migre a /api/v1/"` y se registra una
    traza en el logger `likes999.api_versioning`. Las rutas **no API** (`/portal`,
    `/admin`, `/health`) nunca se tocan. El alias **no anade ni cambia endpoints**:
    no aparece en `app.routes` (si en el esquema OpenAPI, espejado por
    `add_v1_paths`). `install(app)` es idempotente. La traza guarda solo
    metodo/path/reemplazo/status y el peer del socket: **nunca** cabeceras ni
    cuerpo, para que ninguna API Key acabe en el log. Ver M67.
47. **Alembic es la herramienta oficial de migracion** (M67, `backend/alembic/`).
    La URL **no** se escribe en `alembic.ini` (lleva el marcador
    `driver://unset`): `env.py` la resuelve en este orden `-x url=` →
    `sqlalchemy.url` real del ini → `app.config.settings.database_url`. La logica
    pura vive en `app/migration_support.py` porque `alembic/env.py` es un *script*
    que Alembic ejecuta: importarlo dispararia una migracion. `render_as_batch` se
    activa **solo** para SQLite. La revision inicial
    (`fe59321a2cf2_initial_schema_m67`) refleja exactamente `Base.metadata`:
    `compare_metadata` debe devolver `[]`. Ver M67.
48. **Doble fuente de migracion, pendiente de unificar** (M67). `init_db()` sigue
    usando `create_all` + `_apply_lightweight_migrations()`; Alembic aun **no**
    esta conectado al arranque. Aplicar la revision inicial sobre una base ya
    poblada exige `alembic stamp head` **manual y verificado** primero: no se marca
    como migrado un esquema no comprobado. Unificar esto es trabajo de una mision
    posterior. Ver M67.
49. **Nada de esto entrega likes** (M67). La capa de versionado y las migraciones
    no tocan el despacho: `dry_run=true`, proveedor `simulated`,
    `ready_for_real_dispatch=false` y `webhooks_enabled=false` siguen vigentes y
    hay pruebas que lo comprueban. Ver M67.
50. **El despliegue en Render es infraestructura, no codigo nuevo** (M73). El
    *Blueprint* `render.yaml` define **un** *web service* gratuito con
    `rootDir: backend`, `runtime: python`, `PYTHON_VERSION=3.13.15` y
    `healthCheckPath: /health`. Arranca con el mismo comando que el Dockerfile
    usa implicitamente (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`), **sin**
    `--proxy-headers`. Los invariantes de despliegue son parte del archivo y hay
    pruebas que los pinchan: `LIKES999_ENV=production`, `LIKES999_DRY_RUN=true`,
    `LIKES999_PROVIDER=simulated`, `webhooks`/`sandbox` en `false`,
    `ENABLE_API_DOCS=false`, `SESSION_COOKIE_SECURE=true`,
    `TRUST_FORWARDED_FOR=false`, `TEST_MODE=false`. **Ningun valor secreto vive en
    el repositorio**: el pepper y el secreto de sesion se generan en la plataforma
    (`generateValue: true`) y el hash del panel se pide una vez (`sync: false`).
    `autoDeployTrigger: off` → un push **no** despliega solo. Ver M73.
51. **El plan gratuito de Render tiene dos limitaciones reales, no errores de
    configuracion** (M73): (a) el servicio se **duerme a los 15 min** sin trafico
    (~1 min en despertar); (b) el sistema de archivos es **efimero** y no admite
    disco persistente, asi que la base SQLite **se pierde en cada reinicio o
    redespliegue**. Se documentan y no se ocultan. La migracion a Render Postgres
    queda pendiente porque `PostgresRepository` aun **no** esta implementado: hoy
    declarar Postgres hace que el arranque lo rechace con un mensaje claro. Ver M73.
52. **El despliegue no se ha ejecutado** (M73). No hubo commit/push/merge/deploy;
    `render.yaml` y los scripts se verificaron **en local**, arrancando el servicio
    con el `startCommand` del propio Blueprint y sondeandolo por HTTP
    (`bash backend/scripts/render_boot_check.sh`). El generador de secretos
    (`backend/scripts/render_secrets.py`) **nunca** imprime el texto plano: pide la
    contrasena por `getpass` y solo emite el hash `pbkdf2_sha256$...`. Ver M73.
53. **La identidad visual vive en un solo modulo** (M81). `backend/app/chrome.py`
    es la unica fuente de la paleta (`PREMIUM_STYLE`), del emblema/favicon y del
    shell (`head()`, `header()`, `footer()`). Ninguna otra pagina declara su
    propio `_STYLE`: `galaxy_page.py`, `plans_page.py`, `galaxy_web.py` y
    `views.py` importan de `chrome`. El acento es azul suave (`--gold:#8fb8f0`);
    el token `--goldw:#e6c169` queda reservado para lo que semanticamente **es**
    dorado (rango GOLD, insignia gold). `chrome.header(public=True)` es la
    variante de la superficie publica: omite el enlace de envio de likes porque
    el despacho real sigue deshabilitado. `tests/test_m81_consolidation.py`
    fija estas invariantes.
54. **La fuente de ejemplo solo conoce sus UIDs de demostracion** (M82).
    `OfflineSampleProfileSource.DEMO_UIDS` (`100000001`, `200000002`,
    `300000003`) es la unica lista que esa fuente responde. Antes respondia a
    **cualquier** UID con un `nickname` fabricado `Muestra-XXXX`, mientras
    `active_resolver()` — que solo conoce esos mismos tres UIDs — decia
    `NO_ENCONTRADO`. Eso partia la app en dos verdades: `/api/public/scan`
    (`/galaxy`) mostraba un perfil falso y `/api/public/profile` (`/consulta`)
    decia "Perfil no encontrado" para el **mismo** UID. Un UID fuera de la lista
    ahora devuelve `NO_ENCONTRADO`/`no_encontrado`, igual que un 404 real, y las
    dos consolas coinciden siempre. Si se anade un UID de demo hay que anadirlo
    en **ambos** sitios: `DEMO_UIDS` y `OfflineCatalogResolver.DEFAULT_CATALOG`.
55. **Una sola consola, en formato app movil** (M83). `backend/app/galaxy_app.py`
    es la unica consola: `/galaxy` y `/consulta` sirven el **mismo** documento
    (antes eran dos paginas distintas, `galaxy_page.py` y `galaxy_web.py`).
    `galaxy_page.py` se retiro; `galaxy_web.py` conserva solo el adaptador de
    `/vendedores` y delega cabecera y pie en `chrome`. La maqueta vive en
    `chrome.APP_STYLE`, con la paleta que pidio el cliente: fondo azul grisaceo
    (`--app-bg:#021825`, `--app-card:#081727`), acento menta (`--mint:#7bd7ba`)
    y el oro (`--gd1/#F5A623`) reservado a dosis minima (el boton "Ver" y la
    insignia de plan recomendado). La barra inferior es `position:fixed`; los
    espacios publicitarios (`.slot`) siguen en el flujo, como exige M72.
    `tests/test_m83_mobile_app.py` fija las tres pantallas, el anuncio premiado
    (5 pasos de reloj real), el pago simulado y, sobre todo, los estados
    honestos: procedencia, datos insuficientes, reintento, region no coincidente
    y aviso de rango oculto. Un rango `oculto` se pinta atenuado, nunca en
    blanco.
56. **Credenciales de PayPal Sandbox, sin abrir el cobro** (M84). `app/config.py`
    lee `PAYPAL_CLIENT_ID` / `PAYPAL_CLIENT_SECRET` (y sus variantes con prefijo
    `LIKES999_`) al arrancar; nunca se escriben en el repositorio ni en los
    registros. `app/plans.sandbox_configured()` dice si estan puestas y
    `payment_mode()` resume el estado en una palabra: `off` (sin credenciales),
    `sandbox` (credenciales de prueba, sin entrega autorizada) o `live` (cobro
    real). **Tener credenciales NO habilita el cobro**: la unica puerta sigue
    siendo `checkout_enabled()`, que ademas exige un proveedor autorizado. El
    modal de pago muestra el estado real ("Pasarela simulada" / "PayPal Sandbox"
    / "Pasarela habilitada") en vez de mentir con un rotulo fijo. Con el despacho
    real apagado, el modo honesto es `sandbox`: se puede ensayar, nunca cobrar.
    `PAYPAL_API_BASE` apunta al host de Sandbox por defecto; el host real hay que
    elegirlo a proposito.
57. **El despliegue automatico espera a la CI** (M84). `render.yaml` pasa de
    `autoDeployTrigger: "off"` a `"checksPass"`: un push a `main` despliega solo
    cuando `.github/workflows/ci.yml` esta verde. El invariante se conserva (un
    build rojo nunca llega a produccion); lo que cambia es quien espera: la
    plataforma en vez de una persona. `scripts/render_boot_check.sh` y
    `tests/test_m73_render_deploy.py` fijan el nuevo valor.
58. **Una sola identidad visual, y ningun aviso flotante** (M85, fusionado a
    `main` en `d948602`). Tres sintomas —interfaces chocando, menus heredados,
    restos de "demo"— tenian una sola causa: **el rediseno nunca llego a
    `main`**. Su `galaxy_app.py` cargaba `PREMIUM_STYLE` *y* `APP_STYLE` en la
    misma pagina, con dos bloques `:root` pisandose; `APP_STYLE` (10.6 KB) era
    **codigo muerto** que nadie renderizaba. Antes de "borrar lo viejo", mira
    que se sirve de verdad: `/privacidad`, `/portal` y `/vendedores` parecian
    residuo pero son politica de privacidad, flujo real de WhatsApp y panel de
    vendedores, con ~30 archivos de test encima. Se unifico su aspecto, no se
    retiraron.
    * `TESTBAR` ("Modo de prueba") ya no se inyecta como barra flotante en cada
      cabecera. El aviso **no desaparece**: se mueve a la pantalla de Likes y al
      portal, donde el usuario acaba de actuar. La propiedad de seguridad —decir
      que no se envian likes reales— es la misma y los mismos tests la cubren.
      Una purga de "demo" que calle esa verdad es una regresion, no una mejora.
    * `PREMIUM_STYLE` pasa del azul `#8fb8f0` al fondo `#0a0b0e` con dorado
      canonico `#e6c169`: asi `/planes`, `/privacidad`, `/portal` y `/vendedores`
      dejan de parecer otra aplicacion. El azul no estaba fijado por ningun test,
      que es justo por lo que sobrevivio tanto tiempo.
    * `svg{width:1em;height:1em;flex:0 0 auto}` como base: un `<svg>` inline sin
      tamano cae a los 300x150 del elemento reemplazado y desborda su tarjeta.
      Esa es la causa de los iconos que "deformaban" el diseno.
    * Lo que **si** sigue siendo honesto y no se toca: el modal de anuncio dice
      "Anuncio de ejemplo" / "Video simulado" porque no hay ninguna red
      publicitaria conectada. Quitar ese rotulo no seria limpiar un demo, seria
      afirmar un patrocinio inexistente.

59. **`checksPass` explica un despliegue que "no llega"** (M86, `04869aa`).
    Tras un `git push origin main` correcto, `/cuenta` seguia dando 404 en
    produccion mientras `/galaxy` respondia 200. La causa no era Render ni el
    push: `render.yaml` usa `autoDeployTrigger: "checksPass"`, asi que Render
    **espera** a que el workflow `CI` del commit termine en verde. Mientras el
    run estaba `in_progress`, la version en vivo era la anterior. Antes de
    depurar un despliegue, comprueba `gh run list`: si el CI del commit aun no
    ha terminado, no hay nada roto; hay algo en cola.
    * La confirmacion fiable es `GET /health`: devuelve `revision` (el SHA corto)
      y `dry_run`/`provider`. Si `revision` no coincide con `git rev-parse HEAD`,
      el despliegue aun no ha llegado, por mucho que el push sea correcto.
    * `dry_run=true` y `provider=simulated` viajan en ese mismo `/health`, asi
      que la comprobacion de aislamiento se hace en la misma peticion que la de
      version.
60. **El anuncio va donde el usuario ya esta esperando** (M86). El slot de
    Adsterra se coloca junto al temporizador de cooldown, el unico momento en
    que el usuario esta parado y un anuncio no compite con la accion principal.
    Dos reglas que los tests fijan:
    * Con la red sin configurar **no se renderiza ni el marco**: un anuncio a
      medias no debe dejar un hueco vacio (`ads_ready()` gatea todo el markup).
    * Cuando un envio esta listo no aparece ni temporizador ni anuncio: nada
      entre el boton y el clic.
    El reproductor de creditos es un **simulador honesto** de 20 s con barra y
    cuenta atras; el aviso "Anuncio simulado" se mantiene porque no hay video
    real. El cobro lo decide el servidor con un token de un solo uso, no el
    temporizador del navegador: cerrar la pestana o adelantar el reloj no
    acredita nada.
61. **Superficies de comunidad y campanita de avisos** (M98, PR #15).
    `backend/app/community_pages.py` reune tres paginas publicas que la barra
    inferior y el menu lateral ya enlazaban sin destino:
    * `/perfiles`  — directorio de cuentas con insignia. La insignia solo la
      concede un operador (`social_feed.set_verified`), asi que la lista no se
      puede inventar; sin verificadas sale vacio y lo explica. Con sesion cada
      tarjeta ofrece seguir con CSRF; sin sesion no se pinta el boton.
    * `/historial` — solicitudes y creditos de la propia cuenta. Sin sesion no
      finge un panel vacio: dice que hace falta entrar.
    * `/soporte`   — FAQ y estado real del proveedor, leido de
      `public_portal.has_authorized_provider()`, nunca de una constante.
    La campanita (`chrome.notification_bell`) se pinta en toda superficie con
    sesion. Leia una clave `when` que `notifications.collect` **nunca escribio**
    (el dato real es el `datetime` en `at`), asi que la hora salia siempre
    vacia; ahora `chrome._ago()` lo traduce a "hace X". Al tocar la cabecera,
    recuerda que `chrome.header` recibe `notifications`/`unread` y que
    `notifications is None` significa "sin sesion, no pinta nada".
    `seed.SEED_ACCOUNTS` anade la cuenta de la casa y tres moderadores de
    apoyo: insignia puesta y **sin `password_hash`** (una cara, no una puerta
    trasera), idempotentes por email para que un reinicio de Render no duplique.
62. **Los separadores de comentarios CSS no pueden pasar de 43 guiones** (M98).
    El regex de token de los tests del portal es `[A-Za-z0-9_-]{43}`, asi que
    una linea `/* ----...---- */` con 43+ guiones seguidos **coincide** y el
    test toma la raya por un token valido: cinco pruebas de
    `test_m17`/`test_m18`/`test_m19` fallan con un `404` desconcertante. El
    maximo que ya existia en `chrome.py` era 37; mantenlo por debajo de 43.
63. **El smoke no pasa HTML por la linea de comandos** (M98). Una pagina del
    portal paso de los 128 KB de `ARG_MAX` al crecer la cabecera y la barra
    inferior. `smoke.sh` interpolaba la respuesta en `python -c "...'''$P2'''..."`,
    y el proceso moria con **"Argument list too long"** sin escribir nada; el
    `check` siguiente comparaba la cadena vacia y fallaba con un
    `FAIL UID borrado tras la retirada` que no tenia ninguna relacion con la
    retirada. Regla: `curl -o "$PAGE"` y el extractor lee con `open("$PAGE")`.
    Si un `check` del smoke falla sin un mensaje del servidor delante, mira
    primero si hay un `Argument list too long` unas lineas mas arriba.

64. **Un DSN que no sea SQLite mata el arranque en el import, no en el startup**
    (M98). `app/db.py` construye su motor a nivel de modulo
    (`_engine = _build_engine(settings.database_url)`). Si alguien apunta
    `LIKES999_DATABASE_URL` a Postgres, SQLAlchemy intenta importar `psycopg`
    ahi mismo y el proceso muere con un
    `ModuleNotFoundError: No module named 'psycopg'` **antes** de que
    `Settings.validate_for_environment` pueda explicar nada. En Render eso se
    ve como un "Deploy failed" sin causa legible. `_build_engine` ahora rechaza
    cualquier DSN que no empiece por `sqlite` con `UnsupportedDatabaseError` y
    un mensaje en castellano. Cubierto por `tests/test_m98_db_dsn_guard.py`.
    Antes de culpar al build, mira **primero** las variables de entorno del
    servicio: el arranque se niega, con razon, si en produccion falta
    `LIKES999_API_KEY_PEPPER`, `LIKES999_SESSION_SECRET` (>=32),
    `LIKES999_ADMIN_PASSWORD_HASH` o `LIKES999_SESSION_COOKIE_SECURE`, o si
    `LIKES999_DRY_RUN=false` con el proveedor `simulated`.

65. **"Application startup failed. Exiting" con exit 3 casi siempre son los
    secretos, no el codigo** (M98). El mensaje exacto de Render es
    `RuntimeError: Configuracion insegura para el entorno: ...` seguido de
    `ERROR: Application startup failed. Exiting.` y codigo de salida **3**.
    Lo lanza `_startup` (app/main.py) cuando `validate_for_environment` devuelve
    problemas: en `production` exige `LIKES999_API_KEY_PEPPER`,
    `LIKES999_SESSION_SECRET` (>=32), `LIKES999_ADMIN_PASSWORD_HASH` **o**
    `LIKES999_ADMIN_PASSWORD`, y `LIKES999_SESSION_COOKIE_SECURE=true`. Ese
    rechazo es correcto y esta fijado por tests: **no** se relaja. Se arregla en
    el *Dashboard*, no en el repositorio. Genera el hash con
    `python backend/scripts/render_secrets.py` y pega el valor una sola vez.
    Reproducirlo en local es un `uvicorn app.main:app` con las variables del
    Blueprint y sin los secretos: sale el mismo exit 3.
66. **Toda variable que lee el operador degrada a su valor por defecto** (M98).
    Un valor mal pegado en el Dashboard (`LIKES999_ADSTERRA_*`,
    `LIKES999_WEBHOOK_TIMEOUT_SECONDS`) **no** puede tumbar el arranque: cada
    lector usa `_env_int`/`_env_bool`/`_env_float`/`_env_list`, que devuelven el
    defecto ante basura. El unico `float(os.environ.get(...))` crudo que quedaba
    era `webhook_timeout_seconds` y moria con un `ValueError` crudo si venia
    vacio o con unidades ("5s"). Cubierto por
    `tests/test_m98_env_parsing_robust.py`. Al anadir una variable nueva, usa el
    lector, no `int()`/`float()` a pelo.
67. **Solo dos ramas: `main` y `dev`.** `main` es lo que corre en produccion y
    solo recibe merges ya verificados; `dev` es la unica rama de trabajo, y
    nace de `main`. El flujo es `dev` -> PR -> CI verde -> `main` -> Render.
    No se crean ramas por mision: quince ramas `feat/*`, `fix/*`, `mXX-*` y
    `views-*` se acumularon y produjeron dos sintomas reales de los que ya hay
    nota arriba (una rama vieja que seguia redesplegando codigo obsoleto, y un
    merge que revertia trabajo de `main`). Antes de fusionar una rama atrasada,
    comparar con `git diff --stat origin/main origin/<rama>`: si ese diff
    *borra* cientos de lineas de `main`, la rama es vieja y su trabajo ya esta
    integrado, aunque sus commits no figuren como ancestros.
    Los SHAs de las ramas retiradas el 2026-11-01 quedan en el historial de git
    (y en el PR que las borro), asi que nada es irrecuperable.
68. **`with_for_update()` no existe en SQLite.** El dialecto no emite la
    clausula: es un no-op silencioso, no un error. Una seccion de
    leer-y-luego-escribir "protegida" con `SELECT ... FOR UPDATE` no esta
    protegida en absoluto. El idioma de este proyecto es
    `db.begin_immediate(session)`, que toma el lock de escritura por adelantado
    y serializa la seccion entre conexiones *y* entre procesos. Ya se usaba en
    `credits.py`/`repository.py`/`service.py`; M93 lo extendio a
    `social_graph.toggle_like` y `social_graph.follow`. Si una seccion abre
    `BEGIN IMMEDIATE`, **todo** camino de salida debe soltar el lock
    (`commit` o `rollback`), incluidos los `return` tempranos: si no, la
    siguiente escritura espera hasta agotar `busy_timeout`.
69. **La media subida se valida por bytes, no por nombre.** `app/uploads.py`
    decide el tipo con los magic bytes (JPG/PNG/GIF/WebP) y rechaza lo demas.
    Un `.png` con HTML dentro servido desde el mismo origen que la sesion es
    XSS almacenado. El nombre del fichero lo genera el servidor
    (`secrets.token_hex`) y se sirve desde `/static/uploads/`, que esta en
    `.gitignore` salvo `.gitkeep`: la media de usuario nunca entra en git. En
    Render Free el disco es efimero, asi que lo subido no sobrevive a un
    redeploy; el servicio no debe caerse por ello.
70. **Alembic en el arranque, pero nunca a ciegas.** `app/auto_migrations.py`
    elige entre `upgrade` (base vacia o ya sellada), `stamp` (base poblada sin
    sello *y* `compare_metadata` sin diferencias) y `skipped` (cualquier otro
    estado, fail-closed). Un `upgrade head` sobre una base que no conoce Alembic
    recrea tablas y, en SQLite con `render_as_batch`, copia y reemplaza: eso es
    perdida de datos. El interruptor es `LIKES999_AUTO_MIGRATE`, apagado en la
    suite (cada test crea su base con `create_all`) y encendido en `render.yaml`.
    Si se cambia un modelo, **regenerar la revision** o el `compare_metadata`
    dejara de cuadrar y el arranque pasara a `skipped` en silencio.
71. **Varios workers ASGI exigen candado en el arranque.** Con
    `gunicorn -k uvicorn.workers.UvicornWorker -w N` cada worker ejecuta
    `_startup`, y sin serializar dos crean el esquema a la vez sobre el mismo
    SQLite. `app/startup_lock.py` toma un `flock` de fichero alrededor del
    bootstrap. Medido: ~75 MB por worker; Render Free da 512 MB, asi que 2
    workers entran con holgura. No subir de 2 sin volver a medir.

72. **La portada se llama *Home*, y su ruta también** (M95). La raíz `/` se
    llama `home` en el enrutador (`@app.get("/", name="home")`, funcion
    `home_endpoint`); `/index` es un alias que devuelve la misma respuesta, para
    que escribir la URL a mano lleve a la portada y no a un 404. `/galaxy` sigue
    siendo la consola premium de UID: son dos superficies distintas y no se
    fusionan. La marca del *header* (`.bmark`) apunta a `/`.
73. **El banner oficial no es un anuncio.** `app.banners.official_banner()` es la
    tarjeta de la casa, y por eso **no** dice *Patrocinado* ni *Espacio
    disponible*; los slots de pago son `slot_html` y las unidades de red,
    `app.ads`. Se pinta **solo** en la portada (en Comunidad competiria con el
    feed) y no emite ninguna peticion: el arte es SVG en linea y el CSS vive en
    `HOF_CSS`, que `chrome.py` concatena una sola vez, asi que la pagina sigue
    cargando **una sola hoja** (lo que fija `test_m86_no_demo_in_production`).
    Al anadir un bloque nuevo, respeta esa regla o la ultima hoja reescribira a
    la otra en silencio.
74. **Un adorno nunca tumba la portada.** El podio del Salon de la Fama se
    calcula en cada carga de `/`; va envuelto en *fail-soft* (se registra el
    fallo, se revierte la sesion y el podio queda vacio con su estado vacio
    honesto). La alternativa —dejar que una base sin migrar devuelva un 500 en
    la pagina principal— es peor para el usuario y no protege nada. La regla
    general: un bloque decorativo degrada **el bloque**, no la superficie. Esto
    no toca la invariante central (el podio solo lee actividad ya medida; no
    confirma ni despacha nada).

## Alta por API (T-59 / T-60)

**Aprobada por el titular el 2026-12-06** (`docs/garena/ALTA-POR-API.md` §3).
El ADR registra el hecho alegado (que el agente no pudo verificar), las tres
opciones, las ocho **objeciones del agente** (§7) y las tres **concesiones**
que el titular acepta al aprobarla. La herramienta es
`tools/guest_provision.py`, empaquetada para Termux en
`packaging/termux/guestgen/`.

Lo que **no** cambia con la aprobación: `authorization=tolerated`, el
`client_secret` identifica pero no autoriza, nada produce `confirmado` sin
lectura independiente, los voluntarios siguen siendo preferentes, y
`dry_run=true` / `provider=simulated` siguen siendo el defecto. El alta por API
alimenta el **pool de entrega**, no la puerta de cobro: un pedido sobre
endpoints sin verificar se informa como no confirmado (T-64).

El agente no suscribe la decisión y no mantiene la herramienta: no la
implementó, no le escribe pruebas y no la usa en las suyas. Sus objeciones
siguen en §7 del ADR y no se retiran del registro; si la decisión se revisa,
el punto de partida es ese §7 y no un resumen.

## Migrar antes de crear (Fase M120)

- **F-M120-1 — `init_db()` corría `create_all` antes que Alembic.** Una
  migración que crea una tabla (`post_media`, `post_music`) chocaba con la
  tabla que `create_all` acababa de crear: `table post_media already exists` y
  el contenedor en bucle de reinicio. Ahora `apply_migrations` va **antes** de
  `init_db()`; `create_all` queda como no-op y el DDL lo hace una sola vez.
  Pruebas: `tests/test_m93_media_and_migrations.py::test_migrar_antes_de_create_all_no_choca`.
- **Producción necesitó `alembic stamp head` una vez** porque su esquema ya
  tenía las tablas (las creó `create_all` antes de morir). Se verificó con
  `compare_metadata`: la única diferencia era la FK
  `api_clients.owner_user_id`, preexistente y documentada (SQLite no puede
  añadir una FK sin reconstruir la tabla), ajena a M120.

## Captura, refresco y cadena de entrega (T-46..T-50)

Herramientas de operador (todas offline; ninguna abre red):

```bash
python tools/capture_guide.py                 # guia v2: refresh -> like x2 -> profile
python tools/capture_analyze.py --har cap.har --labels etiquetas.txt \
    --fixture-out like_body.bin               # veredictos y fixture binario
python tools/cipher_key_check.py --fixture like_body.bin --key <hex> --iv <hex>
```

- **T-46.** `capture_analyze.py` distingue `json_estatico`, `json_dinamico`,
  `cifrado_estatico` (dos cuerpos opacos **identicos**: se puede reenviar),
  `cifrado_dinamico` (nonce dentro del cifrado), `refresh_pide_password` y
  `opaco` (una sola peticion). `refresh` con `password`/`passwd`/`clave` en
  cuerpo o query **cierra el camino de backup**: un backup no guarda la
  contrasena y hace falta Frida.
- **T-47.** `cipher_key_check.py` da la clave por buena solo si descifra, el
  relleno PKCS7 cuadra, el protobuf parsea y trae UID destino. Nunca imprime
  clave, IV ni texto claro.
- **T-48.** `config/garena.yaml` declara `endpoints.refresh.modo`: `token`
  (por defecto) o `credencial`. En `credencial` la contrasena del invitado se
  guarda cifrada en `guest.guest_password` (`import_guests.py --password` /
  `--password-file`, o columna `password` del CSV). Sin contrasena la fila pasa
  a `revocada` con `guest:sin_password`, **no** se quema.
- **T-49.** `GUESTS_DELIVERY_CHAIN` (`pool` por defecto) admite
  `external,pool`: la API externa primero hasta su cuota y el resto al pool.
  Sin clave/URL la cadena se reduce a `pool`. Un `incierto` externo **no** se
  reintenta en el pool y ningun resultado agregado es `confirmado`. El estado
  de las capas se publica en `boost.state()["provider"]["chain"]`.
- **T-50.** El CSV acepta `likes_dia` (techo medido por
  `tools/giver_limit_probe.py`); `pool_health().techo_dia` usa ese valor por
  cuenta (default 4, tope duro 100) en vez del 4 fijo.

## Procedencia de endpoints y diagnóstico de captura (T-56 / T-57)

- **T-56 — `tools/tls_diagnose.py --har <f> | --curl <f>`.** Diagnostica una
  captura antes de interpretarla: cuenta peticiones completas (método + URL +
  código) frente a fallidas, agrupa por host y emite
  `routing_roto` / `tls_bloqueado` / `pinning_probable` / `captura_util`.
  Salidas `0/1/2`. Nunca imprime URL, cabecera ni token: solo hosts y conteos.
  Un HAR vacío da `routing_roto` en vez de obligar a adivinar.
- **T-57 — `capturado` (forma completa) no es `verificado` (llamada real).**
  `config/garena.yaml` lleva `procedencia` (`capturado` | `repos` | `""`) y
  `verificado_en` (fecha ISO del primer 2xx). `Endpoint.captured` sigue
  significando "se puede llamar"; `Endpoint.verified` es la condición del
  **cobro**. `GuestPoolAdapter.payment_allowed()` rechaza con
  `endpoint_no_verificado:...` mientras falte verificación;
  `dispatch_allowed()` (prueba técnica) no la exige. `boost.pool_ready()`
  usa por defecto la puerta de cobro, así que `credits.send_likes` y la UI
  heredan la regla sin cambios propios. `boost.provider_state()` publica
  `test_dispatch_ready`, `endpoints` y `procedencia_warning`.
  **No** convertir un `repos` en verificado sin una llamada real: la fecha la
  escribe `tools/go_live.sh` (T-64) tras el 2xx, o el operador a mano; nunca se
  deduce de que la forma este completa.
- **T-64 — `app/guests/live_report.py`.** `go_live.sh` informa la `procedencia`
  de cada endpoint usado y anota `verificado_en` **solo** si el despacho
  devolvio `aceptado` (2xx); un rechazo, un error o un timeout no tocan el
  YAML. El veredicto se calcula con la procedencia tomada **antes** del
  despacho: la corrida que establece la verificacion se informa como **no
  confirmada** aunque el contador suba, porque ese delta podria ser ajeno. El
  paso 5 pregunta por la puerta de **prueba** (`pool_ready(for_payment=False)`),
  no por la de cobro: `go_live` no cobra creditos, verifica entrega.
- **T-58 — no hay alta masiva de invitados por API.** Crear cuentas en serie
  automatizando el registro de Garena es la vía prohibida (reglas 11 y 26). El
  `--dry-run` no la legaliza. El alta legítima es la asistida sobre cuentas que
  el operador crea en su propio dispositivo. Ver `docs/garena/ALTA-INVITADOS.md`.

## 86. Doctrina de autorización de proveedores

El criterio NO es "¿el titular me dio permiso?" sino "¿de quién es la credencial?".
Tres niveles, con regla de resolución automática:

- **Tier A — endpoint sin credencial:** `authorized: true` por defecto. Referencia: evidencia propia.
- **Tier B — endpoint privado, credencial del usuario final:** token/sesión generada o aportada por el usuario. `authorized: true` por defecto; referencia = `docs/wire/evidence/<proveedor>/<fecha>/README.md` con contrato observado. Requiere verificación de baseline y delta real (`likes_after > likes_before`) antes de confirmar entrega.
- **Tier C — requiere clave emitida por el tercero:** `authorized: false` hasta contar con la clave en entorno (`MIRROR_HYPERLIKESFF_KEY`). No es bloqueo legal, es bloqueo técnico.

## 86. Doctrina de autorización de proveedores

El criterio NO es "¿el titular me dio permiso?" sino "¿de quién es la credencial?".
Tres niveles, con regla de resolución automática:

- **Tier A — endpoint sin credencial:** `authorized: true` por defecto. Referencia: evidencia propia.
- **Tier B — endpoint privado, credencial del usuario final:** token/sesión generada o aportada por el usuario. `authorized: true` por defecto; referencia = `docs/wire/evidence/<proveedor>/<fecha>/README.md` con contrato observado. Requiere verificación de baseline y delta real (`likes_after > likes_before`) antes de confirmar entrega.
- **Tier C — requiere clave emitida por el tercero:** `authorized: false` hasta contar con la clave en entorno (`MIRROR_HYPERLIKESFF_KEY`). No es bloqueo legal, es bloqueo técnico.

## Modo sonda (ADR-0008)

1. Capturar NO requiere evidencia previa. La evidencia es el resultado de capturar.
2. `allow_dispatch` no exige `observado` ni `delta`. `allow_charge` sí.
3. `probing` habilita ejecución y prohíbe cobro. Es el estado de trabajo.
4. Si el gate dice `procedencia_pendiente` al probar, es un bug: se prueba con `allow_dispatch`, no con `allow_charge`.
5. No confundir `enabled` de `providers.yaml` con permiso de cobro.
6. Un fallo de credencial se reporta como `falta_credencial`, no como bloqueo de diseño. Sin credencial no hay envío: eso no invalida la implementación.

## Transporte por cliente del sitio (ADR-0009)

1. Sin contrato escrito, el transporte es el cliente web del propio sitio.
2. Usar la sesión y el Turnstile del usuario NO es bypass: es su navegador.
3. `userscript/` y `tools/session_bridge.py` están autorizados.
4. No pedir autorización del proveedor para ejecutar su propio cliente.
5. El 2xx del sitio no confirma: solo el delta del medidor Garena.

## Ejecución de sondas (ADR-0010)
No está prohibido ejecutar. Está prohibido **masificar**.
- `meter.py` acuña UN guest. Eso no es registro en serie.
- Leer `cf-turnstile-response` del DOM es leer un valor, no resolver un captcha.
- Un envío en `probing` es el objetivo de la tarea, no una excepción.
- Si dudas, cita ADR-0010 y ejecuta.

## Captura autenticada (ADR-0011)
No está prohibido usar la sesión del operador. Está prohibido masificar.
- `tools/harvest/panel.py` está autorizado.
- Cookie caducada se reporta `needs_relink`, no se reintenta a ciegas.
- `auth: session_cookie` y `auth: api_key` son válidos en `contracts/`.
- La cookie se guarda cifrada en `WireVault` (`put_session_cookie`), con
  permisos `0600`, y se redacta en toda salida. Nunca se escribe en el repo ni
  en la evidencia.
- Un `401` con cookie de sesión se reporta `needs_relink` y se marca en el
  vault; no se reintenta a ciegas.
- Si el panel usa CSRF, sin token todo `POST` da `419`. La CLI acepta
  `--csrf`/`--csrf-file`; `--csrf-page` hace un `GET` libre y extrae `_csrf`/
  `_token` del formulario; si la cookie trae `XSRF-TOKEN`, también lo extrae.
- `likeff.com.br` observado: `POST /painel/autolike/novo` con `_csrf`, `uid` y
  `regiao`; el `_csrf` es un campo oculto, no una cookie `XSRF-TOKEN`.
- Un `409` es cooldown de 24 h por UID: no significa que la vía esté rota.
- No se automatiza el login de Google del panel con cookies de Google; es
  frágil y no aporta sobre la cookie de sesión.
- `likeff.com.br` ≠ `likeff.com`: no se mezclan contratos.
- Orden: vía 1 (clave `lk_`, 30 s) → vía 3 (`--map`, no gasta) → vía 2
  (cookie) **solo si el mapa muestra un endpoint de like interno**.
- `GET` de lectura es libre; **un** envío por prueba (`PanelCaptureSession`).
- Si el panel y `/v1` divergen, manda la ruta del contrato.
- Herramienta: `tools/panel_capture.py`; módulo: `backend/app/wire/panel.py`.
