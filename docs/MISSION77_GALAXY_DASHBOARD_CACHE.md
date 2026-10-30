# MISION 77 — Panel Centro Galaxy y política de caché

Estado: rama `m77-galaxy-dashboard-cache` (PR sobre `main`).

## Diagnóstico: el diseño nuevo sí estaba desplegado

Antes de tocar nada se comprobó contra producción. La evidencia descartó las dos
hipótesis del reporte:

* **No hay plantilla vieja compitiendo.** `/galaxy` se sirve desde un único
  módulo (`app/galaxy_web.py`) y no existe ningún `.html` estático en el
  repositorio. `main` contiene la mision M76 completa (`ads.py`, `resultcard`,
  el enlace a Planes).
* **El deploy llegó.** El HTML en vivo (`likes999-galaxy.onrender.com/galaxy`)
  fue **idéntico byte a byte** al que produce el código en `main` tras
  normalizar el nonce. La CSP en vivo ya era la nueva. `cf-cache-status:
  DYNAMIC` (Cloudflare no cacheaba).

Lo que faltaba era otra cosa, y eran **dos** cosas:

1. **Ninguna cabecera `Cache-Control`.** Sin ella, un navegador cachea el HTML
   de forma heurística y sigue mostrando la copia vieja tras un deploy. El
   operador limpió la caché y aun así podía persistir en otros clientes.
2. **El cambio visual de M76 era demasiado sutil.** Acentuó colores y añadió
   cristal, pero mantuvo *la misma estructura* (hero, buscador, paneles). Frente
   al boceto —un panel "Tu centro Galaxy" con cifras— se percibe como "el diseño
   viejo" aunque los tokens hayan cambiado.

## Cambios

### `Cache-Control: no-store` en HTML
`app/main.py::_security_headers` marca todo `text/html` como `no-store`. Cada
respuesta lleva un **nonce CSP propio**: una página cacheada sirve un nonce que
ya no coincide con el header y su script inline deja de ejecutarse. La regla se
limita a HTML — la API JSON no la hereda — y se añade con `setdefault` para no
pisar una cabecera que un handler fije a propósito.

### Panel "Tu centro Galaxy"
`app/galaxy_web.py::_galaxy_center` reproduce la estructura del boceto:

* cabecera con avatar y subtítulo;
* tira de tres celdas: **Fuente** (Real/Demo), **Envio real**
  (Activo/Deshabilitado) y **Cooldown** (24 h);
* rejilla de accesos directos a `/consulta`, `/galaxy#enviar`, `/vendedores` y
  `/planes`.

**Los números son hechos que el backend conoce.** El mock presume "5.830
usuarios" y "49.921 likes hoy"; este despliegue no tiene fuente para esas cifras,
así que no se muestran. Inventarlas sería presentar actividad fabricada como
real, justo lo que este proyecto rechaza. Hay una prueba que falla si vuelven a
aparecer.

## Verificación

* `pytest`: **2145 pasan** (2137 previas + 8 nuevas de
  `tests/test_m77_galaxy_center_cache.py`).
* `python backend/scripts/bandit_gate.py`: **exit 0**.
* Pruebas nuevas: el panel existe y usa el gate real; ninguna cifra agregada
  fabricada; todas las rutas HTML son `no-store`; la API JSON no lo hereda.
