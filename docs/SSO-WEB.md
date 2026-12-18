# SSO web: code -> token en nuestro backend

Fecha: 2026-12-11. Estado: helper local; `app_id` `100067` y redirect
`gop100067://auth/` confirmados. Falta un `code` real fresco para decidir si el
exchange y `MajorLogin` son viables. El `client_secret` es público del cliente
FF: se trata como configuración, no como secreto privado.

## Objetivo

Que el titular autorice su cuenta en **nuestra** web y que el `code` se canjee
en **nuestro backend**. El navegador nunca recibe `access_token` ni
`refresh_token`; solo una cookie de sesión.

## Requisitos que no se pueden inventar

1. `app_id` del cliente Garena.
2. `redirect_uri` exacto registrado para ese `app_id`.
3. `client_secret` del cliente, solo en el servidor.
4. Consentimiento del titular y cuenta nivel 50+.
5. Revisión de términos de Garena: el `client_secret` del APK identifica a la
   app, no autoriza automatización ni exime de sus reglas.

## Antes de SSO

Si la cuenta tiene contraseña de Garena, usa el password grant existente
(`backend/app/guests/oauth.py:grant_token`). SSO es para cuentas vinculadas solo
a Facebook/Google sin contraseña; no es el canal primario.

## Dos modos

### A. Pegar la URL (sin dominio propio)

- `redirect_uri` es el scheme de la app (`gop100067://auth/`).
- El usuario autoriza, copia la URL de retorno y la pega en nuestra web.
- El backend extrae `code`, lo canjea una vez y lo descarta.
- Ventaja: no hace falta dominio ni callback público.
- Límite: depende de que el navegador muestre la URL de retorno; no es un
  callback automático.
- Mejor variante: `auth_url(..., json_mode=True)` añade `format=json`; Garena
  devuelve el `code` en el cuerpo y se evita el redirect `gop100067://auth/`.
  El usuario pega el JSON y `extract_code` lo acepta.

### B. Callback HTTPS (requiere registrar el redirect)

- `redirect_uri` es `https://<dominio>/auth/garena/callback`.
- `/auth/garena/start` genera `state` y redirige a Garena.
- `/auth/garena/callback` valida `state`, canjea el `code` y crea sesión.
- Ventaja: flujo automático.
- Límite: Garena debe aceptar ese redirect para el `app_id`; no se puede
  cambiar a nuestro dominio por voluntad propia.

## Flujo servidor

```text
GET  /auth/garena/start
  -> state aleatorio, cookie HttpOnly/SameSite=Lax
  -> 302 a auth_url(app_id, redirect_uri, state)

GET/POST /auth/garena/callback
  -> valida state
  -> exchange(code)  # una vez; no se loguea
  -> guarda refresh_token cifrado por cuenta
  -> cookie de sesión; redirige a la app
```

El `code` no se guarda, no se imprime y no se manda a un tercero. El
`refresh_token` se cifra en disco y se puede revocar.

## Después del token

- Compuerta de nivel (`LIKES_NIVEL_MINIMO`, por defecto 50).
- `GetPlayerPersonalShow` antes y después; sin delta no hay éxito.
- Un like por par `(emisor, target)` con ledger.
- Presupuesto diario y jitter; refresh antes de cada lote.
- `NOT_VIP` o flag apagado es estado de cuenta, no bug de wire.

## Extracción del APK

Solo inspección estática; no se ejecuta el APK.

1. `unzip -l` para ver `AndroidManifest.xml`, `classes*.dex`, `assets/`,
   `lib/*/libil2cpp.so` y `global-metadata.dat`.
2. `strings`/`grep` sobre el manifiesto y las librerías:
   - `app_id`, `client_id`, `client_secret`
   - `redirect_uri`, `garena://`, `sso.garena.com`
   - `100067` u otro id de cliente
3. Confirmar que el `redirect_uri` pertenece al mismo `app_id`; un code de otro
   cliente no se puede canjear (`invalid_grant`).
4. No subir el APK a servicios de terceros; se inspecciona localmente.

## Sonda de decisión

El `code` vive minutos y es de un solo uso. Capturarlo con `Preserve log` en
DevTools y pasarlo por stdin, nunca por el historial:

```bash
export GARENA_CLIENT_SECRET='<TOKEN_REDACTADO>'
export GARENA_SSO_APP_ID=100067
export GARENA_SSO_REDIRECT='gop100067://auth/'
PYTHONPATH=backend python tools/sso_probe.py
```

Si el exchange devuelve `access_token`, `tools/sso_probe.py` muestra solo
`_keys` (nombres de campos), no valores. Después, con el token ya canjeado:

```bash
SSO_TOKEN='<TOKEN_REDACTADO>' SSO_UID='<UID>' \
  PYTHONPATH=backend python tools/sso_login_probe.py
```

