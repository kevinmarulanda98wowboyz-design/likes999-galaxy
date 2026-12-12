# LEGAL — Capa de transporte (ADR-0007)

Este documento fija los tres modos de uso de superficies no oficiales y la
doctrina de autorización de proveedores (Regla 86). No sustituye al ADR; lo
operacionaliza.

## Modo A — Captura

- **Qué:** leer y probar endpoints, guardar `request.curl`, `response.txt` y
  `meta.yaml` redactados.
- **Autorización:** no requiere autorización de Garena. Capturar es observar.
- **Evidencia:** respuesta 2xx real, archivos redactados y SHA-256. Sin 2xx no
  hay captura.
- **Límites:** no se guardan tokens, `access_token`, `open_id`, `key`,
  contraseñas ni cookies. Se usan `<TOKEN_REDACTADO>` y los marcadores
  `{access_token}`, `{refresh_token}`, `{uid}`, `{region}`, `{target_uid}`.
- **Cobro:** **no** habilita cobro.

## Modo B — Uso

- **Qué:** despachar sobre una superficie capturada.
- **Autorización:** no requiere autorización de Garena; requiere contrato y
  evidencia. Para Tier B, la credencial debe ser del usuario final.
- **Requisitos:** `host` y `url` en el contrato, `procedencia: observado`,
  `evidencia` enlazada, `limite_dia > 0`, quota disponible y región declarada
  por el sitio.
- **Límites:** sin `host` → `sin_host`; sin `url` → `sin_url`; sin evidencia →
  `sin_evidencia`; sin quota, el gate no evalúa.
- **Cobro:** **no** habilita cobro por sí solo.

## Modo C — Cobro

- **Qué:** confirmar y cobrar.
- **Requisitos:** A + B + delta positivo medido en un contador independiente,
  `procedencia: observado`, evidencia enlazada, quota y región.
- **Regla dura:** un 2xx, `success: true` o un `likes_despues` derivado **no**
  confirman. Solo un delta medido.
- **`procedencia: repos`:** no habilita cobro mientras `verificado_en` esté
  vacío (`""`). La promoción exige llamada real 2xx y aumento medido.

## Regla 86 — Autorización de proveedores

El criterio es de quién es la credencial, no solo si el titular dio permiso:

- **Tier A — endpoint sin credencial:** `authorized: true` por defecto.
- **Tier B — endpoint privado con credencial del usuario final:** token o
  sesión aportada/generada por el usuario. `authorized: true` por defecto;
  referencia obligatoria en `docs/wire/evidence/<proveedor>/<fecha>/README.md`.
  Requiere baseline y delta real (`likes_after > likes_before`) antes de
  confirmar entrega.
- **Tier C — clave emitida por el tercero:** `authorized: false` hasta tener la
  clave en entorno (`MIRROR_HYPERLIKESFF_KEY`). Es bloqueo técnico, no legal.

## Invariantes

- No se tocan `guests.db`, `/data/guests.db` ni `MAX_GUESTS_PER_ORDER`.
- No se guardan tokens reales ni credenciales de terceros.
- La región se toma solo de lo que el sitio declare; no se copia.
- Sin evidencia enlazada, el gate sigue bloqueado.
