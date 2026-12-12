# likesff — autorización Tier B

- Fecha: 2026-12-11
- Tier: B
- Autorizado: `true` (Regla 86: credencial del usuario final)
- Referencia: `docs/wire/evidence/likesff/2026-12-11/README.md`
- Mecanismo de auth: sesión de usuario / Firebase refresh token
- Origen de la credencial: cuenta propia del usuario
- Contrato observado: `GET /api/INFO` para perfil y `GET /api/LIKE-SITE` para envío
- Estado de entrega: `NOT_VIP` observado; sin delta independiente
- Cobro: bloqueado hasta tener plan/credencial válidos y delta medido
- Revocación: borrar el refresh token y cerrar la sesión de la cuenta
- Nota: no se guardan tokens ni valores reales en este repositorio
