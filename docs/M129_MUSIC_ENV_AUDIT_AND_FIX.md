# M129 — Auditoría de M122: por qué la biblioteca musical no funciona

Fecha: 2026-12-01. Rama: `fix/griid2-music-env` (basada en PR #34,
`feat/griid2-music-rights`, `5e09481`). **Sin despliegue y sin tocar producción.**

## Causa raíz demostrada

La integración M122 **sí está en el contenedor** de producción
(`docker exec likes999-backend ls app/music` devuelve `uncommon_ear.py`), pero
**la clave nunca llegó al entorno del backend**:

| Comprobación | Evidencia |
| --- | --- |
| `.env` de producción | `grep -c UNCOMMON /srv/likes999-galaxy/.vps/.env` → `0` (también en los backups `.env.bak-prestitch`) |
| Entorno del contenedor | `docker inspect … | cut -d= -f1 | grep UNCOMMON` → sin resultados |
| Dentro del proceso | `uncommon_key_present False` |
| `/api/v2/music/status` | `{"configured": false, "provider": "none", …}` |
| Proveedor de likes | `LIKES999_PROVIDER=simulated`, `LIKES999_DRY_RUN=true` (no interviene en música) |

El proveedor musical **no** se elige con `LIKES999_PROVIDER` (esa variable
gobierna el envío de likes). `app/music/service.provider()` elige
`uncommon_ear` en cuanto `UNCOMMON_EAR_API_KEY` existe; sin ella responde
`none`. Por eso la biblioteca falla en cerrado con `musica_no_configurada` y la
app no puede buscar.

Los endpoints que responden hoy:

| Endpoint | Código | Cuerpo |
| --- | --- | --- |
| `GET /api/v2/music/status` | 200 | `provider: "none"`, `configured: false` |
| `GET /api/v2/music/filters` | 401 | `{"detail":{"code":"sin_sesion", …}}` (correcto: exige sesión) |
| `GET /api/v2/music/search?q=…` | 401 | igual, sin sesión |

Con sesión, sin clave, la respuesta sería `503 musica_no_configurada`.

### Lo que NO era

- **No es un fallo del adaptador.** Se contrastó con el OpenAPI oficial
  (`https://api.uncommonear.com/openapi.json`): autenticación
  `Authorization: Bearer ue_…`, parámetros `q/kind/genre/mood/energy/tone/use/
  commercial/share_alike/limit/cursor/sort`, respuesta `{tracks,total,cursor,
  more}`, campos `artist`, `preview_url`, `license{id,name,url,status}`,
  `terms{commercial,credit,share_alike}`, `credit_line`. El cliente y el
  normalizador coinciden; la lista de licencias permitidas coincide con el enum
  `LicenseId`.
- **No es un deploy atrasado del código**, aunque `/health` lo parezca:
  `revision=d7cc69865102` está fijado a mano en `LIKES999_GIT_COMMIT` mientras el
  `HEAD` del VPS es `29fa3c7`, que sí contiene M122. El contenedor se construyó a
  las 18:24 UTC con `app/music/uncommon_ear.py` dentro. **Hallazgo aparte:**
  `revision` no es una prueba fiable de lo desplegado; conviene generarlo en el
  build y no a mano.

## Corrección aplicada (rama)

1. `docker-compose.yml` declara explícitamente el paso de la clave y la base:
   `UNCOMMON_EAR_API_KEY`, `LIKES999_UNCOMMON_EAR_API_KEY`,
   `LIKES999_UNCOMMON_EAR_API_BASE`, `LIKES999_MUSIC_TIMEOUT_SECONDS`, siempre
   por interpolación (`${…:-}`); ningún valor secreto en el repositorio.
   El `.vps/docker-compose.yml` real usa `env_file: .env`, así que **con la clave
   en `.vps/.env` llega al contenedor** aunque no se toque ese archivo.
2. `GET /api/v2/music/status` añade un bloque `auth` de diagnóstico:
   `key_present`, `env_var`, `base_url` (solo si hay clave) y
   `missing_reason: uncommon_ear_api_key_ausente`. Nunca devuelve el valor.
3. `backend/scripts/music_probe.py`: prueba real de `meta` + búsqueda + política
   de licencias + `HEAD` del `preview_url`. Sale 2 si falta la clave, 3 si el
   proveedor falla, 4 si nada pasa licencias. No imprime la clave.
4. `tests/test_m129_music_env_passthrough.py`: 6 pruebas que fallan si el
   compose deja de transmitir la variable, si el proveedor depende de
   `LIKES999_PROVIDER`, o si el estado filtra la credencial.

## Acción pendiente del operador (no ejecutada aquí)

La clave **no existe en ningún archivo del VPS** ni en el entorno de este
agente; sin ella no hay forma de demostrar una búsqueda real. Para cerrar M122:

```bash
# 1. En el VPS, añadir LA CLAVE (sin comillas raras) a /srv/likes999-galaxy/.vps/.env
UNCOMMON_EAR_API_KEY=<clave ue_...>
LIKES999_UNCOMMON_EAR_API_BASE=https://api.uncommonear.com

# 2. Recrear SOLO el backend para que tome el entorno (no es un restart):
cd /srv/likes999-galaxy
docker compose --env-file .vps/.env -f .vps/docker-compose.yml up -d likes999-backend

# 3. Comprobar sin imprimir la clave:
docker exec likes999-backend sh -lc 'test -n "$UNCOMMON_EAR_API_KEY" && echo key_present'
curl -s https://griid.online/api/v2/music/status | grep -o '"provider":"[a-z_]*"'
docker exec likes999-backend python scripts/music_probe.py epic
```

Resultado esperado: `provider="uncommon_ear"`, `key_present=true` y una lista de
pistas con `preview=si` y `head=200`/`206`.

## Estado

- Repositorio: reparado y probado (60 pruebas de música en verde).
- Producción: **no modificada** (sin deploy, sin reinicio, sin tocar `.env`, DB,
  proxy ni TLS).
- Búsqueda real contra Uncommon Ear: **no demostrada todavía** porque la clave no
  está disponible en este entorno. No se declara resuelto hasta ejecutar el paso
  anterior.
