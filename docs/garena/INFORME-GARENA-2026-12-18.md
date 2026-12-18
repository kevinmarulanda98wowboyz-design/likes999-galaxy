# Informe técnico — vinculación Garena / Free Fire en GRIID 2.0

Fecha: 2026-12-18  
Repo: `kevinmarulanda98wowboyz-design/likes999-galaxy`  
Producción: `griid.online` · VPS `64.225.121.178` · `/srv/likes999-galaxy`  
Contenedor: `likes999-backend`  
Revisión viva al cierre de este informe: **`4e0ed5d`**

---

## 1. Resumen ejecutivo

La vinculación **todavía no funciona de extremo a extremo**. Lo que ya está resuelto:

- El flujo SSO ya llega a la pantalla de Garena y el botón de Facebook abre Facebook.
- El `code` de OAuth se puede canjear correctamente.
- El backend ya construye el `MajorLogin` de OB56 con el contrato actualizado.
- El error de pagostore que enviaba el `code` al relay equivocado quedó corregido.
- La tarjeta de potenciar ya distingue cuentas activas del respaldo LimiteLike.

El bloqueo actual es **MajorLogin**:

- OB56 responde **HTTP 500** con un cuerpo cifrado de **65 bytes**.
- El texto descifrado corresponde a un rechazo de protección/anti-bot, no a “cuenta inválida”.
- OB55 responde **HTTP 503** en los hosts probados.
- `version.common.redflamenco.com/live/ver.php` responde **500**, por lo que el contrato dinámico de versión no está disponible.

Además, las cuentas del pool **siguen en la base**, pero sus JWT ya caducaron. No tienen `refresh_token` ni contraseña guardada, así que el motor no puede renovarlas solo. Por eso la tarjeta muestra 0 cuentas activas y aparece el respaldo LimiteLike.

Conclusión: **no es un problema de la cuenta del usuario**. Es un problema de contrato/versión/protección del login de juego de Garena y de cuentas de pool sin credencial renovable.

---

## 2. Estado actual de producción

Verificado en `https://griid.online/health`:

```json
{"status":"ok","app":"GRIID","version":"0.6.0","revision":"4e0ed5d","provider":"native"}
```

Rutas relevantes:

| Ruta | Estado actual |
|---|---|
| `GET /sso/start` | 302 a Garena usando callback web de pagostore |
| `GET /sso/start?flow=pagostore` | Igual: callback web, sin abrir Free Fire |
| `GET /sso/start?flow=app` | 302 usando `gop100067://auth/` |
| `POST /api/v1/public/like/link/preflight` | 200 si hay sesión GRIID |
| `POST /api/v1/public/like/link/sso` | 502 `major_login_500` cuando MajorLogin falla |
| `GET /api/v1/public/like/pool/status` | 200, pero `cuentas_activas: 0` si los JWT caducaron |

La pantalla de Garena carga correctamente (`auth.garena.com/universal/oauth`) y muestra Facebook, Google, Garena, etc. El botón de Facebook llega al login de Facebook.

---

## 3. Flujo actual de vinculación

### 3.1 Inicio SSO

`GET /sso/start` crea una URL de autorización de Garena:

```text
https://auth.garena.com/universal/oauth
  ?platform=4
  &all_platforms=1
  &client_id=100067
  &redirect_uri=<callback>
  &response_type=code
  &locale=en-SG
  &scope=get_friends_info get_user_info get_friends payment send_request
```

El callback por defecto ahora es el web de pagostore:

```text
https://api.ff.garena.co.id/auth/auth/callback_n
  ?site=https://api-recompensas-br.pagostore.com/oauth/callback_redirect1/
```

Con `?flow=app` se conserva el esquema registrado:

```text
gop100067://auth/
```

El esquema `gop100067://` es el que provoca el diálogo “Abrir Free Fire”. Si el navegador marcó “Siempre”, deja de preguntar y puede quedar una pantalla en blanco. Por eso el flujo por defecto pasó a web.

### 3.2 Canje del callback

`garena_link.link_from_callback(raw)`:

1. Detecta errores OAuth (`access_denied`, etc.).
2. Extrae un EAT si el callback ya lo trae.
3. Si es callback de pagostore, usa `PAGOSTORE_REDIRECT` y canjea el `code` directo contra:
   ```text
   https://100067.connect.garena.com/oauth/token
   ```
4. Si es callback de discountstore, intenta primero su relay de EAT.
5. Con `access_token` + `open_id`, llama a `_login_with_token`.
6. `_login_with_token` llama a `_major_login`.
7. Si MajorLogin devuelve JWT, `verify_session` valida el perfil y se guarda en el vault.

### 3.3 Payload de MajorLogin OB56

Implementado en `backend/app/guests/login.py`:

- Campos 3, 4, 5, 7, 8, 9, 11–30, 42, 57, 60–107 y 102.
- Campo 106:
  ```text
  cdn_url|abhotupdate_cdn_url|md5(gamevar)
  ```
- Campo 107:
  ```text
  vercfg_sign
  ```
