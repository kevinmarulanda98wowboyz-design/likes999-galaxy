# FASE 14 — GRIID Economy Complete

Rama de trabajo: `integration/wallet-only`  
HEAD de partida: `55c6d63514a0b96bdc363f81c5260221a12cd598`  
Base de producción: `b4fc03eb4b1e1d59dd6a45c25b753fd8e6d76eaf`  
Esta fase **no se publica**: no hubo push, merge, deploy ni cambio en producción.

## 1. Arquitectura económica

La única fuente de verdad sigue siendo la existente:

```text
users.credits_balance          saldo materializado
credit_ledger                  historial append-only de movimientos
missions                       progreso desde eventos reales
reward_items / redemptions     catálogo y canjes
ad_claims                      transacciones de anuncios consumidas
```

No se añadió una segunda billetera, un segundo ledger, una tabla de saldos ni
una migración. La FASE 14 solo añade servicios y endpoints que escriben en esas
estructuras mediante las funciones existentes (`credits`, `missions`,
`social_graph`, `social_feed`).

### Flujo de monedas

```text
registro ───────────────► welcome_bonus ─┐
misión completada ──────► mission.claim ─┤
anuncio confirmado ─────► AdClaim ───────┼─► CreditLedger ─► users.credits_balance
canje de recompensa ────► redeem ────────┘
```

Un movimiento del ledger siempre lleva `user_id`, `reason`, `amount`,
`balance_after` y una referencia no secreta. El saldo se modifica en la misma
transacción que inserta el movimiento.

## 2. Proveedores de anuncios recompensados

### Comparación

| Proveedor | Tipo | Verificación | Configuración pendiente | Estado real |
|---|---|---|---|---|
| Google Ad Manager | rewarded web video | ECDSA/SHA-256 SSV + `custom_data` | unidad rewarded, SSV activo, clave pública y key id, confirmar correlación de `custom_data` | Backend implementado; **no configurado** |
| Google AdMob | rewarded Android | ECDSA/SHA-256 SSV + `custom_data` | unidad rewarded y URL SSV en AdMob | APK 1.0.34 con plugin; backend y VPS configurados con la clave `3335741209` |
| Adsterra | banner/social/native/popunder/interstitial; no hay callback de finalización de vídeo documentado para publishers | HMAC-SHA-256 de un intermediario autorizado | URL/secret del intermediario y confirmación contractual | Backend implementado; **no configurado** |
| AdSense | display gráfico | no aplica | no es un proveedor de vídeo recompensado | **No se usa** |
| Simulado | desarrollo | ninguno | no aplica | Apagado para acreditar; la UI queda bloqueada |

AdSense display y Adsterra display **no** se presentan como vídeo recompensado.
El adaptador HMAC de Adsterra no se activa solo porque exista una unidad
Adsterra: exige un secreto de intermediario que firme el evento de finalización.

### Contrato común

`app/rewarded_ads.py` selecciona uno de los adaptadores implementados:

- `app/gam_ssv.py`: parsea la query cruda, verifica firma ECDSA, `key_id`,
  frescura, `transaction_id`, `ad_unit`, `reward_amount`, `reward_item` y
  `custom_data`.
- `app/ad_rewards.py`: verifica un evento HMAC canónico (`ad-completion-v1`),
  proveedor, identificador, usuario, unidad, frescura y firma.

Ambos terminan en el mismo `AdClaim` y en `CreditLedger`; no existe una segunda
economía.

### Proceso SSV de GAM

```text
1. POST /api/v2/ads/rewarded/session  (sesión GRIID + CSRF)
   └─ emite un token de anuncio firmado y ligado al usuario.

2. El cliente entrega ese token al proveedor como custom_data.

3. Google llama GET /api/v2/ads/rewarded/ssv con:
   transaction_id, ad_unit, reward_amount, reward_item, timestamp,
   custom_data, user_id, signature, key_id

4. El servidor verifica la firma ECDSA sobre la query cruda anterior a
   &signature=, comprueba key_id, frescura y que custom_data sea el token.

5. claim_gam_ssv_reward consume transaction_id en ad_claims y acredita
   una sola vez. Un replay devuelve 409 ssv_duplicado.
```

La correlación por `custom_data` es la única que se acepta. Si GAM no la entrega
en la cuenta real, el adaptador queda en fallo cerrado y no acredita nada.

### Estados

