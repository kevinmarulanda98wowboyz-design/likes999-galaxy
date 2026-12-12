# likeff — autorización Tier B

- Fecha: 2026-12-11
- Tier: B
- Autorizado: `true` (Regla 86: credencial del usuario final)
- Referencia: `docs/wire/evidence/likeff/2026-12-11/README.md`
- Mecanismo de auth: sesión de usuario / refresh token
- Origen de la credencial: cuenta propia del usuario
- Estado del adaptador: mínimo implementado (`POST /functions/v1/free-likes-claim`)
- Estado de entrega: `free_disabled` es estado de cuenta; el delta lo dicta Garena
- Cobro: bloqueado hasta tener `LIKESFF_LIKEOFF_ANON` y baseline/delta reales
- Revocación: borrar el refresh token y cerrar la sesión de la cuenta
- Nota: no se guardan tokens ni valores reales en este repositorio
