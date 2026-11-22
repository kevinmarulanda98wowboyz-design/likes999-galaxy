# GRIID 2.0 — Changelog

Historial curado de cambios relevantes. No sustituye a `git log`; agrupa lo que
un agente o el propietario necesitan saber para continuar.

Formato: fecha, commit (si existe), área y resultado. Los cambios de
documentación también se registran.

---

## 2026-11-22

### Kit visual v2 — integración en superficies reales (`3846aa2`)

- 121 assets originales en `backend/app/static/design/noir/v2/`: retratos,
  marcos, portadas, banners, iconos, insignias, medallas, monedas, cofres y
  fondos; todos servidos desde `/static`.
- Helpers `v2_url()`/`v2_img()` en `griid_assets.py`; la URL lleva la revisión
  desplegada para invalidar caché.
- Home con pasarela visual y franja de personajes después del Salón de la Fama;
  perfil propio/público con `pfhero`, portadas v2, 16 avatares y 12 marcos;
  comunidad, explorar, planes, recompensas, ajustes, notificaciones y misiones
  con arte v2.
- Iconos de Ajustes incrustados como SVG con `currentColor`; sin imágenes
  remotas y con la CSP cerrada.
- Tests de planes y de tokens del portal ajustados al nuevo markup; suite
  completa en verde.
- El código v2 se desplegó en el VPS como revisión `3846aa2`; `agente.griid.online`
  siguió `healthy` y respondiendo 200.

### Fase 2 GRIID Noir — perfil, marcos y colección visual

- Avatares Noir con asset SVG propio, marcos de avatar (Oro, Azul, Rosa y
  Verde Noir) y estantería de insignias/medallas en `/cuenta/perfil`.
- Selectores de portada, avatar y marco guardados por POST con CSRF.
- Corrección de la rejilla del perfil: `.pfw .pcard` vuelve a apilar tarjetas
  y la rejilla de avatares recupera 4 columnas; los SVG recuperan 44 px.
- Assets de la estantería validados contra disco; se sustituyen dos rutas
  inexistentes por `medals/energy.svg` y `medals/silver.svg`.
- `tests/test_m115_noir_visual_integration.py`: 6 pruebas, incluidas las rutas
  de assets y los invariantes de rejilla.
- Verificado en navegador a 1280 px y 320 px: sin scroll horizontal en las
  rutas principales; `agente.griid.online` y el servicio `griid` no se tocan.
- Desplegado en el VPS como revisión `27630c5`, con respaldo previo en
  `/srv/backups/likes999-20261122T194035Z`; `griid.online/health` y
  `agente.griid.online/health` responden 200.

### Fase 1 GRIID Noir — fundaciones visuales locales

- Auditoría del `GRIID_Noir_Visual_Package_v1.zip` registrada en
  `docs/GRIID_NOIR_PACKAGE_AUDIT.md`; el paquete no incluye implementación ni
  assets nuevos.
- Tokens `--griid-*` y Barlow Condensed para marca/titulares dentro de la hoja
  única `chrome.PREMIUM_STYLE`; sin segunda cascada.
- Shell: header compacto y dock táctil con safe-area y objetivos de 44 px.
- Hooks visuales de Home y Comunidad; clips con marco 9:16 y
  `object-fit:contain` para no recortar.
- Tests nuevos `test_m114_noir_foundation.py`.
- Sin cambios de lógica, rutas, economía, likes, proveedores, pagos, anuncios,
  VPS, Render, DNS ni base de datos. Sin commit ni despliegue.

### Fase 7 — Render como legado conservado

- `autoSync` del Blueprint `Likesgalaxy999`: `false`.
- `autoDeployTrigger` del servicio `likes999-galaxy`: `off`.
- Servicio no suspendido; Blueprint, variables, dominios e historial conservados.
- VPS queda como única producción; Render como respaldo secundario reutilizable
  manualmente.
- Pendiente manual en dashboard: revisión de Deploy Hooks y desconexión del
  repositorio.
- Nuevo `docs/RENDER_INDEPENDENCE_CHECKLIST.md`.
- No se modificó código funcional, DNS, VPS, base de datos ni certificados.
- No se hizo push, merge ni despliegue.

### Documentación central de continuidad — commit de esta sesión

