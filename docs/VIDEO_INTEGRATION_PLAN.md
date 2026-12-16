# Integración de video — plan previo, sin implementación

Estado: **documento de preparación**. No se ha añadido un sistema multimedia
nuevo ni se ha modificado el almacenamiento de producción.

> Nota 0B-3/0B-5: el backend actual acepta `LIKES999_UPLOADS_DIR` para mover el
> directorio físico de media a `/data/uploads` en el VPS. Eso mejora la
> persistencia local, pero **no** sustituye el almacén de objetos de este plan:
> los clips siguen siendo archivos del backend y no hay URLs firmadas ni worker
> de transcodificación.

## Objetivo

Incorporar clips de la comunidad a GRIID 2.0 con un flujo que no dependa de
archivos servidos desde el contenedor de la aplicación y que no convierta el
VPS en un almacén de video sin control.

## Flujo necesario

1. **Subida**
   - El cliente pide una URL de subida al backend autenticado.
   - El backend emite una URL temporal firmada para un almacén de objetos.
   - El archivo se sube directamente al almacén; no pasa completo por el
     proceso de la API ni por el disco efímero del contenedor.
   - Límite inicial propuesto: 120 MB por clip y duración máxima de 2 minutos.

2. **Validación**
   - Validar tipo MIME y extensión en el backend, no solo en el navegador.
   - Validar la firma binaria del contenedor (MP4/WebM/Ogg) y la duración con
     `ffprobe`.
   - Rechazar archivos con códec no permitido, pistas múltiples inesperadas o
     metadatos que no correspondan al usuario.
   - Generar un registro `media_asset` con estado `pending`, propietario,
     checksum y tamaño.

3. **Almacenamiento persistente**
   - Almacén de objetos compatible con S3 (no el disco del VPS).
   - Bucket privado; el frontend recibe URLs firmadas de lectura de corta
     duración.
   - Retención y borrado ligados a la cuenta y a la política de privacidad.
   - Copia de los metadatos en la base de datos; el binario no se duplica en
     SQLite.

4. **Procesamiento**
   - Worker separado del proceso web para descargar el original, transcribir,
     generar póster y versiones H.264/AAC y WebM.
   - Estados: `pending → scanning → transcoding → ready | rejected`.
   - Escaneo antivirus antes de publicar.
   - El clip solo aparece en el feed cuando el estado es `ready`.

5. **Reproductor**
   - `<video controls playsinline preload="metadata">` con póster generado.
   - Fuente H.264/AAC para compatibilidad móvil; WebM opcional.
   - `poster` propio, sin autoplay con sonido.
   - Enlaces de descarga o compartición solo para clips publicados.
   - El feed debe usar la URL firmada temporal, no una ruta estática del VPS.

## Lo que no se debe hacer

- No servir videos desde `backend/app/static/uploads` en producción. Ese es el
  directorio físico de desarrollo; en el VPS la media debe vivir en
  `/data/uploads` (`LIKES999_UPLOADS_DIR`) y, para el plan de objetos, fuera del
  disco del contenedor.
- No usar el disco del contenedor como almacenamiento persistente.
- No aceptar el `Content-Type` del navegador como prueba de que el archivo es
  video.
- No procesar video dentro del worker HTTP de FastAPI.
- No publicar un clip antes de que el procesamiento termine.
- No inventar un visor o un reproductor que solo cambie estilos.

## Dependencias de infraestructura

- Proveedor de almacenamiento de objetos con URLs firmadas.
- Worker con `ffmpeg`/`ffprobe` y aislamiento de recursos.
- Política de cuotas por cuenta y por día.
- Reglas de retención y eliminación.
- Presupuesto de ancho de banda y CDN si el tráfico crece.

## Criterios para abrir la fase de implementación

1. Existe un proveedor de almacenamiento decidido y autorizado.
2. El worker puede procesar un clip de prueba sin bloquear la API.
3. La base de datos tiene el modelo `media_asset` y sus estados.
4. Un clip `pending` no es visible en el feed.
5. El reproductor móvil funciona con H.264/AAC y póster.
6. Hay pruebas de rechazo de archivo falso, exceso de tamaño y duración.
7. La política de borrado deja claro qué ocurre con el original y las
   transcodificaciones.
