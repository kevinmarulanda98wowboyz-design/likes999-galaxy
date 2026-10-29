# M55 — Fase 3: interfaces de escritura (investigación)

**Fecha de consulta:** 2026-10-29. **Modo:** solo lectura pública, sin ejecutar
ningún envío, sin extraer secretos.

**Pregunta:** ¿existe una interfaz **documentada y autorizada** para modificar los
likes de un perfil de Free Fire por UID?

**Respuesta corta:** **No.** No hay API pública de Garena. Lo que existe son
proyectos que **automatizan el protocolo interno del cliente** con cuentas de
invitado — es decir, elusión de autenticación — y landings de revendedores sin
contrato público. Ninguno acredita autorización.

## 1. Portal de desarrolladores de Garena

| Host | Resultado |
|---|---|
| `developer.garena.com` | **no resuelve** (NXDOMAIN) |
| `developers.garena.com` | **no resuelve** (NXDOMAIN) |

No hay portal público de desarrolladores ni documentación de API de Free Fire.
(Reconfirmado en esta misión; ya constaba en `docs/PROVIDER-AUTHORIZATION.md`.)

## 2. Repositorios candidatos (inspeccionados por API de GitHub)

| Repo | Lenguaje | Estrellas | Licencia | Últ. push | ¿Código real de envío? | Naturaleza |
|---|---|---|---|---|---|---|
| `Boubarad/free-api-like-freefire` | Python | 0 | **sin licencia** | 2025-11-02 | **Sí** (protobuf + cuentas de invitado) | Automatiza protocolo interno de Garena |
| `mrjackff/FreeFire-Like-API` | Python | 0 | **sin licencia** | 2025-10-14 | **Sí** (fork del anterior) | Igual; añade `pak_config.json` |
| `nyckson06/likesff-v2` | — | 0 | MIT | 2025-08-19 | **No** (solo README + LICENSE) | Envuelve un servidor externo |
| `freefire-dev/FF_Likes` | — | 22 | **sin licencia** | 2025-12-03 | **No** (solo README + imágenes) | Landing de un sitio externo |

### 2.1 Qué hacen realmente los que sí envían

`Boubarad/…` y `mrjackff/…` son el **mismo proyecto** (el segundo es un fork; su
README clona el del primero). Mecanismo observado en `app/like_routes.py`,
`app/token_manager.py`, `app/utils/crypto_utils.py`, `app/utils/protobuf_utils.py`:

* **Protobuf propio** (`like_pb2.py`, `uid_generator_pb2.py`,
  `like_count_pb2.py`) para hablar el protocolo del cliente.
* **Cifrado AES** (`encrypt_aes`) y cabeceras construidas con `get_headers(token)`.
* Endpoint interno tipo `…/GetPlayerPersonalShow` para resolver región.
* **Cuentas de invitado con credenciales incrustadas** en
  `config/br_config.json`, `europe_config.json`, `ind_config.json`, `pak_config.json`.

**Regiones configuradas:** `BR`, `EUROPE`, `IND`, `PAK`. **No** hay `SAC`, `US` ni
`NA` explícitos: no se puede afirmar cobertura LATAM.

**Por qué esto no es utilizable por LIKES999** (independientemente de que
funcione): usa cuentas de invitado con contraseñas incrustadas y automatiza el
protocolo interno del juego. Es exactamente lo que los ToS de Garena prohíben en
(j) —superar medidas de autenticación— y (h)/(s). **No** se ha copiado, ejecutado
ni reutilizado su código. No se reproducen aquí las credenciales.

### 2.2 Qué hacen los que no envían

* `nyckson06/likesff-v2`: el repositorio **no contiene código de envío**; solo
  README y LICENSE. El servicio real vive en un servidor externo, sin contrato
  público.
* `freefire-dev/FF_Likes`: solo README e imágenes; apunta a un sitio externo. **No
  es código auditable.**

## 3. Distinción crítica: perfil ≠ escritura

| Operación | ¿Existe documentación pública autorizada? |
|---|---|
| **Leer** un perfil (contador, apodo, región) | No hay API pública de Garena; existen mirrors no oficiales, sin autorización |
| **Escribir** likes | **No** existe interfaz autorizada documentada |

Tener una API de perfil **no** implica tener una API de escritura. No se ha
encontrado ninguna fuente que acredite autorización para la escritura.

## 4. Conclusión de la fase

* **No hay interfaz de escritura autorizada.** El bloqueo no es de software: es de
  autorización. Los proyectos que sí envían lo hacen por una vía que LIKES999
  tiene prohibida (credenciales incrustadas + protocolo interno del cliente).
* **No se rellenará el vacío con código especulativo.** No se implementa ningún
  inyector, exploit, falsificación de solicitudes ni evasión de protecciones.
* **El requisito exacto para continuar** es: autorización por escrito de Garena (o
  de un revendedor que la posea y la ceda) **más** una interfaz documentada y un
  contrato de solicitud/respuesta. Sin eso, no hay emisor propio legítimo.
