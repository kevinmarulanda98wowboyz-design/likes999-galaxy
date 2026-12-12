# EVIDENCE — Capa de Transporte (ADR-0007)

Documento operativo para la capa de transporte y superficies no oficiales bajo ADR-0007.
- Sin credenciales de terceros; el operador aporta UID y región.
- Sin estado `observado` y evidencia registrada, no se habilita cobro ni confirmación.
- Cambios de superficie pasan a `pendiente` antes de cualquier nueva promoción.

## Captura y promoción (ADR-0008)

- `backend/app/wire/evidence.py::record(root, surface, request=..., status=...,
  response=..., region=..., delta=...)` escribe la carpeta de captura.
- `tools/wire_promote.py --surface <nombre> --dir <carpeta>` valida y enlaza la
  evidencia en `contracts/mirror.surfaces.yaml`.
- `allow_dispatch` permite ejecutar sin evidencia previa; `allow_charge` exige
  `observado` + evidencia + delta > 0.
- No guardar tokens reales: usar `<TOKEN_REDACTADO>` y marcadores.