- `pending`: la sesión se emitió y todavía no existe un `AdClaim`.
- `confirmed`: el callback firmado fue verificado y la transacción se consumió.
- `rejected`: el callback se rechazó (firma, frescura, usuario o unidad); se
  devuelve en la respuesta del callback.
- `duplicate`: el callback ya había consumido esa transacción; se devuelve 409
  y no se vuelve a pagar.

No se inventa un estado `confirmed` a partir de un evento JavaScript del
navegador, de un temporizador ni de un `success: true` del proveedor.

## 3. Endpoints

### Anuncios

| Método | Ruta | Autenticación | Función | Estado | Pruebas |
|---|---|---|---|---|---|
| GET | `/api/v2/ads/rewarded/availability` | sesión | Estado real del proveedor, recompensa, tope y variables que faltan | Implementado | `test_rewarded_ads_api.py` |
| POST | `/api/v2/ads/rewarded/session` | sesión + CSRF | Emite token de sesión para `custom_data` | Implementado; 503 si no hay proveedor | `test_rewarded_ads_api.py` |
| GET | `/api/v2/ads/rewarded/status?transaction_id=...&provider=...` | sesión | `pending`/`confirmed` de la propia cuenta | Implementado | `test_rewarded_ads_api.py` |
| GET | `/api/v2/ads/rewarded/history` | sesión | Recompensas confirmadas de la cuenta | Implementado | `test_rewarded_ads_api.py` |
| GET | `/api/v2/ads/rewarded/ssv` | firma ECDSA de Google | Callback SSV de GAM | Implementado; 503 sin clave | `test_gam_ssv.py`, `test_rewarded_ads_api.py` |
| POST | `/api/v2/ads/rewarded/callback` | firma HMAC del proveedor | Callback de finalización del intermediario | Implementado; 503 sin secreto | `test_ad_rewards_verified.py`, `test_rewarded_ads_api.py` |

Los endpoints legacy `/cuenta/anuncio/iniciar` y `/cuenta/anuncio/cobrar` siguen
existiendo por compatibilidad, pero el frontend no habilita el botón de anuncio
si no hay proveedor **y** reproductor listos. `provider_flow_ready` es `false`
hasta integrar el SDK del proveedor en el cliente; no se usa para acreditar.

### Likes

| Método | Ruta | Autenticación | Función | Estado | Pruebas |
|---|---|---|---|---|---|
| POST | `/api/v2/posts/{post_id}/likes` | sesión + CSRF | Crear/fijar like; idempotente | Implementado | `test_likes_api.py` |
| DELETE | `/api/v2/posts/{post_id}/likes` | sesión + CSRF | Quitar like; idempotente | Implementado | `test_likes_api.py` |
| GET | `/api/v2/posts/{post_id}/likes` | opcional | Contador real, reacción del visitante y desglose | Implementado | `test_likes_api.py` |
| GET | `/api/v2/me/likes` | sesión | Publicaciones a las que reaccionó la cuenta | Implementado | `test_likes_api.py` |
| POST | `/api/v2/posts/{post_id}/reaction` | sesión + CSRF | Endpoint histórico de reacción/toggle | Conservado | `test_api_v2.py`, `test_m92_social_graph.py` |

### Economía existente

| Método | Ruta | Autenticación | Función |
|---|---|---|---|
| GET | `/api/v2/wallet` | sesión | Saldo, ganado, gastado, política, anuncios y ledger reciente |
| GET | `/api/v2/wallet/ledger/{id}` | sesión | Detalle de un movimiento propio |
| GET | `/api/v2/history?limit=&offset=` | sesión | Solicitudes y movimientos paginados |
| GET | `/api/v2/missions` | sesión | Misiones diarias, semanales y mensuales |
| POST | `/api/v2/missions/{key}/claim` | sesión + CSRF | Reclamación idempotente |
| GET | `/api/v2/rewards` | opcional | Catálogo real y canjes de la cuenta |
| POST | `/api/v2/rewards/{id}/redeem` | sesión + CSRF | Canje atómico con saldo, stock e idempotencia |

## 4. Likes propios

No se creó un sistema paralelo. La API nueva usa:

- `post_likes` con índice único `(post_id, user_id)`;
- `social_posts` y el feed existentes;
- `social_graph.like_post` / `unlike_post` / `liked_posts`;
- `BEGIN IMMEDIATE` para serializar la comprobación y la escritura;
- la identidad de la cookie de sesión, nunca un `user_id` del cuerpo.

