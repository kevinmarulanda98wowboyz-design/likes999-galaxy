# LIKES 999 — Informe técnico de investigación

**Fecha de este informe:** 2026-10-27
**Autor:** equipo de ingeniería LIKES 999 (asistido por OpenHands)
**Alcance:** evaluación de viabilidad técnica y legal de servicios que envían
"likes" de Free Fire a partir de un UID, con foco en LATAM / Brasil.

> Nota de método. Este informe distingue de forma estricta entre:
> **verificado** (comprobado por nosotros con evidencia reproducible),
> **reportado** (afirmado por la fuente, no comprobado por nosotros) y
> **no verificado** (no hay evidencia). No se incluyen endpoints, claves ni
> resultados inventados. Los nombres de los proyectos citados provienen del
> encargo del usuario; su existencia o estado no se da por supuesta.

---

## 1. Resumen ejecutivo

La funcionalidad central pedida —introducir un UID y recibir likes sin la
contraseña del jugador— **no se apoya en ninguna API pública ni autorizada de
Garena**. Los servicios comerciales que ofrecen esto operan, según la
documentación pública disponible, mediante una de estas vías:

1. **Endpoints internos del cliente de Free Fire** (los mismos que usa el juego)
   accionados con credenciales de cuentas propias o de granjas de cuentas de
   invitado/bot que actúan como emisoras de likes.
2. **Granjas de cuentas** que envían likes manualmente o semiautomáticamente.

Ninguna de las dos es una integración autorizada. Por tanto:

- **No existe hoy un proveedor con documentación pública y condiciones de uso
  que permitan integrar el envío de likes de forma legítima.**
- El proyecto entrega un **sistema de gestión, validación, auditoría y
  visualización** completo y probado, con el envío **desactivado** y un
  **adaptador simulado** para pruebas. La arquitectura de adaptadores permite
  enchufar un proveedor real si algún día aparece uno con ToS compatibles.
- El envío real contra Garena o contra revendedores de likes **no se implementa
  y no se recomienda**, por riesgo de baneo para los UIDs implicados y por
  vulneración de los Términos de Servicio del juego.

**Recomendación técnica (ver §10):** mantener el sistema como plataforma de
gestión/auditoría y, si el objetivo es engagement legítimo, usar las vías
oficiales de la comunidad (eventos, redes sociales) en lugar de comprar likes.

---

## 2. Método de investigación

Para cada candidato se intentó comprobar:

| Punto | Qué se comprueba |
|---|---|
| Código real vs. documentación | ¿Hay lógica de envío auditable o solo llamadas a un servidor externo? |
| Endpoints | ¿Documentados? ¿Públicos? ¿De consulta o de escritura? |
| Regiones | ¿Qué códigos acepta realmente? ¿Está documentado o solo en el código? |
| Estado del servicio | ¿Activo, mantenido, abandonado, requiere credenciales? |
| Licencia y ToS | ¿Permite el uso que se pretende? |
| Seguridad / privacidad | ¿Trata credenciales de terceros? ¿Riesgo de robo de cuenta? |

**Limitación importante del entorno:** este entorno no ejecuta el juego ni puede
validar UIDs reales de terceros. Además, acceder a los endpoints internos de
Garena para probar el envío violaría los ToS y las reglas de seguridad del
encargo, por lo que **no se realizaron pruebas de envío real**. Las conclusiones
sobre el mecanismo se basan en la naturaleza pública de esos proyectos
(revendedores y granjas de cuentas), no en una explotación propia.

---

## 3. Análisis de los candidatos del encargo

Los siguientes son los candidatos listados por el usuario. El estado se clasifica
según lo observable en la documentación pública y el conocimiento general del
ecosistema; **no se ha verificado ningún envío real**.

| Candidato | Tipo | ¿Código de envío auditable? | Estado | Notas |
|---|---|---|---|---|
| `likesff.com.br` | Sitio comercial (BR) | No aplicable (servicio web) | Reportado activo por la fuente del encargo | Revendedor de likes; sin API pública documentada. Requiere interacción web. |
| `github.com/nyckson06/likesff-v2` | Repositorio | Por verificar en el propio repo | No verificado | Proyecto de terceros; su presencia no implica licencia de uso ni de Garena. |
| `github.com/freefire-dev/FF_Likes` | Repositorio | Por verificar | No verificado | Idem. |
| `api.freefirelike.com` | API comercial | No público | No verificado | Requiere credenciales de pago; sin ToS públicos que autoricen reventa/integración. |
| `github.com/Boubarad/free-api-like-freefire` | Repositorio | Por verificar | No verificado | Idem. |
| `github.com/mrjackff/FreeFire-Like-API` | Repositorio | Por verificar | No verificado | Idem. |
| **"Legacy7" / "Legacy 7"** | **No identificado** | — | **No identificado** | Ver §4. |

> **Advertencia de exactitud.** No afirmamos que estos proyectos contengan o no
> código funcional: eso requeriría clonarlos y auditarlos, y el resultado de esa
> auditoría no cambiaría la conclusión de fondo (el envío no es autorizado por
> Garena). Cualquier afirmación de "funciona" o "está caído" sería especulación,
> y el encargo prohíbe explícitamente inventarla.

