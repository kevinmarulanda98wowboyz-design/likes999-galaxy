# Recuperación de contraseña por correo

## Flujo

1. `POST /api/v2/auth/password-reset/request` con `{"email": "..."}`.
   La respuesta es siempre genérica (`202`) para no revelar si la cuenta existe.
2. `POST /api/v2/auth/password-reset/verify` con `{"email": "...", "code": "123456"}`.
   Si el código es correcto devuelve un `token` temporal de un solo uso.
3. `POST /api/v2/auth/password-reset/confirm` con
   `{"token": "...", "new_password": "..."}`. Consume el token y cambia el hash
   PBKDF2-SHA256.

Las rutas también responden bajo el prefijo canónico `/api/v1/v2`.

## Seguridad

- Código de seis dígitos generado con `secrets.randbelow` (no `random`).
- En base de datos solo se guarda `HMAC-SHA256(pepper, public_id:code)`, nunca el
  código. Sin el pepper, un volcado de SQLite no permite probar los 10^6 códigos
  offline.
- Token de recuperación de alta entropía guardado como SHA-256; se consume una
  sola vez.
- Código: 10 minutos por defecto. Token: 15 minutos por defecto. Intentos: 5.
- Solicitud genérica para correos existentes e inexistentes. Un fallo de entrega
  no cambia la respuesta ni revela la cuenta.
- Límite por IP en cada endpoint y límite por cuenta/hora para solicitudes.
  Reenvío con espera de 60 segundos por defecto.
- El código y el token no se escriben en logs. Los fallos SMTP se registran con
  un hash corto del destinatario, nunca con el correo completo.

## Variables de entorno

```dotenv
LIKES999_EMAIL_PROVIDER=smtp
LIKES999_EMAIL_FROM=GRIID <no-reply@tudominio.com>
LIKES999_SMTP_HOST=smtp.tuproveedor.com
LIKES999_SMTP_PORT=587
LIKES999_SMTP_USERNAME=
LIKES999_SMTP_PASSWORD=
LIKES999_SMTP_SECURITY=starttls
LIKES999_SMTP_TIMEOUT=10
LIKES999_PASSWORD_RESET_PEPPER=
```

`LIKES999_PASSWORD_RESET_PEPPER` es opcional si existe
`LIKES999_SESSION_SECRET`; se recomienda un secreto dedicado de 32 caracteres o
más. En producción se rechaza `LIKES999_SMTP_SECURITY=none`.

Si `LIKES999_EMAIL_PROVIDER` está vacío, la recuperación queda desactivada y la
API responde `503 recuperacion_no_disponible`. No hay proveedor simulado ni
envío ficticio.

## Base de datos

La tabla `password_reset_challenges` se crea de forma idempotente en el arranque
(`init_db`) y con la revisión Alembic `griid2passwordreset`. Solo añade la tabla:
no modifica usuarios ni sesiones.

## Pruebas

```bash
cd backend
python3 -m pytest -q tests/test_password_reset.py
```

La suite inyecta una función de entrega que captura el código; no abre red. El
resto del camino es real: SQLite, HMAC, intentos, caducidad, token y PBKDF2.
Una prueba de entrega real requiere credenciales SMTP autorizadas y un buzón
controlado; no se afirma que se haya hecho si no se hizo.

## Limitación conocida: sesiones anteriores

Las sesiones son cookies firmadas sin estado y no existe un contador de versión
por usuario. Por eso este cambio **no** invalida todas las sesiones abiertas de
la cuenta; solo invalida el código y el token de recuperación. Añadir cierre
global exigiría un campo de versión en `users` y comprobarlo en cada petición,
lo que es un cambio de arquitectura separado.
