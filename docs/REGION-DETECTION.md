# Detección de región a partir de un UID

**Fecha:** 2026-10-27
**Estado:** implementado y probado (solo lectura, sin red por defecto).

Este documento explica qué puede y qué **no** puede hacer LIKES 999 cuando el
usuario introduce únicamente su UID, y por qué el resultado se presenta con
grados explícitos de certeza en lugar de una región "adivinada".

---

## 1. La pregunta y la trampa

El objetivo de Fase 2 es: *el usuario escribe solo su UID; el sistema identifica
su perfil y su región*. La segunda mitad es donde está la trampa.

Los servicios que consultan perfiles de Free Fire no devuelven un código de
región ISO por país. Como mucho, revelan contra qué **clúster de servidores**
responde el UID. Y varios códigos de región comparten el mismo clúster.

Según la documentación pública de terceros que citamos en
`backend/app/providers/region_map.py`:

| Clúster | Códigos de región que agrupa |
|---|---|
| `clientbp.ggblueshark.com` | SG, ID, ME, VN, TH, CIS, EU, TW, MY, PK, BD |
| `client.ind.freefiremobile.com` | IND |
| `client.us.freefiremobile.com` | **BR, US, NA, LATAM** |

Esa tabla es **de terceros, no verificada y no oficial**; el propio README de
origen dice que sus respuestas de ejemplo "no representan la estructura real".
La usamos solo para razonar sobre la ambigüedad, nunca para enviar nada.

> `SAC` no aparece en la fuente. Está en nuestra allowlist y lo agrupamos con el
> clúster US como **suposición etiquetada** (`INFERRED_REGIONS`), nunca como dato
> confirmado.

## 2. La consecuencia incómoda

Los códigos que LIKES 999 tiene permitido *enviar* por defecto son
`BR, SAC, US, NA` (ver `LIKES999_ALLOWED_REGIONS`). **Todos pertenecen al mismo
clúster `us`.**

Por tanto:

> Una sonda a partir del UID puede decirnos *"este perfil está en el clúster de
> las Américas"*, pero **nunca** puede decidir por sí sola si el código correcto
> es BR, US, NA o SAC. Sondear el UID no basta para elegir la región de envío.

Esto no es un fallo de implementación: es una propiedad del sistema real. Un
sistema que "detecta" BR automáticamente a partir de un UID está inventando el
dato.

## 3. Cómo lo resuelve LIKES 999

El resolutor (`backend/app/providers/profile.py`) devuelve un estado explícito,
nunca una suposición:

| Estado | Significado | `region` |
|---|---|---|
| `resuelta` | Perfil hallado y el clúster corresponde a **un solo** código. | El código. |
| `ambigua` | Perfil hallado, pero el clúster agrupa **varios** códigos. | `null` + lista `candidate_regions`. |
| `no_encontrado` | El UID no existe en lo que podemos consultar. | `null` |
| `uid_invalido` | El UID está mal formado; no se consultó nada. | `null` |
| `indeterminada` | No se pudo consultar (resolutor offline, error, etc.). | `null` |

El campo `likes` solo se marca como medido (`likes_verified = true`) cuando un
resolutor lo observó realmente. El catálogo offline lo hace porque es
determinista y sus datos son de prueba declarados.

## 4. Flujo de la aplicación

1. El usuario escribe el UID y pulsa **Detectar perfil y region**.
2. La app llama a `POST /api/resolve` (solo el UID; sin contraseña, sin
   credenciales del jugador).
3. La app muestra el nick, el estado, la región (o "desconocida") y el contador
   solo si fue medido.
4. Si el estado es `ambigua`, la app **no** rellena la región: muestra botones
   con las candidatas y pide al operador que elija una.
5. Solo entonces el operador puede enviar la solicitud, con la región elegida a
   conciencia.

La región nunca se sustituye por un valor por defecto. `null` se muestra como
"desconocida".

## 5. Resolutores disponibles

| Clave | Red | Detección de región | Uso |
|---|---|---|---|
| `offline-catalog` | No | Sí (con estados honestos) | Por defecto. Pruebas y desarrollo. |
| `remote-http` | Sí | Depende del servicio | Deshabilitado por defecto. |

Se selecciona con `LIKES999_PROFILE_RESOLVER`. Una clave desconocida **recae en
`offline-catalog`**, de modo que un error tipográfico no habilita la ruta de red
en silencio. El resolutor remoto no se activa salvo que se configure
explícitamente su URL y su clave; mientras falten, devuelve `indeterminada` sin
salir a la red.

## 6. Matriz de pruebas (Fase 3)

La matriz reproducible vive en `backend/scripts/resolve-matrix.py` y su salida
en `docs/evidence/resolve-matrix.md` / `.json`. Levanta el backend real y un
**servicio de perfil simulado local** (nunca un servicio real) y ejercita todos
los estados. Extracto (16 casos, 2026-10-27):

| Caso | Resolutor | HTTP | Estado | Región |
|---|---|---|---|---|
| perfil válido (un solo código) | offline-catalog | 200 | `resuelta` | IND |
| perfil ambiguo (clúster US) | offline-catalog | 200 | `ambigua` | `null` + 5 candidatas |
| UID inexistente | offline-catalog | 200 | `no_encontrado` | `null` |
| UID inválido | offline-catalog | 200 | `uid_invalido` | `null` |
| remoto: región única | remote-http | 200 | `resuelta` | IND |
| remoto: clúster ambiguo | remote-http | 200 | `ambigua` | `null` |
| remoto: clúster desconocido | remote-http | 200 | `indeterminada` | `null` |
| remoto: 404 del servicio | remote-http | 200 | `no_encontrado` | `null` |
| remoto: 500 del servicio | remote-http | 200 | `indeterminada` | `null` |
| remoto: JSON inválido | remote-http | 200 | `indeterminada` | `null` |
| remoto: timeout (servicio lento) | remote-http | 200 | `indeterminada` | `null` |
| remoto: servicio no disponible | remote-http | 200 | `indeterminada` | `null` |
| remoto: sin credencial | remote-http | 200 | `indeterminada` | `null` |
| remoto: sin credencial (red) | remote-http | — | `sin_llamada_de_red` | — |
| resolutor mal configurado | offline-catalog (fallback) | 200 | `resuelta` | IND |

Notas de honestidad que la matriz deja fijadas:

- **`region = null` es el resultado correcto**, no un fallo, cuando el clúster
  agrupa varios códigos.
- **`ambigua` siempre trae candidatas.** Si no hay candidatas, el estado es
  `indeterminada`, porque "ambigua" sin candidatas afirmaría saber más de lo que
  se sabe. Hay una prueba de regresión que lo fija.
- **"Sin credencial" no toca la red:** la fila de comprobación confirma que el
  contador de peticiones del servicio simulado no cambió.
- **Una clave de resolutor desconocida recae en `offline-catalog`**, de modo que
  una errata de configuración nunca habilita la ruta de red.

La región elegida por el operador no la produce el resolutor: cuando el estado
es `ambigua`, la región la aporta una persona y se registra como tal. La matriz
incluye esa fila como `no_aplica` para que no se confunda con una detección.

## 7. Qué haría falta para una detección regional fiable

- Una fuente autorizada que devuelva el código de región exacto (no el clúster).
- O bien que el usuario confirme la región una vez, y recordarla.
- O bien un resolutor remoto cuyo contrato garantice la región y cuya licencia
  permita el uso.

Hasta entonces, LIKES 999 reporta ambigüedad en lugar de fabricar certeza.
