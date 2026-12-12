# likesffx — autorización Tier B

- Fecha: 2026-12-11
- Tier: B
- Autorizado: `true` (Regla 86: credencial del usuario final)
- Referencia: `docs/wire/evidence/likesffx/2026-12-11/README.md`
- Mecanismo de auth: Supabase refresh + Turnstile + `operationId` idempotente
- Origen de la credencial: cuenta propia del usuario
- Contrato observado: `POST /api/likes/send` con `{uid, operationId, turnstileToken}`
- Estado de entrega: adaptador local; sin verificación end-to-end ni delta independiente
- Cobro: bloqueado hasta confirmar baseline y `likes_after > likes_before`
- Revocación: rotar/borrar refresh token y token Turnstile
- Logs crudos: fuera del repo en `/tmp/likes999-evidence/likesffx-2026-12-11/`
  (contienen UIDs de terceros); no habilitan cobro por sí solos
- Nota: no se guardan tokens ni valores reales en este repositorio
