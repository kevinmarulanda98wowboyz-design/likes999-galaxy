# Envío público (`/recibir-like` + `POST /api/v1/public/like`)

## Qué hace

El visitante escribe su UID, elige la región y resuelve su propio Turnstile en
el navegador. El token Turnstile viaja en el cuerpo de la petición, se usa una
vez y **no se guarda** en el vault ni en disco.

La cuenta vinculada es **obligatoria** para enviar. El usuario registrado
vincula **su** cuenta de likesffx una vez. El backend guarda **solo el refresh
token cifrado** en `wire_user_creds`; nunca la contraseña. El cupo pasa a ser
del usuario (`likesffx:user:<id>`), no del servidor.

Sin una cuenta vinculada no hay envío: un usuario autenticado recibe
`503 sin_cuenta_vinculada` y un anónimo `401 sin_sesion`. El fallback operador
sigue existiendo solo como compatibilidad explícita
(`LIKES999_PUBLIC_LIKE_FALLBACK=operador`) y no se activa por defecto. Esa
cuenta operadora tiene `limite_dia: 1`, así que no sustituye la vinculación.

El registro en GRIID no crea cupo en likesffx. Lo que crea cupo propio es
vincular una cuenta del proveedor.

### Cómo se vincula hoy

El correo transaccional del proyecto de Supabase no está entregando
confirmaciones (`mailer_autoconfirm=false`). El camino que no depende de ese
correo es Google:

- **Google por redirección de Supabase.** Si el proyecto tiene configurado el
  client ID y el secreto OAuth de Google, `Potenciar cuenta` muestra
  `Vincular con Google`. El retorno es `/v2/vincular/retorno`, que canjea el
  `refresh_token` del hash y limpia la URL.
- **Google ya iniciado en likesffx.** El usuario entra a `likesffx.com/auth` con
  Google, copia `refresh_token` desde el Local Storage (`sb-…-auth-token`) y lo
  pega en `Potenciar cuenta`. Es el plan B que siempre funciona.
- **`id_token` de Google.** `POST /like/link/google` acepta un `id_token` y lo
  canjea con Supabase (`grant_type=id_token`). Está listo para cuando GRIID
  tenga un cliente Google que emita ese token; hoy no hay cliente configurado.

El backend no registra ni devuelve el refresh token ni el `id_token`.

## Contrato

`POST /api/v1/public/like` (el alias legado `/api/public/like` sigue
respondiendo, pero registra un aviso de versión)

```json
{"uid": "123456789", "region": "US", "turnstile_token": "<token del widget>"}
```

Respuestas:

| HTTP | `detail.error` | Significado |
| --- | --- | --- |
| 200 | — | `{"ok": true, "measured": N}` con `N > 0` |
| 400 | `region_no_soportada` | Región fuera de US/BR/SAC/NA |
| 409 | `duplicado_hoy` | Ese UID ya tuvo un envío confirmado en el ciclo actual |
| 409 | `relink_requerido` | La credencial del usuario caducó; debe vincular de nuevo |
| 429 | `limite_ip` | Demasiadas escrituras públicas desde la misma IP |
| 502 | `sin_delta`, `sin_baseline`, `cloudflare_403`… | El proveedor no confirmó entrega |
| 503 | `sin_adaptador`, `sin_auth`, `ventana_cerrada`… | Falta credencial, medidor o ventana |
| 503 | `sin_cuenta_vinculada` | Fallback `denegar` y el usuario no vinculó cuenta |
| 401 | `sin_sesion` | Fallback `denegar` y la petición es anónima |

Un `200` exige que el medidor independiente observe `likes_after > likes_before`.
Un 2xx del proveedor por sí solo **no** confirma nada.

### Vincular la cuenta del usuario

Todos los endpoints de vinculación exigen sesión GRIID y CSRF.

`POST /api/v1/public/like/link/refresh` es el sink universal:

```json
{"refresh_token": "<refresh_token de Supabase>"}
```

