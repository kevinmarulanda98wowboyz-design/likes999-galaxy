# M124 — Auditoría y plan de despliegue M122/M123 (2026-12-01)

Documento de preparación. **No se desplegó nada**: producción sigue intacta.

## 1. SHAs

| Rol | Commit | Nota |
| --- | --- | --- |
| Producción (repo `/srv/likes999-galaxy`, rama `deploy`) | `d7cc698` | checkout limpio, sin cambios locales |
| **Candidato** | `5e09481` | `d7cc698` + `41c8c01` (M121 estudio de historias) + `5e09481` (M122/M123) |
| Rollback de código | `d7cc698` | imagen `likes999-backend:0.6.0-vps` (ya en el host) |
| Prohibido | `f25710b` | es **ancestro** de producción; desplegarlo sería un downgrade |

`git merge-base --is-ancestor d7cc698 5e09481` → sí. `git log 5e09481..<rama>` sobre
`main`, `feat/griid-social-experience-vertical` y `feat/root-serves-stitch-v2` →
vacío: **no hay commits fuera del candidato**.

## 2. Hallazgo crítico: la etiqueta de `/health` no prueba el código

`/health` devuelve `revision=d7cc69865102`, pero ese valor sale de
`LIKES999_GIT_COMMIT` (variable del compose), **no** del artefacto construido.
Comprobado dentro del contenedor:

- `grep -c media_kind app/api_v2.py` → `0` (M121 no está en la imagen)
- `grep -c story-media app/api_v2.py` → `0`
- `docker inspect --format {{.Created}}` → `2026-12-01T16:27Z`, posterior al checkout

Es decir: **producción corre M120** (`8232316`) con esquema `8edbbc3225dd`, y la
etiqueta dice `d7cc698`. M121 está en el repo pero nunca llegó a la imagen.

Consecuencia práctica: tras el despliegue no basta con leer `revision`; hay que
comprobar huellas del código (ver §6).

## 3. Por qué la migración automática no corre

`LIKES999_AUTO_MIGRATE=true`, pero `app/auto_migrations.py` es *fail-closed*: si
`compare_metadata` detecta diferencias, devuelve `skipped`. La base tiene una
deriva previa:

```
add_fk  api_clients.owner_user_id -> users.id   (la columna existe, la FK no)
```

Esa deriva (anterior a M122/M123) hace que el arranque **nunca** migre, así que
el despliegue debe ejecutar `alembic upgrade head` de forma explícita.

## 4. Revisión de código `d7cc698..5e09481`

47 archivos, 5.311 inserciones, 329 borrados, **0 archivos borrados**, 0 rutas
retiradas (`grep -c "^-@router"` → 0).

| Área | Estado |
| --- | --- |
| M121 estudio/visor de Stories | `StoryStudio`, `StoryCanvas`, `StoryViewer`, `MusicSheet` presentes; migración `27685fc0b3f1` añade `stories.media_kind`, `post_media.width/height` y `story_music` |
| M122 Uncommon Ear | `app/music/{uncommon_ear,licenses,errors}.py`; migración `c1a9f2b7d4e3` (12 columnas de licencia en `post_music`/`story_music`) |
| M123 derechos y 60 s | `app/video_rights.py`; migración `e7b4c2d9a1f0` (`video_rights_declarations`, `copyright_claims`) |
| Publicaciones y galería | `PostComposerSheet`, `PostCard`, `api.uploadStoryMedia`; intactos |
| Reproductor/selección musical | `MusicSheet`, `/api/v2/music/{filters,tracks/*}` |
| Autenticación | sin cambios de contrato; rutas nuevas exigen sesión/rol admin |
| Migraciones | cadena lineal `8edbbc3225dd → 27685fc0b3f1 → c1a9f2b7d4e3 → e7b4c2d9a1f0` |

## 5. Validaciones ejecutadas

- **Ensayo de migración sobre el esquema real de producción** (DDL, sin datos):
  `alembic upgrade head` aplica las 3 revisiones sin error y deja el sello en
  `e7b4c2d9a1f0`.
