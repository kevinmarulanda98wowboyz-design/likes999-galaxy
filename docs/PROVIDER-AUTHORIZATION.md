# Vías legítimas de autorización de un proveedor

Este documento responde a una pregunta concreta: **¿qué tendría que pasar para
que LIKES 999 pudiera enviar likes de verdad?** La respuesta corta es que hoy no
existe ninguna vía, y este documento explica por qué, con fuentes oficiales.

Todo lo aquí citado se consultó el **2026-10-27** desde estas direcciones
públicas:

| Fuente | URL | Resultado |
|---|---|---|
| Términos de Servicio de Garena | `https://content.garena.com/legal/tos/tos_en.html` | 200 — "Last modified: 29 June 2026" |
| Política de Privacidad de Garena | `https://content.garena.com/legal/pp/pp_en.html` | 200 |
| Sitio oficial de Free Fire | `https://ff.garena.com/en/` | 200 |
| Soporte / FAQ oficial de Free Fire | `https://ff.garena.com/en/support/` | 200 |
| Portal de desarrolladores `developer.garena.com` | `https://developer.garena.com/` | **No resuelve** (DNS NXDOMAIN) |
| Portal de desarrolladores `developers.garena.com` | `https://developers.garena.com/` | **No resuelve** |

**No se encontró ningún portal público de desarrolladores ni documentación de
API de Garena para Free Fire.** Se probaron las dos variantes de subdominio
habituales; ninguna existe. Esto no es una opinión: es el resultado de las
consultas de la tabla.

---

## 1. Lo que dicen los Términos de Servicio de Garena

Los ToS (última modificación **29 de junio de 2026**) establecen, entre otras,
estas prohibiciones textuales. Las letras entre paréntesis son las del documento
original.

> "(g) ... authorize the modification, creation of derivative works, or
> translation of the Services without the express permission of Garena"

> "(h) use the Services for any **commercial purpose or the benefit of any third
> party** or any manner not permitted by the licenses granted herein"

> "(j) attempt to **decompile, reverse engineer, disassemble or hack** the
> Services (or any portion thereof) or any network connected with the Services,
> or to attempt to **breach, defeat or overcome any authentication measures**,
> encryption ..."

> "(s) use any modified, hacked, or other **unauthorized version of the
> Services**, including to cheat, gain unfair advantage relative to other Users,
> or for any other purpose"

> "you agree that you will **not use any robot, spider or any other automatic
> device or manual process** to monitor or copy our Content, **without our prior
> written consent**"

Lectura de ingeniería: enviar likes a un UID mediante un mecanismo no publicado
por Garena caería, como mínimo, en (h) —uso comercial o beneficio de terceros— y
en (j) —intentar superar medidas de autenticación—. La única salida que los
propios ToS contemplan es el **"prior written consent"** de Garena.

---

## 2. Lo que dice el soporte oficial de Free Fire

El FAQ oficial de soporte define así lo prohibido:

> "Cheating includes using any **unauthorized third-party programs that are not
> released by Garena**, modifying the game client, and/or playing in a modified
> game client to access functions that are non-existent in the official game."

> "**Any software that attempts to decompile, reverse engineer, disassemble, or
> hack** the Services (or any portion thereof), or to **defeat or overcome any
> encryption technology or security measures** implemented by Garena ... **is
> prohibited**."

Un servicio que, por fuera del juego, provoca likes en el perfil de un jugador
está creando "funciones que no existen en el juego oficial" y operando sobre la
plataforma sin autorización. Es exactamente el supuesto que el FAQ describe.

---

## 3. Consecuencia para este proyecto

| Pregunta | Respuesta con la evidencia de arriba |
|---|---|
| ¿Existe una API pública de Garena para enviar likes? | **No.** No hay portal de desarrolladores ni documentación. |
| ¿Puede LIKES 999 enviar likes por sí mismo? | **No.** Sería ingeniería inversa y elusión de autenticación: (j) y (s). |
| ¿Puede integrar a un revendedor (LegacyC7, likesff, etc.)? | **No sin autorización por escrito.** Sería uso comercial en beneficio de un tercero: (h). Además esos servicios no publican API ni ToS de integración. |
| ¿Hay alguna vía legítima? | Solo el **consentimiento escrito de Garena**. Es la única que los propios ToS admiten. |