- Se crean `PROJECT_MASTER.md`, `ARCHITECTURE.md`, `DESIGN_SYSTEM.md`,
  `DEVELOPMENT_STATUS.md`, `CHANGELOG.md`, `NEXT_STEPS.md`, `SESSION_LOG.md` y
  `KNOWN_ISSUES.md`.
- Se documenta lo implementado y se separa de lo planificado.
- No se modifica código funcional, base de datos, VPS ni producción.
- No se ejecuta ningún despliegue.

### `24682bd` — fix(ui): ampliar cupo público y pulir perfiles

- Cupo público: 600 lecturas/h y 120 escrituras/h por IP.
- `429` con cabecera `Retry-After`.
- `/perfiles`: avatar por defecto PNG; CSS para SVG/PNG.
- Pestañas de perfil en una fila en móvil.
- Más aire bajo el buscador de `/explorar`.
- Moneda 3D de 28 px con brillo.
- Tests de cabecera obsoletos corregidos.

### `ae41073` — fix(ui): unificar cabecera, ajustes y anchos de la consola

- Cabecera y ajustes alineados con la consola.
- Corrección de anchos y navegación.

### `4794dcc` — chore(deploy): script reproducible para publicar main en el VPS

- `scripts/deploy-vps.sh`: bundle de git, clave temporal destruida al salir,
  verificación de `/health` contra el SHA.

### `30cd44f` — feat(ui): aplica el kit GRIID 2.0 con datos reales

- Tarjetas, historias/cuentas, clips, misiones, recompensas y explorador.
- Sin cifras de maqueta: los contadores salen del servidor.

### `da60398` — fix(css): separa la banda gráfica del banner de alertas

- Corrección de solapamiento visual entre banda y aviso.

---

## 2026-11-03

### `9abddab` — test: fija auto-seeding y layout

- Pruebas de M108/M109 para seeding y layout.

### `903afe1` — feat(seed): auto-seeding opt-in

- Siembra idempotente del escaparate para el disco efímero de Render.
- Cuentas sembradas sin contraseña: no pueden iniciar sesión.

---

## 2026-11-02

### `763f011` — feat(m100-m107): interfaz AAA, moneda holográfica y podio

- Interfaz AAA, moneda holográfica y podio cinematográfico.
- Integración de la capa visual premium.

### `8b4a756` — feat(m75): la raíz sirve la consola

- `/` pasa a servir la consola; se unifica la superficie pública.
- `/galaxy` queda como alias.

---

## 2026-11-01

### `bd96954` — feat(m93): media uploads, migraciones y workers

- Subidas de media con validación por bytes.
- Migraciones en arranque y candado para workers ASGI.

### `17dea5e` — feat(social): perfil público `/u/{id}`

- Perfil público, difusión opcional desde la consola y Gzip.

### `a04e838` — feat(m75,m94,m95): misiones, referidos, clips y Home

- Misiones, referidos, clips, banner oficial y podio fail-soft.

### `0c9b265` / `6714162` — documentación de M98

- Páginas de comunidad, campanita, límite de 43 guiones y fallo de `ARG_MAX`
  del smoke.

---

## 2026-10-31

### `fc7c896` / `000457d` — M98: entorno robusto

- Las variables de entorno mal escritas no tumban el arranque.
- Los timeouts se leen con `_env_float`, no con `float()` crudo.
- Un DSN no SQLite falla con un mensaje claro.

---

## Antecedentes relevantes

- **M70:** interfaz web premium y panel de vendedores.
- **M72:** banners no intrusivos, accesibilidad y logística de publicación.
- **M76:** anuncios fail-closed y pantalla de resultados honesta.
- **M77:** panel Centro Galaxy y `Cache-Control: no-store`.
- **M79/M80:** `revision` en `/health` y marcador de build en HTML.
- **M83:** una sola consola en formato app móvil.
- **M90:** capa social, moderación y avisos.
- **M95:** banner oficial y podio fail-soft.
- **M98:** comunidad, campanita y endurecimiento de entorno.
- **M100-M107:** interfaz AAA, moneda y podio.
- **M108/M109:** auto-seeding y layout.

Los detalles están en `AGENTS.md` y en los documentos de misión. Este changelog
no reescribe la historia: la resume.