También acepta el JSON completo de `localStorage` (`sb-…-auth-token`); el
backend extrae `refresh_token` antes de canjearlo. Supabase puede emitir
refresh tokens opacos de 12 caracteres, así que el mínimo es 8, no 20. Supabase
valida y rota el token. Se guarda **el nuevo**; si Supabase no rota, se conserva
el entrante. Respuesta `{"ok": true, "rotado": true}`. Errores:
`400 refresh_invalido`, `429 limite_intentos`, `503 sin_anon_key`.

`POST /api/v1/public/like/link/google` acepta un `id_token` de Google:

```json
{"id_token": "<id_token de Google>"}
```

Se canjea con `grant_type=id_token&provider=google`. Errores:
`400 google_no_habilitado`, `429 limite_intentos`, `503 sin_anon_key`.

`POST /api/v1/public/like/link` sigue disponible para cuentas con contraseña:

```json
{"email": "usuario@dominio.tld", "password": "<contraseña del proveedor>"}
```

`GET /api/v1/public/like/status` exige sesión y devuelve:

```json
{"vinculado": true, "estado": "activo", "relink_requerido": false,
 "fallback": "denegar", "fallback_operador": false, "fallback_implementado": true,
 "google": {"redirigible": false, "motivo": "missing_oauth_secret",
            "authorize_url": "https://…/auth/v1/authorize?provider=google&apikey=…"},
 "mailer": {"email_habilitado": true, "autoconfirm": false,
            "estado": "configurado_sin_verificar"}}
```

`google.redirigible` es `true` solo si Supabase puede iniciar el OAuth de Google
(se comprueba sin seguir la redirección). `motivo` explica el fallo; hoy en
producción es `missing_oauth_secret` porque el proyecto tiene `external.google`
activo pero le falta el secreto OAuth. `authorize_url` es pública: la UI le
añade `redirect_to`.

`mailer` lee `/auth/v1/settings` sin enviar correo: `email_habilitado` sale de
`external.email`, `autoconfirm` de `mailer_autoconfirm` y `estado` queda en
`configurado_sin_verificar`. No confirma entrega; la UI muestra el email como
último recurso, marcado «solo si te llegó el correo».

Estados: `activo`, `sin_cuenta`, `needs_relink`, `revocado`.

## Deduplicación

- Por UID y ciclo de likesffx: contador persistente en `rate_limit_counters`
  con ventana de 86 400 s que empieza a las **13:00 de America/Sao_Paulo**, no a
  medianoche UTC. No se pierde al reiniciar.
- Por IP: `check_public_write`, ventana de una hora.
- En proceso: un candado evita dos peticiones simultáneas del mismo UID.

El contador de UID se marca **solo después** de un `ok` medido, así que un fallo
de credencial o de medidor no bloquea el reintento. El `Quota` del pipeline y el
`DailyDedup` reciben el mismo día de ciclo para no bloquear tres horas de más ni
liberar tres horas antes.

## Variables

```dotenv
LIKESFFX_SUPABASE_ANON_KEY=...
LIKESFFX_REFRESH_TOKEN=...        # cuenta operadora; rota en cada uso
LIKESFFX_ACCOUNT=likesffx         # identidad para el cupo por cuenta
LIKES999_WIRE_VAULT_KEY=...       # Fernet estable; recomendado en producción
LIKES999_WIRE_VAULT=/data/wire/vault.json
LIKES999_USER_CREDS_DB=/data/wire/user_creds.db
LIKES999_USER_CREDS_KEY=...       # opcional; si falta usa la clave del vault
LIKES999_PUBLIC_LIKE_FALLBACK=denegar  # denegar (defecto) | operador (opt-in)
LIKES999_PUBLIC_BASE_URL=https://griid.online  # redirect_to de Google
LIKES999_WIRE_IDEMPOTENCY=/data/wire/idem.json
LIKES999_WIRE_STATE_DIR=/data/wire/state
LIKES999_WIRE_EVIDENCE_DIR=/data/wire/evidence
LIKES999_KEYPOOL=/data/wire/keys.json
LIKES999_METER_FILE=/data/wire/meter.json
GARENA_MAIN_KEY=...
GARENA_MAIN_IV=...
LIKES999_PROFILE_RESOLVER=meter   # o un resolver con lectura real
```

