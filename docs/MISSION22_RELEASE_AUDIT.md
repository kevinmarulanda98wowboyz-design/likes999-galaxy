# MISIÓN 22 — Auditoría de publicación en GitHub

**Clasificación: LISTO CON PENDIENTES.**

Verificado el 2026-10-27. Rama de publicación `release/m22-publication`. El
código que se publica es exactamente `2b56de3` (M19 + M20 + M21); la rama de
publicación añade encima un commit **solo de documentación** M22, sin tocar el
código. Sin remotos configurados todavía, sin push, sin despliegue. Envío real de
likes: **desactivado** (`dry_run=true`, proveedor `simulated`).

El bloqueo a publicar es solo la aprobación explícita del usuario. No hay ningún
bloqueo técnico ni de seguridad. Los "pendientes" son decisiones que debe tomar
el usuario y que se detallan en la sección 7.

---

## 1. Estado real verificado (Fase 1)

### 1.1 Ramas y commits

```
* 2b56de3  audit/m21-hardening, release/m22-publication   M21
* 1975b77  audit/m20-admin                                  M20
* b96a6d4  audit/m19-nucleo                                 M19
* 3f3fed7  master                                           M18
```

La historia es **lineal**: `b96a6d4 → 1975b77 → 2b56de3`. Comprobado con
`git merge-base --is-ancestor`:

| Relación | Resultado |
| --- | --- |
| `b96a6d4` es ancestro de `1975b77` | **sí** |
| `1975b77` es ancestro de `2b56de3` | **sí** |
| `b96a6d4` es ancestro de `2b56de3` | **sí** |

Por tanto `2b56de3` **contiene** M19 + M20 + M21. Verificado además archivo por
archivo con `git cat-file -e 2b56de3:<ruta>`: existen `docs/MISSION19_AUDIT.md`,
`docs/MISSION20_ADMIN_AUDIT.md`, `docs/MISSION20_TEST_REPORT.md`,
`docs/MISSION21_HARDENING.md`, `docs/MISSION21_TEST_REPORT.md`,
`backend/tests/test_m20_admin_audit.py`, `backend/tests/test_m21_hardening.py` y
`backend/app/shared_state.py`.

### 1.2 Qué aporta cada commit

| Commit | Ficheros | Inserciones |
| --- | --- | --- |
| M19 `b96a6d4` | 15 | 848 |
| M20 `1975b77` | 8 | 904 |
| M21 `2b56de3` | 14 | 1074 |

### 1.3 Etiquetas y remotos

* Etiquetas: `phase-1`, `phase-1-complete`.
* Remotos: **ninguno** configurado todavía (`git remote -v` vacío). Nada se ha
  publicado.
* Árbol de trabajo limpio.

### 1.4 Pruebas de la versión candidata

Ejecutadas sobre `2b56de3`:

| Comprobación | Resultado |
| --- | --- |
| Suite completa `pytest` | **837 passed**, 1 warning (Starlette/httpx, preexistente) |
| Puerta bandit `scripts/bandit_gate.py` | **rc=0** |
| `scripts/verify_m13_privacy.py` | **RESULTADO: OK** |
| `scripts/verify_m14_purge.py` | **RESULTADO: OK** |

### 1.5 Coherencia del paquete Termux

`scripts/build-termux-package.py` reconstruido con éxito. Comparé, byte a byte
(SHA-256), cada archivo del ZIP contra su origen en el árbol:

* 21 módulos de `APP_MODULES` → **0 discrepancias**.
* 9 ficheros de `EXTRA` (scripts y README de Termux) → **0 discrepancias**.
* `app/shared_state.py` (nuevo en M21) está incluido.

El paquete es coherente con el backend. Detalle en el informe de pruebas.

---

## 2. Destino y privacidad (Fase 2)

Comprobado contra la API de GitHub (`GET /repos/kevinmarulanda98wowboyz-design/likes999-galaxy`):

| Campo | Valor |
| --- | --- |
| `full_name` | `kevinmarulanda98wowboyz-design/likes999-galaxy` |
| `private` | **true** |
| `visibility` | **private** |
| `default_branch` | `main` |
| Tamaño | 0 KB (**repositorio vacío**) |
| Permisos del token | `push: true`, `admin: true` |
| Identidad del token | `kevinmarulanda98wowboyz-design` (propietario) |

