# MISIÓN 95 — Home con nombre, banner oficial y podio que no rompe la portada

> **Estado:** implementado en `dev`, suite completa en verde (**2.648 pruebas**,
> exit 0) y `bandit_gate.py` en `OK`.
>
> **Resumen en una frase:** la raíz del sitio pasa a llamarse *Home* (con `/index`
> como alias), la portada estrena el banner oficial Dark & Gold de la casa —que
> **no** es un anuncio y por eso no dice *Patrocinado*— y el podio del Salón de la
> Fama deja de poder tumbar la página principal.

---

## 1. Auditoría de historial: qué quedaba abierto

Se recorrió el histórico de misiones buscando trabajo a medias. Los tres huecos
reales que aparecieron y que esta misión cierra:

| Hueco | Síntoma | Cierre |
|---|---|---|
| La vista principal no tenía nombre | La raíz se llamaba `landing_endpoint`; el producto la llama *Home* y `/galaxy` es la consola de UID, otra superficie | Ruta renombrada a `home`; `/index` es alias de la raíz |
| Faltaba el banner oficial | La portada solo tenía slots de patrocinio (`app.banners`) y unidades de red (`app.ads`); no existía la tarjeta de la casa | `banners.official_banner()` + CSS en `hof_style.HOF_CSS` |
| El podio podía tumbar la Home | `hall_of_fame.podium()` se calculaba en cada carga de `/` sin red de seguridad: una base sin migrar devolvía un 500 en la página principal | Cálculo decorativo envuelto en *fail-soft* |

### Cómo apareció el tercero

Al probar la portada contra la base de desarrollo, ésta estaba sin migrar
(`no such column: users.referral_code`) y `/` respondía con traza. El defecto no
era la base: era que **un adorno** (el podio) tenía poder de veto sobre la página
principal. Un fallo de lectura de un bloque decorativo debe degradar el bloque,
no la superficie entera.

---

## 2. Home: nombre, alias y frontera con la consola

```python
@app.get("/", response_class=HTMLResponse, name="home")
def home_endpoint(...): ...

@app.get("/index", response_class=HTMLResponse, include_in_schema=False)
def index_endpoint(...): ...   # misma respuesta, sin segunda vista
```

* La raíz se llama **`home`** en el enrutador. Un `url_path_for("home")` ya
  resuelve, y el nombre coincide con lo que el producto llama a esa pantalla.
* **`/index` es un alias**, no una vista nueva: devuelve byte a byte la misma
  respuesta. Escribirlo a mano lleva a la portada en vez de a un 404, sin
  duplicar plantilla que luego pueda divergir.
* La marca del *header* (`<a class="bmark">`) apunta a `/`: el logotipo vuelve al
  inicio, que es lo que cualquiera espera al pulsarlo.
* **`/galaxy` sigue siendo la consola premium de UID.** Home y consola son dos
  superficies distintas y no se fusionan: la portada es la casa, la consola es la
  herramienta.

---

## 3. Banner oficial: de la casa, no un anuncio

`app/banners.official_banner()` pinta la tarjeta de presentación de GRIID con la
estética Dark & Gold y acento púrpura, **solo en la portada** (no en
`/comunidad`, donde competiría con el feed de los jugadores).

Reglas que respeta, y que los tests fijan:

* **No dice *Patrocinado* ni *Espacio disponible*.** Es contenido propio;
  rotularlo como anuncio sería mentir en la dirección contraria. Los slots de
  pago siguen siendo `slot_html` y las unidades de red, `app.ads`.
* **Cero peticiones.** El arte es SVG en línea y el estilo vive en
  `HOF_CSS`; no hay `<img>`, `<iframe>`, `<script>` ni URL externa. La CSP sigue
  en `default-src 'none'` y el banner no puede convertirse en un balizador de
  seguimiento en una página que maneja UIDs.
* **Tiene destino real.** El botón *Ver planes* enlaza a `/planes`.

### Dónde vive el estilo

El CSS del banner se añadió a `app/hof_style.py` (`HOF_CSS`), que `chrome.py`
concatena una sola vez en `PREMIUM_STYLE`. Así el banner hereda los tokens
(`--gold`, `--dim`, `--grad-button`) y la página sigue cargando **una sola hoja**
(lo que `test_m86_no_demo_in_production` exige).

