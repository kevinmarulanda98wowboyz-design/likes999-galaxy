# MISION 76 — Integracion visual y anuncios fail-closed

Estado: **mergeada en `main`** (PR #1, rama `m75-planes-fail-closed`).

Esta mision cierra cuatro de las cinco tareas de M75/M76 que quedaban abiertas,
sin romper ninguna invariante del proyecto.

## 1. Pantalla de resultados de likes (vista tipo *status / logs*)

La pagina de resultado de una solicitud (`/galaxy/solicitud`) ahora presenta los
campos que el jugador espera, cada uno con su icono y en una tarjeta con borde
neon:

| Campo            | Significado                                             |
|------------------|---------------------------------------------------------|
| `NICK`           | Nombre del jugador, solo si la fuente devuelve un perfil real |
| `BEFORE`         | Contador antes de la operacion                          |
| `SENT`           | Likes anadidos, con signo `+` solo si hay un valor medido |
| `AFTER`          | Contador despues de la operacion                        |
| `REQUESTS TODAY` | Solicitudes aceptadas del UID en las ultimas 24 h / limite |

Reglas que se mantienen intactas:

* **Un `success: true` del proveedor nunca produce `SUCCESSFUL SEND!`.** El
  distintivo verde solo aparece cuando hay evidencia medida
  (`likes_before < likes_after`). Sin contador, el valor es `no disponible`,
  nunca `+0`.
* **La fuente de demostracion no etiqueta una solicitud real.** Si el proveedor
  activo no devuelve datos reales, el `NICK` queda en `no disponible`; no se
  muestra nunca `Muestra-1906` junto a una solicitud del usuario.
* El contador `REQUESTS TODAY` es de presentacion: el limite que *bloquea* sigue
  viviendo en `app.service._check_limits`.

Implementacion: `app/galaxy_web.py::submission_page`,
`app/public_portal.py::count_accepted_today`, `app/main.py::_nickname_for`.

## 2. Anuncios no intrusivos (Adsterra), fail-closed

Nuevo modulo `app/ads.py`. Contrato:

* **Apagado por defecto.** Solo se renderiza una unidad si
  `LIKES999_ADS_ENABLED=true` **y** estan definidos la URL del script y el id del
  contenedor. Cualquier pieza que falte no dibuja nada (nada de cajas vacias): con
  la funcion apagada no llega a la pagina ningun contenedor, script ni origen
  remoto de anuncios.
* **La CSP se relaja para exactamente un host.** Con los anuncios apagados la
  politica sigue siendo `default-src 'none'` y las paginas son identicas a las de
  antes. Con los anuncios encendidos solo se anade el host configurado a
  `script-src`/`connect-src`/`img-src`/`frame-src`.
* **Host no reconocido = no configurado.** La URL debe ser `https` y su host debe
  pertenecer a un dominio de Adsterra conocido. Un valor hostil o un error de
  escritura se rechaza en vez de confiarse.
* **Etiquetado y en flujo normal.** Cada unidad lleva la palabra *Publicidad* y
  scrollea con la pagina: sin `position:fixed`, sin overlay, sin auto-apertura.
  Mismo contrato que los slots propios de `app.banners` (M72).

Ubicacion de los slots: uno bajo el hero de la consola, uno en la zona de espera
bajo el formulario, y uno en `/planes` bajo las tarjetas.

Configuracion: `app/config.py` (`ads_enabled`, `ads_adsterra_invoke_url`,
`ads_adsterra_container`), declarada en `render.yaml` apagada por defecto.

## 3. Integracion visual (referencia Lovable)

Se portan los tokens de la referencia a las paginas publicas existentes:

* paleta con acento neon cian (`--neon #5ff0dc`) junto al dorado ya presente;
* **cristal esmerilado** (`backdrop-filter: blur(14px) saturate(140%)`) en
  paneles, tarjetas y cabecera;
* foco y chip activos con borde cian.

Se anade el enlace **Planes** a la navegacion principal, que faltaba, para que la
navegacion entre Consola / Planes / Enviar likes / Vendedores sea completa.

Todo el CSS es inline: sin CDN, sin fuente externa, sin paso de build.

## 4. Pagos (PayPal)

Ya implementado y fail-closed en M75 (`app/plans.py`): el boton "Elegir plan"
solo enlaza a la pasarela cuando `payments_enabled` **y** hay un proveedor de
entrega autorizado. Como el despacho real esta desactivado, el cobro permanece
inerte y la pagina lo declara. No se ha cambiado esta logica.

## Verificacion

* `pytest`: **2137 pasan** (2115 previas + 22 nuevas de `tests/test_m76_visual_ads.py`).
* `python backend/scripts/bandit_gate.py`: **exit 0** (sin hallazgos medio/alto).
* Invariantes: `dry_run=true`, proveedor `simulated`, CSP `default-src 'none'`
  con anuncios apagados — todas fijadas por pruebas.
