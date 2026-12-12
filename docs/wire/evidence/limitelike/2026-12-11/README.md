# limitelike — autorización Tier B

- Fecha: 2026-12-11
- Tier: B
- Autorizado: `true` (Regla 86: credencial del usuario final)
- Referencia: `docs/wire/evidence/limitelike/2026-12-11/README.md`
- Mecanismo de auth: `sso_code` de un solo uso + `X-Requested-With: LimiteLike`
- Origen de la credencial: cuenta propia del usuario; no se reutilizan tokens de terceros
- Nivel mínimo: 50
- Contrato observado: `POST /api/verificar` y `POST /api/enviar`; job en `GET /api/enviar/job`
- Estado de entrega: observado hasta 100 likes reportados; **sin delta independiente**
- Cobro: bloqueado mientras no exista baseline + `likes_after > likes_before`
- Revocación: el code es de un solo uso; no hay refresh token persistente
- Nota: no se guardan codes, tokens ni valores reales en este repositorio
