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
