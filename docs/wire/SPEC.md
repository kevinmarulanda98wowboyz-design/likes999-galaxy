# Especificación de capa de transporte (`wire`)

## Principios
1. Todo host, ruta, cabecera y cuerpo candidato se lee desde `contracts/*.yaml`.
2. Ningún host (`https://...`) ni ruta fija puede vivir hardcodeada en el código Python.
3. Antes de abrir red o construir payloads reales, `cipher.configured()` (`GARENA_MAIN_KEY` y `GARENA_MAIN_IV`) debe devolver `True` (`fail-closed`).
4. El orden de clasificación de respuesta en sondas es estricto:
   - Cuerpo de respuesta con prefijo `SignError` -> `SignError` (antes de mapear código HTTP).
   - `200` -> `EXISTE`
   - `400` -> `existe-cuerpo-mal`
   - `404` -> `no-existe`
   - `401` / `403` -> `auth`
   - `429` -> `rate-limit`
5. Las pruebas unitarias corren completamente offline contra `fixtures/probe/`.
