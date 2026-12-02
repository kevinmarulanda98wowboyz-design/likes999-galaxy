# M126 — Galería real con proveedor de medios (Android/Capacitor + web)

Base: `1dd9186` (PR #35). **Sin despliegue.** Continúa M125 sin duplicar pantallas.

## Arquitectura

```
StoryPicker
   └── currentProvider()            src/features/stories/media/index.ts
         ├── nativeProvider  (Capacitor "GriidMedia" → MediaStore)   ← APK Android
         └── webProvider     (File System Access / input del sistema) ← navegador
```

- Contrato único `MediaProvider` (`media/types.ts`): `capabilities()`, `permission()`,
  `requestPermission()`, `albums()`, `list({albumId,cursor,limit})`, `toFile(item)`,
  `release(ids?)`.
- `capabilities()` es explícito y veraz: `browse/albums/thumbnails/liveUpdates` más el
  `reason` cuando la plataforma no puede enumerar. La UI **no** promete una galería que
  no existe y el navegador Android queda declarado como sin acceso completo.
- Lógica pura y probada en `media/paging.ts`: orden por `modified` descendente, unión de
  páginas sin duplicados, `PAGE_SIZE=60`, duración `m:ss`, selección ordenada con tope,
  mapeo de permisos (`granted | partial | denied | prompt | unsupported`).
- El plugin nativo declara permiso total, parcial (`READ_MEDIA_VISUAL_USER_SELECTED`,
  Android 14+) y denegado; la UI muestra el aviso de acceso parcial correspondiente.
- Metadatos sin abrir el archivo: el plugin consulta `_ID`, `MIME`, `DATE_MODIFIED`,
  `WIDTH/HEIGHT`, `DURATION`, `BUCKET_DISPLAY_NAME` y entrega `thumbUri`. El original
  solo se lee en `getFile`, al pulsar Continuar (`toFile` → `File` real para subir).
- Paginación por `_id < cursor` (no por offset: MediaStore no garantiza offsets estables
  cuando cambia la galería) y scroll infinito con `IntersectionObserver` (`rootMargin`
  400 px). Nunca se cargan cientos de miniaturas de golpe.
- Actualización: `liveUpdates` (nativo) refresca al volver a la app (`visibilitychange`);
  en web hay botón “Abrir una carpeta / Actualizar galería”.
- Recursos: `IntersectionObserver` se desconecta, `provider.release()` corre al
  desmontar el selector y `URL.revokeObjectURL` se mantiene en el store de selección.

## Archivos

Nuevos:
- `frontend/src/features/stories/media/{types,paging,index,nativeProvider,webProvider}.ts`
- `frontend/scripts/test-story-media-provider.mjs`
- `android-media-plugin/GriidMediaPlugin.kt`, `android-media-plugin/README.md`
- este documento

Modificados: `frontend/src/features/stories/StoryPicker.tsx` (cuadrícula del dispositivo,
álbumes, permisos, paginado, `data-testid="story-device-*"`), `StoryPicker.module.css`
(`.tilePicked`, `.sentinel`), `frontend/package.json` (`test:media`).

Dependencias: **ninguna nueva**. El plugin usa solo APIs de plataforma
(`MediaStore`, `ContextCompat`, `Base64`) y Capacitor cuando exista la APK.

## Compatibilidad Android

`android-media-plugin/` contiene el plugin completo pero **sin compilar**: el repositorio
no tiene proyecto Android/Capacitor. Para verificarlo falta, exactamente:
`npx cap add android`, copiar el `.kt`, registrar el plugin en `MainActivity`, declarar
los permisos del manifiesto, `npx cap sync android` y probar en dispositivo Android 10+.
Hasta entonces la galería nativa **no se ha probado en un teléfono** y este documento no
afirma lo contrario. En el móvil de hoy (navegador) la app usa el proveedor web.

## Pruebas ejecutadas

- `npm run test:media` 7/7: orden, unión de páginas, duración, selección ordenada,
  mapeo de permisos, “sin app nativa no hay galería” y proveedor nativo contra un puente
  falso (paginado por cursor, `hasMore`, segundos, `toFile` con base64 real).
- `test:overlay` 9/9, `test:ux` 18, `test:video` 10, `test:story` 13, `test:music` 7,
  `test:rights` 4; `tsc --noEmit` limpio; `vite build` OK.
- Chromium 390×844 con `showDirectoryPicker` instrumentado: **no abre diálogo al cargar**,
  sin nota de plataforma, cuadrícula de 3 piezas (2 raíz + 1 en subcarpeta), selección en
  orden invertido (badges 1 y 2), álbum “Camara” filtra a 1 video con badge Video,
  Continuar → editor con cola de 2, volver conserva “2 de 10”, tema claro `#f0f2f5`.
  Capturas: `/tmp/md-1-grid.png`, `/tmp/md-2-back.png`, `/tmp/md-3-light.png`.
- Chromium 360×740 sin File System Access: nota de plataforma, sin botón de carpeta,
  flujo de archivos intacto (2 piezas), 0 px de overflow. `/tmp/md-4-mobile.png`.
- Sin errores de página en ninguno de los dos contextos.

## Limitaciones reales

1. **Nativo sin verificar**: no hay APK ni `frontend/android`; el plugin está listo pero
   sin ejecutar. Casos pendientes en dispositivo: galería vacía, 500+ fotos, videos de
   distinta duración, permiso parcial, denegado y refresco al importar fotos.
2. En navegador Android **no** hay galería completa: solo diálogo del sistema; la pantalla
   lo dice y no se presenta como experiencia principal.
3. `getFile` devuelve base64: para videos largos hay que usar transmisión por chunks o
   subida directa desde el plugin antes de producción masiva (hoy el límite de historia
   es de piezas cortas y el usuario confirma antes).
4. Las miniaturas nativas se sirven con un `thumbUri` estable; el plugin incluido deja la
   generación real a `MediaStore.loadThumbnail` (comentado en el código) para no gatear
   una miniatura por pieza en el hilo de UI.
