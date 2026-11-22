# GRIID 2.0 — Documento maestro del proyecto

**Última actualización:** 2026-11-22
**Commit base de esta revisión:** `24682bd` (`main`)
**Estado:** documentación central creada; sin cambios funcionales ni despliegues en esta sesión.

> Este documento es la puerta de entrada y la fuente de verdad **documental** de
> GRIID 2.0. No sustituye al código ni a las pruebas: si hay contradicción,
> manda el código ejecutable y su test. Después, `AGENTS.md`; después, estos
> documentos. Los informes de misión son evidencia histórica, no estado actual.

---

## 1. Qué es GRIID 2.0

GRIID.online es una plataforma social y de herramientas para la comunidad de
Free Fire, con foco LATAM/Brasil. El repositorio conserva el nombre histórico
`likes999-galaxy` y el prefijo de entorno `LIKES999_*`, pero la marca visible es
**GRIID.online**. El cambio de nombre es deliberado y está centralizado en
`backend/app/brand.py`.

La plataforma combina:

- una **consola de consulta de UID** y perfil de jugador, de solo lectura;
- un **feed social** con publicaciones, imágenes, clips, reacciones, comentarios,
  seguidores y notificaciones;
- **perfiles** públicos y privados, con avatar, marco, portada, biografía y
  métricas reales del grafo social;
- un sistema de **créditos, misiones y recompensas** con libro de movimientos;
- un **explorador** de clips, creadores y secciones;
- páginas de **comunidad, historial, soporte, planes y herramientas**;
- una **economía de publicación** con cooldown, cupos y confirmación simulada.

Lo que **no** es hoy: no envía likes reales, no cobra dinero real, no tiene un
proveedor autorizado de likes, no tiene un motor de torneos y no tiene un visor
de historias efímeras completo. Ver `KNOWN_ISSUES.md`.

---

## 2. Invariantes que no se deben romper

1. **Nada se inventa.** Un dato ausente es `None`/“sin dato”, nunca `0`, nunca un
   valor de ejemplo sin etiqueta. Un perfil de muestra se declara
   `is_real_data: false`.
2. **Un `HTTP 200` o un `success: true` no confirman una entrega.** Solo una
   lectura independiente del contador, con identidad y región coincidentes,
   puede confirmar. El despacho real sigue bloqueado por diseño.
3. **La región no se adivina.** Si el clúster es ambiguo, se devuelve
   `region=null` con candidatas y el operador elige.
4. **La puerta de proveedores es fail-closed.** Un adaptador con efectos reales
   que no esté autorizado no envía, ni siquiera con `LIKES999_DRY_RUN=false`.
5. **No hay secretos en el repositorio.** Las claves viven en variables de
   entorno o en el gestor del despliegue. `.env` no se versiona.
6. **Las escrituras de usuario exigen sesión y CSRF.** Las lecturas públicas
   tienen cupo por IP.
7. **Una sola identidad visual.** La hoja compartida vive en
   `backend/app/chrome.py`; las páginas no declaran su propia paleta.
8. **Un adorno no tumba una superficie.** Un bloque decorativo (podio, banner)
   degrada su bloque, no devuelve un 500 en la página principal.

---

## 3. Estado actual en una pantalla

| Elemento | Valor verificado |
|---|---|
| Rama local/remota | `main` / `origin/main` |
| HEAD | `24682bd` — `fix(ui): ampliar cupo publico y pulir perfiles` |
| Versión de app | `0.6.0` (`backend/app/config.py`) |
| Backend | FastAPI + SQLAlchemy + SQLite |
| Frontend | HTML server-rendered en Python; sin SPA ni Jinja2 |
| Despacho de likes | `dry_run=true`, proveedor `simulated` |
| Perfil real | Fuente `remote-http` solo si el operador configura credenciales; si no, `fuente_no_configurada` |
| CI | pytest + smoke HTTP + Bandit + tests Android |
| Despliegue actual documentado | VPS `64.225.121.178`, `/srv/likes999-galaxy`, contenedor `likes999-backend`; `griid.online` |
| Arquitectura oficial | VPS = única producción; GitHub = repositorio/VCS; OpenHands = agente de desarrollo; Render = secundaria conservada, sin automatismos |
| Última revisión en vivo registrada | `24682bd` en `/health`; `agente.griid.online` sano |
| Cupo público | 600 lecturas/h y 120 escrituras/h por IP |

No se ha desplegado nada en esta sesión de documentación. Para saber qué corre
realmente, no se mira una captura: se consulta `/health` y se compara
`revision` con `git rev-parse HEAD`.

---

## 4. Mapa documental

### Documentos centrales

| Documento | Para qué sirve |
|---|---|
| `PROJECT_MASTER.md` | Este documento: propósito, invariantes, estado y orden de lectura. |
| `ARCHITECTURE.md` | Arquitectura real, capas, módulos, datos, autenticación y despliegue. |
| `DESIGN_SYSTEM.md` | Memoria de diseño: tokens, componentes y estado de cada superficie. |
| `DEVELOPMENT_STATUS.md` | Qué está hecho, qué está en curso y qué falta, con evidencia. |
| `CHANGELOG.md` | Historial curado de cambios relevantes. |
| `NEXT_STEPS.md` | Próximos pasos priorizados; no es una promesa de roadmap. |
| `SESSION_LOG.md` | Protocolo de continuidad y resumen de cada sesión. |
| `KNOWN_ISSUES.md` | Problemas, limitaciones y deuda documental activos. |
| `RENDER_LEGACY_REUSE.md` | Render como infraestructura secundaria conservada y procedimiento de reutilización manual. |
| `RENDER_INDEPENDENCE_CHECKLIST.md` | Comprobación de que GRIID funciona sin Render. |