- Campo 57: hash MD5 de 32 hex del `device_id`.
- Campo 20: IP regional de la cuenta, no la IP del VPS.
- Campo 99/100: plataforma.
- Campo 102: bloque `security_info`.

Headers actuales de OB56:

```text
Host: loginbp.ggblueshark.com
Accept: */*
Accept-Encoding: deflate, gzip
Authorization: Bearer
Content-Type: application/octet-stream
ReleaseVersion: OB56
User-Agent: UnityPlayer/2018.4.11f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)
X-GA: v1 1
X-GA-SV: <timestamp Unix actual>
X-GA-RV: OB56
X-Unity-Version: 2018.4.11f1
```

Puntos importantes:

- `X-GA-SV` **no** es `"1"` ni la firma. Debe ser un timestamp Unix fresco. Un valor fijo produce `SignError1`.
- `Authorization: Bearer` va **sin espacio final**; `httpx` rechaza `"Bearer "` con `Illegal header value`.
- `X-GA-RV` se agregó con el release (`OB56`).
- El `Content-Type` debe ser `application/octet-stream` para OB56; `application/x-www-form-urlencoded` se conserva para OB55.

---

## 4. APK descompilada / análisis IL2CPP

### 4.1 Artefactos disponibles

En `/tmp/ffapk`:

| Archivo | Tamaño |
|---|---:|
| `base.apk` | 14.8 MB |
| `split_config.arm64_v8a.apk` | 84.8 MB |
| `split_asset.apk` | 340.7 MB |
| `libil2cpp.so` | 181.3 MB |
| `global-metadata.dat` | 45.8 MB |
| `meta.strings` | 12.8 MB |

Herramienta de dump:

```text
/tmp/ildsrc/Il2CppDumper
```

Se trabajó con el binario y el código de Il2CppDumper. El `dump.cs` generado no quedó versionado en el repo; los artefactos de entrada sí están en `/tmp/ffapk`.

### 4.2 Hallazgos del dump

Según el análisis de `Assembly-CSharp.dll`/IL2CPP:

- `VerInfoIntegrity.BuildRaw` en `0x87132A8`.
- `BuildRaw` concatena cinco valores sin separador:
  ```text
  cdn_url + abhotupdate_cdn_url + gamevar + vercfg_sign + md5hex(gamevar)
  ```
- Strings relevantes:
  - `X-GA`
  - `X-GA-RV`
  - `X-GA-SV`
  - `ReleaseVersion`
- Métodos/ramas observadas:
  - `Has`
  - `Not`
  - `IsPatched`
  - `Circle`

### 4.3 Contradicción importante: campo 106

El dump sugiere `BuildRaw`, pero el contrato que usan implementaciones vivas del cliente para el campo 106 es:

```text
cdn_url|abhotupdate_cdn_url|md5(gamevar)
```

Por eso el código actual:

- usa `build_vercfg_field()` para el campo 106;
- conserva `build_vercfg_raw()` **solo como diagnóstico**;
- no usa `BuildRaw` en producción.

Esto fue un cambio de hipótesis: la concatenación sin separadores no fue suficiente para pasar el gate. Falta confirmar con una captura real del cliente si el campo 106 definitivo es el pipe o si `BuildRaw` se usa en otro campo/versión.

---

## 5. Hallazgos de las pruebas en vivo

### 5.1 OAuth

- `dump_from_callback` canjeó correctamente un `code` real de pagostore.
- Devolvió `dump_ok`, `body_pb` y `payload_hex`.
- Eso demuestra que el `code` era válido y que el canje OAuth funciona.
- El `code` es de **un solo uso**. Después de usarlo con `dump_from_callback`, `link_from_callback` devolvió `invalid_grant`.
- Regla operativa: **no usar `dump_from_callback` con un code que se vaya a vincular**. Para vincular, llamar `link_from_callback` directamente una sola vez.

### 5.2 MajorLogin

Resultados de sondas:

| Host/variante | Resultado |
|---|---|
| `loginbp.ggblueshark.com` OB56 | HTTP 500, cuerpo cifrado 65 bytes |
| `loginbp.ggblueshark.com` OB55 | HTTP 503 |
| `loginbp.ppmainecoonghj.com` | HTTP 503 |
| `clientbp.*` | HTTP 503 |
| `version.common.redflamenco.com/live/ver.php` | HTTP 500 |
| `MajorLogin` con guest recién creado | 500 / 65 bytes |
| `MajorLogin` con cuenta existente (`sebas`) | 500 / 65 bytes |
| `MajorLogin` OB55 y OB56, US y SAC | 500 / 65 bytes |

El cuerpo de 65 bytes se descifra como rechazo de protección (“Protection Bypass”), no como error de credenciales. No es específico de una cuenta.

### 5.3 Error de pagostore corregido

Antes de `cf45e45`, el log mostraba:

```text
POST /api/v1/public/like/link/preflight 200
SSO discountstore status=400 eat=False len=28
SSO link failed stage=sso_missing: invalid_request
POST /api/v1/public/like/link/sso 422
```

Causa: se enviaba el `code` de pagostore al relay de discountstore. Ese relay solo conoce sus propios callbacks y respondía `invalid_request`; además podía invalidar el código antes del canje directo.

