# Esquema de Contratos `wire` (ADR-0007)

- **Procedencias válidas:** `observado`, `congelado`, `probing`, `pendiente`, `descartado`.
- **Puerta (`gate.py`):** exige `procedencia == "observado"`, `habilitado_cobro == true`, `evidencia` no vacía, `limite_dia > 0`, cupo restante en `Quota` y región dentro de `region_soportada` (cuando se declare).
- **Evidencia:** cada captura requiere `request.curl`, `response.txt` (2xx real) y `meta.yaml` con `sha256`.
