# Evidencia local de AdSense (2026-12-01)

Capturas tomadas contra un backend local con IDs de prueba, no con IDs de
producción. Sirven para comprobar composición, etiqueta y ausencia de
desbordamiento; no demuestran que AdSense haya llenado un anuncio.

## Alcance exacto

El loader y los hosts publicitarios de la CSP solo se emiten en:

- `/galaxy`
- `POST /galaxy/solicitud` (página de resultado)
- `/consulta`
- `/comunidad`
- `/directorio`

`/v2`, `/explorar`, `/perfiles`, `/soporte`, `/buscar`, `/herramientas` y
`/u/*` no cargan el loader ni reciben hosts de AdSense. El shell React `/v2`
conserva su `V2_CSP` original.

## Matriz HTTP

Servidor `127.0.0.1:8014`, con los cinco IDs de prueba activos:

| Ruta | HTTP | Slot propio | Loader | CSP con AdSense |
| --- | --- | --- | --- | --- |
| `/galaxy` | 200 | `1234567890` | 1 | sí |
| `/consulta` | 200 | `2234567890` | 1 | sí |
| `/comunidad` | 200 | `3234567890` | 1 | sí |
| `/directorio` | 200 | `4234567890` | 1 | sí |
| `POST /galaxy/solicitud` | 200 | `5234567890` | 1 | sí |

Rutas excluidas comprobadas con HTTP 200 y **0** loaders, **0** slots y CSP sin
hosts de AdSense: `/explorar`, `/perfiles`, `/soporte`, `/buscar`,
`/herramientas` y `/v2`.

## Revisión visual nueva

Chromium headless del sistema, viewports 390×844 y 1280×900. La página de
resultado se sirvió desde el HTML generado por el POST local para poder
capturarla.

- `galaxy-390.png` / `galaxy-1280.png`
- `consulta-390.png` / `consulta-1280.png`
- `comunidad-390.png` / `comunidad-1280.png`
- `directorio-390.png` / `directorio-1280.png`
- `galaxy-result-390.png` / `galaxy-result-1280.png`

Observación honesta: con IDs de prueba Google no llena las unidades. La unidad
superior de `/galaxy` se ve como `PUBLICIDAD` sin creatividad; las unidades de
pie que Google marca como `unfilled` quedan ocultas por la regla
`.adsense-slot:has(ins[data-ad-status="unfilled"])`, de modo que no dejan un
hueco vacío. No se ha validado llenado publicitario real, aprobación de cuenta
ni ingresos.
