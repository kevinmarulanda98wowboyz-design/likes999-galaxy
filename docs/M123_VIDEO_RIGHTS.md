# M123 — Video propio de hasta 2 minutos, audio original y derechos de autor

## Qué se permite

- Videos propios de hasta **2 minutos**, ya editados, con su **audio o música
  incorporada**. Se aceptan MP4/MOV, WebM y OGV.
- La biblioteca musical de GRIID es **opcional**. No se obliga a usarla ni se
  elimina ni sustituye la pista original del usuario.
- El servidor mide la duración real con `ffprobe` cuando está disponible. Los
  MP4 grandes se recodifican a H.264 conservando la pista de audio original;
  WebM/OGV se guardan tal cual. La pista de audio nunca se sustituye por otra.
- No hay bloqueo automático por "contener música comercial". Tampoco se afirma
  que GRIID tenga licencia sobre la música que el usuario incorporó por su
  cuenta.

## Declaración obligatoria para video

`backend/app/video_rights.py::ensure_declared`. Un video sin declaración no se
publica: `422 derechos_no_declarados`. El texto y su versión
(`2026-12-01`) se guardan en `video_rights_declarations` junto al autor, el
contenido y la fecha. El texto/comprobación es:

> Declaro que tengo autorización para usar este video y el audio o la música que
> incorpora, y que GRIID puede alojarlo y mostrarlo en la plataforma…

En la interfaz, la casilla aparece en el compositor de video (`/crear/video`) y
en el estudio de historias cuando el archivo es video. Sin marcarla, el botón de
publicar queda deshabilitado y el backend lo rechaza igualmente.

## Reclamaciones

`POST /api/v2/copyright/claims` (público, con límite por IP):

```json
{
  "target_type": "post",
  "target_id": 123,
  "claimant_name": "…",
  "claimant_contact": "…",
  "reason": "…",
  "good_faith": true
}
```

Una reclamación entra como `recibida` y **no retira nada**. Se exige nombre,
contacto, motivo (≥ 20 caracteres) y buena fe.

## Moderación

`GET /api/v2/admin/copyright/claims` y
`POST /api/v2/admin/copyright/claims/{id}/resolve` (admin):

| Acción | Efecto |
| --- | --- |
| `desestimar` | cierra la reclamación; no toca el contenido |
| `silenciar` | `audio_muted = true`; el video sigue visible |
| `restringir` | `restricted = true`; sale del feed |
| `retirar` | `deleted_at`; retiro reversible y auditable |

Cada decisión escribe una fila en `moderation_actions`
(`copyright_<acción>`) con responsable, contenido y motivo. Nada se borra de la
base: el retiro es una marca.

## Política pública

`GET /api/v2/copyright/policy` y la página `/v2/derechos` explican el tope, que
la biblioteca es opcional, que no hay bloqueo automático y qué puede pasar con
el contenido denunciado.

## Límites configurables

```
LIKES999_MAX_CLIP_SECONDS=120
LIKES999_MAX_VIDEO_MB=120
```

Ambos se leen con un parser tolerante: un valor inválido usa el defecto y no
tumba el arranque.