Corrección: para callbacks de pagostore se omite discountstore y se canjea directo con `PAGOSTORE_REDIRECT`.

### 5.4 Por qué aparece el mensaje actual

El mensaje:

> Garena confirmó la caída del login de juego (HTTP 5xx). No es tu cuenta: pega un JWT ya emitido o usa el respaldo LimiteLike.

Viene del código `major_login_500` de `api_public_like.py`. Se dispara cuando `link_from_callback` no obtiene JWT después de todos los intentos de MajorLogin. El HTTP interno es 502. Es correcto como diagnóstico: Garena está devolviendo 5xx en el login de juego.

---

## 6. Cambios realizados

Commits recientes relevantes:

| Commit | Cambio |
|---|---|
| `42dda81` | Primer intento con `BuildRaw` y `X-GA-SV=1` |
| `0476a33` | `X-GA-SV` timestamp, campo 106 con pipe, `X-GA-RV` |
| `1ff3f60` | Corregir `Authorization: Bearer` para `httpx` |
| `cf45e45` | Omitir discountstore en callbacks de pagostore |
| `601a4a9` | SSO web por defecto y conteo de activas por usuario |
| `4e0ed5d` | No marcar como vinculado solo por el respaldo LimiteLike |

También se actualizaron tests de:

- headers (`X-GA-SV`, `Authorization`);
- canje de callback de pagostore;
- relay de discountstore;
- `sso/start` por defecto;
- conteo de cuentas activas.

---

## 7. Pruebas ejecutadas

### 7.1 Backend

Resultados actuales de los subconjuntos relevantes:

| Suite | Resultado |
|---|---|
| `backend/tests/test_garena_link.py` | 27 passed |
| `backend/tests/test_major_login_status.py` | 16 passed |
| `backend/tests/test_public_like.py` | 38 passed |
| `backend/tests/test_login_errors.py` | 13 passed, 4 failed |

Los 4 fallos de `test_login_errors.py` son tests viejos/desalineados con el código actual:

1. `test_cuerpo_cifrado_roundtrip`: depende del estado de claves/caché del módulo.
2. `test_sin_claves_es_config`: el módulo ya cargó una clave antes del test.
3. `test_payload_ob56_incluye_version_y_codigo`: espera el campo 57 con plataforma, pero el código usa el hash del cliente.
4. `test_major_login_reintenta_ob56_tras_gate_de_version`: espera el kwarg `ob56`, que ya no se pasa igual.

No son fallos del flujo nuevo de SSO, pero hay que actualizarlos para que la suite completa sea confiable.

### 7.2 Frontend

`npm --prefix frontend run build` terminó correctamente con Vite.

### 7.3 Producción

- `/health` 200 con revisión `4e0ed5d`.
- `/sso/start` 302 a Garena con callback web.
- Pantalla de Garena 200 y botón de Facebook funcional.
- Facebook llega al login de Facebook.
- No hay evidencia de un link exitoso con JWT emitido después de los cambios.

---

## 8. Estado real del pool de cuentas

Base: `/data/wire/user_creds.db` (SQLite cifrado con el vault).

Estado observado:

- 11 cuentas totales.
- 7 con `status=activo`, pero **todas con JWT vencido**.
- 4 con `status=needs_relink` y `last_error=auth_401`.
- `cuentas_activas=0`.
- `capacidad=0`.
- `provider_ready=true` porque hay un code de LimiteLike cargado.

Cuentas con `status=activo` pero JWT vencido:

| Alias | UID | Región | JWT exp |
|---|---|---|---|
| Likesff01 | 8587184740 | US | vencido |
| Likesff1 | 19420719794 | US | vencido |
| Niyiret | 9873652798 | US | vencido |
| Likesff1 | 19391347635 | US | vencido |
| Likesuriel | 18801655551 | US | vencido |
| Uriellike | 5286739561 | US | vencido |
| sebas | 14184728652 | US | vencido |

Cuentas `needs_relink`:

- Jova22
- Boyka
- 11312718670
- Jhaniel

### Por qué no se renuevan solas

`renew_due()` solo renueva si hay:

- `refresh_token`, o
- contraseña guardada.

En estas cuentas:

- `refresh_token` está vacío.
- `password_enc` es `NULL`.

Por eso el motor no puede renovar el JWT y `capacity()` las excluye. No están borradas; están vencidas.

### Por qué aparece LimiteLike

`provider_ready()` devuelve `true` si hay un code de LimiteLike cargado. La tarjeta mostraba ese respaldo como si fuera una vinculación. Ya se corrigió para que:

- “Cuentas activas” use el conteo del usuario;
- el respaldo no marque la tarjeta como “vinculada”;
- se muestre “No hay cuentas Garena activas” cuando corresponde.

---

## 9. Qué falta para que vuelva a vincular como antes

### P0 — Resolver MajorLogin OB56

Es el bloqueo principal. Sin JWT no hay cuenta activa, aunque el OAuth funcione.

Trabajo pendiente:

1. Obtener una **captura real** de un `MajorLogin` exitoso del cliente/APK:
   - headers completos;
   - body protobuf completo;
   - versión, release y firma;
   - respuesta 200 y JWT.
2. Comparar esa captura con el request actual:
   - campo 106 y 107;
   - campo 57;
   - campos 99/100;
   - campo 102;
   - `X-GA-SV`, `X-GA-RV`, `ReleaseVersion`;
   - IP/región.
3. Confirmar si el campo 106 definitivo es `cdn|ABHotUpdates|md5(gamevar)` o `BuildRaw`.
4. Confirmar el contrato real de `ver.php`; hoy responde 500. Mientras tanto se usa el fallback estático, que puede estar obsoleto.
5. Confirmar si el 500/65 bytes es DataDome/protección, versión o firma. No asumir que es “cuenta inválida”.
6. Probar con un `code` OAuth fresco y una cuenta real; no usar `dump_from_callback` antes de `link_from_callback`.

### P1 — Revincular las cuentas del pool

Cada cuenta necesita un code nuevo. El flujo recomendado:

```text
https://griid.online/sso/start?flow=pagostore
```

Luego pegar la URL con `code=...` en la tarjeta, una sola vez.

Si se usa el flujo `?flow=app`, el navegador puede ofrecer “Abrir Free Fire”; no abrirlo. Si ya se marcó “Siempre”, usar el flujo web o un navegador/incógnito.

### P2 — Renovación automática

Cuando el canje OAuth devuelva `refresh_token`, guardarlo y usarlo en `refresh_session`. Hoy las cuentas SSO no tienen refresh token y mueren a las ~24 h.

### P3 — Validación end-to-end

Después de un link exitoso, verificar:

- JWT emitido;
- `verify_session` 200;
- UID/nivel/región;
- `status=activo`, `state=active`;
- `jwt_exp` futuro;
- `capacity()` > 0;
- envío real de un like.

### P4 — Tests

Actualizar los 4 tests viejos de `test_login_errors.py` para que la suite completa no dé falsos negativos.

---

## 10. Handoff para Venice AI

### Diagnóstico que debe asumir

- OAuth y canje del `code`: funcionan.
- SSO web: funciona.
- `MajorLogin` OB56: falla con 500/65 bytes.
- No es un problema de una cuenta concreta.
- El pool está vencido, no borrado.
- LimiteLike es solo respaldo; no arregla MajorLogin.

### Preguntas técnicas que debe responder

1. ¿Qué request exacto envía el cliente OB56 que sí obtiene JWT?
2. ¿Cuál es el contrato vigente de `ver.php` y por qué devuelve 500?
3. ¿El campo 106 es pipe o `BuildRaw`?
4. ¿Qué header/attestation falta para evitar “Protection Bypass”?
5. ¿El `X-GA-SV` debe ser timestamp del servidor, del cliente o de un reloj sincronizado?
6. ¿Qué versión/release acepta el host hoy?
7. ¿El canje OAuth devuelve `refresh_token`? Si sí, guardarlo.

### Regla de oro

No consumir el `code` con herramientas de diagnóstico. Un `code` = un intento de link. Si se usa `dump_from_callback`, ya no se puede usar para vincular.

---

## 11. Comandos útiles

Ver estado de producción:

```bash
curl -sS https://griid.online/health
```

Ver redirección SSO web:

```bash
curl -sS -D - -o /dev/null https://griid.online/sso/start
```

Probar suites relevantes:

```bash
python3 -m pytest backend/tests/test_garena_link.py -q
python3 -m pytest backend/tests/test_major_login_status.py -q
python3 -m pytest backend/tests/test_public_like.py -q
```

Consultar estado del pool sin exponer tokens:

```bash
docker exec -i likes999-backend python - <<'PY'
from app.api_public_like import pool_status
# requiere un objeto auth con user.id
PY
```

---

## 12. Conclusión

La parte de OAuth, callback web, canje de code y contrato de payload ya está mucho más cerca. El bloqueo real sigue siendo **MajorLogin OB56**, y sin una captura exitosa del cliente o el contrato vigente de versión/firma no se puede garantizar el link.

Las cuentas del pool no se perdieron: están vencidas. Para que el motor vuelva a usarlas hay que revincularlas y, si Garena devuelve refresh token, implementar su rotación para que no vuelvan a caducar cada día.

---

## 13. Verificación final del 2026-12-18 (post-informe)

### Lo que quedó confirmado

- `ver.php` **sí responde 200** si se envían los parámetros completos:
  `version`, `lang`, `device`, `channel`, `appstore`, `region` y `app_id`.
  La consulta sin parámetros devuelve 500; no es una caída del contrato.
- El contrato vigente devuelve `server_url=https://loginbp.ppmainecoonghj.com/`,
  `remote_version=1.135.4`, `latest_release_version=OB56` y `vercfg_sign`
  rotativo. El código de link ya usa la firma y el host vivos, no sólo la
  constante local.
- El host de MajorLogin responde `HTTP 500` con `content-type: text/plain`,
  `x-ga-rv: 1` y un cuerpo de **65 bytes**: 64 bytes de marco + `\n`.