- **Ensayo con filas**: una historia, un `post_media` y un `post_music` de prueba
  sobreviven a la reconstrucción de tablas de SQLite; `media_kind` queda en
  `image`, `width/height` en `NULL`, las columnas de licencia en `''`/`NULL`;
  `pragma integrity_check` → `ok`.
- `compare_metadata` tras migrar: **1 diferencia**, la FK de `api_clients` ya
  descrita (deriva previa, no introducida por este cambio).
- **Backend**: 99 pruebas en verde (`test_m121_story_studio`, `test_m122_uncommon_ear`,
  `test_m123_video_rights`, `test_api_v2`, `test_m93_media_and_migrations`,
  `test_video_feed`, `test_operator_auth`).
- **Humo de endpoints** sobre el esquema migrado (servidor local, puerto 8099):
  `/health` 200, `/api/v2/copyright/policy` 200, `/api/v2/music/filters` 401
  (exige sesión), `/api/v2/home` 200.
- **Frontend**: `tsc --noEmit` limpio, `npm run build` OK,
  `test:ux` 18, `test:video` 10, `test:story` 12, `test:music` 7, `test:rights` 4.
- **Base de producción**: `pragma quick_check` → `ok`, `foreign_key_check` → vacío,
  6 usuarios / 9 publicaciones / 4 historias.

No se usaron datos reales de usuarios en las pruebas: el ensayo se hizo sobre DDL
y filas sintéticas.

## 6. Backups creados (producción, sin reiniciar nada)

`/srv/backups/likes999-pre-m122-20261201T174556Z/`

| Archivo | Contenido |
| --- | --- |
| `likes999.db` | snapshot consistente con la API `.backup` de SQLite (no copia en caliente) |
| `media.tgz` | `/data/uploads` + `/data/story-uploads` |
| `env.backup` | `.vps/.env` (permisos 600) |
| `docker-compose.yml.backup` | compose de producción |
| `source-commit.txt`, `container-image.txt` | estado de origen y de la imagen |
| `SHA256SUMS` | hashes; `sha256sum -c` → los 6 OK |

El snapshot se generó con `sqlite3.Connection.backup()` desde una conexión de
solo lectura y se verificó después: `pragma integrity_check` → `ok`, sello
`8edbbc3225dd`, recuentos 6/9/4.

## 7. Plan de despliegue (una pasada, solo `likes999-backend`)

```bash
# 0) Backups nuevos (repetir en la ventana de despliegue)
TS=$(date -u +%Y%m%dT%H%M%SZ); D=/srv/backups/likes999-m122-$TS; mkdir -p "$D"
docker exec likes999-backend python -c "
import sqlite3
src=sqlite3.connect('file:/data/likes999.db?mode=ro', uri=True)
dst=sqlite3.connect('/data/_snap.db'); src.backup(dst); dst.close(); src.close()"
docker cp likes999-backend:/data/_snap.db "$D/likes999.db"
docker exec likes999-backend rm -f /data/_snap.db
docker cp likes999-backend:/data/uploads "$D/uploads"
docker cp likes999-backend:/data/story-uploads "$D/story-uploads"
tar czf "$D/media.tgz" -C "$D" uploads story-uploads && rm -rf "$D/uploads" "$D/story-uploads"
cp /srv/likes999-galaxy/.vps/.env "$D/env.backup"
cp /srv/likes999-galaxy/.vps/docker-compose.yml "$D/docker-compose.yml.backup"
sha256sum "$D"/* > "$D/SHA256SUMS"
python3 -c "import sqlite3;print(sqlite3.connect('$D/likes999.db').execute('pragma integrity_check').fetchone()[0])"

# 1) Código exacto (sin reset, sin rebase; el checkout está limpio)
cd /srv/likes999-galaxy
git fetch origin feat/griid2-music-rights
git checkout --detach 5e09481
git rev-parse HEAD            # debe imprimir 5e09481...
git status --porcelain        # debe estar vacío

# 2) Imagen nueva con etiqueta propia (no pisa 0.6.0-vps → rollback intacto)
sed -i 's/likes999-backend:0.6.0-vps/likes999-backend:0.6.0-m123/' .vps/docker-compose.yml
docker compose -f .vps/docker-compose.yml build backend

# 3) Migraciones explícitas ANTES de soltar tráfico (auto_migrations se salta por deriva)
docker run --rm -v /srv/likes999-galaxy/.vps/data:/data \
  --env-file .vps/.env \
  -e LIKES999_DATABASE_URL=sqlite:////data/likes999.db \
  -e LIKES999_ENV=production \
  likes999-backend:0.6.0-m123 alembic upgrade head
docker run --rm -v /srv/likes999-galaxy/.vps/data:/data \
  likes999-backend:0.6.0-m123 python -c "
import sqlite3;c=sqlite3.connect('/data/likes999.db')
print(c.execute('select version_num from alembic_version').fetchone()[0])"   # e7b4c2d9a1f0

# 4) Sustituir solo el backend
docker compose -f .vps/docker-compose.yml up -d --no-deps backend
docker inspect likes999-backend --format '{{.State.Health.Status}}'
```

