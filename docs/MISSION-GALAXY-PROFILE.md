# MISION GALAXY — Perfil Intelligence & Auto-Region

Estado: implementado en la rama `feature/galaxy-profile-intelligence`.
Sin commit, sin push, sin despliegue. `main` no se ha tocado.

## 1. Concepto visual

LIKES999 GALAXY se presenta como una plataforma gaming premium, no como un
formulario. La direccion artistica es negro profundo y carbon de base, con
dorado metalico como unico acento y destellos Galaxy muy contenidos.

Decisiones de diseno y por que mejoran la experiencia:

- **Una sola pagina autocontenida** (`/consulta`): un estilo inline y un script
  inline. Carga en una sola peticion en movil, sin fuentes ni scripts externos.
  Esto ademas permite mantener la CSP en modo "denegar por defecto" con el
  script autorizado por nonce, en lugar de abrir `'unsafe-inline'`.
- **Tarjeta del jugador como centro de atencion**: portada con degradado sutil,
  avatar de 92 px con borde dorado, nombre grande, UID con boton Copiar y
  etiquetas de estado. La rejilla de estadisticas usa `auto-fit` y muestra
  "no disponible" cuando un dato falta, en vez de rellenarlo.
- **Galeria tipo coleccion digital**: cada objeto vive en su marco con
  proporcion estable (`aspect-ratio:1/1`), `object-fit:contain` (no recorta
  piezas), fondo oscuro con degradado, borde fino y acento de rareza solo si el
  catalogo la aporta. Los filtros por ranura permiten recorrer colecciones
  grandes.
- **Vista ampliada**: modal centrado, imagen grande, nombre, categoria,
  identificador, ranura y el estado real del objeto. Cierre con boton y con
  Escape; se cierra tambien al tocar el fondo.
- **Geometria por funcion**: tarjetas redondeadas (radio 15-22 px) para perfil y
  equipamiento; bloques ligeramente angulares (`panel sq`, radio 6 px) para
  secciones tecnicas como Like Boost y Fuente de datos.
- **Microinteracciones discretas**: elevacion de 1-2 px en hover, transicion de
  0.12 s, aparicion progresiva de imagenes, esqueleto de carga. Todo respeta
  `prefers-reduced-motion`.

Honestidad integrada en el diseno:

- La cabecera lleva una pastilla de disponibilidad que dice "datos de
  demostracion" mientras la fuente activa sea de ejemplo. No afirma estar
  operativo si no lo esta.
- La region se etiqueta segun la evidencia: `confirmada`, `declarada`,
  `ambigua` o `desconocida`. Nunca se muestra un codigo de region que el backend
  no haya confirmado.
- Los objetos se marcan como "Equipado" solo si la fuente devolvio datos reales;
  con datos de ejemplo se marcan "Catalogo" o "Estado desconocido".
- Si una imagen del CDN falla, se muestra "Imagen no disponible" en su lugar.

## 2. Que se ha comprobado

| Comprobacion | Resultado |
|---|---|
| La consulta publica no pide registro, token ni clave | OK (200 sin credenciales) |
| La region no se inventa | OK (`ambigua` -> `region: null`, candidatas listadas) |
| Region declarada no se presenta como confirmada | OK (`region_status: declarada`) |
| UID malformado se explica, no rompe | OK (200 con `status: error`) |
| Limite por IP | OK (429 con `Retry-After`) |
| Rutas privadas siguen protegidas | OK (401 sin clave) |
| `/admin` sigue protegido | OK (303/401) |
| Sin secretos en la respuesta publica | OK (barrido de cadenas) |
| CSP con nonce, sin `unsafe-inline` en scripts | OK |
| Nonce distinto por respuesta | OK |
| Datos de ejemplo marcados | OK (`is_real_data: false`, banner) |
| Suite completa de backend | OK (876 tests) |
| Bandit gate | OK (sin hallazgos medios/altos) |
| Smoke test de CI | OK (`SMOKE OK`) |

## 3. Contrato anadido (aditivo, no rompe nada)

`POST /api/public/profile` — sin autenticacion, solo lectura, limitado por IP.

Entrada: `{ "uid": "<digitos>", "region": "<opcional>" }`

Respuesta: `PublicProfileResponse`, que extiende `ProfileResponseOut` con:

- `region_status`: `confirmada` | `declarada` | `ambigua` | `desconocida`
- `region_note`: explicacion legible del origen de la region.

