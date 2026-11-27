# GRIID 2.0 — Problemas conocidos y deuda

**Última actualización:** 2026-11-22
**Commit de referencia:** `24682bd`

> “Conocido” no significa “roto”. Algunos puntos son decisiones de diseño
> (el despacho real está bloqueado a propósito); otros son deuda real. Se separan
> para que una sesión futura no “arregle” una invariante por error.

---

## 1. Tabla de estado

| ID | Severidad | Estado | Problema | Impacto |
|---|---|---|---|---|
| KI-01 | Crítica (por diseño) | Abierto | No hay proveedor autorizado de likes; el despacho real está bloqueado. | No se pueden entregar likes reales. Es una decisión de seguridad, no un bug. |
| KI-02 | Alta | Abierto | La fuente real de perfiles no está configurada por defecto. | Sin credenciales, la consola responde `fuente_no_configurada`; no inventa un perfil. |
| KI-03 | Alta | Abierto | SQLite y un solo host; Postgres no está implementado. | No hay escala horizontal ni alta disponibilidad real. |
| KI-04 | Alta | Abierto | La media se guarda en disco local, sin CDN ni retención automática. | En un disco efímero se pierde al redesplegar; no hay ciclo de vida. |
| KI-05 | Alta | Abierto | Backups automáticos no programados. | La política existe, pero depende del operador. |
| KI-06 | Media | Abierto | No hay motor de torneos. | `/torneos` es un estado vacío honesto; no hay inscripción, brackets ni premios. |
| KI-07 | Media | Abierto | No hay visor de historias efímeras. | Solo existe el carrusel de cuentas oficiales en `/explorar`. |
| KI-08 | Media | Abierto | No hay 9:16 forzado ni reproductor vertical. | Las tarjetas usan 9/13 y el `<video>` respeta el tamaño natural. |
| KI-09 | Media | Abierto | La duración del clip no se valida en servidor. | El tope de 30 s se comprueba en cliente; el servidor solo acota tamaño/formato. |
| KI-10 | Media | Abierto | Rate limit por IP, no distribuido. | Suficiente para un host; no es un WAF ni cubre múltiples hosts. |
| KI-11 | Media | Abierto | Documentación histórica desactualizada. | `LIMITATIONS.md`, `README.md`, `MISSION95_HOME_AND_BANNER.md` y notas de `AGENTS.md` pueden contradecir el código. |
| KI-12 | Media | Abierto | `main.py` concentra rutas y composición. | Dificulta navegar y testear; separar en routers es una decisión futura. |
| KI-13 | Baja | Abierto | `.vps/docker-compose.yml` no está versionado. | El script de VPS depende de un archivo del host; hay que preservarlo. |
| KI-14 | Baja | Abierto | Barlow Condensed se carga pero no se usa en `--fcond`. | Peso de fuentes innecesario; no afecta la funcionalidad. |
| KI-15 | Baja | Abierto | Cifras de pruebas en README pueden ser históricas. | No usar el README como estado actual; usar la última ejecución registrada. |
| KI-16 | Media | Abierto | Render conserva el repositorio conectado y Deploy Hooks sin verificar. | Auto-Deploy/Auto-Sync están off, pero un hook activo podría disparar un deploy manual. Requiere dashboard. |

---

## 2. Detalle

### KI-01 — Despacho real bloqueado por diseño

No existe un proveedor autorizado. El único proveedor activo es `simulated`.
La puerta `dispatch_allowed()` es fail-closed: un adaptador con efectos reales
que no esté autorizado no envía, ni siquiera con `LIKES999_DRY_RUN=false`.

**No “arreglar” esto relajando la puerta.** La vía es un proveedor legítimo con
autorización escrita y evidencia medida; ver `PROVIDER-AUTHORIZATION.md` y
`AGENTS.md`.

### KI-02 — Fuente real de perfiles

`render.yaml` pide `remote-http`, pero sin `LIKES999_PROFILE_API_BASE_URL` y
`LIKES999_PROFILE_API_KEY` la fuente queda inerte. La respuesta correcta es
`fuente_no_configurada`, no un perfil de ejemplo.

La fuente `offline-sample` solo conoce UIDs de demostración y se etiqueta
`is_real_data: false`. No presentar sus datos como un jugador real.

### KI-03 — Persistencia

`app/db.py` solo admite SQLite. `PostgresRepository` existe pero lanza
`RepositoryNotImplemented`; un DSN no SQLite se rechaza al arrancar. No hay
degradación silenciosa.

### KI-04 — Media

Las imágenes y clips se guardan en `/static/uploads/` con nombre generado por el
servidor y validación por magic bytes. El directorio físico se configura con
`LIKES999_UPLOADS_DIR`: vacío conserva `backend/app/static/uploads`; en el VPS
se usa `/data/uploads` dentro del volumen persistente. No hay CDN, cuota por
usuario ni limpieza automática. Si la variable no apunta al volumen, el
contenido desaparece al redesplegar; además debe incluirse en el backup. Los
fallos internos de disco o permisos se devuelven como 5xx y se registran como
error operativo, no como archivo inválido.