Actualizar `LIKES999_GIT_COMMIT=5e09481` en `.vps/.env` **después** de comprobar
que la imagen contiene el código nuevo (antes era solo una etiqueta).

## 8. Verificación posterior (todo por HTTP/read-only)

1. `curl -s 127.0.0.1:8001/health` → `status=ok`, `dry_run=true`, `provider=simulated`.
2. **Huella de código** (no la etiqueta):
   `docker exec likes999-backend test -f app/video_rights.py && echo M123_OK`
   `docker exec likes999-backend test -f app/music/uncommon_ear.py && echo M122_OK`
   `docker exec likes999-backend grep -qc "story-media" app/api_v2.py && echo M121_OK`
   `docker exec likes999-backend grep -o 'scroll-snap' frontend/dist/assets/*.css | head -1`
3. Endpoints: `/api/v2/copyright/policy` 200, `/api/v2/music/filters` 401 sin sesión,
   `/api/v2/stories` 200, `/api/v2/home` 200, `/api/v2/posts` (POST sin sesión 401).
4. Esquema: `alembic_version = e7b4c2d9a1f0`, `pragma integrity_check = ok`,
   recuentos de `users`/`social_posts`/`stories` iguales a los del snapshot.
5. Media: las URLs existentes siguen respondiendo 200 y `story-uploads` es
   escribible por `appuser` (`touch /data/story-uploads/.probe && rm`).
6. Servicios protegidos: `docker ps` → `escuta-ai`, `griid-ai-agente`,
   `litellm-proxy`, `griid-edge` con el **mismo** uptime que antes (no se tocan).

## 9. Rollback de código

```bash
cd /srv/likes999-galaxy
sed -i 's/likes999-backend:0.6.0-m123/likes999-backend:0.6.0-vps/' .vps/docker-compose.yml
git checkout --detach d7cc698
docker compose -f .vps/docker-compose.yml up -d --no-deps backend
```

La base **no** se revierte: las tres migraciones son aditivas y M120 no lee las
columnas/tablas nuevas. No se restaura ningún backup salvo corrupción demostrada.

## 10. Riesgos y limitaciones

1. **`revision` de `/health` no es prueba de build** (§2). Mitigación: huellas de
   código en §8.2.
2. **`auto_migrations` se salta** por la FK ausente de `api_clients` (§3). Mitigación:
   migración explícita; el paso 3 es obligatorio, no opcional.
3. **`batch_alter_table` reconstruye `stories` y `post_media`** en SQLite (copia y
   reemplazo). Verificado con filas, pero exige el backup previo.
4. **Deriva de nulabilidad** entre la base (creada con `create_all` + migraciones
   ligeras) y la cadena Alembic (p. ej. `media_url` NOT NULL en la base, nullable
   en el modelo). No bloquea el `upgrade`; conviene una revisión posterior.
