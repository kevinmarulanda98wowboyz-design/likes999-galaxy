# MISIÓN 72 — PULIDO VISUAL, BANNERS NO INTRUSIVOS Y LOGÍSTICA DE PUBLICACIÓN

**Fecha:** 2026-10-27
**Rama:** `feature/galaxy-profile-intelligence`
**Rol:** Diseñador UI/UX frontend + Fullstack Senior FastAPI + QA Android.
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`ready_for_real_dispatch=false`, `webhooks_enabled=false`, despacho del sandbox
deshabilitado. **Sin** commit/push/merge/deploy. Sin datos reales de jugadores.
Sin credenciales de terceros.
**El despacho real de likes sigue DESHABILITADO (dry-run / simulado).**

> Resumen en una frase: se cerró el pulido visual de la consola `/galaxy` (M70) —
> se añadió el **rango BR/CS honesto** a la tarjeta de previsualización, se
> perfeccionaron las **cajas de equipamiento interactivas** (accesibles por
> teclado y con cierre de modal por `Esc`/fondo), se integraron **banners
> publicitarios ultra-discretos** que cumplen una política estricta (flujo normal,
> sin red, etiquetados) y se añadió la **logística de publicación** (`/robots.txt`,
> favicon embebido, metadatos de compartición). Se sumaron **32 pruebas** de
> backend nuevas y **2** de Android; la suite completa pasa (**2058** pruebas de
> backend, **78** de Android) y el *gate* de Bandit sigue en verde.

---

## 1. Qué se comprobó antes de tocar nada (línea base real)

| Elemento | Hallazgo |
|---|---|
| HEAD / rama | `07105b0`, rama `feature/galaxy-profile-intelligence`. |
| Módulo de presentación | `backend/app/galaxy_web.py` (950 líneas, M70). HTML puro con `esc()`; **una** etiqueta `<script nonce=...>` por página. |
| Escáner | `backend/app/services/profile_scanner.py` — `ScanResult`. M72 lo extendió con un campo `ranks`. |
| Campos de rango del origen | `app/player_profile.py`: `br_rank`, `cs_rank`, `br_max_rank`, `cs_max_rank`, `show_br_rank`, `show_cs_rank`. `app/profile_source.py`: sección `SECTION_RANKS="ranks"`. |
| Esquema público | `app/schemas.py::ProfileScanOut` — vista plana de solo lectura. |
| CSP | `default-src 'none'; script-src 'nonce-...'; style-src 'unsafe-inline'; img-src 'self' data: https://cdn.jsdelivr.net; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`. |
| `/portal` | **Intacto.** Toda la fase M72 se hizo sobre `/galaxy` y módulos nuevos; `/portal` no se tocó. |
| Modo local-only | `_TEST_MODE_LOCAL_PREFIXES`, `_TEST_MODE_PUBLIC_API_PREFIXES` (M69). |

---

## 2. Entregables de código

### 2.1 `backend/app/banners.py` (nuevo) — banners no intrusivos

Módulo autocontenido que genera los *slots* publicitarios y la barra social del pie.
Cada *slot* obedece un contrato explícito (documentado en el *docstring* del módulo):

| Regla | Por qué |
|---|---|
| **En flujo normal.** Sin `position:fixed/sticky`, sin `overlay`, sin `z-index`, sin modal, sin auto-apertura. | Un banner que flota o se abre solo arruina la usabilidad y puede tapar la tarjeta del jugador. Si se eliminara el *slot*, nada más se movería. |
| **Sin red.** Sin imagen externa, sin CDN, sin iframe, sin script de terceros. Iconos SVG en línea. | Mantiene la CSP en `default-src 'none'` y evita que un patrocinador se convierta en un baliza de rastreo en una página que maneja UIDs. |
| **Etiquetado.** Un *slot* pagado lleva la palabra **Patrocinado**; uno vacío dice **Espacio disponible**. | Regla de divulgación publicitaria; y no fingir una promoción que no existe. |
| **Honesto.** Ningún *slot* afirma una entrega, un descuento inexistente ni una alianza no firmada. | Coherente con la regla de oro del proyecto: no declarar entregas no confirmadas. |

API pública:

- `SLOTS` — diccionario de definiciones (`top`, `mid`), editable para insertar un
  anunciante real **sin tocar el marcado**.
- `slot_html(key, *, class_extra="")` — renderiza un *slot*. Una clave desconocida
  devuelve `""` (un error tipográfico no debe dibujar una caja a medias).
- `social_bar_html()` — barra de navegación del pie (sólida, distinta de un *slot*
  pagado). Enlaces **internos** (`/portal`, `/consulta`, `/privacidad`); no se
  afirma la existencia de ningún perfil de terceros.
- El CTA (`<a>`) solo se emite cuando el anunciante aportó un `href`: un enlace
  vacío sería un control enfocable muerto.

### 2.2 `backend/app/galaxy_web.py` — pulido visual (M70 ampliado)

