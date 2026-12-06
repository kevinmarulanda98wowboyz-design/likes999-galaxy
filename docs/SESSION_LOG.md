# GRIID 2.0 — Bitácora de sesiones y protocolo de continuidad

**Última actualización:** 2026-11-22

Este documento permite que ChatGPT, OpenHands o el propietario retomen el
proyecto sin depender de una conversación anterior. La bitácora se escribe al
final de cada sesión; el protocolo se lee al inicio.

---

## 1. Protocolo de inicio de sesión

### Paso 1 — Leer la documentación central

En este orden:

1. `PROJECT_MASTER.md`
2. `DEVELOPMENT_STATUS.md`
3. `NEXT_STEPS.md`
4. `KNOWN_ISSUES.md`
5. la última entrada de este archivo
6. `ARCHITECTURE.md` y `DESIGN_SYSTEM.md` si se tocará código o UI

### Paso 2 — Identificar rama y último commit

```bash
git status --short
git branch --show-current
git log -1 --format='%h %ad %s' --date=short
git rev-parse HEAD
```

Registrar el SHA corto. Si hay cambios sin commit, no mezclarlos con trabajo
nuevo sin decidir qué hacer con ellos.

### Paso 3 — Recuperar tareas pendientes

Leer `NEXT_STEPS.md` y `KNOWN_ISSUES.md`. Separar:

- lo que está implementado;
- lo que está parcial;
- lo que está planificado;
- lo que está bloqueado por una decisión del propietario.

### Paso 4 — Consultar decisiones anteriores

Antes de proponer un cambio, buscar en:

- `PROJECT_MASTER.md` §6 (decisiones aprobadas);
- `AGENTS.md` (reglas técnicas e invariantes);
- `DESIGN_SYSTEM.md` (si es visual);
- `ARCHITECTURE.md` (si es estructural);
- el documento de misión correspondiente (evidencia histórica).

No se reabre una decisión cerrada sin una razón nueva y explícita.

### Paso 5 — Verificar el estado real, no el recuerdo

Para producción:

```bash
curl -s https://griid.online/health
curl -s https://griid.online/ | grep likes999-build
curl -sSL -o /dev/null -w '%{http_code}\n' https://agente.griid.online/
```

Comparar `revision` con `git rev-parse HEAD`. No confundir “el push salió” con
“el despliegue llegó”.

### Paso 6 — Ejecutar la tarea

- Hacer cambios mínimos y localizados.
- No tocar producción, base de datos, VPS ni secretos sin autorización.
- No crear ramas nuevas si el propietario trabaja solo en `main`.
- No duplicar documentación: enlazar la existente.
- Añadir o actualizar pruebas cuando cambie comportamiento.

### Paso 7 — Actualizar el progreso

Al terminar:

- `DEVELOPMENT_STATUS.md`: qué cambió y qué sigue pendiente;
- `CHANGELOG.md`: entrada con fecha y commit;
- `NEXT_STEPS.md`: nuevas prioridades o bloqueos;
- `KNOWN_ISSUES.md`: errores nuevos, cerrados o deuda documental;
- `DESIGN_SYSTEM.md` si cambió una superficie visual;
- `ARCHITECTURE.md` si cambió una capa, ruta o dependencia.

### Paso 8 — Generar el resumen de continuidad

Añadir una entrada nueva en este archivo con la plantilla de §2. No borrar
entradas anteriores.

---

## 2. Plantilla de resumen de continuidad

```markdown
## YYYY-MM-DD — Título breve de la sesión

**Commit base:** `<sha>`
**Commit de cierre:** `<sha>` o `sin commit`
**Rama:** `main`
**Despliegue:** sí/no; URL y revisión verificada
**Cambios funcionales:** sí/no

### Objetivo
Una frase.

### Hecho
- Cambio 1.
- Cambio 2.

### Evidencia
- Tests: comando y resultado.
- Salud: `/health`, rutas y códigos.
- Capturas o revisión visual, si aplica.

### Decisiones
- Decisión tomada y por qué.

### Pendiente
- Qué queda y qué bloquea.

### Riesgos / notas
- Cualquier efecto colateral, deuda o cosa que no se debe repetir.

### Próximo paso recomendado
Una acción concreta.
```

---

## 3. Reglas de la bitácora

