# Pool de likes Garena

Un like por par `(cuenta, objetivo)` y día. La capacidad de un objetivo es el
número de cuentas activas; el límite diario limita objetivos distintos por
cuenta, no likes al mismo objetivo.

## Endpoints

- `GET /sso/start` → redirige al login de Garena.
- `POST /api/v1/public/like/link/sso` con `{"url": "<callback pegado>"}`.
  Acepta `gop100067://auth/?code=...` y el callback de Facebook/Google. Guarda
  la sesión cifrada con `alias` (por defecto el UID de Garena).
- `POST /api/v1/public/like/link/guest` con
  `{"uid": "...", "password": "...", "alias": "..."}`. Canjea uid+password y
  hace `MajorLogin` con `platform_type=1`.
- `GET /api/v1/public/like/pool/status` → cuentas activas, capacidad, lista de
  cuentas del usuario y nivel/región.
- `POST /api/v1/public/like/pool/order` con
  `{"uid": "...", "objetivo": N}`. Encola y lanza una pasada del pool en
  segundo plano.
- `DELETE /api/v1/public/like/pool/accounts/{alias}` retira una cuenta.

## Job diario

```bash
python3 tools/run_like_pool.py --once
python3 tools/run_like_pool.py --capacity
```

Para cron, ejecutar `--once` una vez al día. El job:

1. salta auto-likes;
2. salta pares ya usados en el día;
3. usa solo cuentas con nivel >= 8 (nivel desconocido se deja pasar);
4. respeta `LIKES999_LIKE_DAILY_CAP` (20 por defecto);
5. confirma cada like leyendo el contador antes y después;
6. marca `sospechosa` tras dos `+0`;
7. pausa 3 s entre POST.

La migración `migrations/001_creds_alias.sql` conserva las filas antiguas con
alias `default` y añade `garena_uid`, `nivel` y `region`. El código también
migra al abrir el vault.

## Entorno

- `GARENA_MAIN_KEY` / `GARENA_MAIN_IV` (obligatorias para `MajorLogin`).
- `LIKES999_LIKE_POOL_DB` (por defecto `/data/wire/like_pool.db`).
- `LIKES999_LIKE_DAILY_CAP` (por defecto 20).
- `LIKES999_USER_CREDS_DB` / `LIKES999_WIRE_VAULT_KEY` (sesiones cifradas).
- `GARENA_CLIENT_SECRET` para el canje de invitado (si no, usa el secreto
  público del cliente 100067).

## Límite honesto

Con una cuenta vinculada, el techo por objetivo es 1. Para 300 likes/día hacen
falta 15 cuentas nivel 8–20 (20 objetivos/día cada una) o menos cuentas de nivel
22+. La UI muestra `cuentas_activas` y `capacidad_hoy`; no promete un número
fijo.

## Unicidad global

Un UID de Garena solo puede estar activo una vez en todo el vault. Si otra
cuenta intenta vincularlo, responde `409 cuenta_ya_en_pool` con el alias que ya
lo tiene. El pool además deduplica por UID al cargar sesiones, para que una fila
duplicada antigua no cuente dos veces.
