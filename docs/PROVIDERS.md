# Comparativa de proveedores

**Fecha:** 2026-10-27

> **Actualización 2026-12-11 — Regla 86.** La clasificación histórica de esta
> página se conserva como investigación, pero ya no es la puerta de integración.
> `limitelike`, `likesff`, `likeff` y `likesffx` son **Tier B**: la credencial es
> del usuario final y se autorizan por defecto con la evidencia de
> `docs/wire/evidence/<proveedor>/<fecha>/README.md`. `hyperlikesff` es **Tier C**
> y sigue bloqueado por falta de `MIRROR_HYPERLIKESFF_KEY`, no por permiso.
> El registro operativo vive en `config/providers.yaml` y
> `backend/app/providers/tier_registry.py`; el router solo confirma con baseline
> y delta medidos (`likes_after > likes_before`). Un 2xx nunca basta.
>
> API: `GET /api/providers/tiers` (VIEWER) lista Tier, `ready`, `missing` y la
> referencia de evidencia. `POST /api/providers/tiers/route` (OPERATOR) recibe
> `{uid, region, operation_id}` y solo despacha por adaptadores listos; sin
> baseline independiente devuelve `sin_baseline`/`no_confirmado`, nunca `ok`.

Clasificación usada (ver `docs/RESEARCH.md`, §2):

- **Verificado por nosotros:** comprobado con evidencia reproducible.
- **Reportado:** afirmado por la fuente, no comprobado.
- **No verificado:** sin evidencia.

> Ninguno de los candidatos fue integrado ni probado con envío real, porque
> hacerlo violaría los ToS de Garena y las reglas de seguridad del encargo.
> Las columnas "Estado" y "API" reflejan la documentación pública observable,
> no una prueba de funcionamiento.

| Proveedor / proyecto | Tipo | API pública | Código de envío auditable | Regiones | Estado | Licencia / ToS | Confianza |
|---|---|---|---|---|---|---|---|
| `likesff.com.br` | Revendedor web (BR) | No documentada | No aplica (SaaS cerrado) | BR (reportado) | Reportado activo | ToS del sitio; no autoriza integración ni lo respalda Garena | Baja |
| `nyckson06/likesff-v2` | Repo de tercero | — | **No** (solo README) | — | Plantilla | **MIT** (`comunidade7x`) | Auditado |
| `suyogdubey/free-api-like2` | Repo de tercero | — | **No** (falta el paquete `app/`) | — | Roto | Sin licencia | Auditado |
| `freefire-dev/FF_Likes` | Repo de tercero | — | **No** (solo README + imágenes) | — | Documentación | Sin licencia | Auditado |
| `CebolinhaWiz/free-fire-api` | Repo de tercero | Revende una API de pago | **Sí, de pago** (clave por Telegram) | Mapeo de clústeres (baja confianza) | Revendedor | Sin licencia; su README avisa de que los ejemplos no son reales | Auditado |
| `api.freefirelike.com` | API comercial | Sí, con credenciales de pago | No | No documentado | No verificado | Sin ToS públicos de reventa | Baja |
| `Boubarad/free-api-like-freefire` | Repo de tercero | — | **Sí, pero inseguro e inservible** | No documentado | **Comprometido** (credenciales y clave AES públicas) | Sin licencia | Auditado |
| `mrjackff/FreeFire-Like-API` | Repo de tercero | — | **Sí, pero inseguro e inservible** | No documentado | **Caído** (dependencia externa con HTTP 402) | Sin licencia | Auditado |
| **`legacyc7.com.br` ("LegacyC7 Loja")** | Tienda BR (revendedor) | **No** (8 rutas probadas: 404) | No aplica (SaaS cerrado) | BR (reportado) | Activo (2026-10-27) | ToS de tienda; **no** autoriza integración; opera con "contas bot" | Auditado |
| **`hyperlikesff.com` ("HyperLikes")** | Revendedor con **API documentada** | **Sí, documentada** (`/docs`), de pago por `key` | No aplica (SaaS cerrado, panel propio) | **US, NA, SAC, BR** (en `/terminos`) | Activo (2026-10-28) | ToS propios; **prohíben** el abuso y **no** autorizan reventa ni integración; no afiliado a Garena | Documentado |
| **"Legacy7" / "Legacy 7"** | **No identificado con certeza** | — | — | — | — | — | **Candidato: LegacyC7** (confianza media) |
| **`simulated` (este proyecto)** | Adaptador interno | Sí (local) | Sí, es el propio código | BR, SAC, US, NA | Activo | Código propio del repo | **Alta** |

