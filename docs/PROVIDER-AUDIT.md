# Auditoría de proveedores y contrato de integración

**Fecha:** 2026-10-27
**Alcance:** registro de auditoría de cada candidato, más el contrato técnico que
debe cumplir un proveedor para poder integrarse en Fase 3.

Complementa a `docs/PROVIDERS.md` (tabla comparativa) y a
`docs/LEGACYC7-RESEARCH.md` (informe del candidato "Legacy7").

> **Nada de esto está integrado.** El envío real sigue desactivado. Ningún
> candidato cumple hoy el contrato de la sección 3.

---

## 1. Método

Para cada candidato: clonar/descargar, leer README, licencia, configuración,
dependencias y **código real**; distinguir documentación de implementación;
buscar endpoints, credenciales y claves incrustadas; comprobar si sigue vivo.
Cuando algo no se pudo comprobar, se marca como no verificado en lugar de
suponerlo.

Reglas aplicadas durante toda la auditoría:

- No se copiaron credenciales, claves ni tokens hallados en repos de terceros.
- No se llamó a ningún endpoint de envío.
- No se registró en ningún servicio de pago.
- No se probó ningún UID que no fuera de prueba y declarado.

---

## 2. Registro por candidato

### 2.1 `nyckson06/likesff-v2` — auditado

- **Contenido real:** solo `README.md` y `LICENSE`. **No hay código.**
- **Licencia:** **MIT**, © 2025 `comunidade7x` (corrige una nota previa nuestra
  que decía "sin licencia").
- **Endpoint documentado:** `GET https://botlikesff.rexapi.com.br/api/v2/likes?uid=...`
  (de un tercero, no del repo).
- **Estado del endpoint:** **caído.** El DNS de `botlikesff.rexapi.com.br` no
  resuelve (2026-10-27); `rexapi.com.br` no figura en RDAP `.br`.
- **Pista:** menciona al dev `@Regiis7x` (ver `docs/LEGACYC7-RESEARCH.md` §3).
- **Conclusión:** documentación, no implementación. No integrable.

### 2.2 `suyogdubey/free-api-like2` — auditado

- **Contenido real:** copia parcial de otro proyecto; falta el paquete `app/`
  que `wsgi.py` importa. **No arranca.**
- **Licencia:** ninguna.
- **Conclusión:** roto. No integrable.

### 2.3 `freefire-dev/FF_Likes` — auditado

- **Contenido real:** solo `README.md` e imágenes; apunta a un sitio externo
  (`fflikes.freefire.dev`). **No hay código.**
- **Licencia:** ninguna.
- **Conclusión:** documentación. No integrable.

### 2.4 `CebolinhaWiz/free-fire-api` — auditado

- **Contenido real:** documentación de una API de **pago** de terceros
  (`free-fire-data.vercel.app`), con clave que se vende por Telegram.
- **Aporte útil:** mapea clústeres de servidor (ver `docs/REGION-DETECTION.md`).
  Su propio README advierte que los ejemplos **no representan** la estructura
  real de Garena.
- **Licencia:** ninguna.
- **Conclusión:** revendedor. No integrable; su mapeo se usa solo como
  hipótesis de baja confianza para razonar sobre ambigüedad regional.

### 2.5 `Boubarad/free-api-like-freefire` — auditado

- **Contenido real:** **sí tiene código de envío** (corrige una nota previa
  nuestra que lo daba como no verificado).
- **Riesgos:** 35 pares de credenciales de cuentas de invitado; clave AES
  incrustada (la misma que la familia `mrjackff`); créditos `t.me/nopethug`.
- **Modelo:** envía **UID + contraseña** a un tercero.
- **Conclusión:** inseguro e inservible. **No se reproduce, no se integra, no se
  copian sus credenciales.**

### 2.6 `mrjackff/FreeFire-Like-API` — auditado

- **Contenido real:** servidor Flask con envío real.
- **Riesgos:** 51 pares de credenciales comprometidas (`europe 13, ind 25, br 2,
  pak 11`); clave AES/IV incrustados; depende de `jwt-maker.vercel.app`, que hoy
  responde **HTTP 402**.
- **Modelo:** envía **UID + contraseña** a un tercero.
- **Conclusión:** caído e inseguro. No integrable.

### 2.7 `api.freefirelike.com` — no verificado

