# Preparación para la beta privada — LIKES 999 GALAXY

Fecha: 2026-10-28
Commit de referencia: `be82673` (base M14; más los documentos de esta misión).
Estado del envío real: **bloqueado** (único proveedor `simulated`).

Este documento responde a una sola pregunta: **¿podemos invitar ya a
voluntarios?** Reúne los requisitos, su estado comprobado y lo que falta. No
sustituye a los informes de misión; los resume.

---

## 0. Respuesta corta

**Todavía no.** El sistema es seguro y estable en lo esencial, pero falta la
prueba en un teléfono Android real y una decisión sobre el manejo de copias.
Ninguno de esos bloqueos depende de terceros.

| Requisito | Estado |
| --- | --- |
| Seguridad y aislamiento de participantes | **Cumplido** |
| Restauración probada | **Cumplido** |
| Política de copias definida | **Cumplido** (documentada; sin automatizar) |
| Prueba física en Android | **Pendiente** |
| Información clara para voluntarios | **Parcial** (texto listo; falta hoja de invitación) |
| Proveedor autorizado (solo si se ofrecen likes reales) | **No existe** |

---

## 1. Seguridad y aislamiento de participantes

**Cumplido.** Verificado en vivo (Misión 9) y cubierto por pruebas.

- [x] El consentimiento es explícito; sin él, el registro se rechaza (400).
- [x] La retirada borra de verdad: `uid`, `region` y `client_ip` quedan vacíos
      y el estado pasa a `deleted`.
- [x] El token se guarda solo como hash (SHA-256 de 32 bytes de entropía) y se
      muestra una sola vez.
- [x] **Conocer el UID de otra persona no permite ver su solicitud ni obtener su
      token.** Consulta por UID → 404; UID como token → 404; 20/20 tokens
      aleatorios → 404.
- [x] Aislamiento entre participantes: un token solo muestra su propia fila.
- [x] Límite de lectura/escritura activo (429 al superar el umbral).
- [x] Panel con sesión firmada, CSRF (403) y rechazo de sesión manipulada (401).
- [x] Ningún endpoint de datos responde sin credenciales.
- [x] Sin contraseñas de Free Fire en código, APK ni base de datos.

---

## 2. Restauración probada

**Cumplido** (Misión 9, `docs/BACKUP-POLICY.md` §5).

- [x] `backup_db.py` crea copias en caliente y las verifica
      (`PRAGMA integrity_check` + tablas esperadas).
- [x] Restauración a una **ruta nueva** con `--restore/--dest`.
- [x] **Nunca sobrescribe** un destino existente: restaurar sobre la base viva
      se rechaza y el hash de la base no cambia.
- [x] Un respaldo corrupto no crea destino.
- [x] 8 pruebas automáticas cubren permisos y restauración.

---

## 3. Política de copias definida

**Cumplido como documento** (`docs/BACKUP-POLICY.md`). En esta misión no se
automatiza nada ni se borran copias.

- [x] Qué datos contienen las copias y quién puede acceder (0600/0700).
- [x] Dónde guardarlas y cómo mantener permisos restrictivos.
- [x] Frecuencia y conservación propuestas (7 días todas; hasta 30 días una por
      día), justificadas para una beta pequeña y alineadas con la retención de
      30 días de la base.
- [x] Cómo restaurar y verificar.
- [x] Cómo eliminar copias vencidas sin tocar la base activa.
- [x] Qué hacer si se pierde o se expone una copia.
- [ ] **Decisión del operador**: confirmar la política y, si aplica, programar
      las copias (fuera del alcance de esta misión).

---

## 4. Prueba física en Android

**Pendiente.** No ejecutada y **no simulada**.

- Este entorno **no** tiene JDK, Android SDK ni `adb`, por lo que no se ha
  compilado ni instalado el APK en un dispositivo.
- El procedimiento completo está en `docs/ANDROID-TEST-CHECKLIST.md` (Redmi 15C).
- Lo que sí está verificado de forma automática: sin desbordamiento a
  360/390/400 px, y todas las pruebas funcionales del portal.

