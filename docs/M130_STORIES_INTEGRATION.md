# M130 — Integración de GRIID Stories y diagnóstico del editor antiguo

## Por qué producción servía el editor antiguo

Producción responde `revision=52f6bfa58c6a` en `/health` y sirve
`/v2/assets/index-DmhvjYa1.js`. Ese bundle es **byte a byte** el que produce
`npm run build` sobre `29fa3c7` (la base de la rama musical), no el de ningún PR
de historias:

- El backend se construye en la misma imagen que el frontend (`Dockerfile`,
  etapa `frontend-build`), así que desplegar `52f6bfa` publicó también el
  `frontend/dist` de su árbol.
- `52f6bfa` desciende de `29fa3c7` (`feat/griid2-music-rights`), donde el editor
  sigue siendo el de M124: un `<input type="file">` oculto y sin selector propio.
- El PR #35 (`feat/griid-stories-picker-editor`) y el PR #37
  (`feat/griid-story-editor-stitch`) están **abiertos** y apilados sobre otras
  ramas; ninguno se fusionó ni se desplegó. El PR #37 además depende de
  `feat/griid2-music-rights` y no contenía las correcciones de música de #36.

No era caché ni un problema de rutas: `/crear/historia` existía y renderizaba
`StoryStudio`, pero la versión antigua. Los metadatos de build y el hash del
bundle lo demuestran sin depender del diseño.

## Qué integra esta rama

Base: `feat/griid-stories-picker-editor` (#35), que ya aporta selector real,
paginado de 20, proveedor nativo Android y rutas separadas.

1. **Editor nuevo** (#37, `c6a01fc`): cabecera, píldora de audio con preview
   real, lienzo 9:16, barra circular y herramientas sin backend marcadas
   «Pronto».
2. **Selector como única entrada**: `/crear/historia` es `StoryPicker` y
   `/crear/historia/editar` es `StoryStudio`. El editor ya no abre un input de
   archivos paralelo: consume `pickerStore` (`useSyncExternalStore`) y «Cambiar»
   vuelve al selector conservando la selección.
3. **Música de #36** (`cc74b76`, `8d43ff8`, `52f6bfa`): clave, User-Agent
   propio y timeout de 20 s con un reintento.
4. **Corrección de la hoja musical**: `.results` era un hijo flex que se
   encogía a ~250 px con `overflow: visible`, así que las pistas se pintaban
   debajo del panel del fragmento. Ahora la lista hace scroll propio y el
   fragmento queda fijo abajo.

## Pruebas ejecutadas

- `npx tsc --noEmit` y `npm run build`.
- `node --test` de los cuatro scripts de historias: 39 pruebas.
- `pytest tests/test_m129_music_env_passthrough.py`: 8 pruebas.
- Playwright con Chromium real, backend local y SQLite temporal:
  registro real, selector, subida de una imagen 1080×1920, editor, búsqueda
  real de «epic» en Uncommon Ear (166 pistas), preview reproduciendo
  (`currentTime > 0`), selección del fragmento y publicación con
  `music.track_id`/`start_seconds` en el cuerpo enviado. Sin errores de consola.
  Capturas en `/tmp/e2e-shots` (no versionadas).

## Despliegue (pendiente de autorización)

1. Snapshot `.backup` de SQLite + `uploads`/`story-uploads` + `.env`/compose.
2. Publicar esta rama en el VPS (bundle o `git fetch`) y reconstruir **solo**
   el servicio `backend` con `.vps/docker-compose.yml`.
3. Verificar `/health` (`revision` = commit nuevo), bundle nuevo y el flujo
   autenticado de selector → editor → música → publicar.
4. Rollback de código: imagen `likes999-backend:rollback-20261201T212520Z` o
   commit `26ef84dd`, sin tocar la base ni la media.

No se toca la base, ni la media, ni los demás contenedores.
