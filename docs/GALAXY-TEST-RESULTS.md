# Informe de la fase GALAXY — Resultados de pruebas

Fase: explorador de perfiles + catálogo de objetos. **Todo de solo lectura.**
El envío de likes sigue desactivado y no se tocó en esta fase.

Fecha de ejecución: 2026-10-27.

## 1. Resumen

| Suite | Pruebas | Fallos | Errores |
|---|---|---|---|
| Backend (`pytest`) | **328** | 0 | 0 |
| Android (`testDebugUnitTest`) | **62** | 0 | 0 |
| **Total** | **390** | **0** | **0** |

En esta fase se añadieron **74 pruebas de backend** y **27 de Android**.
La Fase 4 cerró con 232 y 35 respectivamente, así que ninguna prueba anterior se
rompió.

## 2. Backend

```bash
cd backend && python -m pytest
# 328 passed, 1 warning in 9.89s
```

El único aviso es `StarletteDeprecationWarning` sobre `httpx` en el cliente de
pruebas: es de una dependencia, no del proyecto.

### Suites nuevas

| Archivo | Qué verifica |
|---|---|
| `tests/test_player_profile.py` | Búsqueda tolerante a nombres de campo, inferencia de ranura, estados de campo, serialización |
| `tests/test_catalog.py` | Parseo, duplicados, entradas inválidas, búsqueda, filtros, paginación, fallback, hashing |
| `tests/test_profile_source.py` | Parser de perfil, fuente de ejemplo, fuente HTTP contra servidor real |
| `tests/test_galaxy_api.py` | API completa: autenticación, roles, ambigüedad, caché, enriquecimiento |

### Un fallo real encontrado y corregido

`test_equipped_items_are_slot_labelled` falló al principio. La causa era un
**supuesto mío equivocado en la prueba**, no en el código: esperaba que una
prenda se clasificara como `zapatos` sin catálogo. La ranura de una prenda se
deriva de los metadatos del catálogo, así que sin él la respuesta correcta es
`otro`. Se corrigió la prueba para reflejar el comportamiento honesto y se
añadieron dos pruebas que fijan la distinción (con catálogo → ranura real; sin
catálogo → `otro`).

También se encontraron y corrigieron dos fallos de importación en el código
nuevo (`from ..catalog` fuera del paquete; falta de `normalize_region` en
`main.py`). Ambos se detectaron ejecutando el código, no revisándolo.

### Segundo fallo real: la ruta del catálogo dependía del directorio de trabajo

Al probar la imagen Docker, el catálogo se servía bien dentro del contenedor,
pero al arrancar `uvicorn` desde la raíz del repositorio el catálogo volvía
**vacío** y `available: false`. La ruta configurada (`catalog/catalog.json`) es
relativa a `backend/`, así que dependía de desde dónde se lanzara el proceso.

Peor que el fallo era su síntoma: un catálogo vacío parece un problema de datos,
no de directorio, así que habría costado entenderlo en producción. `from_file`
ahora prueba la ruta tal cual y, si es relativa, también contra la raíz del
paquete. Dos pruebas nuevas fijan el comportamiento (una por cada caso).

### Smoke test ampliado

`backend/scripts/smoke.sh` cubre ahora los endpoints GALAXY: catálogo
disponible, búsqueda con resultados, objeto desconocido que **no** da `404` y
llega con `known: false`, `401` sin credenciales, perfil con región, ambigüedad
explícita sin región, campos no consultados sin valor, y una comprobación de que
el explorador **no crea solicitudes** (compara `total_requests` de `/api/metrics`
antes y después). 16 comprobaciones nuevas, todas en verde.

## 3. Android

```bash
cd android && ./gradlew :app:testDebugUnitTest
# BUILD SUCCESSFUL — 62 tests, 0 fallos
```

| Archivo | Pruebas | Qué verifica |
|---|---|---|
| `GalaxyProfileTest.kt` | 19 | `FieldDto` (un valor desconocido nunca se muestra), vista previa del conjunto, estados de respuesta |
| `GalaxyHttpTest.kt` | 8 | Peticiones reales contra `MockWebServer`: método, ruta, parámetros, cabecera `X-API-Key`, parseo |
| Suites de Fase 4 | 31 | Sin cambios |

Las pruebas HTTP corren contra un `MockWebServer` real, no contra un doble de
nuestra lógica: comprueban el método HTTP, la ruta, los parámetros de consulta y
que la clave viaja en `X-API-Key`.

`LikesRepositoryTest.FakeApi` necesitó los tres métodos nuevos del interface
(`profile`, `catalogSearch`, `catalogStats`); se implementaron para lanzar
`UnsupportedOperationException`, ya que esa suite no los usa.

## 4. Verificación en vivo (backend real, HTTP real)

El backend se arrancó de verdad con `uvicorn` en `127.0.0.1:18080` y se consultó
con `curl`. No son pruebas con cliente de pruebas: es el servidor sirviendo por
socket.

