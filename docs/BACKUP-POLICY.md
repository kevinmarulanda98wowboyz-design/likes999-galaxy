# Política de copias de seguridad — LIKES 999 GALAXY

Fecha: 2026-10-28
Alcance: copias de seguridad de la base de datos del backend. Esta política
**documenta** el procedimiento; en la Misión 10 **no** se automatiza nada, **no**
se borran copias y **no** se cambia la retención de la base de datos.

> Aviso de alcance. Este documento no es asesoramiento legal. Señala lo que hay
> que revisar antes de operar públicamente; la decisión final corresponde a la
> persona responsable del servicio.

---

## 1. Qué datos contienen las copias

Una copia es una fotografía completa de la base SQLite. Contiene, entre otras:

| Tabla | Contenido | Sensibilidad |
| --- | --- | --- |
| `public_submissions` | `uid`, `declared_region`, `client_ip`, estado, `token_hash` | **Datos personales**: UID e IP son identificables |
| `followers` | registro de participantes (UID y metadatos) | **Datos personales** |
| `like_requests` | solicitudes y sus resultados | **Datos personales**: UID e IP (borrados al retirar el consentimiento; el resto, purgado por retención) |
| `counter_observations` | contadores antes/después | **Datos personales**: UID (borrado al retirar; el resto, purgado por retención) |
| `api_clients` | `key_prefix`, `key_hash` (HMAC con pepper) | Credenciales **no reversibles** |
| `audit_events` | ids internos y cambios de estado | Sin UID ni IP (verificado en Misión 9); se eliminan con su solicitud |

Puntos importantes, comprobados en la auditoría de la Misión 9:

- **No hay contraseñas de Free Fire** en ninguna tabla.
- **No hay tokens en claro**: solo `token_hash` (SHA-256 de 32 bytes de entropía,
  no reversible).
- `key_hash` es un HMAC con el *pepper* del servidor: sin el pepper no es
  reutilizable.
- Un UID retirado se borra **de todas las tablas** (portal, `like_requests` y
  `counter_observations`), pero **puede seguir presente en copias antiguas**.
  Esto es normal y hay que gestionarlo por la vía de la retención de copias
  (§3), no reescribiendo copias.
- La retención activa (Misión 13) alcanza a `public_submissions` (retiradas y
  activas caducadas), `like_requests` (con sus `audit_events`) y
  `counter_observations`. Una copia no debe sobrevivir mucho más que esos datos:
  ver el plazo de retención de copias en §4.

Conclusión: **una copia debe tratarse como material con datos personales.** No
es un archivo inocuo.

---

## 2. Quién puede acceder y con qué permisos

- Solo la persona operadora (y quien ella autorice expresamente por escrito).
- Los archivos y su directorio deben tener permisos restrictivos. El script ya
  lo hace:

  ```
  -rw-------  (0600)  el archivo de copia
  drwx------  (0700)  el directorio de copias
  ```

- **Nunca** copiar respaldos a directorios servidos por un servidor web, a una
  carpeta compartida o a un repositorio Git.
- Si la copia sale del equipo (por ejemplo, a un disco externo o a un servicio
  de almacenamiento), debe ir **cifrada** y con acceso controlado.
- Verificar los permisos tras cada copia:

  ```bash
  ls -l  ./backups            # debe mostrar drwx------
  ls -l  ./backups/*.db       # debe mostrar -rw-------
  ```

---

## 3. Dónde guardarlas

- **Local, en un directorio dedicado** (por defecto `backend/backups/`), con
  permisos 0700/0600.
- **Fuera del árbol del repositorio** si ese directorio pudiera acabar en un
  `git add` accidental. Comprobar `git status` antes de cualquier commit.
- **Una segunda ubicación cifrada** para copias que deban sobrevivir a la
  pérdida del equipo. Debe cumplir los mismos requisitos de acceso que el
  original.

No se elige aquí un proveedor externo: eso es una decisión del operador y queda
fuera del alcance de esta misión.

---

## 4. Frecuencia y conservación propuestas

Propuesta **justificada por el uso previsto** (beta privada, pocos
participantes, sin envío real todavía). No es una obligación legal.

| Momento | Acción |
| --- | --- |
| Antes de cada prueba manual o sesión de beta | Copia manual + verificación |
| Una vez al día, si el servicio queda en marcha | Copia manual (o programada **por el operador**, no en esta misión) |
| Antes de cualquier cambio de esquema o actualización | Copia + verificación |

> **Relación con la purga de retención (Misión 14).** La purga elimina datos
> personales de la **base activa** pasado su plazo; **no toca las copias**. Una
> copia antigua puede contener datos que ya se borraron de la base viva, por eso
> §6 manda eliminar las copias vencidas. La purga se ejecuta con
> `backend/scripts/run_purge.py` (ver `docs/MISION-14-RESULTADO.md`); es
> independiente del procedimiento de copias.