`open_id_type=4` es el valor de invitado. La sonda prueba 1..5 y se detiene en
el primer JWT. Si los cinco tipos fallan con `BR_GOP_TOKEN_AUTH_FAILED`, el SSO
no alimenta `MajorLogin` y se documenta como descartado; si todos dan
`LoginConfigError`, falta endpoint/clave, no es el tipo.

## Pendiente

- Recibir un `code` fresco de una cuenta propia.
- Decidir con la sonda si SSO es viable; si no, usar LimiteLike con su code.
- Implementar `/auth/garena/start` y `/auth/garena/callback` con `state`.
- Probar con una cuenta propia y medir el delta real.

## Resultado 2026-12-13 (TOKEN_GARENA)

- `POST https://100067.connect.garena.com/oauth/token` existe: `GET` devuelve
  `405 error_method_not_allowed`.
- El `TOKEN_GARENA` recibido era una URL de
  `https://api-recompensas-br.pagostore.com/oauth/callback_redirect1/?app_id=100067&code=...`.
  Se canjeó con `grant_type=authorization_code`, `client_id`/`app_id` `100067`,
  el `client_secret` público y el `redirect_uri` exacto del callback:
  `200 {"error":"invalid_grant"}`.
- Lectura: el endpoint y el secreto responden; el code ya estaba consumido,
  caducado o no correspondía a ese redirect. Un code es de un solo uso.
- `tools/sso_probe.py` ahora acepta `TOKEN_GARENA`, `--url` o `--code`, usa el
  endpoint correcto y guarda la sesión en `~/.ff_meter.json` con modo `0600`.
- Pendiente: un code fresco capturado **antes** de que otro sitio lo canjee.

## Verificado 2026-12-13: Facebook -> Garena -> like

- El callback de Facebook se completa con `POST /oauth/token/facebook/exchange`
  (form-urlencoded) y `facebook_access_token`; devuelve un `code` Garena.
- El `code` se canjea en `https://100067.connect.garena.com/oauth/token` con el
  `redirect_uri` del `state`; devuelve `access_token`, `refresh_token` y
  `open_id`.
- `MajorLogin` con `open_id_type=1` y `platform_type=3` devolvió JWT y
  `account_id=8587184740` (US).
- Un POST real a `/LikeProfile` subió el contador de `449151906` de 24515 a
  24516. El layout verificado es `int64 uid=1; string region=2;`; el proto
  provisional con `string uid`/`timestamp`/`count` no entrega.

## Endpoint y pool (2026-12-13)

- `GET /sso/start` redirige al login de Garena.
- `POST /api/v1/public/like/link/sso` acepta el callback pegado, canjea el code
  y guarda la sesión cifrada con alias, UID, nivel y región.
- `POST /api/v1/public/like/link/guest` acepta UID + contraseña de invitado,
  hace `MajorLogin` con `platform_type=1` y guarda la sesión cifrada.
- `GET /api/v1/public/like/pool/status` muestra cuentas activas y capacidad.
- `POST /api/v1/public/like/pool/order` encola un objetivo y lanza el pool.
- Detalle y cron en `docs/wire/POOL-GARENA.md`.

## ADR-0011: captura autenticada y redirect exacto (2026-12-13)

- `/sso/start` usa por defecto `gop100067://auth/` (app de Garena). El code
  se canjea con el `redirect_uri` exacto que lo produjo; no se reintenta con
  otro redirect ni con el callback de PagoStore.
- Un code de PagoStore/LimiteLike sigue siendo válido si se pega la URL
  completa: se canjea contra su propio callback. Un code suelto usa
  `gop100067://auth/`.
- `POST /api/v1/public/like/link/dump` (sesión + CSRF) canjea **un** code y
  devuelve el `MajorLogin` construido (`url`, `headers`, `body_hex`,
  `body_pb`, `redirect_uri`, `region`, `client_ip`) sin enviarlo. Sirve para
  comparar dos puertas con dos codes distintos.
- `GARENA_PROXY` / `GARENA_PROXY_<REGION>` y `GARENA_CLIENT_IP` /
  `GARENA_CLIENT_IP_<REGION>` permiten fijar salida e IP de región. El dump
  indica `proxy_configured`; no se inventa un proxy.
- `open_id_type` y `platform_type` salen del `platform` del token; si
  `main_active_platform` no coincide, el enlace falla con
  `platform_mismatch` antes de `MajorLogin`.
- La URL de consentimiento de Facebook (`web.facebook.com/privacy/consent/`)
  no es un callback y no contiene `code`. Hay que pegar la URL posterior a
  `auth.garena.com/universal/oauth/facebook#access_token=...` o, mejor, la
  final `gop100067://auth/?code=...`.
- `/sso/start` añade `format=json` al authorize para que Garena devuelva el
  `code` en el cuerpo y no intente abrir `gop100067://auth/`. Si el navegador
  muestra igualmente "Abrir Free Fire", no cierres esa ventana: el `code` está
  en la URL del diálogo. Cópialo con DevTools (Network, Preserve log) o usa el
  callback web `?flow=pagostore`.