`LIKESFFX_TURNSTILE_TOKEN` es solo una semilla para la CLI; el endpoint público
no la necesita. La `anon key` pública se lee del KeyPool; el refresh token de la
cuenta operadora se lee del entorno o del vault.

Si falta `LIKES999_WIRE_VAULT_KEY`, la clave se genera una vez y se guarda en
`<vault>.key` con permisos `0600`. Así el refresh token rotado sigue siendo
legible tras un reinicio. En producción conviene fijar la clave por entorno y
mantener el vault en un volumen persistente.

### Cuenta operadora

`tools/harvest/likesffx_login.py` crea o autentica la cuenta por la API de
Supabase y guarda email, contraseña y refresh token en un archivo `0600`. La
clave pública se lee de `--key`, de `LIKESFFX_SUPABASE_ANON_KEY` o del KeyPool.

```bash
set -a; . .vps/.env; set +a
python tools/harvest/likesffx_login.py \
  --email operador@dominio.tld --password '<secreto>' \
  --out ~/.ff_likesffx.json \
  --vault /srv/likes999-galaxy/data/wire/vault.json
```

El archivo local guarda email, contraseña y refresh token con permisos `0600`;
el vault guarda solo el refresh token cifrado, que es lo que lee el adaptador.
Si `--signup` no devuelve sesión, la cuenta quedó pendiente de confirmación por
email. Confírmala y vuelve a ejecutar el login sin `--signup`. No se debe pegar
el par email/contraseña en el repositorio.

### Credenciales por usuario

La tabla `wire_user_creds` vive en `LIKES999_USER_CREDS_DB` (por defecto
`/data/wire/user_creds.db`), separada de `guests.db` y de la base principal. El
refresh token se cifra con Fernet usando `LIKES999_USER_CREDS_KEY` o, si no
existe, `LIKES999_WIRE_VAULT_KEY` / `<vault>.key`.

- El refresh token se obtiene por Google o por el token pegado; la contraseña
  solo existe en el endpoint legado y se usa una vez, sin persistirse.
- Cada usuario tiene como máximo una cuenta por proveedor (`user_id`,
  `provider`).
- El cupo se separa por `likesffx:user:<id>`; no compite con
  `likesffx:operador`.
- La rotación de Supabase se escribe en la misma transacción lógica del envío,
  bajo un candado por usuario. Si el proveedor responde `401` dos veces, la fila
  pasa a `needs_relink` y `/like` responde `409 relink_requerido` hasta que el
  usuario vuelva a vincular.
- `LIKES999_PUBLIC_LIKE_FALLBACK=denegar` (defecto): solo usuarios vinculados;
  un anónimo recibe `401 sin_sesion` y un usuario sin cuenta
  `503 sin_cuenta_vinculada`. `operador` es opt-in para pruebas o migraciones:
  quien no vinculó usa la cuenta operadora. `cola` está declarado pero **no
  implementado**; el endpoint responde `503 cola_no_implementada` en vez de
  fingir una cola.

## Por qué el `dry_run` global no gobierna este endpoint

`LIKES999_DRY_RUN` protege el pipeline histórico (`submit_request`, worker y
proveedor `simulated`). El envío público usa la capa `wire` (ADR-0007/0010), que
tiene sus propias puertas: `allow_dispatch` antes de ejecutar y `allow_charge`
después, y solo confirma con delta medido. No se debe poner
`LIKES999_DRY_RUN=false` con `LIKES999_PROVIDER=simulated`: el arranque lo
rechaza, con razón.

## Seguridad

- La sitekey de Turnstile es pública; el secreto de la cuenta operadora no.
- El token del visitante no se registra en logs ni se devuelve en la respuesta.
- La contraseña del proveedor no se guarda ni se registra; solo el refresh token
  cifrado. La base `wire_user_creds` se crea con permisos `0600`.
