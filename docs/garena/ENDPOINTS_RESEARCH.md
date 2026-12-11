# Investigación: umbral de likes, endpoints y APIs de terceros (2026-12)

Documento de investigación con fuentes. **No** es una guía para violar ToS; es para decidir
con datos. Marca de confianza por dato.

## 1. Umbral de nivel

| Dato | Valor | Fuente | Confianza |
|---|---|---|---|
| Nivel mínimo para que el like cuente | **8** | HL Gaming Official (blog): *"To send likes in Free Fire, we require level 8 accounts"* | media (proveedor, no Garena) |
| "Nivel 21 tras OB51" | no confirmado | atribuido a un issue de kaifcodec; no encontrado | baja |
| Nuestro dato | 2 → no; 75 → sí | medición propia (misma IP/app/target) | alta |

**Conclusión:** el umbral probable es **~8**, no 21. Nuestro dato (2 no, 75 sí) es consistente con 8.
Hay que **medir 8/10/15** con el canario. `tools/guest_farm.py --probe` ya sirve para eso.

## 2. Tope diario que Garena cuenta

- HL Gaming reporta que, post-OB51, de 100 likes enviados **solo ~20–25 se cuentan**; el resto
  se ignora internamente. [media]
- Implicación: no sirve mandar 100/día; el techo real es ~20–25 por cuenta/día.
- Fuente: https://www.hlgamingofficial.com/2026/01/why-getting-only-20-likes-from-free.html

## 3. Endpoints (nombres públicos, OB55)

Gist público (SaeedX302) lista endpoints del cliente. La convención del repo es `/{Título}`.
Nombres visibles (info/config, **no** hay `Claim*` claro):

`GetMailList`, `GetReportMailList`, `GetReturnPlayerDesc`, `GetLevelRewardsConfig`,
`GetLevelRewardsDisplayConfig`, `GetEPInfo`, `GetPlatformProfile`, `GetFestivalAttendanceInfo`,
`GetGuideOfNewPlayer`, `GetLabSetting`, `GetNewbieGuideDesc`, `GetNewbiePushDesc`,
`GetCreditScoreInfo/Desc/ChangeInfo`, `GetWorkshop*`, `LoginGetDesc`, `BatchGetSelectedProfiles`,
`GetAccountExploreInfo`, `GetAccountFreshInfo`, `GetPlayerSpecialModeInfo`, `GetFreshDesc`.

- Fuente: https://gist.github.com/SaeedX302/d9e2c5c382ea37907cd37b0c7794a270
- **Límite:** son endpoints `Get*` (leer). El **claim** real (reclamar mail/misión) no aparece
  documentado; hay que **capturarlo** en la app (Frida/mitm) para obtener request/response
  protobuf exactos. Saber la ruta **no basta**: el cuerpo protobuf y sus campos son lo difícil.

## 4. Referencias de implementación (like/guest)

- `kaifcodec/freefire-like-and-guest-api`: usa `ff_proto/send_like_pb2.py`,
  `create_like_payload`, `LikeProfile`, one-like-per-guest-per-target. Confirma nuestro enfoque
  (protobuf `LikeProfile` + AES-CBC). https://github.com/kaifcodec/freefire-like-and-guest-api
- `kaifcodec` issue #29: menciona `MAIN_KEY = b'Yg&tc%DEuh6%Zc^8'` y posibles rotaciones de claves
  (HTTP 500 en `/LikeProfile`). Nuestro repo ya toma las claves de `GARENA_MAIN_KEY/IV` (el
  contenedor las tiene). https://github.com/kaifcodec/freefire-like-and-guest-api/issues/29
- `@spinzaf/freefire-api` (deprecado → `ffapis` de `senoseya`): librería con Register/Like/Profile.
  https://www.npmjs.com/package/@spinzaf/freefire-api

## 5. APIs de terceros (entrega de likes)

| Servicio | Qué ofrece | Riesgo |
|---|---|---|
| HL Gaming Official | "hasta 100 likes/día por UID", auth por UID/API-key + whitelist de dominio | **ToS**, de pago, "garantía" es marketing; requiere cuentas nivel 8 (las piden a usuarios) |
| freefiremania.com.br | 100 likes/24h gratis por ID+región, "bots" | **ToS**, resultado variable, sin garantía |
| `ff-garena.run.place` | Venice dice "likes nivel 8+/sin requisito" | **no verificable** (error de certificado TLS al abrir) |
| `lizlli/FREE-FIRE-FREE-LIKE-API` | "likes gratis sin login", "Download Now" | **rojo**: 0 estrellas, descarga de binario → riesgo de malware/estafa |

**Regla:** nunca dar contraseña/email/código a sitios de likes. Los "gratis sin login" suelen ser
scam o malware (igual que el `guestgen.zip` que resultó ser backdoor).

## 6. Qué falta para "reclamar diario" de verdad

1. Capturar en la app el request/response de **reclamar mail/misión** (Frida/mitm) — no está en el gist.
2. Añadir esos endpoints a `config/garena.yaml` con su protobuf.
3. Probar contra una cuenta propia y verificar el XP (campo 7) que sube.

Mientras tanto, `guest_farm` hace **login + logindata** (login diario) y **sonda** con canario.

## 7. Recomendación operativa

- **Medir el umbral** a 8/10/15 con canario (no asumir 8 ni 21).
- **Techo real ~20–25/día** por cuenta; no quemar envíos.
- **No** integrar APIs de terceros a ciegas (ToS + estafa/malware); si se usan, que sea con
  cuentas propias y sin credenciales.
- Para reclamar recompensas: **capturar** el flujo real primero.
