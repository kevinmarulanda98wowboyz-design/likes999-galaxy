# Prompt para Venice AI — MajorLogin OB56 / Free Fire

Copia y pega este prompt en Venice AI. Adjunta los archivos indicados al final.
No incluyas tokens de sesión, cookies ni credenciales reales.

---

## Rol

Actúa como ingeniero inverso senior de Unity/IL2CPP, protocolos protobuf y
clientes Android. Trabajas sobre una integración **autorizada** de nuestra
propia cuenta de Free Fire y nuestro propio backend. El objetivo es que el
usuario pueda volver a vincular su cuenta de Garena después de la actualización
del cliente.

## Objetivo

Necesito que analices el cliente actual de Free Fire (split `arm64` + assets) y
me digas **exactamente qué cambió en `MajorLogin` de OB56**, por qué el servidor
responde `HTTP 500` con un cuerpo de 65 bytes, y qué debo cambiar en mi builder
de Python para que el login vuelva a funcionar.

No quiero una lista de hipótesis genéricas. Quiero:

1. El flujo real del cliente actual: campos, valores, orden, cabeceras, firma,
   cifrado y versión.
2. Una comparación con el payload OB56 que ya tenemos.
3. Un parche concreto para nuestro código.
4. Un plan de verificación con un token nuevo.

## Contexto del producto

- Backend: Python/FastAPI, repo `likes999-galaxy`, desplegado en `griid.online`.
- Flujo: el usuario abre el login universal de Garena (`gop100067://auth/`),
  vuelve un callback/EAT, el backend canjea el EAT por un `access_token`, llama
  a `MajorLogin` y guarda el JWT de juego.
- Endpoint afectado: `POST /api/v1/public/like/link/sso`.
- El canje del callback **sí funciona**. El fallo está en `MajorLogin`.

## Lo que observamos

Log real del último intento:

```text
SSO inspect keys=app_id,create_time,expiry_time,login_platform,login_type,main_active_platform,open_id,platform,scope,uid
SSO link: region=US sign=1.9346773058e02f4a version=1.135.4
MajorLogin exige OB56; reintentando region=US sign=1.9346773058e02f4a version=1.135.4
SSO link rejected: MajorLogin HTTP 500
POST /api/v1/public/like/link/sso HTTP/1.1" 400 Bad Request
```

- El `inspect` del `access_token` **no devuelve región**. Devuelve:
  `app_id`, `create_time`, `expiry_time`, `login_platform`, `login_type`,
  `main_active_platform`, `open_id`, `platform`, `scope`, `uid`.
- El EAT trae `region=US`, pero la cuenta guardada es **SAC**.
- `MajorLogin` clásico responde `BR_LOGIN_VERSION_NOT_ALLOW`.
- `MajorLogin` OB56 responde **HTTP 500** con cuerpo de **65 bytes** (64 + `\n`)
  para todas las combinaciones probadas.
- El host `loginbp.ppmainecoonghj.com` responde 500/1 byte en algunas pruebas;
  `loginbp.ggblueshark.com` también respondió 500.
- Los CDN (`dl.gmc.freefiremobile.com`, `core-gmc...`) sí son alcanzables.

## Versiones y datos que ya probamos

Cliente/versión:

- `OB56`, versiones probadas: `1.135.1`, `1.135.21`, `1.135.3`, `1.135.4`.
- Códigos probados: `2019121489`, `2019121229`.
- `ReleaseVersion: OB56`.
- Unity `2018.4.12f1`.
- `User-Agent` probado:
  `UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/7.52.0-DEV 0.50.1-DEV)`
  y `... libcurl/8.5.0-DEV`.
- `Content-Type` probado: `application/octet-stream` y
  `application/x-www-form-urlencoded`.
- `Authorization`: `Bearer` y `Bearer ` (con espacio; httpx lo rechaza).
- `X-GA: v1 1`, `X-GA-SV: <timestamp>`.
- AES-CBC con la clave/IV públicos del cliente (`Yg&tc%DE` / `6oyZDr22`,
  equivalentes a los bytes que ya usa el builder).

Payload OB56 actual (campos protobuf; el builder completo está en el anexo):

