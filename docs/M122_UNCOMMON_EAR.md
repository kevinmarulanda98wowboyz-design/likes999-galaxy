# M122 — Biblioteca musical Uncommon Ear (opcional)

La biblioteca musical es un **extra**. Un video propio se publica con su audio
original aunque no haya ninguna biblioteca configurada.

## Cliente

`backend/app/music/uncommon_ear.py` — cliente de solo lectura.

- `Authorization: Bearer <UNCOMMON_EAR_API_KEY>`. La clave **nunca** viaja en la
  URL, en la respuesta ni en el frontend.
- Sin clave: `configured()` es falso y toda llamada lanza
  `MusicNotConfigured` → la API responde `musica_no_configurada` (503).
- Caché TTL en memoria (solo éxitos) y sin descarga de audio: se usan las URLs
  del proveedor.
- Errores traducidos: `MusicUnauthorized` (401), `MusicRateLimited` (429 con
  `Retry-After`), `MusicNotFound` (404), `MusicUnavailable` (red/JSON roto).

## Política de licencias

`backend/app/music/licenses.py`. **Nada es publicable por defecto.**

Se exige: licencia en la lista permitida, estado `verified`, uso comercial y
sin *share-alike*. Datos ausentes o contradictorios ⇒ excluido. Si la licencia
exige crédito y el proveedor no entrega `credit_line`, también se excluye: no se
inventa una atribución.

Las pistas descartadas no se muestran; el recuento viaja en `filtered_out` para
que la interfaz pueda decirlo sin fingir que la búsqueda vino vacía.

## Endpoints (`/api/v2/music`, sesión requerida)

| Ruta | Qué hace |
| --- | --- |
| `GET /status` | proveedor activo, política y límites. Nunca la clave. |
| `GET /search?q=&genre=&mood=&cursor=` | búsqueda filtrada por licencia |
| `GET /filters` | facetas reales del proveedor (o `source: "hints"`) |
| `GET /tracks/{id}` | detalle |
| `GET /tracks/{id}/similar` | similares, mismo filtro |

Límite por usuario: 20 peticiones/minuto y 300/día.

## Frontend

- `MusicSheet` muestra el proveedor real, la categoría de GRIID, la licencia de
  cada pista y la línea de crédito exacta cuando es obligatoria.
- `musicPolicy.ts` decide la etiqueta; no promete permisos que el backend no
  confirmó.
- El bundle se comprueba en `scripts/test-music-policy.mjs`: falla si aparece
  una clave `ue_…` o el nombre de la variable en el JavaScript servido.

## Variables

```
UNCOMMON_EAR_API_KEY=
LIKES999_UNCOMMON_EAR_API_BASE=https://api.uncommonear.com
```
