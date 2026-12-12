# likeff — autorización Tier B

- Fecha: 2026-12-11
- Tier: B
- Autorizado: `true` (Regla 86: credencial del usuario final)
- Referencia: `docs/wire/evidence/likeff/2026-12-11/README.md`
- Mecanismo de auth: sesión de usuario / refresh token
- Origen de la credencial: cuenta propia del usuario
- Estado del adaptador: **dormido**; `free_likes_enabled=false`
- Estado de entrega: no hay adaptador de despacho implementado
- Cobro: bloqueado; no se puede usar hasta implementar y medir el contrato
- Revocación: borrar el refresh token y cerrar la sesión de la cuenta
- Nota: no se guardan tokens ni valores reales en este repositorio
