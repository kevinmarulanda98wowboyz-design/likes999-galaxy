# M125 — Selector de medios y editor de historias

Fecha: 2026-12-01. Base: `29fa3c7` (producción). **Sin despliegue**: solo rama y PR.

## Arquitectura encontrada

- SPA React 18 + Vite (`base: /v2/`), React Router con rutas relativas.
- API FastAPI `/api/v2` con sesión por cookie + CSRF; subida multipart
  (`POST /api/v2/uploads/story`) con validación por *magic bytes*, espacio privado
  y entrega autenticada en `GET /api/v2/stories/{id}/media` (soporta `Range`).
- Historias: `Story` (body ≤280, `media_url` privado, `media_kind`) +
  `StoryMusic` (M122) + `video_rights.ensure_declared` (M123) + TTL 24 h.
- Diseño: dos generaciones de tokens. La vigente (`src/styles/tokens/tokens.css`)
  define `--griid-*` con variante completa en `:root[data-theme="light"]`; el tema
  se aplica con `document.documentElement.dataset.theme`. Los CSS de historias
  anteriores usaban colores fijos (`#05070a`, `#fff`, `#e6c169`) y por eso no
  seguían el tema.
- No existe empaquetado Android propio: el proyecto se sirve como web/PWA. La
  futura APK (WebView/Capacitor) hereda estas pantallas sin cambios.

## Pantallas integradas

**1. Selector** — `/crear/historia` (`StoryPicker.tsx`)
- Rejilla 3 columnas con las piezas **reales** que el usuario elige; nunca
  imágenes de ejemplo ni recursos de GRIID.
- Selección múltiple (hasta 10), orden numerado, quitar pieza, contador,
  “Limpiar”, “Continuar”.
- Duración real de los videos medida una vez por archivo (`videoSeconds`), sin
  cargar los archivos completos al abrir.
- Álbumes: se muestran los de origen real. En Chromium de escritorio se puede
  **enumerar una carpeta** del dispositivo (File System Access API, permiso
  explícito) y sus subcarpetas pasan a ser álbumes; en Android/iOS la API no
  existe y la pantalla lo dice en vez de inventar álbumes.
- Estados: vacío, error, aviso de límite y nota de plataforma.
- La selección vive en un store en memoria (`pickerStore.ts`), así volver del
  editor no la pierde.

**2. Editor** — `/crear/historia/editar` (`StoryStudio.tsx`)
- Lienzo 9:16 con `object-fit: contain` y fondo difuminado de la misma pieza.
- Texto: añadir, mover arrastrando, tamaño (3 %–18 % del alto), 6 colores,
  alineación, traer al frente / enviar al fondo, eliminar.
- Stickers: 12 emojis, mismo modelo de arrastre/tamaño/capas.
- Efectos: Original, Cálido, Frío, Contraste.
- Música: reutiliza `MusicSheet` (M122); opcional, nunca sustituye el audio del video.
- Video: se publica con su audio original y declara derechos (M123). Los
  superpuestos se deshabilitan en video con aviso: el servidor no recodifica y
  quemarlos sería mentir sobre el resultado.
- Publicación: las fotos con texto/stickers/efecto se **componen en canvas**
  (`storyBake.ts`, 1080×1920) y se suben ya quemadas; progreso “Publicadas N de M”,
  error real del servidor y confirmación solo tras la respuesta.
- “Solo texto”: historia sin medio, publicada por el mismo endpoint.

## Funciones reales / pendientes

| Función | Estado | Dependencia |
| --- | --- | --- |
| Galería real del dispositivo | Real vía selector del sistema | APK: plugin de medios nativo para rejilla completa |
| Álbumes enumerados | Real solo en navegadores con File System Access | APK: MediaStore/PhotoKit |
| Texto, stickers, efectos, capas | Real y publicado en fotos | Video: requiere transcodificación en servidor |
| Música | Real (M122) | — |
| Menciones `@usuario` | Validación pura disponible | Falta endpoint de búsqueda/validación de usuarios y campo en `Story` |
| Enlaces | Validación http(s) pura disponible | Falta campo persistible en `Story` (migración) |
| Privacidad por historia | **No implementada** | `Story` no tiene columna de privacidad: requiere migración y autorización |
| Reacciones/visitas | Las existentes | — |

No hay un segundo sistema de historias: selector y editor escriben por
`POST /api/v2/uploads/story` + `POST /api/v2/stories` y el visor actual las muestra.

## Archivos

Nuevos: `StoryPicker.tsx` + `.module.css`, `StoryOverlayLayer.tsx` + `.module.css`,
`pickerStore.ts`, `deviceGallery.ts`, `storyOverlay.ts`, `storyBake.ts`,
`scripts/test-story-overlay.mjs`, este documento.

Modificados: `StoryStudio.tsx` + `.module.css` (tokens + herramientas),
`StoryCanvas.tsx` + `.module.css` (prop `filter`, tokens), `App.tsx` (dos rutas),
`package.json` (`test:overlay`).

## Pruebas

- `npm run test:overlay` 9/9 (modelo, límites, capas, enlaces, menciones, wrap).
- `test:ux` 18, `test:video` 10, `test:story` 13, `test:music` 7, `test:rights` 4
  (sin cambios, verdes), `tsc --noEmit` limpio, `vite build` OK.
- Backend: `pytest tests/test_m121_story_studio.py tests/test_api_v2.py` 25/25.
- Chromium 390×844 y 360×740, con eventos táctiles y `setInputFiles` reales:
  selector vacío → 2 piezas → quitar → añadir → continuar → texto arrastrado →
  inspector (tamaño/color/alineación/capas/eliminar) → sticker → efecto →
  volver conserva selección → publicar → media **1080×1920** (prueba de quemado)
  → modo texto → tema claro y oscuro sin recargar ni perder selección.
  Capturas: `/tmp/pk-1-empty.png` … `/tmp/pk-8-light-editor.png`,
  `/tmp/pk-wrap-small.png`.

## Compatibilidad Android / riesgos

- Sin overflow horizontal a 360 px; alturas con `100dvh` y `env(safe-area-inset-*)`.
- Un solo `<input type="file">` por acción (permiso pedido al usarlo).
- Riesgo 1: en Android el navegador no puede enumerar la galería; la cuadrícula
  solo muestra lo elegido. La APK lo resuelve con un plugin nativo.
- Riesgo 2: quemar overlays reencodea la foto a JPEG 0.92 (1080×1920). Es
  intencional para que la vista previa sea el resultado; el original no se envía.
- Riesgo 3: sin transcodificación de video no hay superposiciones en video.