`POST` dos veces deja una sola fila. `DELETE` dos veces no falla. El total es
siempre `COUNT(*)` de filas reales. El desglose por reacción sale de la misma
tabla. Las misiones de likes ya cuentan `post_likes`; no se cambió su meta ni su
recompensa.

## 5. Configuración

### Variables nuevas

```text
LIKES999_REWARDED_ADS_ENABLED=false
LIKES999_REWARDED_ADS_PROVIDER=off        # off | gam | adsterra | auto
LIKES999_GAM_SSV_PUBLIC_KEY_PEM=         # clave pública ECDSA, no secreta
LIKES999_GAM_SSV_KEY_ID=                 # key id esperado
LIKES999_GAM_SSV_MAX_AGE_SECONDS=300
LIKES999_ADSTERRA_REWARD_SECRET=         # secreto HMAC del intermediario
LIKES999_ADSTERRA_REWARD_MAX_AGE_SECONDS=300
```

`LIKES999_REWARDED_ADS_ENABLED=false` es el estado seguro. Sin él, la sesión
devuelve `503 proveedor_no_configurado` y los callbacks devuelven `503`. Ningún
secreto vive en el frontend ni en el repositorio.

### Activación pendiente

1. Crear/confirmar la unidad rewarded web en Google Ad Manager.
2. Activar SSV y registrar la URL HTTPS `/api/v2/ads/rewarded/ssv`.
3. Confirmar que el SSV de la cuenta entrega `custom_data`; sin esa confirmación
   no se activa GAM.
4. Copiar la clave pública y el `key_id` de Google a las variables del backend.
5. Integrar el SDK/reproductor de GAM en el cliente y cambiar
   `provider_flow_ready` solo cuando exista una prueba real de extremo a extremo.
6. Para Adsterra, confirmar por contrato un intermediario que firme el evento de
   finalización; Adsterra display no sirve para esto.

## 6. Seguridad

- Callback GAM: firma ECDSA, `key_id`, frescura, `transaction_id`, `ad_unit`,
  `reward_amount`, `reward_item`, `custom_data` y token ligado a usuario.
- Callback HMAC: firma sobre payload canónico, proveedor permitido, frescura,
  usuario firmado y unidad.
- Replay: `ad_claims.token_digest` es clave primaria; una segunda transacción
  devuelve `409` y no toca el saldo.
- Tope diario: se cuenta dentro de `BEGIN IMMEDIATE`, no en una dependencia
  FastAPI.
- Usuario: el callback no acepta un `user_id` de navegador; GAM usa el token
  `custom_data`; HMAC usa el usuario firmado.
- Likes: `csrf_required` en escrituras, `auth_required` para `/me/likes`,
  identidad desde la sesión, índice único y transacción.
- Rate limiting por IP en callbacks, sesiones, estado, historial y likes.
- Logs: no se registra la query SSV cruda, tokens, firmas ni secretos.
- No se añadieron secretos al repositorio.

## 7. Pruebas ejecutadas

Backend (SQLite temporal, `LIKES999_DRY_RUN=true`):

```text
test_gam_ssv.py                  ECDSA, manipulación, frescura, custom_data
test_ad_rewards_verified.py      HMAC, replay, usuario ajeno, caducidad, tope
test_rewarded_ads_api.py         disponibilidad, sesión, SSV, replay, historial
test_likes_api.py                POST/DELETE/status/me, duplicados, concurrencia
test_wallet_history_api.py       detalle de movimiento y paginación
test_api_v2.py                   contrato de wallet, misiones, canjes
test_m92_social_graph.py         grafo social existente
test_m93_media_and_migrations.py locks y migraciones
```

Frontend:

```text
npx tsc --noEmit
npm run build
npm run test:wallet
npm run test:stitch-channel
npm run test:ux
npm run test:video
npm run test:economy
```

La suite completa se ejecuta con los grupos de archivos del proyecto; no se
declara verde hasta que todos los grupos terminen al 100%.

## 8. Rollback

El rollback de esta fase es **solo de código**, nunca de base de datos:

```text
volver al commit de producción b4fc03e
```

No se debe restaurar una copia antigua de SQLite, no se deben borrar tablas y no
se deben revertir los `AdClaim` ya confirmados: son historia de la economía. Si
se desactiva un proveedor, basta con:

```text
LIKES999_REWARDED_ADS_ENABLED=false
```

Los endpoints devuelven `503` y la UI no muestra el botón. Los datos existentes
permanecen intactos.
