# ADR-0007 — Capa de transporte con contratos locales

- Estado: **aprobado**
- Fecha: 2026-12-11
- Aprobado por: titular del proyecto
- Sustituye parcialmente: reglas 11 y 26 de AGENTS.md

## Contexto

El proyecto necesita una capa de transporte hacia superficies no oficiales
(sitios de entrega y superficies de chat). No existe contrato firmado ni API
oficial publicada, y esperar a que exista bloquea el producto.

Hubo una integración previa que funcionaba. Se perdió el acceso a las consolas
y a la documentación de esas superficies. Lo único que queda es el
comportamiento observado, que se ha congelado en `contracts/`.

## Decisión

1. El contrato **vive en el repositorio** (`contracts/*.yaml`), no en una wiki
   ni en la cabeza de nadie.
2. El código **lee el contrato**; no hay hosts ni rutas en el código.
3. La procedencia de cada contrato se etiqueta: `observado`, `congelado`,
   `pendiente`. Solo `observado` habilita cobro.
4. Se prohíbe adivinar: sin contrato, el transporte falla cerrado.
5. Un 2xx no es entrega. Solo un delta medido en el contador lo es.

## Alternativas descartadas

- Esperar API oficial: sin fecha, bloquea el producto.
- Integrar SDK: no hay SDK.
- Hardcodear endpoints: se rompe en cada cambio sin dejar rastro.

## Consecuencias

- Positivo: el contrato es versionable, auditable y sustituible por superficie.
- Negativo: hay que mantener `contracts/` y revisar cuando una superficie cambie.
- Riesgo asumido: el contrato es por observación, no por acuerdo escrito.

## Invariantes

- Nunca credenciales de terceros; solo UID y región.
- `pendiente` nunca cobra.
- Sin evidencia (`evidence[]`), el contrato no se marca `observado`.