- `3`: fecha UTC `YYYY-MM-DD HH:MM:SS`
- `4`: `free fire`
- `5`: `1` si platform es 1/4; si no, platform
- `7`: versión del cliente (`1.135.x`)
- `8`: `Android OS 10 / API-29 (...)`
- `9`, `24`: `Handheld`
- `11`, `42`: `WIFI`
- `12`: `1666`, `13`: `750`, `14`: `400`
- `15`: `ARM64 FP ASIMD AES | 2304 | 8`
- `16`: `5602`
- `17`: `Adreno (TM) 618`
- `18`: string de OpenGL ES 3.2
- `19`: `Google|<uuid>`
- `20`: IP del cliente (probamos IP del VPS, IPs regionales y `8.8.8.8`)
- `21`: `en`
- `22`: `open_id`
- `23`: `open_id_type` / platform
- `25`: `Xiaomi POCO X3`
- `26`: región (`US`, `SAC`, `BR`, `BD`, `IND`)
- `29`: `access_token`
- `30`: `1`
- `57`: `7428b253defc164018c604a1ebbfebdf`
- `60`–`67`: valores de memoria/CPU (`107339`, `98183`, `2477`, `673`,
  `98311`, `107339`, `98311`, `107339`)
- `73`: `2`
- `74`: ruta `lib/arm64`
- `76`: `1`
- `77`: `b8e0cd5e295eee42f5860d3c86e483dd|/data/app/.../base.apk`
- `78`: `3`, `79`: `2`, `81`: `64`
- `83`: código de versión (`2019121489` o `2019121229`)
- `85`: `3`, `86`: `OpenGLES2`, `87`: `4095`
- `88`: platform
- `90`: ciudad, `91`: estado
- `92`: `5000` (o aleatorio 5000–9000)
- `93`: `android`
- `94`: blob base64 de `KqsHTw...`
- `95`: `111207`
- `96`: JSON de cur_rate
- `97`: `1`, `98`: `0`
- `99`, `100`: platform
- `102`: `security_info` = subprotobuf `{8: 3602980918476556118}`
- `104`: `25589`, `105`: `1`
- `106`: URLs de ABHotUpdates + hash
- `107`: `vercfg_sign`

Firma/región:

- `vercfg_sign` del campo 107 **rota en cada request** en
  `https://version.ggwhitehawk.com/live/ver.php`; hemos visto
  `1.9346773058e02f4a`, `1.414b928132d7753c`, `1.f03abb0051baf3c6`,
  `1.d0f201b305dd516a`.
- También probamos firmas hardcodeadas por región.
- Probamos región `US`, `SAC`, `BR`, `BD`, `IND`, con IPs regionales.
- Probamos device determinista y device nuevo por intento.
- Probamos `MajorRegister` antes de `MajorLogin` y el flujo guest.
- El `MajorLogin` clásico (payload mínimo) siempre da
  `BR_LOGIN_VERSION_NOT_ALLOW`; el OB56 siempre 500.

## Hipótesis que queremos validar o descartar

1. El cliente actual usa un **OB57** o una versión `1.135.x` distinta y el
   `ReleaseVersion`/campo 83 ya no es OB56.
2. El campo `102 security_info` cambió de estructura o de valor; puede requerir
   más subcampos, un nonce o un hash del payload.
3. El servidor exige una firma adicional (`X-GA`, `X-GA-SV` o un campo
   protobuf) calculada con una clave nativa que no está en el Python actual.
4. El `Content-Type`/framing correcto no es el que probamos; el cuerpo de 65
   bytes puede ser un error cifrado o un `Protection Bypass`.
5. El host correcto para SAC no es `loginbp.ppmainecoonghj.com`.
6. La cuenta tiene una sesión concurrente y Garena rechaza el segundo login;
   pero el mismo 500 aparece con cuentas/regiones distintas, así que no lo
   asumimos como causa principal.
7. El `access_token` del EAT es válido, pero `MajorLogin` requiere un
   `login_token` distinto (no el `access_token`).

## Lo que necesito que hagas con el APK

Analiza estos archivos (te los adjunto):

- `base.apk` (contiene `classes.dex`, `classes2.dex`, `classes3.dex`).
- `split_config.arm64_v8a.apk` (contiene `lib/arm64-v8a/libil2cpp.so`,
  `libunity.so`, etc.).
- `split_asset_pack_install_time.apk` (assets, metadata, configs).
- `global-metadata.dat` (si lo puedes extraer del split de assets).
- Opcional: `libil2cpp.so` y `libunity.so` ya extraídos.

Busca y reporta:

1. La implementación de `MajorLogin` / `CSMajorLoginReq` / `MajorLoginReq` en
   el cliente actual. Indica clase, método, archivo y pseudocódigo.
2. La lista exacta de campos protobuf que envía el cliente, con valores
   literales y cómo se calculan.