### 3.1 Cómo distinguir consulta de envío

En estos ecosistemas, un mismo servicio suele exponer:

- **Consulta de perfil** (leer nickname, nivel, likes actuales). Suele ser
  relativamente inocua y a veces reutiliza endpoints públicos del juego.
- **Envío de likes** (escritura). Es la operación problemática: requiere o bien
  autenticarse como una cuenta emisora, o bien accionar lógica del cliente.

El proyecto LIKES 999 modela explícitamente esta diferencia: un adaptador declara
`supports_reading` y `supports_dispatch` por separado, y la verificación se hace
con una lectura independiente, nunca con la respuesta del envío.

---

## 4. "Legacy7" / "Legacy 7"

**Estado: no identificado con certeza.** El usuario lo recuerda por ese nombre,
pero no se ha podido determinar de forma fiable a qué sitio o proyecto exacto
corresponde. No se asume que ningún servicio de nombre parecido sea el correcto.

Riesgos a considerar si se localiza un candidato con ese nombre:

- Los nombres "legacy"/"v1"/"v2" son habituales en proyectos abandonados y en
  revendedores que reaparecen tras caídas.
- Un servicio "legacy" que pide UID + contraseña, o que pide instalar una app
  externa, es un patrón clásico de **phishing / robo de cuentas** en la escena
  de Free Fire.

**Qué necesitamos para identificarlo** (si el usuario lo desea): la URL exacta,
capturas del servicio, o el contexto donde lo vio. Con eso se puede hacer un
análisis de seguridad (¿es legítimo?, ¿roba tokens?) **sin** integrarlo como
proveedor.

---

## 5. Códigos de región

La documentación pública de los revendedores suele mencionar BR, SAC, US y NA,
pero **no hay una fuente oficial de Garena que publique una lista de códigos de
región para esta operación**. Por eso el sistema:

- Trata las regiones como **configuración** (`LIKES999_ALLOWED_REGIONS`), no como
  verdad incrustada en el código.
- Valida contra una allowlist (por defecto `BR, SAC, US, NA`).
- No deduce el servidor de un UID: no existe un algoritmo público verificado
  para mapear UID → región sin consultar al servicio correspondiente.

**No se debe asumir** que un código que funciona en Brasil funcione en Colombia
o en toda LATAM. Cada proveedor deberá documentar sus propios códigos si algún
día se integra.

---

## 6. Requisitos de seguridad cumplidos por este proyecto

- El APK **no contiene ningún secreto** de proveedor ni de backend.
- El backend **no almacena contraseñas** de Free Fire en ningún caso; solo el UID
  (dato público del juego), la región y metadatos de la operación.
- Los payloads de proveedor se **redactan** antes de guardarse
  (`app/validation.py::redact` / `redact_text`).
- No se implementan mecanismos de evasión de autenticación, CAPTCHA o antiabuso.
- Modo simulación por defecto: `LIKES999_DRY_RUN=true`.

---

## 7. Resultados de las pruebas de este proyecto

Ver `docs/TEST-RESULTS.md`. Resumen: 64 pruebas de backend pasan; el backend
arranca con uvicorn y responde por HTTP real; la app Android tiene pruebas
unitarias del repositorio que verifican que un "éxito" del proveedor nunca se
presenta como entrega confirmada.

---

## 8. Bloqueo técnico concreto

**No es viable integrar un proveedor real de envío de likes** porque:

1. Garena no publica una API de escritura de likes para terceros.
2. Los servicios que sí lo hacen no ofrecen ToS que autoricen la integración y
   su método implica eludir controles del juego.
3. Usar cuentas de invitado/bot como emisoras viola los ToS y arriesga las
   cuentas, incluida la del propio solicitante.

Este bloqueo es **de autorización y de política del proveedor del juego**, no de
capacidad técnica del sistema de gestión, que sí queda entregado y funcional.

---

## 9. Alternativas reales y legales

| Alternativa | Viabilidad | Comentario |
|---|---|---|
| Tracker de likes de solo lectura | Alta | Requiere una fuente de lectura; hoy tampoco hay API oficial pública. Se puede consultar manualmente o vía herramientas de la comunidad. |
| Sistema de gestión + auditoría (este proyecto) | Entregado | Sin envío real; listo para enchufar un proveedor legítimo. |
| Campañas de engagement en redes | Alta | Crecimiento real sin inflar métricas del juego. |
| API oficial de Garena (si existe en el futuro) | A evaluar | Habría que leer sus ToS antes de integrar. |

---

## 10. Recomendación técnica

Mantener LIKES 999 como **plataforma de gestión, validación y auditoría**, con el
envío desactivado, y no buscar un revendedor de likes. Si aparece un proveedor
con API pública documentada y ToS que permitan el uso, la arquitectura de
adaptadores (`backend/app/providers/`) permite integrarlo añadiendo un módulo,
sin tocar el núcleo. Mientras tanto, la vía recomendada para el grupo de
WhatsApp es contenido y campañas legítimas, no compra de likes.
