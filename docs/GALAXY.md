# GALAXY — Explorador de perfiles y catálogo de objetos

Fase de evolución de LIKES 999 hacia una aplicación profesional de **consulta de
perfiles de Free Fire por UID**. Todo lo que describe este documento es de solo
lectura.

## Qué añade esta fase

| Área | Antes (Fase 4) | Ahora (GALAXY) |
|---|---|---|
| Perfil | Solo resolución de región (`/api/resolve`) | Perfil normalizado completo (`/api/profile`) |
| Objetos | Ninguno | Catálogo de 30.588 objetos con búsqueda e iconos |
| Vista previa | Ninguna | Composición de iconos por ranura, con aviso explícito |
| App Android | Una pantalla (solicitudes) | Dos destinos: **Perfil** y **Solicitudes** |
| Caché | Ninguna | Caché TTL acotada que reporta su edad |

## Invariante que se mantiene intacto

El envío de likes sigue **desactivado**. Esta fase no lo toca:

* No se añadió ningún proveedor nuevo.
* `dispatch_allowed()` sigue siendo *fail-closed*.
* Los endpoints nuevos son de lectura y no crean filas en `like_requests`
  (hay una prueba que lo verifica: `test_catalog_endpoints_do_not_touch_like_requests`).

## Modelo de perfil: estados por campo

El problema central de mostrar un perfil es la **ausencia de datos**. Un `0` o un
campo vacío se leen como un valor real, y eso engaña. Por eso cada campo lleva su
propio estado:

| Estado | Significado | Cómo lo pinta la app |
|---|---|---|
| `disponible` | El valor llegó y es utilizable | El valor, en texto claro |
| `ausente` | El campo existe pero vino vacío | "sin dato" + etiqueta `sin dato` |
| `privado` | El jugador lo ocultó | "sin dato" + etiqueta `privado` |
| `no_consultado` | Nadie preguntó por él | "sin dato" + etiqueta `no consultado` |
| `desactualizado` | Hay un valor viejo, no vigente | "sin dato" + etiqueta `desactualizado` |

Solo `disponible` produce un valor visible. La distinción importa: `matches`,
`wins` y `kills` (estadísticas de partida) llegan como `no_consultado` porque el
endpoint de perfil no las devuelve. La app **no** las muestra como ceros, y el
texto de la pestaña explica por qué.

## Fuentes de perfil

### `offline-sample` (por defecto)

Genera un perfil de ejemplo determinista a partir del UID. Existe para que el
sistema completo se pueda probar sin depender de un tercero.

**Nunca se presenta como un perfil real.** La respuesta lleva
`is_real_data: false`, la app muestra un aviso ámbar, y el apodo es
`Muestra-XXXX` para que sea imposible confundirlo.

### `remote-http`

Lee un servicio HTTP documentado. Está **deshabilitado** hasta que se configure:

* `LIKES999_PROFILE_SOURCE=remote-http`
* `LIKES999_PROFILE_API_BASE_URL`
* `LIKES999_PROFILE_API_KEY`

Si falta la URL o la clave, la fuente responde `no_consultado` y **no hace la
petición**. La clave vive en el backend; el APK no la contiene.

El parser (`parse_documented_profile`) tolera las variantes de nombres que usan
los servicios públicos (`basicInfo` / `basic_info` / `BASICINFO`), convierte los
timestamps epoch a ISO-8601 y **no inventa** ningún campo que no venga en el
payload. Una sección ausente queda `no_consultado`, no vacía.

### Regla de solo lectura

`HttpProfileSource` emite únicamente `GET`. Hay una prueba
(`test_only_get_is_used`) que falla si alguna vez se introduce otro verbo.

## Catálogo de objetos

### Procedencia

`backend/catalog/catalog.json` se genera con `backend/scripts/import-catalog.py`
a partir de **jinix6/ItemID** (dataset público de IDs de objetos).

| Campo | Valor |
|---|---|
| Versión | `2025-09-06` |
| Objetos | 30.588 |
| SHA-256 | `e3634963c124caa4f8c21c95c71819dca19524ff2b8b0378e01439260e51dd84` |
| Fuente | `jinix6/ItemID@HEAD-2025-09-06` |

El importador reporta y descarta entradas inválidas y duplicadas en lugar de
fallar en silencio; los problemas quedan en `problems[]` de `/api/catalog/stats`.

### Ranuras

La ranura se **deriva de metadatos** del catálogo (tipo de colección, tipo de
objeto, y pistas del nombre del icono), nunca de una tabla escrita a mano. Un
objeto que no se puede clasificar queda en `otro`, que es la respuesta honesta.

Reparto real (16 ranuras): `otro` 10.928, `conjunto` 4.408, `arma` 2.898, `torso`
2.147, `piernas` 1.684, `zapatos` 1.584, `cabeza` 1.493, `avatar` 1.132, `banner`
956, `accesorio` 911, `mochila` 721, `emote` 412, `rostro` 397, `tabla` 335,
`mascota` 334, `paracaidas` 248.

### Iconos

Los iconos se sirven desde un CDN público de terceros
(`AfnanTawsif/ff-catalog` vía jsDelivr), con la plantilla:

```
https://cdn.jsdelivr.net/gh/AfnanTawsif/ff-catalog@main/Item-icons/{id}.webp
```

**Cobertura medida**, no supuesta: sobre una muestra aleatoria de 60 objetos del
catálogo, **57 devolvieron HTTP 200 con imagen real (95 %)**. Los 3 restantes
devolvieron error.