| Comprobación | Resultado |
|---|---|
| `GET /health` | `200` |
| `GET /api/catalog/stats` | `available: true`, **30.588** objetos, versión `2025-09-06`, hash `e3634963c124caa4…` |
| `POST /api/profile` (UID + `BR`) | `status: completa`, `is_real_data: false`, 13 piezas, **13 con imagen** |
| `POST /api/profile` (solo UID) | `status: no_consultado`, `region_ambiguous: true`, candidatas `[BR, LATAM, NA, SAC, US]` |
| `GET /api/catalog/search?q=Pug` | 7 resultados (Pug y sus skins) |
| `GET /api/catalog/items/999999999999` | `200`, `known: false`, `name: null`, `image_url: null` |
| `POST /api/profile` sin clave | `401` |

Nota de honestidad: el perfil devuelto es **de ejemplo** (`offline-sample`), y así
lo declara la respuesta. No hay ningún proveedor real configurado.

## 5. Verificación de iconos del CDN

Los iconos no se dan por buenos: se comprobó que las URLs resuelven.

**Peticiones puntuales** a 6 objetos del perfil de ejemplo:

| ID | HTTP | Bytes |
|---|---|---|
| 205000051 | 200 | 2.824 |
| 203000001 | 200 | 2.740 |
| 102000022 | 200 | 3.718 |
| 1300000126 | 200 | 2.744 |
| 901000011 | 200 | 2.518 |
| 907193902 | 200 | 2.494 |

**Cobertura sobre muestra aleatoria** (semilla 42, 60 objetos del catálogo):
**57 con icono (95 %)**, 3 sin icono (`801037859`, `902040026`, `710043096`).

Esta es la razón por la que `image_url` es nullable y la app muestra un marcador
"sin imagen" en lugar de sustituir el icono por otro: el CDN es de terceros y su
cobertura no es del 100 %.

## 6. Verificación en contenedor Docker

La imagen se construyó y se ejecutó de verdad (`docker build` + `docker run`),
no solo se revisó el `Dockerfile`. Se encontró que el `Dockerfile` **no copiaba
el catálogo**, así que la imagen arrancaba con `available: false`. Corregido con
un `COPY backend/catalog ./catalog`.

Verificación dentro del contenedor (puerto 18081, contenedor `healthy`):

| Comprobación | Resultado |
|---|---|
| `GET /health` | `200`, contenedor `Up (healthy)` |
| `GET /api/catalog/stats` | `available: true`, **30.588** objetos, `2025-09-06` |
| `POST /api/profile` (BR) | `completa`, `is_real_data: false`, 13 piezas, 13 con imagen |
| `ranks.matches.status` | `no_consultado` (no un cero) |
| `GET /api/catalog/search?q=AK` | 482 resultados |

## 7. Auditoría de secretos del APK (0.5.0)

Inspección del ZIP del APK desplegado (`app-debug.apk`, 19.448.263 bytes):

| Patrón buscado | Coincidencias |
|---|---|
| `GARENA` | 0 |
| `client_secret` | 0 |
| `BEGIN PRIVATE KEY` | 0 |
| `apiKey = "` / `secret = "` / token de 16+ caracteres | 0 (en el código fuente Android) |
| `k999_` | 0 |
| Endpoints de envío (`sendLike`, `/like/send`, …) | 0 |

Conclusión: **no hay ninguna credencial incrustada** y **no existe código de
envío de likes**. La clave la introduce el operador en tiempo de ejecución y se
guarda cifrada con `EncryptedSharedPreferences`.

## 8. Verificación del bloqueo de envío

El invariante central sigue intacto. Estado del registro de proveedores:

```
simulated    dispatch_allowed=True   real_side_effects=False
```

El adaptador `simulated` pasa la puerta porque **no produce ningún efecto real**.
La puerta es *fail-closed* para cualquier adaptador con efectos reales: exige
`authorized` **y** `authorization_reference`, y si falta cualquiera de los dos,
rechaza el envío aunque `LIKES999_DRY_RUN=false`.

Se añadió además una prueba (`test_catalog_endpoints_do_not_touch_like_requests`)
que cuenta las filas de `like_requests` antes y después de llamar a los endpoints
nuevos, y exige que no cambien. Los endpoints GALAXY no pueden crear solicitudes.

## 9. Lo que esta fase **no** demuestra

- **No** se ha consultado ningún perfil real. No hay fuente real configurada; el
  único perfil que se ve es de ejemplo y se etiqueta como tal.
- **No** se ha renderizado ningún personaje. Solo hay composición de iconos.
- **No** se ha instalado el APK en un dispositivo físico ni en un emulador: no
  hay `adb` ni emulador en este entorno (ver `docs/ANDROID-DEVICE-TESTING.md`).
- **No** se ha probado ningún UID de terceros: solo sintéticos.
- La cobertura de iconos del 95 % es una **medida sobre 60 objetos**, no una
  garantía sobre los 30.588.