- **CSS nuevo** para `.slot` (borde discontinuo, etiqueta flotante arriba),
  `.social` (barra de píldoras), y pulido de `.pcard`/`.pname`/`.avatar`/`.item`
  (profundidad, `text-shadow` del nombre para legibilidad sobre el avatar,
  elevación al pasar el ratón, `:focus-visible` visible). Media query `@media(max-width:640px)`.
- **Dos *slots* integrados** en `/galaxy`: `top` (bajo la cabecera, en flujo) y
  `mid` (antes de la sección de revendedores). Barra social en el pie.
- **Favicon embebido** (`_FAVICON`, SVG *data URI*): elimina el 404 de
  `/favicon.ico` sin desplegar un archivo ni hacer una petición.
- **Metadatos de compartición** (`_head(..., description=...)`): `description` y
  `og:title`/`og:description`/`og:type`. **No** se emite `og:url`/`og:image`: no hay
  URL pública declarada por el despliegue y no se inventa un host en una tarjeta
  de previsualización.
- **Tarjeta de previsualización interactiva** perfeccionada: las cajas de
  equipamiento ahora son operables por teclado (`tabIndex=0`, `role="button"`,
  `aria-label`, `Enter`/`Espacio`) y el modal se cierra con `Esc` o clic en el
  fondo y **mueve el foco** a su botón al abrir.
- **Rango en la tarjeta**: badges `BR`/`CS` y dos tarjetas de estadística
  ("Rango BR", "Rango CS"). Un rango oculto se rotula **"oculto"**; uno ausente,
  **"no disponible"**. Nunca se imprime un `0`.

### 2.3 `backend/app/services/profile_scanner.py` — resumen de rango honesto

- `ScanResult` extendido con `ranks: dict[str, str]` (y `to_dict()`).
- Helper `_rank_summary(profile) -> dict[str, str]` con tres reglas:
  1. Un campo que el origen **no respondió** se **omite** (nunca `0` ni un rango
     de relleno).
  2. Si el juego dice que el rango está **oculto** (`showBrRank`/`showCsRank`
     falsy), el valor es `"oculto"`.
  3. Los valores son **códigos crudos** del juego (índice numérico). Se muestran
     tal cual porque el mapeo código→nombre no está confirmado por documentación
     oficial; **no** se inventan etiquetas como "Heroico".
- Usa `getattr(profile, ..., None)` para tolerar perfiles de prueba que no exponen
  los campos de rango (no rompe la suite M69).

### 2.4 `backend/app/schemas.py` — `ProfileScanOut.ranks`

Campo `ranks: dict[str, str] = {}` con documentación: clave ausente = el origen no
respondió; valor `oculto` = el jugador oculta ese rango; **nunca** `"0"`.

### 2.5 `backend/app/main.py` — logística de publicación

- `POST /api/public/scan` ahora propaga `ranks=result.ranks` (antes el campo
  llegaba vacío al cliente: se detectó con la prueba de integración).
- **`GET /robots.txt`** (nuevo, `include_in_schema=False`): solo indexa las
  superficies públicas de solo lectura (`/`, `/galaxy`, `/consulta`,
  `/privacidad`); **prohíbe** `/admin`, `/vendedores`, `/api/`, `/docs`, `/redoc`,
  `/openapi.json`. Es una convención de publicación, no un control de acceso (el
  control real es la autenticación y el modo local-only).

### 2.6 Android (Kotlin / Compose)

- `data/ScanDtos.kt` — `ProfileScanDto` gana `ranks: Map<String, String>` y el
  helper `rankLabel(key)`: `"no disponible"` si falta, `"oculto"` si está oculto,
  el código tal cual si es real.
- `ui/GalaxyScreen.kt` — `ScanCard` muestra **siempre** "Rango BR" y "Rango CS",
  de modo que un rango ausente u oculto sea explícito y no un hueco silencioso.

---

## 3. Matriz de pruebas (evidencia)

### 3.1 Backend

| Comando | Resultado |
|---|---|
| `python -m pytest tests/test_m72_final_polish.py` | **32 passed** |
| `python -m pytest tests/test_m70_web_interface.py tests/test_m69_sandbox_and_scan.py` | **68 passed** |
| `python -m pytest` (suite completa) | **2058 passed**, 1 warning (264.95 s) |
| `python scripts/bandit_gate.py` | exit 0 — sin hallazgos medio/alto; los bajos son los conocidos/justificados |

`tests/test_m72_final_polish.py` (nuevo, 6 clases):

1. **`TestSponsorSlots`** — etiquetado, clave desconocida → nada, sin red, sin
   manejadores *inline*, *slot* pagado → "Patrocinado", CTA solo con `href`,
   barra social interna.