- El `refresh_token` del hash se limpia con `history.replaceState` antes de
  canjearlo; nunca se escribe en logs ni en la URL final.
- `/like/link`, `/like/link/refresh` y `/like/link/google` exigen sesión y CSRF;
  además tienen límite de intentos por IP.
- La CSP de `/recibir-like` abre solo `https://challenges.cloudflare.com`; el
  resto de páginas conserva `default-src 'none'`.
- Un UID solo recibe un envío confirmado al día. El límite por IP es independiente.
- Si falta cualquier pieza, el endpoint responde cerrado con el nombre de la
  variable que falta; nunca simula una entrega.

## Estado del captcha (2026-12-13)

- La CSP de `/recibir-like` ya abría `https://challenges.cloudflare.com` en
  `script-src`, `frame-src` y `connect-src`; el widget se renderiza con
  `turnstile.render()` explícito y ahora muestra el código de error en la página.
- En `griid.online` el widget responde `110200 Domain not authorized` (el panel
  de Cloudflare lo confirma; en la referencia de errores, `110200` significa
  «Domain not authorized»). No es un problema de CSP ni de render.
- La sitekey `0x4AAAAAAGbjJYgLKi_4VJ-W` pertenece a likesffx y `griid.online`
  no está en su Hostname Management. Para habilitar el captcha hay que añadir
  `griid.online` y `www.griid.online` a esa sitekey en Cloudflare, o emitir una
  sitekey propia de GRIID con su secreto. Sin ese cambio, el envío público no
  puede obtener un token válido.
- Prueba decisiva del 2026-12-13 contra `POST https://likesffx.com/api/likes/send`
  con un access token de Supabase válido, UID inexistente de formato válido y
  `turnstileToken: "x"`: respondió `403 CAPTCHA_FAILED`. likesffx **sí valida**
  el token; quitar el widget no es una opción.
- Plan B `likeff`: `likeff.app` no resuelve (NXDOMAIN) y la función
  `free-likes-claim` responde `401 unauthenticated` sin una anon key válida. No
  hay `LIKESFF_LIKEOFF_ANON` en el repo ni en el VPS; el cambio de proveedor
  queda bloqueado hasta obtener esa clave pública.
- `/like/link/google` acepta ahora `id_token`, `access_token` o ambos. Intenta
  primero ambos, luego solo `id_token` y por último solo `access_token`. Queda
  probado con mocks; falta un access token real de Google para verificar contra
  Supabase.
- Candidato `likeff.com.br`: su API `GET /v1/like` exige una clave `lk_...` de
  un plan activo (desde R$ 29,90/mes), no tiene captcha y devuelve
  `likes_antes`/`likes_depois`, así que no necesitaría medidor de Garena. No es
  un cupo gratuito. Evaluación y sondas en
  `docs/wire/evidence/likeffbr/2026-12-13/README.md`; queda pendiente de la
  clave y de decidir el plan.
- ADR-0011 (2026-12-13) autoriza **probar** el backend del panel con la cookie
  del operador: `auth: session_cookie` es válido en el contrato, los `GET` de
  lectura son libres y el envío se limita a uno por prueba. La cookie vive
  cifrada en el vault con permisos `0600`; un `401` produce `needs_relink` y no
  se reintenta a ciegas. Si el panel usa CSRF, sin `X-XSRF-TOKEN` el `POST` da
  `419`. Un `409` es el cooldown de 24 h por UID, no una vía rota. Orden:
  vía 1 (clave `lk_`, 30 s) → vía 3 (`--map`, no gasta) → vía 2 (cookie) solo
  si el mapa muestra un endpoint de like interno. No se automatiza el login de
  Google del panel con cookies de Google. `likeff.com.br` ≠ `likeff.com`. El
  plan de pago sigue siendo necesario para producción, no para la captura. Ver
  `docs/adr/ADR-0011-captura-autenticada-panel.md` y
  `tools/panel_capture.py`.

## Limitaciones conocidas (2026-12-12)

