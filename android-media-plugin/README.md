# GriidMedia — plugin Capacitor de galería para la APK de GRIID

`StoryPicker` ya habla con este plugin cuando detecta
`window.Capacitor.isNativePlatform()` y `Capacitor.Plugins.GriidMedia`. En navegador
usa el proveedor web y muestra la limitación real; no hay galería inventada.

## Estado

- Código del plugin: incluido aquí (`GriidMediaPlugin.kt`), **sin compilar**: el
  repositorio **no contiene un proyecto Android/Capacitor** todavía.
- Por eso la galería nativa **no se ha podido verificar en dispositivo**. Lo que
  falta exactamente:
  1. `npx cap add android` en `frontend/` (crea `frontend/android/`).
  2. Copiar `GriidMediaPlugin.kt` a
     `frontend/android/app/src/main/java/online/griid/app/`.
  3. Registrar la clase en `MainActivity.kt`
     (`registerPlugin(GriidMediaPlugin::class.java)`).
  4. Declarar permisos en `AndroidManifest.xml` (abajo).
  5. `npx cap sync android` y compilar la APK en un dispositivo con Android 10+.
  6. Probar con galería vacía, 500+ fotos, videos de distinta duración y permisos
     concedido / parcial (`READ_MEDIA_IMAGES` vs `READ_MEDIA_VISUAL_USER_SELECTED`) /
     denegado.

## Manifiesto

```xml
<uses-permission android:name="android.permission.READ_MEDIA_IMAGES" />
<uses-permission android:name="android.permission.READ_MEDIA_VIDEO" />
<uses-permission android:name="android.permission.READ_MEDIA_VISUAL_USER_SELECTED" />
<uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE"
    android:maxSdkVersion="32" />
```

## Contrato con el frontend

| Método | Devuelve |
| --- | --- |
| `permission()` | `{state: granted|partial|denied|prompt}` |
| `requestPermission()` | igual, tras el diálogo del sistema |
| `albums()` | `{albums:[{id,name,count}]}` |
| `list({albumId,cursor,limit})` | `{items:[MediaItem],cursor,hasMore}` |
| `getFile({id})` | `{base64,mime,name}` (solo al continuar) |
| `release({ids})` | libera miniaturas en caché |

`MediaItem` = `{id,kind,uri,thumbUri,name,modified,seconds,album,width,height}`.
El frontend ordena por `modified` descendente y pagina de 60 en 60; nunca pide
el archivo completo hasta que el usuario confirma.