Conservación propuesta para la beta privada:

- **Últimos 7 días: conservar todas las copias.**
- **Entre 8 y 30 días: conservar una copia por día.**
- **Más de 30 días: eliminar** (§6). El número 30 se alinea con
  `LIKES999_PUBLIC_RETENTION_DAYS` (por defecto, 30), de modo que una copia no
  sobreviva mucho más que los datos activos que contiene.

Estos números son una **propuesta razonable para una beta pequeña**, no un
mínimo legal. Antes de operar públicamente hay que decidir la política de
retención con criterio jurídico (ver §7).

---

## 5. Restaurar a una ruta separada y verificar

Nunca se restaura sobre la base activa. El script **se niega** a sobrescribir un
archivo existente, precisamente para proteger la base viva.

```bash
cd backend

# 1) Crear una copia nueva (verificada automáticamente)
python scripts/backup_db.py --out ./backups

# 2) Restaurar a una RUTA NUEVA (no sobrescribe nada)
python scripts/backup_db.py --restore ./backups/likes999-<fecha>.db \
                            --dest ./restore/likes999.db

# 3) Verificar la copia restaurada de forma independiente
python scripts/backup_db.py --verify ./restore/likes999.db
```

Qué debe verse:

- `integrity_check: ok` y `VERIFICACION OK.`
- El mensaje `El destino es un archivo NUEVO; la base original no se ha tocado.`

Solo después, y con el backend **detenido**, se puede apuntar
`LIKES999_DATABASE_URL` al archivo restaurado. Comprobar antes el contenido con
una consulta de solo lectura.

Comprobación de seguridad (recomendada tras cada restauración):

```bash
# El hash de la base viva no debe cambiar al restaurar en otra ruta
sha256sum <base-viva>.db
```

---

## 6. Eliminar copias vencidas sin afectar la base activa

Reglas:

1. **Identificar** las copias a eliminar por fecha en el nombre
   (`likes999-AAAAMMDD-HHMMSS.db`), no por orden de directorio.
2. **Comprobar primero** que existe al menos una copia reciente verificada:

   ```bash
   python scripts/backup_db.py --verify ./backups/likes999-<la-mas-reciente>.db
   ```

3. **Eliminar solo archivos de copia** que cumplan la antigüedad de §4. Nunca
   tocar la base activa ni el directorio `restore/`.
4. **No usar comodines amplios** (`rm -rf ./backups/*`) ni eliminar el
   directorio completo.
5. Registrar qué se eliminó y cuándo (nota manual basta en la beta).

En esta misión **no se elimina ninguna copia**: esta sección es la política, no
una orden de ejecución.

---

## 7. Qué revisar antes de operar públicamente

No se inventan obligaciones legales. Son puntos que hay que **decidir con
asesoría** antes de abrir el servicio al público:

- Base jurídica para tratar UID e IP (por ejemplo, GDPR/LGPD y normativa local).
- Plazo de retención definitivo de datos activos **y** de copias.
- Cifrado en reposo y en tránsito de las copias que salgan del equipo.
- Procedimiento de atención a solicitudes de acceso, rectificación y supresión.
- Quién es el responsable del tratamiento y cómo se documenta.
- Si se usa un servicio de almacenamiento externo, su contrato y ubicación.

Mientras no haya envío real de likes ni datos de terceros sin consentimiento,
estos puntos son de baja urgencia; se vuelven críticos al abrir al público.

---

## 8. Qué hacer si se pierde o se expone una copia

**Si se pierde una copia (no hay filtración):**

1. Comprobar si es la única copia reciente. Si lo es, crear una nueva **cuanto
   antes** desde la base viva.
2. Verificar que la base viva sigue íntegra (`--verify` sobre una copia nueva).
3. Anotar el incidente.

**Si una copia se expone (filtración):**

1. **Contener**: retirar el archivo del lugar expuesto y restringir el acceso.
2. **Evaluar el contenido**: la copia contiene UID e IP (datos personales), pero
   **no** contraseñas ni tokens en claro. Los `token_hash`/`key_hash` no son
   reutilizables sin el secreto del servidor.
3. **Rotar secretos del servidor** por prudencia si la copia incluyó
   `api_clients`: regenerar el *pepper* invalida los `key_hash` antiguos. Esto
   obliga a reemitir las claves de API.
4. **Notificar** según corresponda, una vez decidido con asesoría (no se asume
   aquí ningún plazo legal concreto).
5. **Documentar** causa, alcance y medidas tomadas.

---

## 9. Referencias

- `backend/scripts/backup_db.py` — respaldo, verificación y restauración.
- `docs/MISION-9-AUDITORIA.md` — permisos 0600/0700 y prueba de restauración.
- `docs/LIMITATIONS.md` — riesgos abiertos (retención, SQLite, límites por IP).