### Documentos de referencia que no se deben duplicar

| Documento | Contenido |
|---|---|
| `../AGENTS.md` | Memoria técnica extensa del repositorio, reglas de contribución y lecciones caras. |
| `../README.md` | Presentación y arranque rápido. Puede tener cifras históricas. |
| `../SECURITY.md` | Modelo de seguridad, roles y secretos. |
| `GALAXY-CORE-ARCHITECTURE.md` | Arquitectura profunda de la capa GALAXY. |
| `GALAXY.md` | Explorador de perfiles y catálogo. |
| `MISSION70_PREMIUM_WEB_INTERFACE.md` | Interfaz premium y panel de vendedores. |
| `MISSION72_FINAL_POLISH.md` | Banners, accesibilidad y publicación. |
| `MISSION76_VISUAL_ADS.md` | Anuncios fail-closed y política visual. |
| `MISSION77_GALAXY_DASHBOARD_CACHE.md` | Panel Galaxy y caché `no-store`. |
| `MISSION95_HOME_AND_BANNER.md` | Banner oficial y podio fail-soft. |
| `LIMITATIONS.md` | Limitaciones históricas; algunas están desactualizadas. |
| `BETA-READINESS.md` | Criterios de beta privada. |
| `TEST-PROCEDURE.md` | Procedimiento de pruebas. |
| `BACKUP-POLICY.md` | Política de copias. |
| `PROVIDER-AUTHORIZATION.md` | Vías legítimas de autorización de proveedores. |

Los documentos de misión son **evidencia histórica**. No se borran ni se
reescriben para que parezcan actuales; si una decisión cambia, se registra en
`CHANGELOG.md`, `DEVELOPMENT_STATUS.md` y `SESSION_LOG.md`.

---

## 5. Orden de lectura para una sesión nueva

1. `PROJECT_MASTER.md` (este documento).
2. `DEVELOPMENT_STATUS.md` y `NEXT_STEPS.md`.
3. `KNOWN_ISSUES.md`.
4. Última entrada de `SESSION_LOG.md`.
5. `ARCHITECTURE.md` y `DESIGN_SYSTEM.md` si se va a tocar código o UI.
6. `AGENTS.md` para las reglas técnicas y las trampas ya pagadas.
7. `git status`, `git branch --show-current` y `git log -1 --oneline`.

No se propone un cambio funcional hasta contrastarlo con el código y los tests.

---

## 6. Decisiones de producto ya aprobadas

Estas decisiones están respaldadas por código, pruebas o documentos existentes;
no son una lista de deseos:

- **Marca GRIID.online, repositorio `likes999-galaxy`.** El prefijo
  `LIKES999_*` se conserva para no romper el despliegue.
- **Consola única en `/`.** `/galaxy` y `/index` son alias que redirigen a la
  raíz. `/consulta` sirve la misma consola. No se crean copias de la vista.
- **Feed completo en `/comunidad`.** La portada puede mostrar solo comunicados
  oficiales; el muro completo vive en Comunidad.
- **Perfil propio en `/perfiles` y perfil público en `/u/{id}`.** Son
  superficies distintas, con permisos distintos.
- **Navegación inferior de cinco destinos:** Inicio, Explorar, Publicar,
  Monedas, Perfil. La fuente única es `chrome.bottom_nav`.
- **Créditos, no dinero real.** El saldo se mide en créditos; los planes y el
  cobro real siguen apagados.
- **Anuncios apagados por defecto.** Solo se encienden con configuración
  explícita y CSP acotada.
- **Sin proveedor real de likes.** La puerta de despacho sigue cerrada.

---

## 7. Cómo recuperar el contexto desde ChatGPT

Prompt mínimo recomendado:

```text
Proyecto GRIID 2.0 (repo likes999-galaxy, rama main).
Lee en este orden: docs/PROJECT_MASTER.md, docs/DEVELOPMENT_STATUS.md,
docs/NEXT_STEPS.md, docs/KNOWN_ISSUES.md y la última entrada de
docs/SESSION_LOG.md. Después revisa git log -1 y el código real antes de
proponer cambios. No inventes funcionalidades ni decisiones. Distingue siempre
"implementado" de "planificado". No toques producción ni secretos.
```

Para una revisión técnica, añade `docs/ARCHITECTURE.md` y `AGENTS.md`. Para una
revisión visual, añade `docs/DESIGN_SYSTEM.md`.

---

## 8. Regla de mantenimiento

Cada sesión que cambie el proyecto debe terminar con:

- `DEVELOPMENT_STATUS.md` actualizado;
- `CHANGELOG.md` con el cambio relevante;
- `NEXT_STEPS.md` con lo que queda;
- `KNOWN_ISSUES.md` con errores nuevos o cerrados;
- una entrada nueva en `SESSION_LOG.md`;
- `AGENTS.md` actualizado solo si se aprendió una regla técnica duradera.

Si no hubo cambios funcionales, se registra igualmente la sesión y se dice
explícitamente “sin cambios funcionales”.