### KI-05 — Backups

`backend/scripts/backup_db.py` y `BACKUP-POLICY.md` existen, pero la ejecución
programada y la retención dependen del operador. No se ha automatizado en esta
línea de trabajo.

### KI-06 — Torneos

`/torneos` muestra un estado vacío explícito: no hay torneos registrados. No hay
modelo, inscripción, brackets, resultados ni premios. No rellenar con datos de
ejemplo.

### KI-07 — Historias

`griid2_pages._stories()` pinta una tira de **Cuentas oficiales** con enlace al
perfil. No es un visor de historias: no hay secuencia, progreso, caducidad ni
publicación temporal.

### KI-08 — 9:16

Las tarjetas de clip usan `aspect-ratio: 9/13`. El feed usa un `<video>` nativo
con `max-height: 70vh`. No hay recorte forzado, `object-fit` vertical ni scroll
snap a pantalla completa.

### KI-09 — Duración del clip

`uploads.store_video()` valida tamaño y formato, pero no decodifica el
contenedor. El límite de 30 s se aplica en el cliente. Un cliente malicioso
podría subir un video más largo si respeta tamaño y formato.

### KI-10 — Rate limit

El contador es persistente y atómico (`rate_limit_counters`), compartido entre
workers del mismo host. No es distribuido entre hosts y no sustituye un WAF/CDN.
La IP solo honra `X-Forwarded-For` con `LIKES999_TRUST_FORWARDED_FOR=true`.

Cupo actual por defecto: 600 lecturas/h y 120 escrituras/h por IP.

### KI-11 — Deriva documental

Ejemplos concretos:

- `LIMITATIONS.md` afirma que el rate limit es en memoria; el código actual usa
  la base.
- `MISSION95_HOME_AND_BANNER.md` describe una Home separada; el código sirve la
  consola en `/` y `/galaxy` redirige.
- `AGENTS.md` menciona una paleta menta de M83; el código actual usa carbón y
  dorado.
- `README.md` puede contener un número de pruebas anterior.

La referencia vigente es `DEVELOPMENT_STATUS.md` + código + tests. No se borran
los documentos históricos; se marcan como históricos o se actualizan con
autorización.

### KI-12 — Monolito de rutas

`backend/app/main.py` contiene la app, los middlewares y cientos de rutas. Es
funcional, pero complica la navegación y el test aislado. Una separación en
routers exige una tarea de arquitectura planificada, no un refactor impulsivo.

### KI-13 — Compose del VPS

`scripts/deploy-vps.sh` usa `.vps/docker-compose.yml`, que no está en este árbol
(probablemente ignorado o presente solo en el host). Si se pierde, el script no
puede desplegar. No se debe asumir que el repositorio contiene toda la
configuración del VPS.

### KI-14 — Fuente Barlow

Se descargan archivos Barlow Condensed, pero `--fcond` resuelve a Inter. Es deuda
de peso y coherencia tipográfica; no cambia el layout.

### KI-15 — Cifras históricas

El README dice “232 pruebas”. Esa cifra puede haber cambiado. Para el estado
actual, ejecutar la suite y registrar el resultado en
`DEVELOPMENT_STATUS.md`; no citar el README como si fuera un reporte fresco.

### KI-16 — Render conserva conexión histórica

`autoDeployTrigger` y `autoSync` están desactivados, por lo que un push a `main`
no despliega en Render. Sin embargo, el servicio todavía muestra el repositorio
`likes999-galaxy` conectado y no se pudieron inspeccionar los Deploy Hooks desde
la API.

Riesgo residual: un Deploy Hook activo podría iniciar un deploy manual. No se
revocó nada sin verificar consumidores. La resolución requiere el dashboard:
Settings → Deploy Hook y Settings → Build & Deploy → Repository → Disconnect.

---

## 3. Riesgos cerrados que no hay que reabrir

- Exposición del backend sin autenticación: cerrado con API Key + roles y panel
  Basic.
- Fuga de claves API en la base: solo se guarda HMAC con pepper.
- XSS por subida de archivo: tipo por magic bytes y nombre generado.
- CSRF en escrituras: token verificado.
- Sesiones revocables: tabla `revoked_sessions`.
- Deploy que sirve un commit viejo: `/health` publica `revision` y el HTML lleva
  marcador de build.
- HTML cacheado con nonce viejo: `Cache-Control: no-store`.
- Un adorno tumba la portada: podio fail-soft.

---

## 4. Cómo reportar un problema nuevo

Añadir una fila a la tabla con:

- ID nuevo (`KI-16`, …);
- severidad (`Crítica`, `Alta`, `Media`, `Baja`);
- estado (`Abierto`, `Mitigado`, `Cerrado`);
- problema e impacto;
- evidencia (ruta, test, respuesta HTTP o commit).

Si se cierra, no borrar la fila: cambiar el estado y explicar la mitigación. La
historia de un fallo es útil para no repetirlo.