- El mismo 500 aparece con:
  - `ReleaseVersion` OB54/OB55/OB56;
  - `X-GA-RV` ausente, `1`, `OB56` o `1.135.4`;
  - `X-GA-SV` con hora actual y hora del servidor;
  - `Authorization` presente y ausente;
  - headers de referencia (Dalvik, `X-Unity-Version`, `X-GA: v1 1`);
  - `Expect`, `Keep-Alive`, `Accept-Encoding: gzip` presentes y ausentes;
  - payload mínimo de 4 campos, payload completo de OB56, prefijo de 64 ceros,
    prefijo del marco de error y SHA-512 del `BuildRaw`;
  - cuentas guest nuevas y las cuentas públicas de referencia (`AMERICAS`,
    `GLOBAL`).
- El cuerpo de error no se descifra con `LOGIN_KEY/IV` ni con
  `GARENA_MAIN_KEY/IV` en AES-CBC/ECB. No se debe presentar ese marco como
  “Protection Bypass” confirmado: es una hipótesis.
- `griid.online` quedó desplegado en `revision=d66b97e`, `provider=native`, `dry_run=false`; el contenedor está healthy.

### Cambios de código de esta pasada

- `garena_link._ob56_config()` usa `vercfg_sign` y `server_url` devueltos por
  `ver.php`; antes sólo actualizaba `remote_version`.
- El device_id se mantiene estable entre reintentos; cambiarlo por intento
  producía una sesión nueva y podía empeorar el 500.
- `_major_login()` deja de reintentar el marcador clásico cuando Garena
  responde `BR_LOGIN_VERSION_NOT_ALLOW`; pasa directo a OB56.
- Tests de `test_login_errors.py` alineados con la clave del cliente y el
  campo 5 del payload OB56. Suite relevante: **94 passed**.
- Prueba real dentro del contenedor de producción, con la cuenta pública
  `AMERICAS` y el `vercfg` vivo (`1.9346773058e02f4a`, `1.135.4`,
  `loginbp.ppmainecoonghj.com`): `MajorLogin HTTP 500`, cuerpo de 65 bytes.
  Es el mismo resultado que antes del despliegue; el 500 no depende de la
  firma local ni del host fijo.

### Lo que falta para cerrar T4/T6

1. Obtener una captura real de un MajorLogin OB56 exitoso (dispositivo propio,
   cuenta propia y cliente oficial) o el contrato de attestation/frame.
2. Confirmar si los 64 bytes del request son `BuildRaw`, un hash o un frame
   nativo; el dump actual no permite afirmarlo.
3. Repetir el link end-to-end y verificar JWT, `verify_session`, `status=activo`
   y `capacity()>0`.

Mientras Garena mantenga el 500 uniforme, ningún cambio de payload local puede
demostrarse como arreglo. El respaldo LimiteLike sigue siendo la única vía
operativa, y no se debe marcar una cuenta como vinculada sólo por el respaldo.

---

## 14. Lectura exacta de los 65 bytes y granja (2026-12-18)

### Lectura sin recortes

Petición de control: `POST /MajorLogin` con `b"abc"`, `ReleaseVersion: OB56`.
Respuesta: `HTTP 500`, `content-length: 65`, `x-ga-rv: 1`.
Cuerpo: **64 bytes AES-candidatos + `\n`**.

Ciphertext (64 B):

```text
0b7d9f6dd62d353f6c435273f8e2acce05431e6f901e28081de4fdfd6b9af5e7
27f3049c9e323f2d8ee736c417851a0f271dce3c149ba6e95370d615ad721700
```

Descifrado AES-128-CBC con `LOGIN_KEY`/`LOGIN_IV`, **sin quitar padding**:

```text
plain hex:
ad677d7c4a4308e0df423be21715b0bf0fbda51b43f2193672c5ddc6c609afe1
fc57a6ab470aa2942988d4be0894d3fba20b98dde733d71f4555b550db21121b

plain ascii:
.g}|JC...B;.........C..6r........W..G...)............3..EU.P.!..
```

No aparece `Protection Bypass`, ni texto legible, ni un padding PKCS7 válido.
El mismo resultado se obtiene con `GARENA_MAIN_KEY`/`GARENA_MAIN_IV`, con
AES-ECB, con IV antepuesto y con las permutaciones de key/IV. Por tanto:

- **No está demostrado** que esos 64 bytes sean AES-CBC con la key/IV del
  juego. La hipótesis es razonable, pero no se sostiene con las claves
  conocidas.
- **No está demostrado** que el 500 sea “Protection Bypass”; puede ser un
  cuerpo opaco de rechazo. No se debe escribir esa etiqueta como hecho.
- Lo que sí está confirmado: el servidor negocia `x-ga-rv: 1` y devuelve una
  decisión de aplicación, no un crash de parseo.

### Backend de la granja ya implementado

- `POST /internal/auth/ingest`
  - Exige `LIKES999_FARM_TOKEN` (`X-Farm-Token` o `Authorization: Bearer`).
  - Valida JWT, `exp`, UID del claim, región y `server_url` con allowlist
    Garena (rechaza HTTP, IPs y localhost).
  - Llama a `verify_session()` antes de guardar; no acepta JWT sin perfil.
  - Actualiza la cuenta existente por UID (aunque esté en `needs_relink`) o
    crea `farm:<uid>`; guarda la sesión en el vault como las demás.
