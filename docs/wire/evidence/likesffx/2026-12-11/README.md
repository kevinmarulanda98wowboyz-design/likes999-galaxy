# likesffx — contrato observado

- Fecha: 2026-12-11
- Tier: B
- Mecanismo de auth: sesion usuario / refresh token
- Origen de la credencial: usuario final
- Baseline/veredicto: observado_pendiente_delta_real
- Revocación: borrar refresh token
- Nota: no usar secretos reales; confirmar delta real antes de habilitar cobro.
- Logs crudos: se conservan fuera del repo en
  `/tmp/likes999-evidence/likesffx-2026-12-11/` (contienen UIDs de terceros).
  No incluyen baseline ni delta independiente; no habilitan cobro por sí solos.