- El VPS no tiene hoy `LIKESFFX_REFRESH_TOKEN` de operador ni
  `/data/wire/meter.json`. La `anon key` pública sí está en el KeyPool. Sin
  medidor, un envío de usuario vinculado llega al proveedor pero no puede
  confirmarse (`sin_baseline`); sin refresh de operador, el fallback responde
  `sin_adaptador`. No se inventó ninguna credencial.
- El proyecto de Supabase de likesffx tiene `external.google=true` y
  `mailer_autoconfirm=false`, pero `/auth/v1/authorize?provider=google` responde
  `400 validation_failed: missing OAuth secret`. Por eso el botón de Google
  aparece deshabilitado con ese motivo y el camino operativo hoy es pegar el
  `refresh_token` de una sesión de Google ya abierta en `likesffx.com/auth`.
  Para habilitar la redirección hay que cargar el client ID y el secreto OAuth
  de Google en el panel de Supabase; no se pueden inventar.
- GRIID no tiene `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, así que su flujo
  Google de `/cuenta/google` está apagado. El endpoint `/like/link/google`
  queda listo para un `id_token`, pero hoy no hay cliente que lo emita.
- La prueba de entrega del mailer no se pudo completar: `/auth/v1/otp` con un
  correo inexistente responde `422 otp_disabled` («Signups not allowed for otp»),
  y no hay buzón ni consentimiento para probar con una cuenta real. `/settings`
  confirma `external.email=true` y `mailer_autoconfirm=false`; el estado queda
  como `configurado_sin_verificar`.
- La prueba de `grant_type=id_token` tampoco se pudo completar: con un token
  falso Supabase responde `400 Bad ID token`, lo que solo demuestra que el
  endpoint existe. Falta un `id_token` real o el `aud` del cliente que usa
  likesffx para saber si un token de otro cliente pasaría la validación.
- Un `TOKEN_SESION` real de likesffx reveló que su `refresh_token` es opaco y
  mide 12 caracteres, no un JWT. El validador pedía mínimo 20 y lo rechazaba
  antes de llamar a Supabase; corregido a mínimo 8 con prueba de regresión. El
  token aportado era del 2026-12-11 y Supabase ya responde
  `refresh_token_not_found`, así que hace falta una sesión fresca para probar
  el canje completo.
- El canje real se verificó el 2026-12-12 con una sesión Google fresca:
  `POST /like/link/refresh` devolvió `200`, `rotado: true`, y
  `GET /like/status` quedó en `vinculado: true`, `estado: activo`. El token de
  prueba se rotó al canjearlo; para vincular una cuenta real hay que capturar
  una sesión nueva. La vía `id_token` sigue sin probar con un token real.
- `limite_dia: 1` se aplica por `superficie:cuenta`. La cuenta operadora sigue
  teniendo **un despacho al día**; el dedup por UID es una segunda barrera, no
  un multiplicador. Para más capacidad sin vincular usuarios habría que añadir
  cuentas operadoras y rotarlas (no implementado).
- El registro en GRIID **no** crea cupo en likesffx. Lo crea vincular una cuenta
  del proveedor. Con la política por defecto (`denegar`) no hay envío sin
  vincular. Si se activa `operador` como compatibilidad, el envío consume el
  cupo de la cuenta operadora y el primero que despacha agota el día; los demás
  reciben `limite_dia_alcanzado` (503).
- Cada usuario puede vincular una sola cuenta por proveedor. Un usuario con
  varias cuentas requeriría una clave `(user_id, provider, alias)` y no está
  implementado.
- El candado de rotación es por proceso. Con varios workers sobre el mismo
  usuario, dos refresh simultáneos pueden competir; para producción multi-worker
  hay que mover el candado a la base o a un lock distribuido.
- `fallback=cola` no está implementado: devuelve `503 cola_no_implementada`.
- `tools/harvest/meter.py --from-curl` ya extrae el host y `meter_likes` acepta
  un JWT de sesión sin `open_id`. `mint()` sigue deshabilitado por T-58: el
  medidor no registra invitados. Sin un `meter.json` válido el delta no se puede
  confirmar y el endpoint falla cerrado con `sin_baseline`.