El endpoint privado `/api/profile` no cambia. El CSP pasa de una constante a
`_csp_header(nonce)` por respuesta, conservando `default-src 'none'`,
`frame-ancestors 'none'` y `form-action 'self'`.

## 4. Archivos

Modificados:
- `backend/app/main.py` — endpoint publico, shaper publico, CSP con nonce,
  alcance de modo prueba, ruta `/consulta`.
- `backend/app/schemas.py` — `PublicProfileResponse`.
- `backend/app/views.py` — enlaces de descubrimiento a `/consulta`.

Nuevos:
- `backend/app/galaxy_page.py` — pagina premium (CSS + HTML + script con nonce).
- `backend/tests/test_public_profile.py` — 39 pruebas.
- `docs/MISSION-GALAXY-PROFILE.md` — este informe.

## 5. Pruebas y evidencia

- `python -m pytest` -> **876 passed** (39 nuevas en `test_public_profile.py`).
- `python backend/scripts/bandit_gate.py` -> OK, sin hallazgos medios/altos.
- `bash backend/scripts/smoke.sh` -> SMOKE OK.
- Vista previa real servida en `127.0.0.1:12000`, consultada desde el navegador:
  la tarjeta, las 13 fichas, los filtros por ranura y el modal de detalle
  renderizaron correctamente; una imagen ausente del CDN mostro el fallback
  honesto.

## 6. Limitaciones de las vistas previas

- La fuente activa es `offline-sample`: los perfiles y el equipamiento mostrados
  son datos de EJEMPLO, no de jugadores reales. La pagina lo declara en pantalla.
- Algunos iconos del CDN publico devuelven 404; se ve el estado "Imagen no
  disponible". No se ha verificado la disponibilidad de cada icono.
- La deteccion automatica de region esta en modo catalogo offline: los UID de
  prueba caen en el cluster US (ambiguo), por eso el caso por defecto muestra
  "Region ambigua". Con una fuente de resolucion real devolveria un codigo
  unico y `confirmada`.
- No se ha probado en un dispositivo Android fisico en esta mision.

## 7. Como revisar desde Android

1. En el equipo, arrancar el servidor de prueba:
   `bash backend/scripts/run_test_server.sh` (activa `LIKES999_TEST_MODE`).
2. Desde el telefono en la misma Wi-Fi, abrir
   `http://<IP-del-equipo>:8000/consulta`.
   En modo prueba, `/consulta` y `/api/public/profile` son alcanzables desde la
   LAN; el panel y el resto de `/api` siguen limitados a loopback.
3. Introducir un UID de demostracion (por ejemplo `100000001`), pulsar
   "Consultar perfil" y comprobar: tarjeta, copia de UID, filtros por ranura y
   la vista ampliada de un objeto.

## 8. Restricciones respetadas

- Rama de trabajo: `feature/galaxy-profile-intelligence`.
- Sin commit, sin push, sin merge, sin despliegue.
- `main` sin modificar.
- `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` intactos.
- Sin contrasenas, tokens, claves ni secretos en el APK o en la pagina.
- El envio real de likes permanece deshabilitado; "Like Boost" se muestra como
  modulo en preparacion, sin boton operativo ni contadores.

## 9. Hash SHA-256 de los archivos finales

```
d6f2ae794844f51915ee17c9c895e5a9e4b986ab3b657ce8c3d3bb3c4e8ba1d2  backend/app/galaxy_page.py
b199f10c0840889741cb455aaea50f793124ea23372b7486ab71877a63f2446e  backend/app/main.py
20f2d880dce480d1498300a947341e1f8ee884e15733643361f05127d7d55c60  backend/app/schemas.py
ca7580fedcda2a37a5e93a0efcbbd2c71d60fed218ba333e08b346d209cb9fb2  backend/app/views.py
8d97aa23d663d4fb39618bc8ca9bd6095161b2ae9f9fd684745315c462404faf  backend/tests/test_public_profile.py
```

## 10. Recomendacion tecnica

Siguiente paso propuesto: configurar una fuente de resolucion de region real
(`LIKES999_PROFILE_RESOLVER` / `LIKES999_PROFILE_SOURCE=remote-http` con una
fuente autorizada) para que `region_status` pase de `ambigua` a `confirmada`, y
repetir esta matriz de pruebas. Mientras no exista esa fuente, el sistema
entrega la gestion honesta y no finge enviar ni confirmar likes.
