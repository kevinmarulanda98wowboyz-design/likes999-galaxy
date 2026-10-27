# Consulta a Guild Manager / GM Studios — borrador y hallazgos

Fecha: 2026-10-27
Contexto: determinar si «HYPER LIKE APP» está desarrollado o alojado por
Guild Manager / GM Studios, o si esa empresa solo lleva el sistema de tickets.

> Este documento tiene dos partes: (1) lo que se ha podido comprobar en fuentes
> públicas antes de preguntar, y (2) el mensaje propuesto. No se ha enviado
> nada: hace falta que el usuario lo revise y decida.

---

## 1. Comprobación previa (antes de preguntar)

Preguntar sin haber buscado primero es una pérdida de tiempo para ambas partes.
Esto es lo que se ha verificado:

| # | Búsqueda | Resultado |
|---|---|---|
| 1 | ID del servidor `1429128806559649794` en código público | **0 resultados** |
| 2 | `"HYPER LIKE APP"` en código público | **0 resultados** |
| 3 | Repositorios «Guild Manager» / «GM Studios» | 22 + 1, **ninguno relacionado con Free Fire ni con Hyper Ultra** |
| 4 | «guild manager» + tickets | **0 resultados** |
| 5 | El bot en directorios públicos (`discord.bots.gg`) | Sin coincidencia |

**Conclusión previa:** no hay ninguna evidencia pública que vincule a Guild
Manager con el servidor Hyper Ultra ni con el bot. Los repositorios llamados
«Guild Manager» son proyectos de gestión de gremios de otros juegos (Guild Wars
2, World of Warcraft, servidores de Minecraft) sin relación.

Esto **no demuestra** que Guild Manager no tenga relación. Solo significa que,
si la tiene, no es pública. Por eso la pregunta sigue teniendo sentido: es la
vía para obtener información que no está publicada.

## 2. Por qué conviene separar las dos preguntas

El mensaje propuesto hace dos preguntas distintas a propósito:

1. **¿Desarrollan o alojan el bot?** (pregunta principal)
2. **Si no, ¿dónde se consulta la documentación o se contacta al desarrollador?**

La segunda es la que suele dar resultado. Aunque la respuesta a la primera sea
«no», la segunda puede orientar hacia quien sí sabe. Y si la respuesta es «solo
llevamos los tickets», eso ya descarta una vía y ahorra tiempo.

## 3. Ajustes hechos al mensaje original

| Antes | Ahora | Motivo |
|---|---|---|
| «utilizamos un bot» | «en ese servidor se usa un bot» | No atribuir la propiedad del servidor al remitente sin necesidad |
| Pregunta directa | Pregunta + petición de redirección | Aumenta la probabilidad de respuesta útil |
| — | Añadido que no se busca integrar sin permiso | Deja claro que no hay intención de abusar; reduce la desconfianza |
| — | Añadido «sin prisa» y oferta de retirar la consulta | Facilita una respuesta negativa, que es la más probable |

**Lo que se ha evitado deliberadamente:** no se mencionan claves, no se adjuntan
capturas de terceros, no se pide acceso a nada, y no se presiona. El objetivo es
obtener información, no una autorización por insistencia.

## 4. Mensaje propuesto

> Hola. Estoy investigando una posible integración técnica relacionada con Free
> Fire y el servidor de Discord Hyper Ultra.
>
> En ese servidor se usa un bot llamado HYPER LIKE APP que recibe un UID y
> devuelve el apodo, los likes anteriores, los enviados y los posteriores.
>
> Quisiera confirmar si ese bot está desarrollado o alojado por Guild Manager /
> GM Studios, o si Guild Manager únicamente proporciona el sistema de tickets del
> servidor.
>
> No busco integrarlo sin autorización: mantengo mi proyecto en modo de solo
> lectura y no envío nada precisamente por eso. Solo quiero saber a quién
> dirigirme.
>
> Si no está relacionado con ustedes, ¿podrían indicarme dónde consultar la
> documentación o cómo contactar con el desarrollador correspondiente?
>
> Gracias. Sin prisa; si prefieren no responder, lo entiendo y no insistiré.

## 5. Qué haría con cada respuesta posible

| Respuesta | Interpretación | Siguiente paso |
|---|---|---|
| «No, solo llevamos los tickets» | Descarta esta vía | Preguntar al desarrollador del bot por otra vía, o cerrar la línea |
| «Sí, es nuestro» | Vía abierta | Pedir la lista de `docs/HYPERLIKE-PUBLIC-SOURCES.md` §D |
| «No sabemos / no respondemos» | Sin información | Cerrar la línea; no insistir |
| Silencio | Sin información | No insistir. Un silencio no es un permiso |

**En ningún caso** una respuesta afirmativa activaría el envío por sí sola.
Seguiría haciendo falta: endpoint documentado, contrato de autenticación,
referencia de autorización por escrito y UID de prueba consentido.

## 6. Recordatorio sobre el campo «likes posteriores»

Independientemente de quién sea el desarrollador, sigue en pie el hallazgo de la
fase anterior: en la muestra reportada, `23511 + 194 = 23705` exactamente. El
«después» es una **suma calculada**, no una lectura independiente del contador.

Por eso, si el desarrollador confirma que es suyo, la primera pregunta técnica
sigue siendo la 12 de `docs/HYPERLIKE-PUBLIC-SOURCES.md` §D: *¿de dónde sale el
campo «likes posteriores»?*

## 7. Estado

* **Mensaje: sin enviar.** Requiere revisión del usuario.
* **Integración: sin cambios.** Solo lectura, envío desactivado.
* **Código: sin modificar** en esta fase.