---

## 4. El podio nunca rompe la portada

```python
hall = None
if official_only:
    try:
        hall = hall_of_fame.podium(session)
    except Exception:  # adorno: nunca debe romper la portada
        logger.exception("No se pudo calcular el Salon de la Fama.")
        session.rollback()
        hall = {key: [] for key, _, _ in hall_of_fame.CATEGORIES}
```

* El fallo se **registra** (no se traga en silencio) y la sesión se revierte para
  no arrastrar una transacción rota al resto de la vista.
* El podio queda **vacío**, y el estado vacío ya es honesto: la tarjeta dice que
  aún no hay datos. No se inventa ninguna clasificación.
* Esto **no** toca la invariante central: el podio no confirma ni despacha nada;
  es una lectura de actividad ya medida. El aislamiento (`dry_run`,
  `provider=simulated`) queda intacto.

> **Por qué no es un `except` perezoso.** La alternativa —dejar que un adorno
> devuelva 500 en la página principal— es peor para el usuario y no protege nada:
> el fallo se registra, se degrada solo el bloque afectado y el resto de la
> portada (comunicados oficiales, feed, enlaces) se sirve con normalidad.

---

## 5. Anuncios no intrusivos: dónde están los slots

Repaso del sistema publicitario completo, tal y como quedó:

| Superficie | Mecanismo | Ubicación |
|---|---|---|
| Portada | `banners.official_banner()` | Tarjeta de la casa, arriba del todo |
| Consola | `banners.slot_html("top"/"mid"/"footer")` | Franjas en flujo normal, nunca `position:fixed` |
| Muro / consola | `ads.ad_unit_html()` | Columna lateral, al final del contenido útil |
| Espera (cooldown) | `_reward_stage()` dentro del modal *Anuncio premiado* | El espacio de espera de 5 s antes de ejecutar la consulta |

Todas cumplen el mismo contrato: **en flujo normal** (sin overlay, sin
`z-index` sobre el contenido, sin auto-apertura), **sin red** salvo la red de
anuncios explícitamente configurada, **rotuladas** (*Patrocinado* / *Publicidad*)
y **honestas** (nada promete una entrega). Con la red apagada —el valor de
fábrica— las páginas solo muestran los slots propios y la CSP no se relaja.

---

## 6. Pasarela PayPal: estado real

Sin cambios de comportamiento; se confirma que sigue *fail-closed*:

* El botón *Elegir plan* solo emite URL cuando `payments_enabled` **y**
  `paypal_base_url` están puestos **y** existe un proveedor de entrega
  autorizado (`plans.checkout_enabled()`).
* Con el despacho real desactivado por diseño, `checkout_enabled()` es `False`:
  el botón queda `aria-disabled` y la página declara que aún no se cobra.
* `render.yaml` mantiene `LIKES999_PAYMENTS_ENABLED=false` y la base de PayPal
  con `sync: false` (valor de negocio del operador, nunca un secreto en el repo).

Cobrar una suscripción que el sistema no puede entregar sería un problema de
protección al consumidor, no una función pendiente.

---

## 7. Verificación

* **Suite completa:** `2648 passed` (exit 0), incluidos los 11 tests nuevos de
  `tests/test_m95_home_and_banner.py`.
* **Seguridad:** `backend/scripts/bandit_gate.py` → `OK: sin hallazgos
  medio/alto`; los bajos son los conocidos y justificados.
* **Prueba de humo real:** `/`, `/index`, `/galaxy`, `/comunidad` → 200; el
  banner aparece solo en `/`; la marca apunta a `/`.
* **Alembic sobre base nueva:** `upgrade head` aplica las tres revisiones sin
  error.

## 8. Tests nuevos (`tests/test_m95_home_and_banner.py`)

| Clase | Qué fija |
|---|---|
| `TestHomeIsTheRoot` | La ruta se llama `home`; `/index` es alias idéntico; `/galaxy` sigue siendo otra superficie; la marca apunta a `/` |
| `TestOfficialBanner` | Se pinta solo en la portada; no dice *Patrocinado*; no añade `<img>`/`<iframe>`/`<script>`/URL; tiene destino |
| `TestThePodiumNeverBreaksTheHome` | Con el podio roto, `/` sigue en 200 con el Salón de la Fama visible; el muro no calcula el podio |
