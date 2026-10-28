# MISIÓN 22 — Informe de purga del historial (Opción A)

Ejecutado el 2026-10-28. Rama `release/m22-publication`. **Sin push.** Envío real
de likes sigue desactivado (`dry_run=true`, `simulated`).

Objetivo: eliminar del historial las tres cadenas personales detectadas (correo
personal de contacto registral, número de WhatsApp del titular y nombre del
titular registral) conservando la evidencia técnica y el historial granular.

---

## 1. Copia de seguridad y SHA originales (condición 1)

Antes de tocar nada:

| Elemento | Valor |
| --- | --- |
| Rama de respaldo | `backup/m22-pre-purge` → `be5f1dfcae737aec4a441e55d3e65c9cfca3ea06` |
| SHA original (tip) | `be5f1dfcae737aec4a441e55d3e65c9cfca3ea06` |
| Lista de los 54 SHA originales | `.purge-evidence/shas-originales.txt` (SHA-256 `a013a42e…`) |
| Tarball del árbol original | `.purge-evidence/arbol-original-be5f1df.tar.gz` (SHA-256 `d541cb35…`) |

La rama `backup/m22-pre-purge` **no se ha borrado ni modificado**. La evidencia
está guardada **fuera del repositorio** (en `/workspace/purge-evidence/`) para que
nunca pueda quedar rastreada ni publicarse por accidente.

## 2. Sustitución exacta (condición 2)

Revisé el procedimiento antes de aplicarlo y probé el reemplazo sobre un commit
real. Las tres sustituciones son **exactas** (sin cambios en contenido técnico).
Por seguridad, este informe **no imprime las cadenas literales**; las identifica
por su rol:

| Cadena original (por rol) | Reemplazo |
| --- | --- |
| correo personal de contacto registral | `<correo personal redactado>` |
| número de WhatsApp del titular | `<número redactado>` |
| nombre del titular registral | `<titular registral>` |

Se aplicó con `git filter-branch --tree-filter` limitado a las 5 rutas que
contienen las cadenas (`docs/LEGACYC7-RESEARCH.md`, `docs/PHASE4-REPORT.md`,
`docs/PROVIDER-AUDIT.md`, `docs/RESEARCH.md`, `docs/MISSION22_RELEASE_AUDIT.md`),
sobre la rama `release/m22-publication`.

## 3. Verificación del historial reescrito (condición 3)

| Comprobación | Resultado |
| --- | --- |
| Commits en la rama | **54** (igual que antes: historial granular conservado) |
| Commits con las 3 cadenas | **0** |
| Blobs alcanzables con las 3 cadenas | **0** |
| Objetos alcanzables escaneados | **883**, 0 con datos |
| Árbol de trabajo | 0 apariciones |
| Mensajes de commit, autores, committers | 0 apariciones |
| Tags (`phase-1`, `phase-1-complete`) | limpios |

**Que solo cambió lo previsto** (comparación commit por commit, original vs.
reescrito):

* Commits con diferencias: **49** (exactamente los que contenían datos).
* Commits con diferencias **no** esperadas: **0**.
* Líneas eliminadas fuera de las 3 cadenas: **ninguna**.
* Líneas añadidas fuera de los 3 marcadores: **ninguna**.
* Tree del tip: **idéntico** (`1d93101d…`) antes y después (la redacción ya
  estaba en el tip).

## 4. Pruebas y artefactos (condición 4)

| Comprobación | Resultado |
| --- | --- |
| Suite completa | **837 passed**, 1 warning preexistente |
| Puerta bandit | **rc=0** |
| `verify_m13_privacy.py` | **RESULTADO: OK** |
| `verify_m14_purge.py` | **RESULTADO: OK** |
| `docs/SHA256SUMS.txt` vs. árbol | **223 verificados, 0 problemas** |
| Working tree | limpio |

## 5. SHA antiguos y nuevos (condición 5)

Mapeo completo de los 54 pares en `.purge-evidence/mapeo-sha.txt`
(SHA-256 `9c8049a7…`). Puntos clave:

| | SHA |
| --- | --- |
| Tip original | `be5f1dfcae737aec4a441e55d3e65c9cfca3ea06` |
| Tip reescrito | **`0485e4ef52aeb7769c3a98fd1b7bf607154ee4ba`** |
| M21 original | `2b56de398b7ac7dd8a5b25b79cb4b868444a0c63` |
| M21 reescrito | `d5a8152a3bf46f9012aa4940ac20c9cac8c737c8` |
| M22-docs original | `f28ac152481663a7d542dfa4d5a36bcb03acad6c` |
| M22-docs reescrito | `f0791f386367168296a3d2663260435e022a5131` |

