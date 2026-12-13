# Esquema de Contratos `wire` (ADR-0007 / ADR-0011)

- **Procedencias válidas:** `observado`, `congelado`, `probing`, `pendiente`, `descartado`.
- **Puerta (`gate.py`):** exige `procedencia == "observado"`, `habilitado_cobro == true`, `evidencia` no vacía, `limite_dia > 0`, cupo restante en `Quota` y región dentro de `region_soportada` (cuando se declare).
- **Evidencia:** cada captura requiere `request.curl`, `response.txt` (2xx real) y `meta.yaml` con `sha256`.
- **Autenticación (`auth`):** `none`, `api_key` o `session_cookie`. `api_key`
  es una clave emitida al operador; `session_cookie` es la cookie de una sesión
  que el propio operador abrió en el panel. Ambas viven cifradas en el vault,
  nunca en el contrato ni en la evidencia. Los valores históricos
  (`firebase_idtoken`, `supabase_jwt`, `garena_code`) siguen aceptados.
- **Captura de panel (ADR-0011):** un `GET` de lectura es libre; el envío real
  se limita a uno por prueba. Si el panel y `/v1` divergen, manda la ruta del
  contrato. Una sesión caducada produce `needs_relink`, igual que un refresh
  token caducado.
