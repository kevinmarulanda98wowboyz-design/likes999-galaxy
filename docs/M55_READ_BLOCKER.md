# M55 — Bloqueo de lectura real: requisitos exactos

**Pregunta:** ¿qué falta exactamente para que LIKES999 pase de lecturas
sintéticas a una lectura real y autorizada del contador de likes de un UID?

Este documento responde con el estado del código, no con opiniones.

## 1. Qué espera el adaptador de lectura (`HttpProfileSource`)

`backend/app/profile_source.py` implementa **una única** operación: una `GET`
solo-lectura, que **nunca** puede cambiar estado ni apuntando a un host erróneo.

| Aspecto | Valor real en el código |
|---|---|
| Método | `GET` (nunca POST/PUT) |
| Ruta | `{base_url}/info` |
| Parámetros | `uid=<UID>`, `region=<br\|sac\|us\|na>` (en minúsculas) |
| Cabecera de auth | `x-api-key: <clave>` |
| Formato de respuesta | JSON con `basicInfo` |
| Campos leídos | `basicInfo.accountId`/`uid`, `nickname`, `region`, `liked` (contador) |
| Contador de likes | `basicInfo.liked` → mapeado a `Reading.likes` |
| Timeout | `LIKES999_PROFILE_API_TIMEOUT` (por defecto 10 s) |
| Caché | TTL `LIKES999_PROFILE_CACHE_TTL` (por defecto 300 s) |

**Contrato mínimo exigible a una fuente real:**

```json
{ "basicInfo": { "accountId": "23511", "nickname": "…", "region": "BR", "liked": 23791 } }
```

Nota crítica: `accountId` debe **coincidir** con el UID consultado. Si no coincide,
el parser marca identidad ambigua y la lectura no es utilizable (degradación a
`INCONCLUSO`). Una fuente que devuelva el contador de *otro* UID es peor que no
tener fuente.

## 2. Qué configuración falta

| Variable | Estado actual | Necesaria |
|---|---|---|
| `LIKES999_PROFILE_API_BASE_URL` | `''` (vacía) | URL del servicio de perfil autorizado |
| `LIKES999_PROFILE_API_KEY` | `''` (vacía) | Clave de la fuente (solo backend) |
| `LIKES999_PROFILE_SOURCE` | `offline-sample` | Fuente real cuando exista |

Sin las dos primeras, `HttpProfileSource.configured` es `False` y toda lectura
real responde `FUENTE_NO_CONFIGURADA`. Ese es el bloqueo exacto.

## 3. Requisitos de autorización (no técnicos)

Según `docs/PROVIDER-AUTHORIZATION.md` (consultado 2026-10-27):

* No existe portal de desarrolladores de Garena (`developer(s).garena.com` →
  DNS NXDOMAIN). No hay API pública de Free Fire para leer ni escribir likes.
* Los ToS de Garena prohíben el uso comercial/beneficio de terceros (h) y superar
  medidas de autenticación (j), salvo **consentimiento previo por escrito**.
* Por tanto, una fuente de lectura legítima exige **autorización por escrito** de
  Garena (o un contrato con un revendedor que la tenga y la ceda).

## 4. Lista exacta de requisitos faltantes para desbloquear la lectura

1. **Un endpoint de perfil autorizado** que devuelva `basicInfo.liked` para el UID
   consultado (contrato del §1).
2. **Una credencial legítima** (`x-api-key`) emitida para LIKES999.
3. **Autorización por escrito** documentada (`authorization_reference`).
4. **Confirmación de frescura**: que el valor no sea de caché (segunda lectura con
   ventana temporal para comprobar persistencia).
5. **Códigos de región** aceptados por ese proveedor (`BR/SAC/US/NA` o los suyos).

## 5. Opción alternativa viable (sin proveedor externo)

Si no hay proveedor autorizado, la única fuente real y legítima es **el propio
jugador**, con su consentimiento, leyendo su perfil desde su propio cliente y
transcribiendo el valor. En ese caso:

* La lectura es **observación del usuario** (`observacion_usuario`), no
  `lectura_independiente` del backend.
* El motor la acepta pero **no** la eleva a `CAMBIO_OBSERVADO` sin fuente real.

## 6. Qué NO vale como fuente (y por qué)

| Candidato | Por qué no |
|---|---|
| Landing page de un revendedor | No es un contrato de API; un 200 no es una función |
| Ejemplo de JSON en un README | Es documentación, no un servicio en marcha |
| Un mock o respuesta sintética | No lee el contador real |
| Una API que devuelve el contador de otro UID | Rompe la identidad → `INCONCLUSO` |
| Extraer sesiones/cookies de Discord o Garena | Prohibido: es elusión de autenticación |
