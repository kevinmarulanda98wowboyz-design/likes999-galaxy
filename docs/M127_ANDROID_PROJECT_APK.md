# M127 — Proyecto Android real, plugin registrado y APK de depuración

Base: `c8a0add` (PR #35). **Sin despliegue.** Producción intacta.

## Auditoría

| Elemento | Estado |
| --- | --- |
| Vite | 5.x, `base` ahora es configurable (`LIKES999_BASE`), por defecto `/v2/` |
| React | 18 + Router con `basename` inyectado (`LIKES999_ROUTER_BASE`, por defecto `/v2`) |
| PWA | No hay service worker; manifest en `public/`. La APK no depende de él |
| Node | 24.22 (build verificado) |
| JDK | Temurin 17 (instalado para esta verificación) |
| Gradle | wrapper del template Capacitor 6 (`8.2.1`) |
| Android SDK | compileSdk 34, build-tools 34.0.0, minSdk 22, targetSdk 34 |
| Plugin | `GriidMediaPlugin` (Java) compila y queda en `classes4.dex` del APK |
| Puente JS | `nativeProvider.ts` ↔ `Capacitor.Plugins.GriidMedia` con tipos `MediaItem` |
| Miniaturas | `MediaStore.loadThumbnail(256)` → JPEG data URL, cacheada por sesión |
| Originales | `copyToCache` escribe en `cacheDir/griid-media` y el WebView descarga por streaming; base64 completo solo como respaldo |

Correcciones necesarias encontradas: el `basename` del router y las rutas de fuente
estaban fijados a `/v2`, así que la APK (raíz `/`) mostraba una página en blanco con
fuentes 404. Ahora ambos son relativos/configurables y la web sigue sirviendo `/v2/`.

## Proyecto Android

- `frontend/capacitor.config.ts`: `appId online.griid.app`, `appName GRIID`,
  `webDir dist`, `androidScheme https`, sin `cleartext`, sin depuración WebView.
- `npx cap add android` → `frontend/android/` (proyecto Gradle completo).
- `MainActivity.java` registra `GriidMediaPlugin` antes de `super.onCreate`.
- `AndroidManifest.xml`: `READ_MEDIA_IMAGES`, `READ_MEDIA_VIDEO`,
  `READ_MEDIA_VISUAL_USER_SELECTED` (Android 14+), `READ_EXTERNAL_STORAGE`
  (`maxSdkVersion=32`), `INTERNET`, `usesCleartextTraffic=false`,
  `allowBackup=false`, `adjustResize` para el teclado.
- Iconos: mipmaps + adaptive icon (`#0B0D14` + monograma) generados aquí mismo.
- Tema nativo: `Theme.AppCompat.DayNight.NoActionBar` con barras del color de fondo;
  las pantallas web respetan `env(safe-area-inset-*)` en cabecera y pie.
- Scripts: `npm run build:android`, `android:sync`, `android:apk`.

## Galería nativa

`GriidMediaPlugin` (Java, ~380 líneas):

- `permission` / `requestPermission`: total, **parcial** (Android 14) y denegado.
- `albums`: `BUCKET_DISPLAY_NAME` + conteo.
- `list`: filtra imagen/vídeo, orden `_ID DESC` (más reciente primero en la UI por
  `DATE_MODIFIED`), paginado por `_id < cursor`, `hasMore`, duración en segundos,
  ancho/alto, álbum y `thumbUri`.
- `copyToCache`: copia por bloques de 256 KB a `cacheDir` y devuelve la ruta.
- `getFile`: respaldo base64 (solo si `copyToCache` no está).
- `release` limpia la caché de miniaturas; `handleOnDestroy` cierra el executor.

Archivos eliminados o movidos: si un `id` ya no existe, `copyToCache` falla y el
frontend muestra el error real ("no se pudo preparar la pieza"), no una miniatura rota.

## Importación y memoria

- Preferido: `copyToCache` + `Capacitor.convertFileSrc` + `fetch().blob()` → `File`.
  El archivo se copia por streaming y no se genera una cadena base64 del original.
- Respaldo base64 (33 % extra de memoria) solo para versiones antiguas del plugin.
- El flujo de subida no cambió: `POST /api/v2/uploads/story` multipart autenticado con
  CSRF y validación por *magic bytes* en el backend. Nada privado se expone: la copia
  vive en el `cacheDir` privado de la app.
- Límite conocido: un vídeo grande sigue materializándose como `Blob` en memoria del
  WebView al construir el `File`; para >100 MB conviene subir por chunks con
  `fetch` + `ReadableStream` (pendiente, no bloquea historias cortas).

## Pruebas ejecutadas

- `npm run test:media` 7/7, `test:overlay` 9/9, `test:story` 13, `test:ux` 18,
  `test:video` 10, `test:music` 7, `test:rights` 4; `tsc --noEmit` limpio.
- `vite build` web (`/v2/`) y `build:android` (`/`) OK.
- `gradlew assembleDebug` → **BUILD SUCCESSFUL**, `app-debug.apk` 50.0 MB.
- APK verificado con `aapt2`: `package online.griid.app`, `targetSdk 34`, label
  `GRIID`, permisos de galería correctos; `GriidMediaPlugin` presente en
  `classes4.dex`.
- Bundle dentro del APK: `index.html` referencia `/assets/...` (raíz) y las fuentes
  son relativas, así que no dependen de `/v2/`.
- Build raíz servido con `vite preview`: `/crear/historia` 200, selector y editor
  renderizan, navegación al editor, tema claro `#f0f2f5` y oscuro, fuentes sin error,
  cero `pageerror`. Capturas: `/tmp/apk-2-picker-light.png`,
  `/tmp/apk-1-editor-dark.png`, `/tmp/apk-3-editor-light.png`.

## Lo que NO se pudo verificar

- **No hay emulador ni teléfono**: `/dev/kvm` no existe y `adb devices` está vacío.
  Por eso **la galería nativa no se declara validada**. Pendiente en dispositivo:
  galería vacía, 500+ fotos, vídeos de distinta duración, permiso parcial, denegado,
  archivo borrado entre listar y continuar, y memoria con vídeo grande.
- No se firma la APK: solo `debug` (keystore automático de depuración). No se generó
  ni inventó credencial `release`.
- `google-services.json`, FCM y deep links no se configuraron porque no hay backend
  de notificaciones en este alcance.