3. La construcción de `security_info` (campo 102), `vercfg_sign` (107),
   `client_using` (57), `version_code` (83), `field 92`, `field 95`, `field 98`,
   `field 99/100`, y cualquier campo nuevo.
4. Cómo se calculan `X-GA`, `X-GA-SV`, `ReleaseVersion`, `User-Agent` y
   `Content-Type`; si hay una firma HMAC/hash del cuerpo.
5. Claves/IV de AES y cualquier capa de cifrado adicional; si la clave está en
   `libil2cpp.so` o en un `.so` nativo.
6. La versión real del cliente (`1.135.x`, OB56/OB57, version code) y el host
   de login que usa para SAC/LATAM.
7. Si el `libil2cpp.so` está protegido: dinos cómo volcar los métodos desde
   memoria con Frida, o qué script/hook usar para capturar el payload real de
   `MajorLogin` en un dispositivo/emulador.
8. Un diff claro: **payload que funciona en el cliente actual** vs **payload
   que enviamos nosotros**.

## Entregables

- Tabla de campos: `campo | valor actual | valor nuestro | acción`.
- Pseudocódigo o código C#/Java relevante (no inventado).
- Parche concreto para `backend/app/guests/login.py` y
  `backend/app/guests/garena.py` (puedes escribir el diff).
- Script de prueba que reciba un `access_token`/EAT fresco y ejecute un solo
  `MajorLogin`, imprimiendo estado, longitud y hex del cuerpo de respuesta.
- Lista de comandos para reproducir el análisis (Ghidra, Il2CppDumper,
  Cpp2IL, Frida, jadx, etc.).
- Si necesitas más archivos, dilo explícitamente.

## Reglas

- No inventes claves, campos ni URLs. Si no lo ves en el binario, dilo.
- Distingue **evidencia** (cadena, método, offset, fichero) de **hipótesis**.
- No incluyas tokens, cookies ni datos personales en la respuesta.
- Prioriza la solución que podamos implementar en Python sin depender de un
  dispositivo físico, pero si el único camino es un hook Frida, dilo y da el
  script.
- El objetivo final es que el usuario vuelva a vincular su cuenta y que el
  backend obtenga un JWT válido de `MajorLogin`.

## Anexo: builder actual (resumen)

```python
# backend/app/guests/login.py
OB56_RELEASE = "OB56"
OB56_VERSION = "1.135.1"
OB56_VERSION_CODE = "2019121489"
OB56_CLIENT_USING = "7428b253defc164018c604a1ebbfebdf"
OB56_UNITY = "2018.4.12f1"
OB56_HOST = "https://loginbp.ppmainecoonghj.com"

# El payload se construye con _field_varint/_field_bytes y luego:
#   protobuf -> PKCS7 -> AES-CBC(key, iv)
# Campos principales: 3,4,5,7,8,9,11..30,42,57,60..67,73,74,76..79,
# 81,83,85..88,90..100,102,104..107.
# 102 = _field_bytes_raw(102, _field_varint(8, 3602980918476556118))
# 107 = sign (vercfg_sign)
```

```python
# backend/app/guests/garena.py — cabeceras OB56
headers = {
    "Host": "loginbp.ppmainecoonghj.com",
    "Accept": "*/*",
    "Accept-Encoding": "deflate, gzip",
    "Authorization": "Bearer",
    "Content-Type": "application/x-www-form-urlencoded",
    "ReleaseVersion": "OB56",
    "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
    "X-GA": "v1 1",
    "X-GA-SV": str(int(time.time())),
    "X-Unity-Version": "2018.4.12f1",
}
```

## Anexo: error de decompilación que ya vimos

- `global-metadata.dat` tiene magic `0xFAB11BAF` y versión **31**.
- Cpp2IL 2022.1 pre-release falla con
  `EndOfStreamException` al leer `Il2CppMethodDefinition`.
- Il2CppDumper v6.7.46 detecta la metadata, pero avisa
  `This file may be protected` y se queda en `Searching...`.
- `libil2cpp.so` pesa ~181 MB; `global-metadata.dat` ~45 MB.
- Por eso necesitamos saber si hay que volcar desde memoria (Frida) o si el
  split `arm64` trae una copia sin proteger.

---

### Archivos que adjuntaré

1. `base.apk`
2. `split_config.arm64_v8a.apk`
3. `split_asset_pack_install_time.apk`
4. `global-metadata.dat` (si lo tengo)
5. `libil2cpp.so` (si lo tengo)
6. Logs de los intentos (sin tokens)
