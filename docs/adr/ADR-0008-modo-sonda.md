# ADR-0008 — Modo sonda

- Estado: **aprobado**
- Fecha: 2026-12-11

## Decisión

La capa `wire` separa dos puertas:

- `allow_dispatch` es la puerta de prueba/ejecución. **No exige evidencia ni
  delta**: la evidencia solo puede existir después de ejecutar. Exige `host`,
  `url`, región soportada, `limite_dia` y cupo disponible. La procedencia
  `pendiente` o `probing` no bloquea la sonda.
- `allow_charge` es la puerta de cobro. Primero pasa por `allow_dispatch` y
  luego exige `procedencia: observado`, evidencia enlazada y delta medido
  positivo (`delta > 0`). `probing` nunca cobra.

`pendiente` significa que no se conoce el contrato; `probing` significa que se
está capturando y se puede ejecutar sin cobrar; `observado` habilita cobro con
evidencia y delta.

## Evidencia

`backend/app/wire/evidence.py::record` tiene dos modos:

1. Captura: `record(root, surface, request=..., status=..., response=...)`
   escribe `request.curl`, `response.txt` y `meta.yaml` bajo
   `<root>/<surface>/<fecha>/` y devuelve la carpeta.
2. Promoción: `record(contract, surface, evidence_dir)` valida los archivos y,
   si el meta declara estado observado, respuestas 2xx y delta positivo, enlaza
   la evidencia en el contrato. `tools/wire_promote.py` usa este modo.

No se guardan secretos: solo hashes SHA-256 de archivos redactados.

## Invariantes

- Un 2xx o un `success: true` no confirman nada sin delta medido.
- `probing` no habilita cobro.
- No se tocan `guests.db`, `/data/guests.db` ni `MAX_GUESTS_PER_ORDER`.