- `GET /internal/auth/farm/pending?within=7200`
  - Lista UID/alias/región/`jwt_exp`/`device_id` de cuentas que vencen en la
    ventana. No devuelve tokens.
- Política de device: `farm_devices` con `uid` único y `device_id` único.
  Un UID no puede cambiar de device y un device no puede servir a dos UIDs.
- Pruebas nuevas: `backend/tests/test_farm_ingest.py` (5) y suite relevante
  **99 passed**.
- Verificado en producción: `GET /internal/auth/farm/pending` responde 200
  con 7 cuentas del pool y sus `device_id` aún vacíos (la primera ingesta los
  fija). `LIKES999_FARM_TOKEN` quedó configurado en `.vps/.env`.

### Cron de renovación

La granja debe ejecutar cada 15 minutos:

```bash
curl -fsS -H "X-Farm-Token: $LIKES999_FARM_TOKEN" \
  "http://127.0.0.1:8001/internal/auth/farm/pending?within=7200"
```

Para cada cuenta devuelta: re-login en el emulador con el mismo `device_id`,
capturar el JWT y llamar a `/internal/auth/ingest`. El backend no puede
re-login solo: el cliente oficial vive en la granja.

### Pendiente

- Configurar `LIKES999_FARM_TOKEN` en `.vps/.env` (no se versiona).
- Montar el emulador/Frida y el cron de la granja.
- Confirmar la lectura de los 64 bytes con una captura del cliente real; sin
  eso no se puede afirmar que sean AES ni que el texto sea “Protection Bypass”.

---

## 15. Ingest agnóstico y backbone de fuentes (2026-12-18)

### Decisión de despliegue

El ingest vive en el **mismo proceso** del backend, bajo `/internal/auth`, con
tres barreras:

1. `X-Ingest-Key` con comparación de tiempo constante.
2. Sólo loopback (`127.0.0.1`/`::1`) o `LIKES999_INGEST_ALLOWED_IPS`; se
   rechaza cualquier petición con `X-Forwarded-For`/`X-Real-IP`.
3. El edge nginx devuelve **404** para `/internal/` en `griid.online`; no se
   publica.

No se abre un servicio aparte: comparte el mismo vault y evita otro puerto,
otra clave y otro despliegue. La separación de superficie se hace en nginx.

### Contrato implementado

`POST /internal/auth/ingest` con `X-Ingest-Key`:

```json
{
  "alias": "Likesff01",
  "uid": "8587184740",
  "jwt": "eyJhbGciOi...",
  "server_url": "https://client.us.freefiremobile.com",
  "lock_region": "US",
  "device_id": "a1b2...",
  "source": "native|farm|limitelike|manual",
  "issued_at": 1766100000,
  "exp": 1766186400
}
```

Validación: JWT de 3 segmentos, `alg=HS256`, `exp > ahora+10 min`,
`exp-iat <= 36 h`, `account_id`/UID contra el alias registrado, región,
allowlist `client.*.freefiremobile.com` / `clientbp.*`, `verify_session`
contra el `server_url` recibido, anti-replay por `sha256(jwt)` y rate limit
(1/alias/5 min, 60/hora/IP). El JWT se cifra en `jwt_enc`; el pool sigue
leyendo la sesión cifrada de `refresh_enc`.

### Almacenamiento y migración

Columnas nuevas en `wire_user_creds`: `jwt_enc`, `jwt_iat`, `jwt_source`,
`jwt_hash`, `ingested_at` (más `jwt_exp` existente). La migración es
idempotente, crea el índice único parcial de `jwt_hash` y marca las cuentas
históricas como `source=limitelike`.

### Fuentes y salud

- `get_session(alias)` devuelve primero el JWT vigente (>30 min); después la
  sesión histórica; después recorre `LIKES999_AUTH_SOURCES` con resolvers
  inyectables (`native` → `farm` → `limitelike`).
- `provider_ready()` ya no mira el code de LimiteLike: mira si hay al menos
  una fuente configurada.
- `GET /internal/auth/health` devuelve cuentas y edad del token más viejo por
  fuente, más eventos/fallos de las últimas 24 h.
- `GET /internal/auth/farm/pending?within=7200` sigue siendo la lista de
  renovación para el cron de 10 minutos.

### Pruebas

`test_farm_ingest.py` cubre ingesta, device, clave, SSRF, UID falso, replay,
alias desconocido y `alg` distinto. Suite relevante: **102 passed**.

---

## 16. Firma X-GA estática: estado de la VPS (2026-12-18)

No están en `/tmp/ffapk`; los artefactos reales están en `/root/ff`:

```text
/root/ff/libil2cpp.so       176 MB, ELF aarch64, stripped
/root/ff/global-metadata.dat 55 MB
/root/ff/libFFWebRequest.so  2.7 MB
```

