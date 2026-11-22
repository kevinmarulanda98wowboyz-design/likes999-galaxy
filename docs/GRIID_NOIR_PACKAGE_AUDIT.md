# GRIID Noir — auditoría del paquete visual v1

**Fecha:** 2026-11-22
**Workspace:** `/workspace/project/repo` (conversación original `82bdcea4-bacb-429d-9f3f-a9ef57fbeff8`)
**Rama:** `main`
**HEAD:** `291743a26c978b394f1fda64eeb58aeda547b8eb`
**Estado:** la inspección fue de solo lectura. La Fase 1 posterior se registra en §7; no hubo commit, push, merge, deploy ni cambios de infraestructura.

## 1. Paquete descargado

- URL: `https://www.mediafire.com/file/hwsl7ro0dunapkp/GRIID_Noir_Visual_Package_v1.zip/file`
- Archivo local: `/tmp/GRIID_Noir_Visual_Package_v1.zip`
- SHA-256: `1fe9406a5238a485ffca9f354fed3599e5192b06344d787220f76a72dc228bb2`
- ZIP válido, 9 entradas, extraído en `/tmp/griid-package/GRIID_Noir_Visual_Package_v1/`.

### Archivos

| Archivo | Tamaño | Tipo |
|---|---:|---|
| `README.md` | 1.929 B | Especificación y límites |
| `01_DESIGN_SYSTEM/griid-noir-tokens.css` | 2.907 B | Tokens CSS starter |
| `01_DESIGN_SYSTEM/GRIID_NOIR_DESIGN_SYSTEM.md` | 6.702 B | Sistema visual |
| `02_SCREEN_SPECS/SCREEN_BY_SCREEN.md` | 11.130 B | Fichas A–Z |
| `03_ASSET_CATALOG/ASSET_INVENTORY_AND_PRODUCTION_LIST.md` | 5.261 B | Inventario y producción |
| `04_IMPLEMENTATION_GUIDE/OPENHANDS_IMPLEMENTATION_GUIDE.md` | 2.813 B | Fases e invariantes |
| `04_IMPLEMENTATION_GUIDE/COMPONENT_MARKUP_PATTERNS.md` | 1.799 B | Patrones HTML |
| `05_REFERENCE/REFERENCE_README.md` | 547 B | Instrucciones de referencias |
| `05_REFERENCE/griid-noir-screen-atlas.png` | 2.046.812 B | Atlas 1213×1296 |

**No contiene:** implementación, CSS/HTML de producción, assets nuevos, capturas por pantalla, fuentes, iconos, portadas, posters ni clips. Solo hay un atlas conceptual y especificaciones.

## 2. Cobertura del paquete

| Superficie real | Ruta | Cobertura del ZIP | Observación |
|---|---|---|---|
| Inicio / consola | `/` | Completa | Orden propuesto difiere del código: el ZIP pone la consulta UID antes del Salón; el código la deja al final. |
| Consulta UID | `/consulta` | Parcial | Se menciona dentro de Inicio; no hay ficha separada. |
| Comunidad | `/comunidad` | Completa | Mantiene tabs reales. |
| Explorar | `/explorar` | Completa | Reconoce que el carrusel no son historias efímeras. |
| Buscar | `/buscar` | Completa | Advierte que el índice es parcial. |
| Perfil propio | `/perfiles` | Completa | Correcto. |
| Perfil público | `/u/{id}` | Completa | Correcto. |
| Directorio | `/directorio` | Completa | Correcto. |
| Monedero | `/cuenta`, `/monedas` | Parcial | El ZIP lo llama “Monedero”; en el código `/cuenta` es el hub de cuenta y `/monedas` redirige. No crear una página nueva. |
| Misiones | `/misiones` | Completa | El ZIP sugiere tabs Diarias/Semanales/Especiales; el código pinta categorías del snapshot, no tabs. |
| Recompensas | `/recompensas` | Completa | Correcto; no prometer canjes inexistentes. |
| Planes | `/planes` | Completa | Correcto; pagos apagados. |
| Notificaciones | `/notificaciones` | Parcial | El ZIP sugiere tabs Todas/Social/Misiones/Sistema; el código no tiene tabs. |
| Historial | `/historial` | Completa | Correcto. |
| Login / alta | `/cuenta/entrar`, `/cuenta` | Completa | Correcto. |
| Ajustes | `/cuenta/ajustes` | Completa | Correcto. |
| Editar perfil | `/cuenta/perfil` | Completa | Correcto. |
| Sesiones | `/cuenta/sesiones` | Completa | Correcto. |
| Herramientas | `/herramientas` | Completa | Correcto: no hay binarios. |
| Servicios | `/servicios` | Completa | Correcto. |
| Portal | `/portal`, `/portal/consulta` | Parcial | El ZIP cubre el flujo; no detalla todas las acciones POST. |
| Vendedores | `/vendedores` | Completa | Correcto; API key y licencia. |
| Torneos | `/torneos` | Completa | Correcto: placeholder. |
| Soporte | `/soporte` | Completa | Correcto. |
| Admin | `/admin/*` | Parcial | Cubre login/dashboard; no detalla `/admin/api-keys`, participantes ni solicitudes. |
| Legales | `/privacidad`, `/terminos` | Completa | Correcto. |
| Salud / robots | `/health`, `/healthz`, `/ping`, `/robots.txt` | No cubierta | No requieren rediseño visual. |
| Alias / redirects | `/index`, `/galaxy`, `/publicar`, `/monedas`, `/cuenta/feed`, `/tiktok` | No cubierta | Conservar comportamiento; no crear vistas duplicadas. |
| Acciones POST | feed, perfil, cuenta, portal, vendedores, admin | No cubierta como pantallas | Se preservan con IDs, CSRF y rutas actuales. |