5. **`/data/story-uploads` es `drwx------` de `appuser`**: correcto para el
   contenedor, pero un `docker cp` o script de backup debe correr como root/root
   del host (así se hizo).
6. **Bundle del frontend**: se construye dentro de la imagen (etapa `node:22-slim`),
   así que el despliegue publica el frontend de `5e09481` sin pasos extra.
7. Las pruebas visuales no se hicieron: solo compilación y contenido del bundle.

## 11. Auditoría funcional de historias (flujo Facebook/Instagram)

Verificación sobre el candidato, con servidor local real (uvicorn + `vite preview`) y
Chromium headless a 390×844 con eventos táctiles reales (CDP). No se usó ningún
dato de producción.

| # | Requisito | Estado | Evidencia |
| --- | --- | --- | --- |
| 1 | Crear historia desde el botón de agregar | COMPLETO | Home (`StoryRail`) y perfil (`profile-add-story`) navegan a `/crear/historia`; E2E: rail visible y estudio cargado. Antes el botón del home apuntaba a `/crear/publicacion?tab=historia`, que publicaba un **post**. |
| 2 | Cámara del dispositivo o galería | COMPLETO | Dos `<input type="file">`: galería (`multiple`) y cámara (`capture="environment"`). |
| 3 | Seleccionar fotografías y videos | COMPLETO | Selección múltiple en galería; E2E subió 2 imágenes y la cola mostró 2 piezas. |
| 4 | Editor y vista previa antes de publicar | COMPLETO | `StoryCanvas` en vivo con texto y música; E2E: captura del editor con las dos piezas. |
| 5 | Texto y música opcional | COMPLETO | Campo de texto (280) + `MusicSheet`; sin clave de Uncommon Ear el editor avisa y permite publicar sin música. |
| 6 | Audio original de los videos | COMPLETO | Sin transcodificación (se guarda el archivo tal cual); `<video muted={false}>`; E2E: `muted=false` y `currentTime` avanzando. |
| 7 | Agrupar por usuario | COMPLETO | `groupStories` por autor; E2E: “Historias E2E · 2 historias” y “GRIID Oficial · 3 historias”. |
| 8 | Historias en los perfiles | COMPLETO | `ProfilePage` pinta `profile-stories` + visor; E2E abrió el visor desde `/u/{id}`. |
| 9 | Visor casi a pantalla completa | COMPLETO | `position:fixed; inset:0`; medido: 390×844 sobre viewport 390×844. |
| 10 | Progreso, avance, navegación, retroceso y cierre por gesto | COMPLETO | Barra animada (25%→67% medido), vídeo avanza al `ended`, botones anterior/siguiente, swipe izquierda/derecha y swipe abajo cierran (CDP táctil), Escape y clic fuera. |
| 11 | 24 horas de vigencia | COMPLETO | `expires_at − created_at = 24.00 h` en las tres piezas creadas; el visor y `/media` rechazan historias vencidas (404). |
| 12 | Carga, errores, reintentos y persistencia | COMPLETO | `ErrorState` con `refetch` en la lista; la publicación informa “Publicadas N de M” y deja reintentar solo lo pendiente; media en `/data/story-uploads` (volumen) y tras reiniciar el backend las 6 historias siguen sirviéndose (vídeo 200 con `Range` → 206). |

Correcciones aplicadas en esta pasada:

1. El botón “Tu historia” del inicio y el estado vacío de `/historias` llevaban a
   `/crear/publicacion?tab=historia`, que **publicaba un post** en vez de una historia.
   Ahora llevan a `/crear/historia` y `CreatePage` redirige `?tab=historia` al estudio.
2. `CreatePage` ya no tiene modo “historia”: se retiró para que exista un único editor.
3. La galería del estudio acepta **varias** piezas (`multiple`), muestra la cola
   (pestañas 1..N) y publica una historia por pieza, informando el progreso y
   reintentando solo lo que falló.

Limitación real: la cámara se abre con `capture="environment"` (una captura por vez);
grabar vídeo desde la cámara con el navegador no está implementado.