- Una entrada por sesión, no una por commit.
- Se escribe al final, con el estado real; no se planifica en pasado.
- Si no hubo cambios funcionales, se dice.
- Si no se ejecutaron pruebas, se dice.
- Si no se desplegó, se dice.
- No se guardan tokens, contraseñas, cookies, claves privadas ni datos
  personales.
- Los enlaces a documentos son preferibles a copiar su contenido.
- Las decisiones se registran con su motivo, no solo con su resultado.

---

## 4. Entradas

### 2026-11-22 — Kit visual v2: integración en superficies reales

**Commit base:** `3004d1e`
**Rama:** `main`
**Despliegue:** sí — VPS `64.225.121.178`, código v2 `3846aa2`; revisión viva en `/health`
**Cambios funcionales:** no (presentación y assets; sin tocar economía ni despacho)

#### Objetivo

Integrar el paquete visual v2 en las superficies que ya existen, sin romper la
CSP, la persistencia ni los flujos de cuenta.

#### Hecho

- 121 assets v2 copiados a `backend/app/static/design/noir/v2/`; validación
  automática de que todas las rutas referenciadas existen.
- `griid_assets.py`: `v2_url()`/`v2_img()` versionados con la revisión.
- Home, perfil propio/público, comunidad, explorar, planes, recompensas,
  ajustes, notificaciones y misiones usan el arte v2.
- Perfil: 16 avatares, 12 marcos con SVG superpuesto y 8 portadas; las claves
  guardadas no cambian.
- `settings_page.py`: iconos v2 monocromos incrustados con `currentColor`.
- Tests de markup, assets y tokens actualizados; `test_m75_plans` acepta arte
  del mismo origen.

#### Evidencia

- Suite completa: **100% en verde** (`pytest -q`, rc=0).
- `git diff --check`: sin errores.
- Respaldo previo en `/srv/backups/likes999-pre-3004d1e1-20261122T215353Z.tgz`
  (más DB y configuración de nginx).
- Despliegue: `/health` reporta la revisión viva; el código v2 es `3846aa2`.
  `/`, `/perfiles`, `/comunidad`, `/planes`, `/recompensas`, `/cuenta/ajustes`
  y los assets v2 responden 200.
- `agente.griid.online/` responde 200 y `griid-ai-agente` sigue `healthy`.
- No se tocaron Render, DNS, base de datos ni secretos.

#### Pendiente

- Revisión visual del propietario en dispositivos reales.
- Extender el kit a las superficies restantes por lotes.

### 2026-11-22 — Fase 2 GRIID Noir: perfil, marcos y colección

**Commit base:** `291743a` + cambios locales preservados
**Rama:** `main`
**Despliegue:** sí — VPS `64.225.121.178`, revisión `27630c5`
**Cambios funcionales:** no (solo presentación y validación)

#### Objetivo

Cerrar la integración visual Noir en el perfil sin tocar cuentas, economía ni
infraestructura.

#### Hecho

- `profile_page.py`: 8 avatares Noir con asset SVG, 4 marcos Noir, estantería
  de insignias/medallas y pickers de portada/avatar/marco por POST con CSRF.
- `chrome.py`: estilos `.noir-shelf-grid`, `.noir-chip`, pagehead/banner y
  corrección `.pfw .pcard{display:block}`; los avatares conservan 44 px.
- `tests/test_m115_noir_visual_integration.py`: 6 pruebas; incluye existencia
  de los 8 assets de la estantería y los invariantes de rejilla.
- Navegador local (Chromium/CDP): perfil logueado, rejilla de 4 columnas,
  avatares de 44 px y estantería sin imágenes rotas.
- 320 px: `scrollWidth == clientWidth` en `/`, `/comunidad`, `/explorar`,
  `/misiones`, `/recompensas`, `/planes`, `/cuenta`, `/cuenta/perfil`,
  `/perfiles`, `/buscar`, `/herramientas` y `/soporte`.

#### Pendiente

- Revisión del propietario del kit visual.
- Migrar las superficies restantes por lotes.

#### Evidencia

- Tests UI/layout: pasan.
- Suite completa: 5 fallos previos en el paquete Termux (`/portal/consulta`);
  no se tocaron esos archivos.
- `git diff --check`: sin errores.
- No se tocó producción, VPS, Render, DNS, base de datos ni secretos.


### 2026-11-22 — Fase 1 GRIID Noir: fundaciones visuales

