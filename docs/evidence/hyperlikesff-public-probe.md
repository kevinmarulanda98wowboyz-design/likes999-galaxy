# Evidencia — sondas públicas no destructivas a `hyperlikesff.com`

Fecha de captura: 2026-10-28 (UTC)
Método: `curl` sobre HTTP/HTTPS, sin clave, sin cuenta, sin pago.
Alcance: **solo lectura de páginas públicas y del endpoint documentado
`/api/v1/check` sin credencial. No se envió ningún like. No se llamó nunca a
`/api/v1/like`.**

## 1. Resolución DNS y diferencia con el nombre mal escrito

| Nombre | Resultado | Comando |
|---|---|---|
| `hyperlikessff.com` (dos "s") | **NXDOMAIN** — no existe | DoH Cloudflare, `type=A` |
| `hyperlikesff.com` (una "s") | Resuelve, detrás de Cloudflare | `curl -I` |

Conclusión: el dominio real del servicio es `hyperlikesff.com`. El nombre con
dos "s" que circula no resuelve.

## 2. Páginas públicas

```
GET /          -> HTTP 200  (página de venta)
GET /docs      -> HTTP 200  (documentación de la API)
GET /terminos  -> HTTP 200  (términos y condiciones)
```

## 3. Sonda al endpoint documentado, SIN clave

```
GET https://hyperlikesff.com/api/v1/check
HTTP 200
{"ok":false,"error":"Key requerida"}
```

Lectura: el servicio responde y el error coincide **exactamente** con la tabla
de errores de `/docs` ("Key requerida: no enviaste el parámetro `key`"). Es una
comprobación de que el contrato documentado existe. **No** es prueba de que el
envío de likes funcione, ni se ha probado el envío.

## 4. Lo que NO se hizo

- No se creó cuenta ni se pagó ningún plan.
- No se obtuvo ni se usó ninguna `key`.
- No se llamó a `/api/v1/like` (el endpoint con efectos).
- No se probó ningún UID ajeno.

## 5. Nivel de confianza

| Hallazgo | Confianza | Base |
|---|---|---|
| `hyperlikesff.com` está vivo y sirve `/docs` y `/terminos` | Alta | HTTP 200 reproducible |
| La documentación declara `GET /api/v1/like` y `GET /api/v1/check` | Alta | Texto de `/docs` |
| El servicio exige una `key` de pago por día de envíos | Alta | `/docs` + `/terminos` |
| Que los likes se entreguen de verdad | **No verificado** | Sin key ni pago; no se probó |
| Que sirva "para todo el mundo" | **Contradicho** | `/terminos` limita a US, NA, SAC, BR |
