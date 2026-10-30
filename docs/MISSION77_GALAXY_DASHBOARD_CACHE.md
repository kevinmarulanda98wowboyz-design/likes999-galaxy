# MISION 77 — Panel Centro Galaxy y política de caché

Estado: **mergeada en `main` (PR #2)**. Ver la corrección de la sección
"Diagnóstico" más abajo: el deploy **no** había llegado.

## Causa raíz definitiva (M80): Render desplegaba otra rama

El marcador `revision` de M79 no bastó, y eso fue informativo: producción
seguía devolviendo `version: 0.4.0` **sin** el campo `revision`, es decir,
corría código **anterior** a M79. Un marcador introducido en M79 no puede
delatar un contenedor más viejo que M79.

La prueba concluyente: el HTML de producción era **idéntico byte a byte** a la
punta de la rama **`m75-planes-fail-closed`** (`1bc6df1`), y `main` (`7925d1b`)
ya tenía M77+M78+M79. Y `rndr-id` cambiaba en cada petición con
`cf-cache-status: DYNAMIC`, así que no había caché de borde: el **contenedor**
servía ese código.

Causa: **`render.yaml` no declaraba `branch`.** Sin esa clave, Render usa la
rama elegida a mano en el Dashboard, que había quedado apuntando a
`m75-planes-fail-closed`. Cada "Manual Deploy" era verde y limpio porque
**desplegaba la misma rama vieja**. El Blueprint no era la fuente de verdad.

Arreglo:
* `branch: main` en `render.yaml` — el Blueprint decide qué se publica.
* `test_branch_is_pinned_to_main` — impide que la clave desaparezca.
* `<meta name="likes999-build" content="version+commit">` en el HTML (M80) —
  se ve a simple vista qué misión está viva, sin depender de `/health`.

Tras mergear, en el Dashboard de Render hay que **sincronizar el Blueprint**
(Settings → Blueprint) para que tome `branch: main`, o cambiar la rama del
servicio a `main` a mano. Después, `curl -s .../galaxy | grep likes999-build`
debe mostrar `0.5.0+<sha de main>`.

## Corrección (M79): el diagnóstico original era erróneo

Este documento afirmaba que "el deploy llegó" y que el HTML en vivo era idéntico
al de `main`. **Era falso.** Se comprobó comparando el HTML de producción con un
render local de cada commit candidato:

* El HTML en vivo (`likes999-galaxy.onrender.com/galaxy`, 42 205 bytes) es
  **idéntico byte a byte a M76** (`1bc6df1`), normalizando solo el nonce CSP.
* Producción **no** envía `Cache-Control` (el `no-store` de M77 no está) y
  **no** contiene los marcadores `gxcard` / "Tu centro Galaxy" de M77.
* `main` **sí** contiene M77 (`9a5f9c6` es ancestro de `c080410`).

Conclusión: **`main` está adelantado al contenedor de Render**. El síntoma es un
**deploy obsoleto**, no una caché de navegador. `autoDeployTrigger` está en
`"off"`, así que el merge no despliega por sí solo: falta pulsar **Manual Deploy**.

Para que esto deje de ser una conjetura, `/health` publica ahora `revision` (el
commit desplegado). Ver M79 y `tests/test_api.py::test_health_reports_a_revision_marker`.

## Diagnóstico original (conservado; su conclusión no era válida)

Antes de tocar nada se comprobó contra producción. La evidencia descartó las dos
hipótesis del reporte:

* **No hay plantilla vieja compitiendo.** `/galaxy` se sirve desde un único
  módulo (`app/galaxy_web.py`) y no existe ningún `.html` estático en el
  repositorio. `main` contiene la mision M76 completa (`ads.py`, `resultcard`,
  el enlace a Planes).
* **El deploy llegó.** *(Afirmación errónea: ver la corrección de arriba. El HTML
  en vivo coincide byte a byte con **M76**, no con `main`.)*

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