**Commit base:** `291743a` + cambios locales preservados
**Rama:** `main`
**Despliegue:** no
**Cambios funcionales:** no

#### Objetivo

Iniciar el rediseño visual por las fundaciones compartidas y el shell, sin
tocar lógica de negocio ni infraestructura.

#### Hecho

- Se descargó y auditó `GRIID_Noir_Visual_Package_v1.zip` (SHA-256
  `1fe9406a...228bb2`); 9 archivos, sin implementación ni assets nuevos.
- Auditoría y matriz en `docs/GRIID_NOIR_PACKAGE_AUDIT.md`.
- `_NOIR_CSS` dentro de `chrome.PREMIUM_STYLE`: tokens `--griid-*`, Barlow
  Condensed en `--fcond`, header/dock táctiles y safe-area.
- Hooks `data-noir="home"`, `.griid-community`, `.griid-post`,
  `.griid-composer`, `data-noir="tabs"`.
- Clips con `.griid-video-frame`: `aspect-ratio:9/16` y
  `object-fit:contain`; sin recorte ni deformación.
- Capturas locales 320/360/390/430 de Home y Comunidad.
- Test nuevo `tests/test_m114_noir_foundation.py`.

#### Pendiente

- Revisión del propietario de la Fase 1.
- Migrar superficies restantes por lotes.
- Decidir si el dock mantiene Monedas o cambia a Comunidad; el ZIP y el código
  actual mantienen Monedas.

#### Evidencia

- Tests focalizados de UI: pasan.
- `git diff --check`: sin errores.
- No se tocó producción, VPS, Render, DNS, base de datos ni secretos.


### 2026-11-22 — Fase 7: Render como legado conservado

**Commit base:** `24682bd`
**Rama:** `main`
**Despliegue:** no
**Cambios funcionales:** no

#### Objetivo

Eliminar la dependencia operativa automática de Render sin eliminar la
infraestructura histórica.

#### Hecho

- `autoSync` del Blueprint `Likesgalaxy999`: `false`.
- `autoDeployTrigger` del servicio `likes999-galaxy`: `off`.
- Servicio no suspendido; Blueprint, 25 variables, 2 dominios e historial
  conservados.
- Documentación oficial: VPS única producción; GitHub repositorio/VCS;
  OpenHands desarrollo; Render secundaria conservada.
- Checklist de independencia creado en
  `docs/RENDER_INDEPENDENCE_CHECKLIST.md`.

#### Pendiente manual

- Inspeccionar y, si procede, revocar Deploy Hooks de LIKES999 en el dashboard.
- Desconectar el repositorio GitHub del servicio Render en el dashboard.
- No se intentaron endpoints no documentados ni sustitutos por API.

#### Evidencia

- `griid.online/health`: HTTP 200, `revision 24682bd`.
- `agente.griid.online/health`: HTTP 200.
- DNS de `griid.online`, `www.griid.online` y `agente.griid.online` apunta a
  `64.225.121.178`.
- Respaldo cifrado con SHA-256 verificado.
- No se modificó IAN, escuta-ai, DNS, VPS, base de datos ni certificados.
- No se hizo push, merge ni despliegue.


### 2026-11-22 — Sistema central de memoria y continuidad

**Commit base:** `24682bd`
**Commit de cierre:** commit de documentación de esta sesión (ver `git log -1`)
**Rama:** `main`
**Despliegue:** no
**Cambios funcionales:** no

#### Objetivo

Crear una fuente de verdad documental para que GRIID 2.0 se pueda retomar desde
ChatGPT, OpenHands o una sesión nueva sin perder decisiones ni avances.

#### Hecho

- Se auditó la documentación existente: `AGENTS.md`, `README.md`,
  `GALAXY-CORE-ARCHITECTURE.md`, `GALAXY.md`, misiones M70/M72/M76/M77/M95,
  `LIMITATIONS.md`, `BETA-READINESS.md`, entre otros.
- Se auditó el código real de rutas, páginas, diseño, datos, auth y despliegue.
- Se crearon los ocho documentos centrales:
  `PROJECT_MASTER.md`, `ARCHITECTURE.md`, `DESIGN_SYSTEM.md`,
  `DEVELOPMENT_STATUS.md`, `CHANGELOG.md`, `NEXT_STEPS.md`, `SESSION_LOG.md` y
  `KNOWN_ISSUES.md`.