Los commits anteriores a la primera aparición (`136eb036…`) conservan su SHA
idéntico. El historial granular se conserva: siguen siendo 54 commits con sus
mensajes.

## 6. Referencias recuperables y cómo evitar fugas (condición 7)

Esto es lo más importante de este informe. Tras la reescritura **existen
referencias locales que aún alcanzan los datos originales**:

| Referencia | ¿Contiene datos? | ¿Se enviaría con el push? |
| --- | --- | --- |
| `refs/heads/release/m22-publication` | **No** (limpia) | **Sí** — es lo único que se publica |
| `refs/original/refs/heads/release/m22-publication` | **No** | No |
| `refs/heads/backup/m22-pre-purge` | **Sí** (es la copia de seguridad) | **No** |
| `refs/heads/master` | **Sí** | **No** |
| `refs/heads/audit/m19-nucleo`, `m20-admin`, `m21-hardening` | **Sí** | **No** |
| Reflog de la rama | Apunta a SHAs antiguos | **No** |
| Objetos no alcanzables (`git fsck`) | 9 objetos, **0 con datos** | No |

**Por qué no se filtran con el push:** un `git push origin
release/m22-publication:main` envía **solo** los objetos alcanzables desde esa
ref. Verificado con `--dry-run`: envía únicamente `release/m22-publication -> main`
(883 objetos, todos limpios). Las otras ramas locales, el reflog y `refs/original`
**no se envían** porque no se empujan como refs, y sus objetos no son alcanzables
desde `release/m22-publication`.

**Riesgo residual y mitigación:**

* El reflog y `refs/original` guardan SHAs antiguos **en local**. No viajan en un
  push normal, pero podrían viajar si alguien hiciera `git push --mirror` o
  `git push --all`. **Mitigación:** el push previsto empuja una sola ref
  explícita, nunca `--all` ni `--mirror`.
* El objeto del commit antiguo sigue en el `.git` local hasta que se purgue. Si
  el usuario quiere eliminar todo rastro local, se puede hacer (con autorización)
  `git reflog expire --expire=now --all && git gc --prune=now --aggressive` y
  borrar `refs/original` y `backup/m22-pre-purge`. **No lo he hecho**: la
  condición 1 prohíbe borrar la copia de seguridad sin autorización.

## 7. Estado del remoto

* Remoto `origin` configurado **sin token embebido** (verificado en `.git/config`).
* `git push --dry-run` confirma: `* [new branch] release/m22-publication -> main`.
* Repositorio remoto: **privado**, **0 ramas**, 0 KB. Nada publicado.
* Sin `--force`. Sin desplegar. Sin comprar planes. Visibilidad sin cambios.

## 8. Limitaciones de la purga

* Cambian los SHA de 49 commits. Cualquier referencia externa a los SHA antiguos
  queda obsoleta (no hay ninguna: el remoto está vacío).
* El contenido técnico es idéntico salvo las 3 sustituciones; los hashes de
  `SHA256SUMS.txt` se regeneraron en el commit de redacción y verifican.
* Los datos originales **siguen existiendo en local** en `backup/m22-pre-purge`,
  en `refs/original` y en el reflog. No se eliminan por la condición 1 y porque
  no se publican. Si el usuario autoriza limpiarlos, se hace en un paso aparte.
* El repositorio es **privado**; aun así la purga se hizo porque el usuario la
  pidió y porque reduce el riesgo si la visibilidad cambiara en el futuro.

## 9. Resultado

**VERIFICADA.** Las tres cadenas no aparecen en el historial reescrito, ni en el
árbol, ni en los mensajes/metadatos, ni en ninguno de los 883 objetos que se
enviarían. El árbol es funcional (837 tests, bandit rc=0, M13/M14 OK,
SHA256SUMS íntegro).

**SHA final propuesto para el push:** el tip de `release/m22-publication` tras
este informe (calculado y reportado en la entrega). El tip reescrito por la purga,
**antes** de añadir este informe, es `0485e4ef52aeb7769c3a98fd1b7bf607154ee4ba`.

Pendiente de tu revisión. **No se ha ejecutado el push.**