- **Contenido real:** API comercial; requiere credenciales de pago.
- **Licencia/ToS:** sin términos públicos que autoricen integración.
- **Conclusión:** no verificado. No integrable sin contrato explícito.

### 2.8 `likesff.com.br` — reportado

- **Contenido real:** revendedor web (BR). Sin API documentada.
- **Licencia/ToS:** términos del sitio; no autorizan integración.
- **Conclusión:** reportado. No integrable.

### 2.9 **LegacyC7 Loja** (`legacyc7.com.br`) — auditado (nuevo, Fase 3)

- **Contenido real:** tienda Next.js que vende **likes de Free Fire por UID**,
  "Turbo likes", pases, up de guilda y **paquetes de "contas bot"**.
- **Declara** no pedir la contraseña de Free Fire (`/terms`).
- **API pública:** **no existe** (8 rutas probadas, todas 404; JS sin URLs).
- **Datos registrales:** titular `<titular registral>`, contacto
  `<correo personal redactado>`, dominio registrado en **2026-04** (RDAP `.br`).
- **Conclusión:** candidato identificado para "Legacy7", pero **no integrable**:
  no expone API, no publica ToS de integración y su operación depende de
  cuentas-bot. Detalle completo en `docs/LEGACYC7-RESEARCH.md`.

### 2.10 `simulated` (interno) — el único activo

- **Contenido real:** código propio del repo (`backend/app/providers/simulated.py`).
- **Efectos reales:** **ninguno**. Solo mueve un contador en memoria.
- **Conclusión:** es el proveedor activo. Verificado por pruebas.

---

## 3. Contrato de integración (Fase 3)

Para que un proveedor pueda integrarse debe cumplir **todo** esto, y estar
documentado en este archivo antes de activarlo:

| # | Requisito | Cómo se comprueba |
|---|---|---|
| 1 | API pública con documentación estable | URL de la doc + versión |
| 2 | ToS que **autoricen explícitamente** este uso | cita literal + enlace |
| 3 | No requiere eludir auth/CAPTCHA/antiabuso | revisión del flujo |
| 4 | No depende de cuentas de terceros ni granjas de bot | revisión del modelo |
| 5 | Ofrece **lectura** del contador (para verificar antes/después) | endpoint de lectura |
| 6 | No requiere la contraseña del jugador | declaración del proveedor |
| 7 | Ofrece un mecanismo de límites/cuotas respetable | doc de rate limits |

### 3.1 Cómo lo hace cumplir el código

El contrato no es solo documental; está **codificado** y probado
(`backend/tests/test_provider_integration.py`):

- `LikeProvider` expone `performs_real_side_effects`, `authorized`,
  `authorization_reference` y `requires_player_password`.
- `register()` **rechaza** registrar un adaptador que:
  - ponga `requires_player_password = True` → error `proveedor_prohibido`;
  - se declare `authorized` sin `authorization_reference` → error
    `autorizacion_sin_referencia`.
- `dispatch_allowed()` es la **puerta** que consulta el servicio antes de enviar
  algo real. Es *fail-closed*: si el adaptador tiene efectos reales y no está
  autorizado (o no acredita referencia), la solicitud se **rechaza** con el
  código `proveedor_no_autorizado`, incluso si `LIKES999_DRY_RUN=false`.
- `TemplateLikeProvider` (`backend/app/providers/template.py`) es el esqueleto
  para un futuro proveedor: tiene la forma HTTP completa, pero **rutas vacías y
  `authorized = False`**, así que no puede hacer una sola petición. No está en
  el registro por defecto.

### 3.2 Regla de confirmación por cambio real (invariante intacta)

Sigue vigente y **no depende del proveedor**:

> Una solicitud solo pasa a `confirmado` si se mide `likes_before < likes_after`
> sobre el mismo UID y región. Un `HTTP 200` o un `success: true` del proveedor
> nunca producen `confirmado`; sin evidencia, el máximo es `no_confirmado`.

Esto es lo que permite que, el día que exista un proveedor legítimo, el sistema
distinga "aceptó" de "entregó" sin cambiar el pipeline.

---

## 4. Conclusión

Ninguno de los 10 candidatos auditados cumple el contrato de la sección 3. El
envío real permanece **desactivado**, y el sistema se entrega como plataforma
completa de gestión, validación, verificación y auditoría, con la puerta de
integración lista y probada para cuando aparezca un proveedor legítimo.