Por eso el envío real está **bloqueado por código** (`performs_real_side_effects`
+ `authorized` + referencia de autorización, en `backend/app/providers/base.py`),
y no depende de la buena voluntad de quien configure el sistema.

---

## 4. Vías que SÍ son legítimas (en orden de realismo)

### 4.1 Autorización escrita de Garena (la única vía de envío)

Requisitos, si algún día se persigue:

1. Contacto formal por los canales de soporte/negocio oficiales de Garena.
2. Petición explícita de permiso para operar sobre la plataforma.
3. Si lo conceden: **documentación de endpoints**, entornos de prueba y un
   identificador de integración.
4. Referencia de la autorización (contrato, ticket, correo con dominio de
   Garena) registrada en `authorization_reference` del adaptador.

**Probabilidad realista hoy:** muy baja. Garena no publica un programa de
desarrolladores para esto y el ToS apunta en sentido contrario.

### 4.2 Resolución de perfil con datos que el propio jugador aporta

Lo que **sí** hace el proyecto y no requiere permiso de nadie:

- Validar el UID y su formato.
- Detectar el clúster de servidor con una fuente de solo lectura, marcando
  `ambigua` cuando no se puede decidir.
- Llevar límites, deduplicación, auditoría y estados.

Esto ya está implementado y probado.

### 4.3 Programa de creadores / marca de Free Fire

Los programas de creadores de contenido (no de integración) pueden dar acceso a
activos de marca y a canales de soporte, pero **no** autorizan a enviar likes por
API. No sirven como vía técnica.

### 4.4 Proveedor comercial con permiso verificable

Si en el futuro aparece un revendedor que (a) publique una API documentada,
(b) tenga un ToS que permita la integración por terceros y (c) permita leer el
contador antes y después, entonces se podría escribir un adaptador. Hoy
**ninguno** de los candidatos auditados cumple las tres. Ver
`docs/PROVIDERS.md` y `docs/PROVIDER-AUDIT.md`.

---

## 5. Procedimiento para añadir un proveedor autorizado

Cuando exista uno, el camino es corto y está preparado:

1. Crear un adaptador en `backend/app/providers/<nombre>.py` heredando de
   `LikeProvider`.
2. Declarar `performs_real_side_effects = True`, `authorized = True` y una
   `authorization_reference` no vacía.
3. Implementar `read_counter` (obligatorio para poder verificar) y
   `request_likes`.
4. **No** registrar el adaptador por defecto: debe activarlo un operador con
   `LIKES999_ACTIVE_PROVIDER`.
5. Añadir pruebas contra un cliente falso, como ya hace
   `tests/test_provider_integration.py`.
6. Ejecutar el protocolo de pruebas consentidas de `docs/TEST-PROCEDURE.md` con
   un UID propio, y comprobar el contador antes y después.

La puerta de `dispatch_allowed` seguirá negándose mientras falte cualquiera de
esos elementos, y las pruebas de `tests/test_phase4_regression.py` lo verifican.

---

## 6. Riesgos de ignorar esto

| Riesgo | Consecuencia |
|---|---|
| Ban de las cuentas de los miembros | El FAQ de soporte lo contempla explícitamente. |
| Ban de las cuentas-bot usadas por el revendedor | Arrastra a quien integre. |
| Phishing / robo de cuentas | Los servicios "solo UID" suelen pedir login; ya vimos que LegacyC7 usa Google. |
| Responsabilidad legal | Uso comercial y elusión de medidas técnicas: ToS (h) y (j). |
| Datos personales | Tratar UID y perfiles de terceros exige base legal; ver `docs/RESEARCH.md`. |

---

## 7. Resumen

- **No hay** API pública de Garena. Verificado por consulta directa.
- Los ToS prohíben el uso comercial en beneficio de terceros y la elusión de
  autenticación. Citado textualmente.
- La única vía de envío es el permiso escrito de Garena.
- Mientras no exista, LIKES 999 sigue siendo un sistema completo de **gestión,
  validación y auditoría**, con el envío real desactivado y verificablemente
  desactivado.
