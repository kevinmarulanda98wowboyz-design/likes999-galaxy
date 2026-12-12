# ADR-0010 — Se autoriza ejecutar sondas

Estado: aprobado. Fecha: 2026-12-12. Enmienda: T-58, invariante Turnstile.

## Decisión
1. **Un** guest para medidor se acuña con `meter.py` (no es "serie"; T-58 habla de serie).
2. El token de Turnstile se lee de `cf-turnstile-response`. Leer el valor del DOM
   no es resolver captcha: el navegador ya lo resolvió. No se usan solvers externos.
3. Se ejecuta **un** envío en `mode=probing` por superficie lista.
4. `probing` no cobra. `allow_charge` sigue cerrado hasta evidencia + delta.
5. Ejecutar no requiere autorización del proveedor: se ejecuta su propio cliente.

## Lo que sigue sin hacerse
- Sin solvers de captcha de terceros.
- Sin más de un guest por corrida.
- Sin tocar `guests.db` ni `MAX_GUESTS_PER_ORDER`.

## Enmienda 2026-12-12 — el visitante aporta el captcha
- `POST /api/v1/public/like` acepta el token Turnstile del navegador del
  visitante y lo pasa tal cual al adaptador. El servidor no resuelve captchas.
- El servidor usa **una** cuenta operadora (`LIKESFFX_REFRESH_TOKEN`); no hay
  una cuenta por visitante.
- El dedup por UID sigue el ciclo de likesffx (13:00 America/Sao_Paulo), no el
  día UTC.
- `tools/harvest/likesffx_login.py` obtiene el refresh token por Supabase Auth
  con email/contraseña. Si Supabase exige confirmación, la cuenta no sirve hasta
  que el operador confirme el email.