> El candidato "LegacyC7" se documenta en detalle en
> `docs/LEGACYC7-RESEARCH.md`. **No hay evidencia independiente** de que sea el
> mismo servicio que el usuario recuerda como "Legacy7"; solo coinciden en el
> nombre. No se integra.

### Detalle del hallazgo crítico: la familia `mrjackff` / `Boubarad`

Son los **únicos** candidatos con código de envío real, y precisamente por eso
son los más peligrosos. La auditoría (2026-10-27) encontró:

- **`mrjackff/FreeFire-Like-API`**: 51 pares de credenciales de cuentas de
  invitado de terceros en `config/*.json`; clave AES y su IV incrustados en
  `crypto_utils.py` (`key = b'...'`, `iv = b'...'`); dependencia de
  `jwt-maker.vercel.app`, que hoy responde **HTTP 402**.
- **`Boubarad/free-api-like-freefire`**: 35 pares de credenciales; la **misma**
  clave AES incrustada; créditos a `t.me/nopethug` y autoría de `paulafredo`
  (misma familia). Envía a `*/LikeProfile` con cuentas de invitado.
- Ambos **envían UID + contraseña** del jugador a un tercero, lo que rompe el
  requisito de "sin contraseña" del encargo.

Conclusión: **no se reproducen, no se integran y no se usan como referencia de
endpoints**. Solo se documentan como evidencia negativa. Los pares de
credenciales hallados **no se copian** a este proyecto en ninguna forma.

### Detalle: `hyperlikesff.com` ("HyperLikes")

Único candidato de la lista con **documentación pública de API**. Se auditó
**solo en lectura** el 2026-10-28 (ver `docs/evidence/hyperlikesff-public-probe.md`
y `docs/HYPERLIKESFF-RESEARCH.md`).

- **Contrato declarado** en `/docs`: base `https://hyperlikesff.com/api/v1`;
  `GET /api/v1/like?key=…&target=<UID>&region=…` (envío) y
  `GET /api/v1/check?key=…` (consultar la key). Cada envío = **220 likes**; el
  mismo UID se puede reusar cada **24 h**.
- **Regiones** según `/terminos`: **US, NA, SAC y BR** únicamente. La home
  afirma "todo el mundo", pero los términos lo acotan: se toma la fuente
  restrictiva.
- **Credencial**: una `key` de pago, con cupo diario según plan (25/50/100
  envíos/día, 30 días). El conteo diario se reinicia a las 19:00 hora de
  Colombia.
- **Por qué NO se integra:** (1) es un servicio de reventa **no afiliado a
  Garena** y sus términos **no autorizan** integración ni reventa; (2) prohíben
  explícitamente el uso indebido de su API; (3) exige pago por adelantado y sus
  términos excluyen reembolsos; (4) no hay evidencia independiente de entrega.
  No cumple los cinco criterios de integración de esta página.

> Nota de nombres: `hyperlikesff.com` **no** es el proyecto "HYPER LIKE APP"
> (Discord `discord.gg/hyperultra`) documentado en `docs/HYPERLIKE-RESEARCH.md`.
> Son dominios y comunidades distintos.



## Criterios que debe cumplir un proveedor para poder integrarse

Para añadir un adaptador real en `backend/app/providers/`, el servicio debe
cumplir **todos** estos puntos, documentados y revisados:

1. API pública con documentación oficial y estable.
2. Condiciones de uso que **permitan explícitamente** este uso e integración.
3. Método que **no** requiera eludir autenticación, CAPTCHA ni antiabuso.
4. Que no dependa de cuentas de terceros ni de granjas de cuentas-bot.
5. Un mecanismo de **lectura** del contador para poder verificar (antes/después).

La lista histórica no es la puerta actual. El registro operativo de
`config/providers.yaml` ya declara cuatro Tier B (`limitelike`, `likesff`,
`likeff`, `likesffx`) con credencial del usuario y evidencia; `likeff` ya tiene
adaptador mínimo y ninguno confirma cobro sin baseline/delta medido por Garena.
`hyperlikesff` sigue Tier C por falta de `MIRROR_HYPERLIKESFF_KEY`.

## Cómo se hace cumplir el contrato (Fase 3)

El contrato está codificado, no solo documentado. Ver
`docs/PROVIDER-AUDIT.md` §3 para el detalle y
`backend/tests/test_provider_integration.py` para las pruebas:

- `register()` rechaza adaptadores que pidan la contraseña del jugador o que se
  declaren autorizados sin una referencia de autorización.
- `dispatch_allowed()` es la puerta *fail-closed*: un adaptador con efectos
  reales que no esté autorizado nunca envía, ni con `LIKES999_DRY_RUN=false`.
- `TemplateLikeProvider` es el esqueleto para un futuro proveedor: sin endpoints
  y deshabilitado, no puede hacer una sola petición.