2. **`TestConsoleLayout`** — los *slots* están en la página, **no** son *overlays*
   (el CSS de `.slot` no declara `fixed`/`sticky`/`z-index`), hay barra social, no
   hay recurso externo (solo el `<link>` de favicon *data URI*), favicon embebido,
   metadatos de compartición sin `og:url`/`og:image`, modo de prueba declarado.
3. **`TestRankSummary`** — `ranks` presente en el JSON, la muestra oculta CS y
   muestra BR, nunca `"0"`, claves solo respondidas, UID malformado → `ranks` vacío,
   el script sabe pintar `"oculto"`.
4. **`TestKeyboardAccessibility`** — cajas enfocables/`role=button`, `Enter`,
   `Escape`, foco al abrir el modal.
5. **`TestRouteLogistics`** — `/galaxy` 200, `/vendedores` 401 sin sesión, scan
   200, `/health` honesto, `/robots.txt` 200 con los `Disallow` correctos.
6. **`TestMission72Invariants`** — `dry_run=True`, `active_provider=="simulated"`,
   y `banners.py` no importa `requests`/`urllib`/`httpx`/`socket`.

### 3.2 Android

| Comando | Resultado |
|---|---|
| `./gradlew :app:testDebugUnitTest` | **78 passed**, 0 failed |
| `ScanHttpTest` | 8 pruebas (2 nuevas de rango) |

Pruebas nuevas: `scanParsesRankSummaryAndHidesOculto` (BR `318`, CS `oculto`,
nunca `"0"`) y `absentRankIsReportedAsUnavailableNotZero` (clave ausente →
`"no disponible"`).

### 3.3 Smoke test en vivo (servidor real, `uvicorn`, puerto local)

| Petición | Resultado |
|---|---|
| `GET /galaxy` | HTTP 200, 35 325 bytes |
| `class="slot"` | 2 (top + mid) |
| `class="slabel"` | "Espacio disponible" ×2 |
| `class="social"` | presente |
| `position:fixed` en la página | 1 — **solo** `.modal` (el diálogo de detalle), nunca un *slot* |
| `POST /api/public/scan {"uid":"100000001"}` | `ranks = {"br": "318", "cs": "oculto"}` |
| CSP | `default-src 'none'; script-src 'nonce-2Afo9jmMf2pKRkY4LNrNBQ'; ...` |
| `GET /` · `/galaxy` · `/vendedores` | 200 · 200 · 401 |

### 3.4 APK

| Artefacto | Valor |
|---|---|
| `./gradlew :app:assembleDebug` | **BUILD SUCCESSFUL** |
| `android/app/build/outputs/apk/debug/app-debug.apk` | 19 607 517 bytes |
| SHA-256 | `b7de26c7e97dcf84eaa376e0845e81c22c791bed4ffc4b86db023f52deaabb2b` |
| Escaneo de secretos (ZIP + `.dex`/`.xml`/`.json`) | **0 hallazgos** (sin pepper, sin clave de admin, sin clave privada, sin `AIza`/`sk-`) |
| Entradas sospechosas (`.properties`/`.env`/`.key`) | solo `META-INF/.../app-metadata.properties` (versión de AGP, no es un secreto) |

---

## 4. Limitaciones, riesgos y pendientes

1. **El APK no cambia la naturaleza del proyecto.** Sigue siendo una app de
   *gestión/consulta*: no existe proveedor autorizado y operativo, así que **no
   hay** envío real de likes. La app muestra resultados reales vs. no confirmados,
   no una entrega.
2. **Los *slots* son marcadores de posición.** `SLOTS["top"]` y `SLOTS["mid"]`
   dicen "Espacio disponible"; no hay anunciante real. Insertar uno es editar el
   diccionario (y, si es pagado, poner `paid=True`).
3. **`ranks` depende del origen.** Con el origen simulado (M69) los valores son de
   muestra; con un origen real serán los que devuelva el proveedor. El mapeo
   código→nombre de rango **no** está confirmado: se muestran códigos crudos.
4. **`/robots.txt` es una convención.** No impide el acceso; la protección real es
   la autenticación y el modo local-only.
5. **Sin `og:url`/`og:image`.** Cuando el despliegue declare una URL pública base,
   se podrán añadir; hoy no se inventa un host.
6. **Pendiente de misiones previas que sigue abierto:** unificar Alembic con
   `init_db()` (M67) y los riesgos de `docs/LIMITATIONS.md`. Fuera del alcance M72.

---

## 5. Recomendación técnica sobre el siguiente paso

Cerrar la línea GALAXY de presentación (M70–M72) y **no** ampliar superficie web
hasta que exista (a) una **URL pública base** declarada por el despliegue —que
habilita `og:url`/`og:image` y la logística real de publicación— y (b) un
**anunciante real** con el que poblar `SLOTS`. En paralelo, el siguiente paso de
mayor valor no es más UI, sino **integración del bot de WhatsApp** (entregable F de
la arquitectura) sobre el mismo servicio canónico `admit_order`, manteniendo el
despacho real desactivado hasta que haya un proveedor autorizado y verificado.
