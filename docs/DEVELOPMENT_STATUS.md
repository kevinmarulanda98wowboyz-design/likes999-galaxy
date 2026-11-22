# GRIID 2.0 — Estado del desarrollo

**Última actualización:** 2026-11-22
**Commit de referencia:** `3846aa2`
**Rama:** `main`
**Despliegue realizado en esta sesión:** sí — VPS `64.225.121.178`; revisión viva en `/health` (código v2 `3846aa2`)

> Estado verificado contra el árbol de trabajo y el historial de git. Donde no
> hay evidencia, se dice “no verificado”; no se rellena con una suposición.

---

## 1. Resumen ejecutivo

GRIID 2.0 tiene una base funcional amplia: consola de UID, feed social,
perfiles, comunidad, créditos, misiones, clips, explorador, historial y
navegación móvil. La identidad visual está unificada y el sitio se sirve como
HTML generado en Python, sin SPA.

Los bloqueos de producto siguen siendo los mismos:

- no hay proveedor autorizado de likes ni despacho real;
- no hay proveedor real de perfiles configurado por defecto;
- no hay cobro real;
- no hay motor de torneos;
- no hay visor de historias efímeras ni reproducción 9:16 forzada;
- la persistencia es SQLite y el almacenamiento de media es local.

La documentación central se crea en esta sesión para que estos hechos no se
pierdan entre conversaciones.

---

## 2. Estado por área

| Área | Estado | Evidencia / notas |
|---|---|---|
| Consola de UID | **Implementada** | `/`, `/consulta`; `/galaxy` y `/index` redirigen. `galaxy_app.py`. |
| Perfil propio | **Implementado** | `/perfiles`; pestañas y editores. `galaxy_app.profiles_page`, `profile_page.py`. |
| Perfil público | **Implementado** | `/u/{id}`; seguir, privacidad, métricas reales. `community_pages.profile_public_page`. |
| Feed social | **Implementado** | `/comunidad`; publicar, media, reacciones, comentarios, guardar, compartir. `feed_page.py`, `social_feed.py`. |
| Historias | **Parcial** | Carrusel de cuentas oficiales en `/explorar`; no hay visor efímero. |
| Videos verticales | **Parcial** | Clips de 30 s y tarjetas 9/13; no hay recorte 9:16 ni reproductor vertical forzado. |
| Comunidad | **Implementada** | `/comunidad`, `/directorio`, `/soporte`, `/notificaciones`. |
| Torneos | **Placeholder honesto** | `/torneos` declara que no hay eventos; no hay motor. |
| Monedas / créditos | **Implementado** | Libro de movimientos, anuncios, misiones. `credits.py`. |
| Recompensas / misiones | **Implementado** | `/misiones`, `/recompensas`; progreso medido. `missions.py`. |
| Explorador | **Implementado** | `/explorar`; buscador, chips, cuentas, clips. `griid2_pages.explore_page`. |
| Historial | **Implementado** | `/historial`; solicitudes y créditos propios. `community_pages.history_page`. |
| Navegación | **Implementada** | Cabecera + barra inferior de cinco destinos. `chrome.bottom_nav`. |
| Panel admin | **Implementado** | `/admin` con Basic; no se tocó en esta sesión. |
| Portal anónimo | **Implementado** | `/portal`; flujo por token, sin despacho real. |
| Panel de vendedores | **Implementado** | `/vendedores`; API Key propia, licencia y cuota. |
| API JSON | **Implementada** | `/api/*` y alias `/api/v1/*`; auth por rol. |
| Android | **Existe** | App Kotlin/Compose; pruebas unitarias en CI. Prueba física pendiente. |
| Postgres | **No implementado** | `PostgresRepository` lanza `RepositoryNotImplemented`. |
| Despacho real de likes | **Bloqueado por diseño** | `dry_run=true`, proveedor `simulated`, puerta fail-closed. |
| Cobro real | **Apagado** | `PAYMENTS_ENABLED=false` por defecto; sin proveedor autorizado. |
| Anuncios reales | **Apagados** | `ADS_ENABLED=false`; solo slots propios/etiquetados. |

---

## 3. Lo que se cerró recientemente

### 2026-11-22 — Kit visual Noir v2 (`3846aa2`)

- Se incorporaron **121 assets v2** en `backend/app/static/design/noir/v2/`:
  16 retratos, 12 marcos, 8 portadas, banners, iconos, insignias, medallas,
  monedas, cofres y fondos. Todo se sirve desde `/static`; no hay hosts
  externos ni peticiones a CDN.
- `griid_assets.py` expone `v2_url()` y `v2_img()` con la revisión del
  despliegue como marca de caché.
- Home: pasarela visual a perfiles, misiones, recompensas y planes, y franja
  de personajes; se colocan **después** del Salón de la Fama para no desplazar
  el contenido principal.
