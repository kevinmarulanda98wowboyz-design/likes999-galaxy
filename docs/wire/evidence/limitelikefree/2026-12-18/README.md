# limitelikefree.win — captura de endpoints

Fecha: 2026-12-18. Host: `limitelikefree.win`. Captura pública del frontend y
de respuestas sin credenciales. No se usaron codes, cookies ni tokens reales.

## Login con Garena

`GET /go/garena` responde `302` a:

```text
https://auth.garena.com/universal/oauth
  ?platform=4
  &all_platforms=1
  &response_type=code
  &locale=en-SG
  &client_id=100067
  &redirect_uri=https://api.ff.garena.co.id/auth/auth/callback_n?site=https://api-recompensas-br.pagostore.com/oauth/callback_redirect1/
```

Diferencias relevantes frente al flujo anterior de GRIID:

- `platform=4` (no `3`): muestra la página de Garena con todos los proveedores.
- `redirect_uri` apunta al relay de **pagostore** (`callback_redirect1`), no a
  discountstore.
- No envía `scope` ni `display`.

## Cabeceras del frontend

```http
Content-Type: application/json
X-Requested-With: LimiteLike
```

## Endpoints

| Método | Ruta | Cuerpo / query | Respuesta observada |
|---|---|---|---|
| POST | `/api/verificar` | `{code, ref?, device?}` | `{ok, creditos, mensaje?, ...}` |
| POST | `/api/enviar` | `{target_uid}` | `{ok, job?, ...}` |
| GET | `/api/enviar/job` | `?id=<job>` | `{ok, listo, likes_despues?, ...}` |
| GET | `/api/estado` | — | `{ok, codigo, creditos, gastados, invitados, likes_enviados, min_level}` |
| GET | `/api/feed` | `?desde=<epoch>` | `{ok, ahora, items[], vistas[]}` |
| GET | `/api/stats` | — | `{ok, envios, likes, usuarios}` |
| GET | `/api/vistas` | — | `{ok, activo, limite_dia, restante, envios[], otros[]}` |
| POST | `/api/vistas/enviar` | `{target_uid}` | `{ok, enviado, envio?, error?}` |
| GET | `/api/regalo` | — | `{ok, activo, cupos, premio, historial[]}` |
| POST | `/api/regalo/verificar` | `{target_uid}` | `{ok, valido, uid?, error?}` |
| POST | `/api/regalo/reclamar` | `{target_uid}` | `{ok, enviado, mensaje?, error?}` |

## Respuestas públicas sin credenciales

- `POST /api/verificar` con `{}` → `400 {"ok":false,"error":"Pega tu code primero."}`
- `POST /api/enviar` con `{}` → `400 {"ok":false,"error":"ID destino invalido."}`
- `POST /api/vistas/enviar` con `{}` → `400 {"ok":false,"error":"ID destino invalido (8 a 15 digitos)."}`
- `GET /api/stats` → `200 {"ok":true,"envios":...,"likes":...,"usuarios":...}`
- `GET /api/estado` → `200 {"ok":true,"creditos":0,...}`

## Reglas de seguridad

- El code es de un solo uso y no se persiste en este repositorio.
- La captura no incluye cookies, tokens, claves ni datos personales.
- El envío real sigue exigiendo baseline y delta independiente.
