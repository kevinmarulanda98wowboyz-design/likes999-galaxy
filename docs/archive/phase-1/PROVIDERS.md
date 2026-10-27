# Comparativa de proveedores

**Fecha:** 2026-10-27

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
| `nyckson06/likesff-v2` | Repo de tercero | — | No verificado | No verificado | No verificado | Sin revisar | Baja |
| `freefire-dev/FF_Likes` | Repo de tercero | — | No verificado | No verificado | No verificado | Sin revisar | Baja |
| `api.freefirelike.com` | API comercial | Sí, con credenciales de pago | No | No documentado | No verificado | Sin ToS públicos de reventa | Baja |
| `Boubarad/free-api-like-freefire` | Repo de tercero | — | No verificado | No verificado | No verificado | Sin revisar | Baja |
| `mrjackff/FreeFire-Like-API` | Repo de tercero | — | No verificado | No verificado | No verificado | Sin revisar | Baja |
| **"Legacy7" / "Legacy 7"** | **No identificado** | — | — | — | — | — | **Ninguna** |
| **`simulated` (este proyecto)** | Adaptador interno | Sí (local) | Sí, es el propio código | BR, SAC, US, NA | Activo | Código propio del repo | **Alta** |

## Criterios que debe cumplir un proveedor para poder integrarse

Para añadir un adaptador real en `backend/app/providers/`, el servicio debe
cumplir **todos** estos puntos, documentados y revisados:

1. API pública con documentación oficial y estable.
2. Condiciones de uso que **permitan explícitamente** este uso e integración.
3. Método que **no** requiera eludir autenticación, CAPTCHA ni antiabuso.
4. Que no dependa de cuentas de terceros ni de granjas de cuentas-bot.
5. Un mecanismo de **lectura** del contador para poder verificar (antes/después).

Hoy **ningún** candidato de la lista cumple el conjunto. Por eso el registro de
proveedores (`backend/app/providers/__init__.py`) contiene únicamente
`simulated`.