`aarch64-linux-gnu-objdump` está instalado. Al desensamblar alrededor de
`0x87132A8` aparecen operaciones de `std::string`/vector y llamadas a
`pthread_rwlock`, no un hash ni una referencia a una cadena secreta. Además,
`X-GA`, `X-GA-SV` y `X-GA-RV` no aparecen como literales en `.so`; sí están en
`global-metadata.dat`:

```text
1552590: X-GA
1552601: X-GA-SV
35098956: X-GA-SV
35098964: X-GA-RV
8725262: BuildRaw
```

Eso apunta a que `BuildRaw` es un método IL2CPP y que la dirección dada no es
la VMA del cuerpo (o el dump usa otro desplazamiento). Para seguir hace falta
el `dump.cs`/`method pointer` de Il2CppDumper; no está en la VPS y no se
instaló para no inventar la dirección. La hipótesis de salt en metadata sigue
abierta, pero **no se puede afirmar que `0x87132A8` sea BuildRaw** con la
evidencia actual.

Siguiente paso correcto: generar el dump con Il2CppDumper (o mapear
offset→VMA de la sección `.text`, que en este ELF tiene `File off=0x32229d4`
y `VMA=0x32269d4`) y volver a desensamblar el método real.

---

## 17. Probe de firmador y renovador interno (2026-12-18)

### Probe barato

`/root/ff/base.apk` sí está accesible en la VPS; no hace falta subirlo. Se
leyeron `classes.dex`, `classes2.dex` y `classes3.dex` con `zipfile`, y se
pasaron los literales de `libFFWebRequest.so`.

Resultado:

- `X-GA` aparece **una sola vez** en `classes.dex` (`0x26befd`) dentro de un
  bloque genérico de cabeceras (`X-DD-B`, `X-Goog-Api-Key`, `X-SF-CC`,
  `X.509`). No hay `X-GA-SV`/`X-GA-RV` ni clase firmadora alrededor.
- `libFFWebRequest.so` **no contiene** `X-GA`; sus `md5`/`sha` son símbolos
  de OpenSSL/curl (`MD5_Init`, `EVP_sha256`, `SHA256_Update`, `curl_*`), no
  un firmador propio.
- No hay `BuildRaw` en ninguno de los tres dex. La pista sigue apuntando a
  IL2CPP, no a Java ni a `libFFWebRequest.so`.

Conclusión: el probe **no encontró** el salt ni una función Java/nativa de
firma. No se afirma que `X-GA` sea el firmador; sólo que existe como literal
de cabecera en el dex. El siguiente paso sigue siendo Il2CppDumper con el
`Offset` correcto, no con la VA.

### Renovador interno

Implementado en `api_farm.py`:

- Tarea `asyncio` cada `600 s + jitter(0..60)`; flag
  `LIKES999_SCHEDULER_ENABLED`, apagado por defecto.
- `renew_due_sources()` toma `pending(within=7200)`, salta alias renovados
  hace menos de 5 min y prueba las fuentes en orden.
- `renew_alias()` comparte `_validate_and_store()` con el ingest: mismas
  reglas, mismo `verify_session`, mismo device y mismo anti-replay.
- `POST /internal/auth/renew/{alias}` y `?source=` para forzar una fuente.
- `source_health` persiste `fuente_ok`, `fuente_fail` y `last_error`; `health`
  los expone junto a `scheduler.enabled/running`.
- Un token repetido del **mismo alias/UID** devuelve `200 idempotente`; un
  token de otra cuenta sigue siendo `409 jwt_replay`.

### Límite real de `limitelike`

`limitelike` en este repositorio **no es un emisor de JWT**: su code se usa
para `/api/verificar` y `/api/enviar` del proveedor de likes. `verify_limitelike()`
devuelve UID/nivel/región, no un JWT de Garena. Por eso el renovador no tiene
un resolver `limitelike` y `POST /renew/Likesff01?source=limitelike` devuelve
`sin_fuente` con `sin_resolver`. No se inventó un éxito. El resolver `native`
(refresh token/password existente) sí está registrado; farm/limitelike se
enchufan con `register_source_resolver()` cuando exista un cliente real.

Pruebas: `test_farm_ingest.py` 10 passed; suite relevante 104 passed.

---

## 18. Il2CppDumper en la VPS: bloqueo por protector (2026-12-18)

Se instaló .NET SDK 8 (`8.0.134`) y se descargó Il2CppDumper
`v6.7.46` (`net7`, ejecutado con `DOTNET_ROLL_FORWARD=Major`). El dump
**no produjo `out/stringliteral.json`**:

```text
Initializing metadata...
Metadata Version: 31
Initializing il2cpp file...
Applying relocations...
WARNING: find .init_proc
ERROR: This file may be protected.
Il2Cpp Version: 31
Searching...
CodeRegistration : a41c8b8
MetadataRegistration : a5c7f60
System.OverflowException: Arithmetic operation resulted in an overflow.
   at Il2CppDumper.Il2Cpp.Init(UInt64 codeRegistration, UInt64 metadataRegistration)
   at Il2CppDumper.Il2Cpp.AutoPlusInit(...)
   at Il2CppDumper.Elf64.PlusSearch(...)
ERROR: An error occurred while processing.
```