### Atlas

El atlas incluye 9 pantallas: Inicio, Comunidad, Perfil, Explorar, Monedero, Misiones, Planes, Notificaciones y Cuenta/Ajustes. **No** incluye Admin, Portal, Vendedores, Historial, Buscar, Directorio, Sesiones, Herramientas, Servicios, Torneos, Soporte ni legales.

## 3. Discrepancias que deben resolverse antes de implementar

1. **Dock:** el texto del ZIP mantiene `Inicio / Explorar / Publicar / Monedas / Perfil`; el atlas muestra `Inicio / Explorar / Publicar / Comunidad / Perfil`. El código y los tests actuales usan Monedas. Se conserva Monedas hasta decisión explícita.
2. **Home:** el ZIP mantiene la consola y coloca la consulta UID antes del Salón; el código actual deja la consulta al final. No se cambia el orden sin aprobación.
3. **Monedero:** el ZIP lo trata como pantalla; el código tiene `/cuenta` y `/monedas` redirige. No se crea una ruta nueva.
4. **Notificaciones:** el ZIP propone tabs; el código no las tiene.
5. **Misiones:** el ZIP propone tabs; el código usa categorías del snapshot.
6. **Historias:** el ZIP confirma que el carrusel de cuentas oficiales no es un visor efímero. No se debe etiquetar como historias.
7. **9:16:** el ZIP reconoce que el backend no fuerza el ratio ni valida duración. El CSS puede reservar un marco 9:16 con `object-fit:contain`, pero no se puede afirmar soporte técnico completo.
8. **Assets:** el catálogo del ZIP omite los 9 archivos de fuentes y el listado exacto; el inventario local es la fuente de verdad.
9. **Admin:** el ZIP no detalla las subrutas reales; se conservan Basic auth, tablas y acciones.
10. **Dock/Comunidad:** el ZIP pide no añadir Comunidad como sexto destino ni mover Monedas sin decisión. Se respeta.

## 4. Inventario local que complementa el ZIP

- 144 rutas totales: 138 en `main.py` + 6 webhooks.
- 45 GET de página/operación; 39 POST de acción; 51 API en `main.py` + 6 webhooks.
- 20 archivos en `backend/app/static/design/`: 7 PNG, 3 WebP, 1 MP4, 9 fuentes WOFF2.
- 10 avatares SVG, 6 marcos, 10 portadas SVG, 26 iconos compartidos, 14 iconos de navegación, 8 tipos de banner art.
- `backend/app/static/uploads/` contiene 1 archivo de usuario; no se inspeccionó.
- Capturas locales: 24 baseline (8 pantallas × 360/390/412) + 19 secundarias a 390.

## 5. Fase 1 aprobada para iniciar

Alcance de esta fase, sin tocar lógica:

1. Fundaciones visuales GRIID Noir dentro de la hoja única existente.
2. Tokens/alias y tipografía editorial.
3. Shell: header y dock consistentes, safe area y objetivos táctiles.
4. Home y Comunidad: hooks visuales, tarjetas y marco 9:16 con `object-fit:contain`.
5. Capturas 320/360/390/430 y pruebas de rutas/regresiones.

**No se toca:** autenticación, CSRF, CSP, APIs, proveedores, economía, misiones, monedas, pagos, anuncios, VPS, Render, DNS, certificados, base de datos ni secretos.

## 6. Criterio de revisión

La fase se considera lista para revisión cuando:

- las rutas siguen respondiendo;
- los tests afectados pasan;
- no hay scroll horizontal global en 320 px;
- el dock no tapa CTAs;
- los clips usan marco 9:16 con `object-fit:contain` y no se deforman;
- no se alteró ningún ID, formulario, CSRF ni acción existente.

## 7. Fase 1 implementada localmente

- `_NOIR_CSS` dentro de `chrome.PREMIUM_STYLE`: tokens `--griid-*`, Barlow
  Condensed en `--fcond`, header/dock táctiles y safe-area.
- Home: `data-noir="home"`; Comunidad: `.griid-community`, `.griid-post`,
  `.griid-composer`, `data-noir="tabs"`.
- Clips: `.griid-video-frame` con `aspect-ratio:9/16` y
  `object-fit:contain`; sin recorte ni deformación.
- Capturas: `/tmp/phase1-home-{320x800,360x800,390x844,430x932}.png` y
  `/tmp/phase1-comunidad-{320x800,360x800,390x844,430x932}.png`.
- Tests focalizados: `test_m109`, `test_m83`, `test_m113`,
  `test_m86_no_demo_in_production`, `test_m97_community_pages`,
  `test_m103_premium_panels`, `test_m111_ui_refresh`,
  `test_m112_griid2_navigation` y `test_m114_noir_foundation`: pasan.
- `git diff --check`: sin errores.
- Sin commit, push, deploy, VPS, Render, DNS ni base de datos.
- La suite completa se lanzó pero es muy lenta en este entorno y se detuvo al
  observar fallos no diagnosticados. No se usa como evidencia de verde total;
  la evidencia de esta fase son los tests focalizados.