Por eso `image_url` es **nullable**: cuando el catálogo no conoce el id, o
cuando el CDN no tiene el icono, la app muestra un marcador "sin imagen". Nunca
sustituye el icono por el de otro objeto ni por un recurso genérico, porque eso
haría creer al usuario que el jugador lleva equipado algo que no lleva.

### Fallback del catálogo

Si `catalog.json` falta o está corrupto, el backend **no falla**: carga un
catálogo vacío, marca `available: false` y explica el motivo en `problems[]`.
La app sigue funcionando y lo dice en pantalla.

## Vista previa del conjunto

`OutfitPreview` tiene tres modos y siempre declara cuál es:

| Modo | Cuándo | Aviso mostrado |
|---|---|---|
| `RENDER` | Un servicio **verificado** devolvió una imagen del conjunto | "Imagen renderizada por un servicio externo..." |
| `ICON_COMPOSITION` | Hay iconos de catálogo | "Composicion de iconos... **NO es un render oficial**" |
| `NONE` | No hay ninguna imagen | "No hay imagenes disponibles..." |

Puntos deliberados:

1. **La app nunca construye una URL de render.** Solo un servicio verificado
   puede aportar una, y hoy no hay ninguno. Por eso el modo por defecto es la
   composición.
2. **El aviso no es opcional.** Presentar la composición como un render oficial
   sería la forma más fácil de engañar a alguien con esta pantalla, así que el
   texto va siempre.
3. Las piezas sin imagen se excluyen de la composición (un hueco vacío parecería
   equipamiento) pero **siguen listadas** debajo, para que no desaparezca nada
   de lo que el perfil sí trae.

## Caché

`ProfileCache` es acotada (512 entradas) y con TTL (300 s por defecto). Solo
guarda consultas **exitosas**: un error transitorio no queda fijado durante toda
la ventana.

La respuesta siempre dice de dónde salió el dato:

```json
"cache": {"hit": true, "age_seconds": 42.1, "ttl_seconds": 300, "remaining_seconds": 257.9}
```

Así la app puede decir "servido desde caché (42 s)" en lugar de insinuar que
acaba de consultar. `POST /api/galaxy/cache/reset` (rol `operator`) la vacía.

## Endpoints nuevos

Todos requieren rol `viewer` salvo donde se indica.

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/api/profile` | Perfil normalizado por UID y región |
| `GET` | `/api/catalog/search` | Búsqueda paginada (q, slot, category, rarity) |
| `GET` | `/api/catalog/items/{id}` | Un objeto; desconocido → `known: false` |
| `GET` | `/api/catalog/stats` | Procedencia, conteos y hash |
| `POST` | `/api/galaxy/cache/reset` | Vacía la caché (rol `operator`) |

### Por qué un item desconocido no da 404

Un `404` obligaría a cada cliente a tratar ese caso aparte. Un cuerpo con
`known: false` ya lleva la información que la interfaz necesita (mostrar el
marcador y el id), así que la respuesta es `200` con `known: false`.

### Ambigüedad de región

`POST /api/profile` sin región intenta resolverla. Si el clúster agrupa varias
(BR, LATAM, NA, SAC, US comparten uno), la respuesta es:

```json
{"status": "no_consultado", "region": null, "region_ambiguous": true,
 "candidate_regions": ["BR","LATAM","NA","SAC","US"]}
```

La app muestra botones para que el operador elija. **Nunca se rellena una región
por defecto** — misma regla que en la Fase 2, y sigue siendo deliberada.

La ambigüedad viaja en campos estructurados (`region_ambiguous`,
`candidate_regions`), no en prosa. Parsear un mensaje de texto para decidir algo
sería frágil y ya se corrigió una vez durante esta fase.

## App Android

* `GalaxyScreen` — cabecera, tarjeta de acceso y búsqueda, y cinco pestañas
  (Resumen, Estadísticas, Equipamiento, Clan y mascota, Objetos).
* `MainActivity` — dos destinos: **Perfil** (GALAXY) y **Solicitudes** (la
  pantalla de la Fase 4). La separación refleja la del backend y evita que la
  pantalla de exploración parezca capaz de enviar algo.
* `GalaxyColors` — paleta oscura morado/azul. Los colores de texto se eligieron
  para superar contraste AA (≥ 4.5:1) sobre sus fondos, de modo que la
  accesibilidad se cumple por paleta y no por retoques por pantalla.
* La clave de API se pide en tiempo de ejecución y se guarda cifrada. **No hay
  ningún secreto en el APK** (verificado por auditoría; ver `TEST-RESULTS.md`).

## Pruebas

| Suite | Pruebas |
|---|---|
| Backend | 326 (72 nuevas en esta fase) |
| Android | 62 (27 nuevas en esta fase) |

Las pruebas nuevas cubren: tolerancia de nombres de campo, inferencia de ranura,
catálogo (parseo, duplicados, búsqueda, paginación, fallback), parser de perfil,
fuente HTTP contra servidor real, y la API completa con autenticación y roles.

## Limitaciones conocidas

Ver `LIMITATIONS.md`. Las principales de esta fase:

1. **No hay proveedor de perfiles reales configurado.** Todo perfil que se ve hoy
   es de ejemplo y así se etiqueta.
2. **El render del personaje no existe.** Solo hay composición de iconos.
3. **La cobertura de iconos es del 95 %**, medida sobre una muestra de 60; no es
   una cifra garantizada para todo el catálogo.
4. **Las estadísticas de partida** (partidas, victorias, eliminaciones) necesitan
   una fuente que no está integrada.