Se probaron `v6.7.46`, `v6.7.45`, `v6.7.40`, `ForceDump`, `ForceVersion=31`,
`NoRedirectedPointer` e input `0`; el resultado es el mismo. `v6.7.40` ni
siquiera soporta metadata 31.

El binario es el original de `split_arm64.apk` (mismo MD5
`fff935b8...`), no un archivo truncado. Depende de `libanort.so` y contiene
`AnoSDKOnRecvSignature`; el aviso de `.init_proc` y el overflow al leer
`CodeRegistration` apuntan a protección/ofuscación, no a un offset mal
elegido.

Por tanto no hay `grep -n 'X-GA' out/stringliteral.json` que pegar: el
archivo no existe. No se debe ejecutar la matriz de firmas sobre una
dirección adivinada. La vía estática queda bloqueada hasta desempaquetar
`libanort`/`libanogs` o conseguir una captura del cliente ya inicializado.

Se intentó además un parche local de Il2CppDumper para saltar los `rgctx`
malformados (`range.length` fuera de rango). El dump avanzó sólo hasta un
`IndexOutOfRangeException` en `Il2Cpp.Init`, sin generar `dump.cs` ni
`stringliteral.json`. `libil2cpp.so` no exporta `g_CodeRegistration` ni
`g_MetadataRegistration` (`nm -D`/`readelf -s` vacíos), así que no hay atajo
por símbolos. El `CodeRegistration` que encuentra el buscador heurístico no es
usable sobre este binario protegido.

## 19. Probe 1: ANO SDK vs. stub del empaquetador (2026-12-18)

`libanort.so` no exporta símbolos útiles:

```text
$ aarch64-linux-gnu-nm -D --defined-only /root/ff/libanort.so | grep -iE 'sign|hmac|ano'
(sin salida)
```

Tampoco tiene `init_proc`; su `.init_array` está a cero. El SDK ANO real es
`libanogs.so`:

```text
AnoSDKInit
AnoSDKOnRecvData
AnoSDKOnRecvSignature
AnoSDKIoctl
AnoSDKSetUserInfo
JNI_OnLoad
```

Pero `AnoSDKOnRecvSignature` **no es prueba de un firmador**: el nombre es
`OnRecv`, no `OnSend`/`Sign`; no hay `hmac` ni `AnoSDKSign*`; sus únicas
importaciones relacionadas son `memcmp`, `strcmp` y `signal`; strings no
muestran `X-GA`/`hmac`/`salt` (sí `CertMD5` y `key=%s|allow=%d`). El cuerpo
está ofuscado, así que no se puede descartar criptografía inline, pero el
probe **no confirma** que ANO firme el header.

El hallazgo más importante está en `libil2cpp.so`: **no tiene `.init_array`**.
Tiene un `DT_INIT` en `0xb1ca42c` dentro de un segmento extra del empaquetador,
y sus strings incluyen:

```text
stub_decrypt_elf
libunpacker_16k_align.so
libanort.so
ELF_HOOK_BRIDGE_LoadMetadataFile
ELF_HOOK_BRIDGE_InitializeRuntimeMetadata
ELF_HOOK_BRIDGE_il2cpp_init
```

Eso explica el fallo del dumper: el punto de entrada visible es el stub que
descifra el ELF en memoria, no el `il2cpp_init` real. El Probe 2 (leer
`.init_array` y sacar dos globals) no aplica a este binario; primero hay que
desempaquetar `libil2cpp.so` o emular `stub_decrypt_elf`. `libanort.so` no es
el firmador; es parte del cargador/empaquetador.

## 20. Probe 0: no hay libssl, pero `libFFWebRequest.so` exporta SSL (2026-12-18)

`base.apk` no trae nativas. `split_arm64.apk` no tiene `libssl.so`,
`libcrypto.so` ni `libcurl.so` separados. Pero **`libFFWebRequest.so` enlaza
OpenSSL y curl estáticamente** y exporta:

```text
00000000000e2658 T SSL_write
00000000000e2334 T SSL_read
```

También exporta `curl_easy_*`. No hace falta dump ni offsets: el hook se
engancha al módulo concreto:

```js
function hook() {
  const m = Process.findModuleByName('libFFWebRequest.so');
  if (!m) return setTimeout(hook, 250);
  const show = (tag, p, n) => console.log(tag, n, hexdump(p, { length: n, ansi: false }));
  Interceptor.attach(m.findExportByName('SSL_write'), {
    onEnter(a) { show('REQ', a[1], a[2].toInt32()); }
  });
  Interceptor.attach(m.findExportByName('SSL_read'), {
    onEnter(a) { this.buf = a[1]; this.n = a[2].toInt32(); },
    onLeave(ret) { const r = ret.toInt32(); if (r > 0) show('RES', this.buf, Math.min(r, this.n)); }
  });
}
hook();
```

Esto conserva el APK stock: no se repackea ni se re-firma, así que `CertMD5`
de ANO sigue siendo el original. La captura debe usar `split_arm64.apk` +
`base.apk`/resto de splits originales, no el APK parcheado.