Bloqueo: se necesita el teléfono en la mano y el entorno de compilación
Android. Es el requisito de mayor peso que queda abierto.

---

## 5. Información clara para voluntarios

**Parcial.** El portal ya explica su propósito y para qué se guarda cada dato
(Misión 8), y existe una **página de privacidad pública** en `/privacidad`
(Misión 13). Falta una hoja breve de invitación que el voluntario lea **antes**
de participar.

La página de privacidad **no inventa** la identidad del responsable: mientras no
se definan `LIKES999_PRIVACY_CONTROLLER` y `LIKES999_PRIVACY_CONTACT`, muestra un
marcador explícito y advierte de que la beta pública queda bloqueada.

Contenido que debe tener esa hoja (a redactar por el operador):

- Qué se prueba: el **flujo de registro y seguimiento**, no la entrega de likes.
- Qué NO va a pasar: **no se enviarán likes**; no hay proveedor autorizado.
- Qué datos se piden: UID público y región declarada; **nunca** la contraseña.
- Cómo retirar el consentimiento y que los datos se borran.
- Que puede abandonar en cualquier momento sin dar explicaciones.

---

## 6. Proveedor autorizado (solo si se pretenden likes reales)

**No existe.** El envío real permanece bloqueado por diseño.

- Único proveedor registrado: `simulated` (`performs_real_side_effects=False`).
- `has_authorized_provider()` → `False`.
- `dispatch_allowed()` es **fail-closed**: un proveedor real sin autorización
  escrita y sin referencia verificable se rechaza.
- Vía para cambiarlo: permiso escrito de Garena
  (`docs/PROVIDER-AUTHORIZATION.md`).

Si la beta se plantea **solo como gestión y seguimiento** (sin entrega), este
punto no bloquea. Si se pretende entregar likes reales, **bloquea por completo**.

---

## 7. Qué falta antes de invitar voluntarios

1. **Prueba en el Redmi 15C** siguiendo `docs/ANDROID-TEST-CHECKLIST.md`.
2. **Confirmar la política de copias** (`docs/BACKUP-POLICY.md`) y decidir si se
   programa o se hace manual.
3. **Redactar la hoja de invitación** (§5).
4. **Definir la identidad del responsable** (`LIKES999_PRIVACY_CONTROLLER`,
   `LIKES999_PRIVACY_CONTACT`) y revisar `/privacidad` (Misión 13). Sin esto, la
   página lo declara pendiente y la beta pública queda bloqueada.
5. **Ejecutar o programar la purga de retención** con
   `python backend/scripts/run_purge.py` (manual) o instalando una plantilla de
   `deploy/scheduler/` (programada). Ver `docs/MISION-14-RESULTADO.md`. En el
   entorno de desarrollo **no hay planificador activo**: si no se instala uno, la
   purga se ejecuta a mano. Previsualiza antes con `--dry-run` y comprueba el
   último resultado con `--status`.
6. **Primera ronda con datos 100% sintéticos**, con el operador presente.

## 8. Qué falta antes de abrir al público

Además de lo anterior (ver también `docs/LIMITATIONS.md` y
`docs/MISION-8-BETA-PRIVADA.md` §7.2):

- Proveedor autorizado, si se ofrecen likes reales.
- Verificación independiente del resultado (contador antes/después).
- Limitador de tasa distribuido y base de datos adecuada para concurrencia.
- 2FA en el panel y firma de *release* del APK.
- Revisión de las condiciones de uso y de la base jurídica del tratamiento
  de datos (`docs/BACKUP-POLICY.md` §7).

---

## 9. Decisión

**Beta privada: BLOQUEADA** hasta completar §7.1–§7.4 (teléfono, política de
copias confirmada, hoja de invitación, identidad del responsable). Es una decisión
conservadora: el software está listo; falta la comprobación humana y una decisión
operativa.

El envío real seguirá bloqueado. No se conectan proveedores, WhatsApp, anuncios
ni servicios externos. No se recopilan UIDs reales. No se invita ni se despliega
desde esta misión.
