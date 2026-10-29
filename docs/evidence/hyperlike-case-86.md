# Evidencia — caso «+86» (2026-10-29)

**Clasificación:** evidencia externa aportada por el usuario, más comprobación
aritmética local. **No** es una lectura independiente del backend.

Este documento registra el primer caso con un contador final aportado por el
usuario. Separa con precisión los cuatro tipos de evidencia para que nadie
confunda una afirmación con una medición.

## E1. Valores declarados por Hyperlikes (afirmación del proveedor)

| Campo | Valor declarado |
|---|---|
| Contador inicial (previo) | 23.705 |
| Likes enviados | +86 |
| Contador «después» (mostrado por el bot) | 23.791 |
| Hora indicada en la respuesta | 01:06 |
| Bot | «HYPER LIKE APP» (nombre visible) |

Estado: **declarado por el proveedor**. Es lo que el bot afirmó. No es una
medición independiente.

## E2. Capturas suministradas por el usuario

| Artefacto | Estado |
|---|---|
| Captura del mensaje del bot | **aportada** (referenciada, no procesada por el backend) |
| Captura de la transición del contador | **aportada** (referenciada, no procesada) |

Nota honesta: el backend **no** procesó los archivos originales, así que **no** se
registra ningún SHA-256 de esas capturas. Inventar un hash de un archivo que no se
ha leído sería falsear la evidencia. Si el usuario adjunta los ficheros, se
calcula el digest y se añade aquí.

## E3. Confirmación del usuario sobre el contador final

| Hecho | Valor |
|---|---|
| El usuario afirma que su contador alcanzó | 23.791 |

Estado: **observación manual del usuario**. Es evidencia relevante, pero **no** es
una lectura independiente obtenida por el software del backend. Se registra como
`observacion_usuario`, jamás como `lectura_independiente`.

## E4. Lecturas independientes del backend

| Fuente | Resultado |
|---|---|
| `HttpProfileSource` (solo-lectura) | **no configurada** → `fuente_real_no_configurada` |

Estado: **no existen lecturas independientes del backend** para este caso. Es el
bloqueo que M55 debe nombrar con precisión.

## Comprobación aritmética (esto sí es verificable localmente)

```
23705 + 86 = 23791
23791 − (23705 + 86) = 0
```

**Consecuencia, con precisión:** el «después» del bot es exactamente
`antes + enviados`. Eso **no prueba** que el contador del juego cambiara; prueba
que el número mostrado es coherente con la suma. Es una comprobación aritmética,
no una prueba de la implementación interna.

**Importante:** que el usuario haya visto 23.791 en su perfil **sí** es evidencia
nueva y relevante (una observación humana del estado final), pero procede del
usuario, no del backend. La distinción importa: un `+86` declarado más una
confirmación humana **acerca** el caso, pero no lo cierra como medición
independiente.

## Qué haría falta para cerrar el caso

1. Una **lectura real autorizada** del contador, antes y después, obtenida por el
   software (no por el usuario). Hoy: bloqueada (`fuente_real_no_configurada`).
2. Idealmente, una segunda lectura posterior para comprobar persistencia.

Con esas dos cosas, el caso +86 pasaría de `observacion_usuario` a
`CAMBIO_OBSERVADO` (correlación temporal, nunca «confirmado»). Sin ellas, el
estado honesto es `FUENTE_NO_CONFIGURADA`.
