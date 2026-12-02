# Evidencia local de AdSense (2026-12-01)

Capturas tomadas contra un backend local con IDs de prueba, no con IDs de
producción. Sirven para comprobar composición, etiqueta y ausencia de
desbordamiento; no demuestran que AdSense haya llenado un anuncio.

## Matriz HTTP

Servidor `127.0.0.1:8012`, con los cinco IDs de prueba activos:

| Ruta | HTTP | Slot propio | Loader |
| --- | --- | --- | --- |
| `/galaxy` | 200 | `1234567890` | 1 |
| `/consulta` | 200 | `2234567890` | 1 |
| `/comunidad` | 200 | `3234567890` | 1 |
| `/directorio` | 200 | `4234567890` | 1 |
| `POST /galaxy/solicitud` | 200 | `5234567890` | 1 |

Servidor `127.0.0.1:8013`, sin IDs:

- Ninguna de las cinco rutas emitió `<aside class="adslot adsense-slot">` ni
  `data-ad-slot`; no queda marco vacío.
- `/admin/login`, `/cuenta`, `/cuenta/entrar`, `/planes`, `/portal`,
  `/privacidad` y `/docs` respondieron 200 con **0** loaders.

## CSP reproducida

Antes del arreglo, Chromium bloqueó:

```text
https://ep1.adtrafficquality.google/getconfig/sodar
```

Después del arreglo, la cabecera incluye `ep1`/`ep2.adtrafficquality.google`,
`www.google.com` y `www.gstatic.com`. No quedan violaciones CSP de AdSense en
la consola de las cinco páginas.

## Consola JavaScript

Comprobación con Chromium 156 vía CDP, viewport 390×844 y 1280×900:

- Sin excepciones de código propio de GRIID.
- Sin desbordamiento horizontal: `documentElement.scrollWidth == innerWidth`.
- En `/galaxy` y `/consulta` aparece una excepción **dentro de**
  `pagead2.googlesyndication.com/pagead/js/adsbygoogle.js` con los IDs de
  prueba y `127.0.0.1`. No se reprodujo en `/comunidad` ni `/directorio`.
  Es del loader de Google bajo un entorno no autorizado, no del bundle de
  GRIID; no se puede validar el llenado real sin cuenta/dominio aprobados.

## Capturas

- `galaxy-390.png`
- `galaxy-1280.png`
- `consulta-390.png`
- `comunidad-390.png`
- `directorio-390.png`
- `galaxy-result-390.png`

La banda superior de `/galaxy` aparece como `PUBLICIDAD` sin creatividad porque
el ID es de prueba y Google no llenó la unidad. Con IDs reales AdSense rellena
o el contenedor permanece compacto; no se inventó ningún ID.
