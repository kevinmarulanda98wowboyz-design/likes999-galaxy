# M128 — Selector tipo Facebook y editor de historias rediseñado

Fecha: 2026-12-01. Rama: `feat-griid-stories-picker-editor`. Sin merge ni despliegue.

## Hallazgo sobre los diseños Stitch

En el repositorio **no existe** un HTML Stitch de selector de medios ni de editor
de historias: `frontend/src/stitch/` contiene `crear.html`,
`crear-contenido.html` y el resto de pantallas, pero ninguna de las dos
pantallas de historias. No se inventó una "copia" de un diseño inexistente: el
editor se compone con los tokens reales de GRIID (`--griid-*`, temas claro y
oscuro) y con los mismos componentes que ya publican historias.

## Selector (`StoryPicker.tsx`)

- `PAGE_SIZE = 20`: primera carga de 20 piezas recientes de MediaStore.
- Botón explícito **Ver más** carga los siguientes 20 (`cursor`), con estado
  "Cargando más…"; al agotar la galería muestra "No hay más archivos".
- Sin `IntersectionObserver` ni scroll infinito: nunca se piden cientos de
  miniaturas de golpe.
- `mergePages` evita duplicados; la selección se guarda por `id` y sobrevive a
  cargar más páginas.
- La selección de la galería nativa se persiste en `sessionStorage`
  (`pickerStore.getDeviceSelection/setDeviceSelection`), de modo que volver del
  editor no la pierde. "Limpiar", descartar y publicar la borran.
- Barra inferior **fija** (`position: fixed` + `env(safe-area-inset-bottom)`)
  con contador y botón `Continuar (N)`, desactivado sin selección.
- Rejilla 3 columnas 1:1; los videos llevan botón de reproducción y chip con la
  duración real; las fotos no llevan etiqueta.

## Editor (`StoryStudio.tsx`)

- Lienzo 9:16 protagonista (`aspect-ratio: 9/16`, `max-height` con `svh`),
  fondo oscuro y sombra; el texto/stickers se siguen arrastrando como antes.
- Cabecera: volver al selector (`chevron_left`, conserva la selección),
  "GRIID · Editor" y descartar.
- Riel vertical de herramientas sobre el lienzo: Texto, Stickers, Efectos,
  Música. **Menciones, Enlace y Privacidad aparecen deshabilitados con "Pronto"**:
  el backend no tiene búsqueda de usuarios, columna de enlaces ni privacidad por
  historia; no se presentan como funcionales.
- Efectos pasan a una hoja propia (`story-effects-sheet`) para no ocupar espacio
  permanente; siguen siendo los cuatro filtros reales sobre fotos.
- Barra inferior fija con el botón de publicación y el resumen real
  ("Se publica en Historias y dura 24 h" / "N piezas en esta historia").

## Verificación

- `tsc --noEmit` 0 errores; `npm run build` OK; APK compilada.
- `npm run test:paging` (nuevo): 4/4 — bloque de 20, dos páginas = 40 sin
  duplicados, selección intacta al cargar más, orden de 520 elementos.
- Suites `native`, `overlay`, `story`, `media`, `ux`, `video`, `rights`,
  `music`: 64 pruebas, 0 fallos.
- Navegador (Playwright 390x844, bridge `GriidMedia` **simulado**): 20 piezas
  iniciales, `Continuar (2)`, barra fija a 834 px de 844, 40 tras "Ver más",
  selección `['1','2']` conservada al volver del editor, temas oscuro y claro.
  Capturas: `docs/evidence/m128/`.
- Publicación real contra backend **local** (`127.0.0.1:8001`): registro 201,
  `POST /uploads/story-media` 200, `POST /stories` 201 y la historia aparece en
  `GET /stories`. No se publicó nada en producción.

## Pendiente

- Verificación **física** en Redmi 15C: la galería real de MediaStore y la
  subida de un video no se pudieron ejecutar aquí.
- Menciones, enlaces y privacidad por historia requieren cambios de backend
  (búsqueda de usuarios, columnas y migración).