El destino coincide con el indicado por el usuario y **sigue siendo privado**. El
token pertenece al propietario y puede hacer push. No se cambiará la visibilidad.

---

## 3. Auditoría de secretos (Fase 2)

### 3.1 Árbol de trabajo

* `.gitignore` cubre: `.env`, `*.env`, `secrets/`, `*.pem`, `*.key`, `*.db`,
  `*.sqlite*`, `*.jks`, `*.keystore`, `*.apk`, `local.properties`, `/dist/`,
  `.venv/`, `__pycache__/`. Sólido.
* Archivos rastreados con extensión sensible (`.env`, `.db`, `.pem`, `.key`,
  `.jks`, `.keystore`, `.apk`, `.log`…): **ninguno**.
* No existe `.env` real en el árbol (solo `.env.example`, plantilla con valores
  vacíos y comentarios).
* `backend/likes999.db` existe en disco pero **no está rastreada** (ignorada);
  no se publicaría. Contiene 0 clientes API, 2 eventos de auditoría y 1 solicitud
  de desarrollo, sin datos personales reales.

### 3.2 Historial completo (no solo el último commit)

Escaneé **todos los blobs** de todos los commits (`git rev-list --all --objects`,
52 commits) con patrones de clave privada, tokens de GitHub, claves de nube y
tokens de Slack. Resultados:

| Patrón | Hallazgo | Veredicto |
| --- | --- | --- |
| `BEGIN ... PRIVATE KEY` | 2 blobs: `docs/GALAXY-TEST-RESULTS.md` (dos versiones) | **Falso positivo**: es una tabla de auditoría que *lista* el patrón con recuento `0` |
| `ghp_`, `gho_`, `github_pat_`, `sk-`, `AKIA`, `xox*` | ninguno | limpio |
| `.env`, `*.db`, `*.pem`, `*.jks` añadidos alguna vez | solo `.env.example` | limpio |

**No hay ningún secreto real en el historial.** La comprobación cubre también
commits antiguos, así que el hecho de que el último commit esté limpio no oculta
nada anterior.

### 3.3 Credenciales de prueba

`backend/scripts/verify_m13_privacy.py` contiene constantes como
`PEPPER = "m13-evidence-pepper-not-a-real-secret"` y
`BOOTSTRAP_KEY = "k999_m13evidence_bootstrap-key-for-local-test-only"`.

* Están **etiquetadas explícitamente** como no-secretas.
* Se usan **solo** contra una base de datos temporal
  (`tempfile.mkdtemp(prefix="likes999-m13-")`), nunca contra datos reales.
* No coinciden con ninguna credencial de producción (no existe ninguna en el
  repo).

No son un secreto que filtrar; se documentan por transparencia.

### 3.4 Bases de datos y datos personales

* No hay ninguna base de datos de producción en el repo ni en el historial.
* No hay volcados de usuarios ni credenciales de Free Fire.
* El `backend/catalog/catalog.json` (7.4 MB) contiene **solo** metadatos de
  objetos del juego (30 588 ítems: id, nombre, categoría, rareza, icono). Sin
  datos personales. Está por debajo del límite de 100 MB de GitHub.

**`catalog.json`: origen, licencia y necesidad (verificado).**

| Aspecto | Detalle |
| --- | --- |
| Origen | `jinix6/ItemID` (datos crudos), normalizados con `backend/scripts/import-catalog.py` |
| Licencia de la fuente | MIT **con condiciones** (no comercial, marca intacta, atribución) |
| Versión / build | `2025-09-06`, construido 2026-10-27; `content_sha256` en `catalog.manifest.json` |
| Necesidad funcional | **Sí**: lo consume `app/galaxy.py` → `app/catalog.py` (`ItemCatalog`) para el explorador de perfiles (`/api/catalog/*`). Sin él, esa función queda `available=false` |
| Contenido | **Solo metadatos**. No incluye imágenes ni código de terceros; los iconos se referencian por URL (`LIKES999_ICON_CDN_BASE`) y **no se redistribuyen** |
| Atribución | El manifiesto guarda `source`, `source_sha256` y `license`, de modo que la redistribución puede llevar la atribución exigida |

Conclusión: se **conserva**. Es necesario para la aplicación y su licencia lo
permite para uso no comercial con atribución, que el manifiesto ya registra. No
se redistribuyen activos de imagen.

### 3.5 Datos de contacto de terceros — redactados

