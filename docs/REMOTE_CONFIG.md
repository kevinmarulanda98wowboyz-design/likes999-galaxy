# Configuración remota y actualizaciones pequeñas

La APK de producción no lleva la interfaz dentro del paquete: abre
`https://griid.online/v2`. Por eso un cambio de texto, una pantalla o un rediseño
web ya se ve al recargar, sin publicar una APK nueva. El APK solo cambia cuando
cambia la parte nativa (permisos, icono, splash, plugins, código Android).

Además del despliegue web, GRIID tiene una capa de configuración remota para
cambios operativos que no deberían esperar a un despliegue.

## Qué se puede cambiar sin APK

| Cambio | Cómo se aplica |
| --- | --- |
| Textos, navegación, temporada | Configuración remota |
| Anuncio global | Configuración remota |
| Colores/tokens CSS | Configuración remota (`theme`) |
| Encender/apagar funciones | Configuración remota (`features`) |
| Pantallas, layout, flujo | Despliegue web normal |
| Icono, splash, permisos, plugins nativos | APK nueva |

## Panel

En `/admin`, sección **Contenido remoto**, hay un editor JSON. Al guardar se
escribe `app-config.json` en el volumen persistente y los clientes lo reciben al
recargar o al volver a la app.

La API es:

- `GET /api/v2/app-config`: pública, sin sesión.
- `GET /api/v2/admin/app-config`: requiere sesión de operador.
- `PUT /api/v2/admin/app-config`: requiere operador con permiso de escritura y
  cabecera CSRF.

## Formato

```json
{
  "version": 1,
  "copy": {
    "brand.tagline": "TU COMUNIDAD FREE FIRE",
    "nav.inicio": "Inicio",
    "nav.explorar": "Explorar",
    "home.season": "Temporada 38 • Activa"
  },
  "announcement": {
    "enabled": true,
    "message": "Temporada nueva disponible",
    "tone": "success",
    "href": "/novedades"
  },
  "theme": {
    "--griid-primary": "#e8b04b"
  },
  "features": {
    "stories": true,
    "video": true,
    "chat": true
  },
  "links": {
    "support": "/soporte",
    "vip": "/planes/vip",
    "download": "https://griid.online/v2/downloads/griid-galaxy.apk"
  },
  "update": {
    "min_version_code": 0,
    "message": ""
  }
}
```

Reglas de validación: solo se aceptan las claves de primer nivel del ejemplo;
`theme` solo admite tokens `--nombre`; los textos tienen límites de longitud; el
archivo completo no puede superar 64 KB. Una configuración inválida no reemplaza
la anterior.

## Dónde vive

- Producción: `/data/app-config.json` (volumen persistente).
- Variable opcional: `LIKES999_APP_CONFIG_PATH`.
- Sin archivo, la API devuelve los valores por defecto de
  `backend/app/app_config.py`.

## Añadir un texto nuevo

En el componente:

```tsx
const { copy } = useRemoteConfig();
return <h1>{copy("miPantalla.titulo", "Título por defecto")}</h1>;
```

Después se agrega `"miPantalla.titulo"` al JSON del panel. El valor por defecto
sigue funcionando si la configuración no está disponible.

## Límites

- Un cambio de código, una ruta nueva o un componente nuevo sí requiere
  desplegar el bundle web; no requiere APK.
- La configuración remota no ejecuta código ni acepta HTML: solo textos, flags,
  enlaces y tokens CSS.
- El APK conserva su propio `app-update.json` para avisar de versiones nativas
  nuevas.
