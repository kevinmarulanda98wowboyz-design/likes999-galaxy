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

## Panel autenticado (ADR-0011)

- `tools/panel_capture.py --surface <nombre>` lee la ruta y el `auth` del
  contrato. La cookie de sesión del operador o la `api_key` se leen del vault
  cifrado (`--vault`) o de un archivo local; nunca se imprimen.
- Los `GET` de lectura no consumen cupo. El envío real se limita a uno por
  ejecución y a `limite_dia`; `PanelCaptureSession` lo impone.
- La captura escribe `request.curl` y `response.txt` **redactados**. Si la
  cookie caducó, el resultado es `needs_relink`; no se promueve nada.
- Evidencia real de activación: `docs/wire/evidence/likeffbr_panel/2026-12-21/`
  (un `POST` aceptado) y `.../2026-12-21-verify/` (GET libre que muestra el ID).
  Un `2xx` del panel no mide delta: no promueve a `observado`.