En la documentación de investigación aparecían datos de contacto obtenidos de
**fuentes públicas** (RDAP `.br`, webs de los proveedores). Por indicación del
usuario se redactaron **solo los datos personales identificativos**, conservando
la evidencia técnica (fechas, infraestructura, conclusiones).

Redactado (sustituido por marcadores) en `docs/LEGACYC7-RESEARCH.md`,
`docs/PHASE4-REPORT.md`, `docs/PROVIDER-AUDIT.md` y `docs/RESEARCH.md`:

* correo personal de contacto registral → `<correo personal redactado>`;
* número de WhatsApp del titular → `<número redactado>`;
* nombre del titular registral → `<titular registral>`.

Conservado (contactos **comerciales/organizativos** de proveedores, no datos
personales; son el canal legítimo para pedir autorización de integración):
`flame@freefire.dev`, `support@freefire.dev`, `contato@likesff.com.br` y los
Discord de cada proveedor.

Verificación: `git grep` sobre el árbol confirma **0 apariciones** del correo
personal, del número y del nombre del titular.

---

## 4. Integridad y salvaguardas

* `dry_run=true` y `active_provider=simulated` confirmados en `config.py` y en
  `.env.example`. El envío real de likes sigue desactivado.
* `scripts/serve-dist.py` publica los informes M21 en la página de descargas.
* `docs/SHA256SUMS.txt` regenerado (226 líneas) e incluye los artefactos de M21.

---

## 5. Rama de publicación

Creada `release/m22-publication` desde `2b56de3`, **sin tocar** ninguna rama
anterior. `master`, `audit/m19-nucleo`, `audit/m20-admin` y `audit/m21-hardening`
quedan intactas. La rama de publicación lleva encima un único commit **solo de
documentación** (M22), que no modifica código ni configuración. No se usará
`git push --force`.

---

## 6. Comando de push propuesto

Cuando el usuario apruebe, el push sería (una sola referencia, sin `--force`):

```bash
git remote add origin https://github.com/kevinmarulanda98wowboyz-design/likes999-galaxy.git
git push -u origin release/m22-publication:main
```

Notas:

* El repositorio remoto está **vacío** y su rama por defecto es `main`, así que
  la primera publicación sube `release/m22-publication` como `main`.
* No se sube `master` local (que apunta a M18) para no crear una rama `main`
  desactualizada; la rama `main` remota quedará en la versión acumulada M19–M21.
* Si el usuario prefiere conservar la rama con su nombre, la alternativa es
  `git push -u origin release/m22-publication` y luego cambiar la rama por
  defecto en GitHub. A decidir antes del push.
* Se usará la URL con el token solo en el momento del push y no se dejará el
  token en la configuración del remoto (ver nota de seguridad abajo).

**Nota de seguridad sobre el token.** El push necesita credenciales. La forma más
segura es no persistir el token en `.git/config`: usar un remoto sin token y
autenticar en el momento con `GIT_ASKPASS` o un `credential.helper` efímero, o
hacer el push contra una URL con token y borrar el remoto después. No se dejará
el token escrito en el repositorio.

---

## 7. Pendientes (decisiones del usuario)

1. **Aprobación explícita del push.** Requisito de la misión.
2. **Nombre de la rama remota**: `main` (recomendado) o
   `release/m22-publication`.
3. ~~**Datos de contacto de terceros**~~ **Resuelto**: redactados los datos
   personales identificativos (§3.5); se conservan los contactos comerciales de
   proveedor.
4. **`catalog.json` de 7.4 MB**: se conserva. Es necesario para el explorador de
   perfiles (`/api/catalog/*`); sin él la función queda `available=false`. Es
   solo metadatos de objetos del juego, sin datos personales ni código de
   terceros con licencia restrictiva (ver §3.4 y el informe de pruebas).

Ninguno de estos pendientes impide técnicamente la publicación; son elecciones
del usuario.

---

## 8. Limitaciones de esta auditoría

* El escaneo de secretos usa patrones conocidos; no sustituye a una herramienta
  dedicada (p. ej. `gitleaks`/`trufflehog`), que no está instalada. Aun así, la
  búsqueda cubre los patrones de mayor riesgo en **todo** el historial.
* No he probado el push real (requiere aprobación). La verificación del destino y
  los permisos se hizo por API.
* El plan de Blitz Cloud (Fase 4) está en
  `docs/MISSION22_RELEASE_TEST_REPORT.md`; no se ha conectado ni desplegado nada.
