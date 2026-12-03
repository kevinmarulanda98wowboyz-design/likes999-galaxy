# GRIID Wallet 2.0 — evidencia visual

Revisión local del PR #41 sobre la rama `feat/griid-wallet-v2-clean`.

- **Fecha:** 2026-12-03
- **Commit revisado:** `ab9b0f9fd6b16be9598a366584c57ecc6b7b368a`
- **Navegador:** Chromium 156.0.8078.108, Playwright Core
- **Backend local:** `127.0.0.1:8001`, SQLite temporal `/tmp/wallet-visual.db`, `dry_run=true`, proveedor `simulated`.
- **Frontend local:** `127.0.0.1:4174/v2/`, build de Vite.
- **Cuenta de prueba:** `wallet.visual@example.com` (solo base temporal local).
- **Datos iniciales:** 40 G, 3 movimientos, 4 recompensas activas.
- **Canje verificado:** Marco Neón, 5 G; saldo 40 → 35, stock 25 → 24.

## Capturas

### 390 × 844

- `overview-390x844.png`
- `ganar-390x844.png`
- `ganar-ad-390x844.png`
- `ganar-ad-button-390x844.png`
- `ganar-misiones-390x844.png`
- `historial-390x844.png`
- `history-income-390x844.png`
- `recompensas-390x844.png`
- `recompensas-catalogo-390x844.png`
- `recompensas-canjes-390x844.png`
- `redeem-modal-390x844.png`
- `redeem-confirmed-390x844.png`
- `informacion-390x844.png`
- `home-coin-390x844.png`
- `coin-planes-390x844.png`
- `coin-notificaciones-390x844.png`

### 720 × 1600

- `overview-720x1600.png`
- `ganar-720x1600.png`
- `ganar-ad-720x1600.png`
- `ganar-ad-button-720x1600.png`
- `historial-720x1600.png`
- `history-income-720x1600.png`
- `recompensas-720x1600.png`
- `redeem-modal-720x1600.png`
- `informacion-720x1600.png`
- `home-coin-720x1600.png`

### 1280 × 900

- `overview-1280x900.png`
- `ganar-1280x900.png`
- `ganar-ad-1280x900.png`
- `ganar-ad-button-1280x900.png`
- `historial-1280x900.png`
- `history-income-1280x900.png`
- `recompensas-1280x900.png`
- `redeem-modal-1280x900.png`
- `informacion-1280x900.png`
- `home-coin-1280x900.png`

`review.json` contiene las mediciones de ancho, scroll vertical, overflow horizontal, botón de anuncio y estado del modal para las tres resoluciones.

## Comprobaciones visuales

- **Saldo y tarjetas:** saldo, ganado, gastado y movimientos visibles y coherentes con el backend.
- **Pestañas:** las cinco pestañas existen y se navegó a todas con Playwright. En 390 px la tira es desplazable horizontalmente; en reposo la última etiqueta queda parcialmente visible. En 720 y 1280 caben las cinco.
- **Historial y filtros:** se verificaron `Todos`, `Ingresos` y `Gastos`; los movimientos muestran fecha, saldo posterior y delta.
- **Referencias internas:** las capturas muestran solo referencias enmascaradas (`UID ••••…`); no aparece una referencia completa.
- **Misiones:** se verificaron tarjetas diarias, progreso, botones de cobro y estados `COBRADO`/`En curso`.
- **Catálogo:** se verificaron tarjetas, coste, stock y botón `Canjear`.
- **Confirmación de canje:** el modal muestra coste, saldo, disponibilidad y la nota de idempotencia; el canje real se confirmó una vez y actualizó saldo, stock y movimientos.
- **Anuncio recompensado:** con `provider_configured=false`, el botón queda deshabilitado (`PUBLICIDAD NO DISPONIBLE`), se muestra el aviso de que no se emiten tokens ni se acreditan créditos, y no se abre el modal. El botón medido está `disabled=true`.
- **Moneda flotante:** se oculta en `/wallet`, `/historias`, `/explorar` y `/chat` por diseño. En `/planes` a 390 px se midió en `x=322, y=630, 56×56` sin solapamiento con controles interactivos; en `/` a 390 px se ocultó porque su posición habría chocado con el menú de una publicación. En 1280 px se mostró sin solapamientos.
- **Scroll y áreas seguras:** no se detectó overflow horizontal en ninguna pestaña (`scrollWidth == clientWidth`). El contenido largo usa scroll vertical. No se emuló un notch físico; se comprobó que la barra inferior y los controles quedan dentro del viewport y que la moneda usa `env(safe-area-inset-*)`.
- **Rutas heredadas:** en runtime, `/v2/historial` abre Wallet con la pestaña `Historial`; `/v2/recompensas` con `Recompensas`; `/v2/misiones` con `Ganar`; `/v2/wallet/retiro` con `Información`. Las cuatro terminan en `/v2/wallet` sin 404.

## Limitaciones reales de esta revisión

- No se validó en un dispositivo físico con notch; la comprobación de safe-area es estructural y de viewport.
- La tira de pestañas a 390 px requiere scroll horizontal; no se rediseñó en este PR.
- La moneda flotante se oculta cuando no encuentra un hueco libre para no tapar controles; en la portada móvil puede no verse.
- El anuncio recompensado sigue siendo una experiencia simulada; esta revisión no lo conecta a AdSense ni a una red publicitaria.

## Estado de GitHub

Consulta del PR #41 y del SHA `ab9b0f9`:

- `GET /repos/.../pulls/41` (estado final): `draft=true`, `mergeable=true`, `mergeable_state=clean`.
- GraphQL `mergeStateStatus`: `CLEAN`; `statusCheckRollup.state`: `SUCCESS`.
- `GET /repos/.../commits/<sha>/status`: `state=pending`, `total_count=0` (no hay estados de commit publicados; los checks son de GitHub Actions).
- Workflows de Actions del commit final: `47007464387` (`pull_request`, success); los tres jobs (`Backend tests`, `Android unit tests`, `Security scan (Bandit)`) terminaron en success. También quedaron verdes `47002656225` (`pull_request`) y `47002650679` (`push`) del commit anterior.
- `GET /repos/.../commits/<sha>/check-runs`, `/branches/main/protection` y `/rulesets` devolvieron **403** para el token disponible. No se pudo leer la lista de checks requeridos ni la protección de rama; no se inventa una causa.
- **Causa exacta de `unstable`:** cada push a la rama dispara **dos** workflows `CI` (uno `pull_request` y otro `push`). Mientras el segundo seguía `in_progress`, `statusCheckRollup` estaba `PENDING` y el PR aparecía `unstable` aunque el workflow del PR ya hubiera terminado. Al completarse ambos, el mismo commit pasó a `clean`/`CLEAN` sin cambios de código. En el commit final `e267db2`: `47009221776` (pull_request, success) y `47009215850` (push, success).