- Perfil propio y público: nueva cabecera `pfhero`/`pfid`/`pfav`/`pfstats`,
  16 avatares, 12 marcos y 8 portadas con arte SVG superpuesto.
- Comunidad, explorar, planes, recompensas, ajustes, notificaciones y misiones
  usan banners, iconos y arte v2; la CSP sigue cerrada y los iconos de Ajustes
  se incrustan como SVG con `currentColor`.
- Tests: se actualizaron expectativas de markup y de assets; `test_m75_plans`
  permite `<img>` del mismo origen y los `TOKEN_RE` del portal exigen límites
  de palabra para no confundir variables CSS con tokens de 43 caracteres.
- **Suite completa: 100% en verde**. El código v2 se desplegó como revisión
  `3846aa2`; `griid.online/health` y `agente.griid.online/` responden 200. La
  revisión viva se consulta siempre en `/health`.
- Sin cambios en economía, cuentas, despacho, Render, DNS ni base de datos.

### 2026-11-22 — `24682bd`

- Cupo público elevado a **600 lecturas/h** y **120 escrituras/h** por IP para
  evitar el `429` que bloqueaba la navegación normal.
- El `429` incluye `Retry-After`.
- `/perfiles` usa el retrato PNG por defecto en la ficha y el CSS ajusta
  avatares SVG/PNG.
- Pestañas de perfil en una sola fila en móvil.
- Aire bajo el buscador de `/explorar`.
- Moneda 3D a 28 px con brillo, sin tapar contenido.
- Tests de cabecera obsoletos actualizados.

### 2026-11-22 — `ae41073`

- Cabecera, ajustes y anchos de consola unificados.

### 2026-11-22 — `4794dcc`

- Script reproducible de despliegue al VPS.

### 2026-11-22 — `30cd44f`

- Kit GRIID 2.0 aplicado con datos reales.

### 2026-11-02 / 11-03

- Interfaz AAA, moneda holográfica, podio cinematográfico (`763f011`).
- Auto-seeding opt-in y ajustes de layout (`9abddab`, `903afe1`).
- La raíz sirve la consola y unifica la superficie pública (`8b4a756`).

El historial completo y curado está en `CHANGELOG.md`.

---

## 4. Pruebas y verificación

### Última ejecución registrada

- Suite completa de backend: **sin fallos** en `24682bd`.
- Tests dirigidos de UI/perfil/rate limit: **verdes**.
- Smoke HTTP: cubierto por CI (`backend/scripts/smoke.sh`).
- Bandit: cubierto por CI (`backend/scripts/bandit_gate.py`).
- Android: tests unitarios en CI; prueba en dispositivo físico pendiente.

### Estado en vivo registrado

En la última verificación de la sesión anterior:

- `/health` devolvió `revision: 24682bd`, `dry_run: true`,
  `provider: simulated`.
- `likes999-backend` estaba `running healthy`.
- `/perfiles` respondió 80 veces seguidas con `200`.
- `/`, `/explorar`, `/perfiles`, `/comunidad`, `/cuenta/ajustes` respondieron
  `200`.
- `agente.griid.online` redirigió a `/canvas/` y terminó en `200`.
- `griid-ai-agente` estaba `healthy`.

**No se ha vuelto a desplegar ni a modificar producción en esta sesión.** Para
confirmar el estado actual, repetir las comprobaciones de `ARCHITECTURE.md` §7.

---

## 5. Trabajo en curso

- Mantener la documentación central sincronizada con el código.
- Revisar y aprobar el sistema documental; el commit local se hace en esta
  sesión y el push queda pendiente de autorización.
- Decidir si se corrige la deuda documental histórica (`LIMITATIONS.md`,
  `README.md`, notas de misiones) o se deja marcada como histórica.
- Decidir el alcance real de historias, 9:16 y torneos antes de implementarlos.

No hay una funcionalidad a medio implementar que se esté presentando como
terminada. Lo que es parcial está marcado como parcial.

---

## 6. Lo que no está implementado

- Proveedor autorizado de likes y despacho real.
- Fuente real de perfiles configurada y verificada en producción.
- Cobro real y retiro de saldo.
- Motor de torneos.
- Visor de historias efímeras.
- Recorte/reproducción 9:16 forzada.
- Postgres operativo, Redis o cola distribuida.
- CDN/almacenamiento de objetos para media.
- Backups automáticos programados.
- Prueba física Android en esta línea de trabajo.

Ver `KNOWN_ISSUES.md` para el detalle y el impacto.

---

## 7. Cómo verificar sin desplegar

```bash
cd backend
python -m pytest -q
bash scripts/smoke.sh
python scripts/bandit_gate.py
```

Para una comprobación de solo lectura en vivo:

```bash
curl -s https://griid.online/health
curl -s https://griid.online/ | grep likes999-build
curl -sSL -o /dev/null -w '%{http_code}\n' https://agente.griid.online/
```

No ejecutar despliegues ni cambiar variables del VPS sin autorización del
propietario.