- Se separó explícitamente lo implementado de lo parcial y de lo planificado.
- Se documentó el protocolo de inicio y cierre de sesión.

#### Evidencia

- No se modificó código funcional, base de datos, VPS ni producción.
- No se ejecutaron pruebas funcionales porque no hubo cambios de código.
- La documentación se contrastó contra el árbol en `24682bd`: rutas, módulos,
  tokens, configuración y despliegue.

#### Decisiones

- El código y los tests mandan sobre la documentación histórica.
- `AGENTS.md` sigue siendo la memoria técnica extensa; los documentos centrales
  son el índice y el estado.
- Los documentos de misión no se borran: se marcan como históricos cuando
  contradicen el código actual.
- No se inventan funcionalidades para “completar” la memoria de diseño.

#### Pendiente

- Revisión y aprobación del propietario.
- Decidir push; esta sesión no despliega.
- Reconciliar documentos históricos si se autoriza una pasada documental.
- Decidir el alcance de historias, 9:16 y torneos antes de implementarlos.

#### Riesgos / notas

- `LIMITATIONS.md`, `README.md`, `MISSION95_HOME_AND_BANNER.md` y algunas notas
  de `AGENTS.md` contienen afirmaciones desactualizadas. La referencia vigente es
  `DEVELOPMENT_STATUS.md` + código.
- El script de VPS depende de `.vps/docker-compose.yml`, que no está versionado
  en este árbol; es una dependencia del host.
- No se debe confundir el carrusel de “Cuentas oficiales” con un visor de
  historias efímeras.

#### Próximo paso recomendado

Revisar `PROJECT_MASTER.md` y `DEVELOPMENT_STATUS.md`, confirmar que el estado
descrito es correcto y decidir si se commitea el sistema documental en `main`.

### 2026-12-03 — T-46..T-50: cerrar el contrato real antes de capturar cuentas

**Commit base:** `e016832`
**Rama:** `feat/t0106-release`
**Despliegue:** no — sin push, sin merge, sin deploy (orden del propietario)

#### Objetivo

Dejar listo el camino a un proveedor real: saber si una captura basta (T-46),
validar la clave por descifrado (T-47), cerrar el contrato del refresco (T-48),
encadenar la API externa con el pool (T-49) y conectar el techo medido por
cuenta (T-50). Sin inventar entregas ni tocar producción.

#### Hecho

- `tools/capture_guide.py` v2: orden refresh → like ×2 → profile; explica
  Frida y por qué el backup no sirve si el refresco pide contraseña.
- `tools/capture_analyze.py` v2: `cifrado_estatico`/`cifrado_dinamico`,
  `refresh_pide_password` y exportación del cuerpo del like a un binario.
- `tools/cipher_key_check.py`: la clave solo es válida si descifra, el relleno
  cuadra, el protobuf parsea y trae UID destino. Nunca imprime clave ni claro.
- `app/guests/refresh.py` + `Endpoint.modo` (`token`/`credencial`): contraseña
  del invitado cifrada en `guest.guest_password`; sin contraseña la fila pasa a
  `revocada` con `guest:sin_password`, no se quema.
- `app/guests/chain.py` + `GUESTS_DELIVERY_CHAIN`: `external,pool`; sin clave se
  reduce a `pool`; un `incierto` externo no se reintenta; nunca `confirmado`.
  Estado de capas publicado en `boost.state()["provider"]["chain"]`.
- `likes_dia` en el CSV y `pool_health().techo_dia` por cuenta (default 4, tope
  100). Se documenta la desviación: un `min(4, likes_dia)` literal nunca podría
  elevar el techo, que es el objetivo de T-50.
- `send_likes` por defecto 30 con validador del techo de Garena (30×3 < 100).

#### Evidencia

- Suite completa: exit 0, sin `FAILED` (`/tmp/suite_t46b.log`).
- 41 pruebas nuevas en `test_t46`..`test_t50`; T-28 actualizado al orden v2.
- `bandit_gate.py`: 0 medio/alto, 35 bajos conocidos, exit 0.
- `npx tsc --noEmit` y `npm run build`: exit 0.

#### Pendiente

- Captura real del voluntario (HAR + clave) y ejecutar las tres herramientas.
- Proveedor externo autorizado: sin URL/clave, la cadena queda en `pool`.
- Push/merge/deploy: no autorizados en esta fase.
