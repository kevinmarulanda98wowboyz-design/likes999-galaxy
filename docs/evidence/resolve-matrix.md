# Matriz de pruebas del resolutor (`POST /api/resolve`)

Generado: 2026-10-27T16:17:49Z

| Caso | Resolutor | UID | HTTP | Estado | Region | Candidatas | Likes | Verificado | Fuente |
|---|---|---|---|---|---|---|---|---|---|
| perfil valido (region unica) | offline-catalog | `200000002` | 200 | `resuelta` | IND | IND | 555 | True | offline-catalog:1.0.0 |
| perfil ambiguo (cluster US) | offline-catalog | `100000001` | 200 | `ambigua` | - | BR, LATAM, NA, SAC, US | 1234 | True | offline-catalog:1.0.0 |
| UID inexistente | offline-catalog | `999999999` | 200 | `no_encontrado` | - | - | - | False | offline-catalog:1.0.0 |
| UID invalido | offline-catalog | `abc` | 200 | `uid_invalido` | - | - | - | False | validation |
| region explicita del operador | offline-catalog | `100000001` | None | `no_aplica` | BR | - | - | None | entrada del operador |
| remoto: region unica | remote-http | `200000002` | 200 | `resuelta` | IND | IND | 1234 | True | remote-http:1.0.0 |
| remoto: cluster ambiguo | remote-http | `100000001` | 200 | `ambigua` | - | BR, LATAM, NA, SAC, US | 5000 | True | remote-http:1.0.0 |
| remoto: cluster desconocido | remote-http | `666666666` | 200 | `indeterminada` | - | - | 9 | True | remote-http:1.0.0 |
| remoto: perfil inexistente | remote-http | `404040404` | 200 | `no_encontrado` | - | - | - | False | remote-http:1.0.0 |
| remoto: error del servicio | remote-http | `500500500` | 200 | `indeterminada` | - | - | - | False | remote-http:1.0.0 |
| remoto: JSON invalido | remote-http | `888888888` | 200 | `indeterminada` | - | - | - | False | remote-http:1.0.0 |
| remoto: timeout | remote-http | `777777777` | 200 | `indeterminada` | - | - | - | False | remote-http:1.0.0 |
| remoto: servicio no disponible | remote-http | `200000002` | 200 | `indeterminada` | - | - | - | False | remote-http:1.0.0 |
| remoto: sin credencial | remote-http | `200000002` | 200 | `indeterminada` | - | - | - | False | remote-http:1.0.0 |
| remoto: sin credencial (comprobacion de red) | remote-http | `200000002` | None | `sin_llamada_de_red` | - | - | - | None | servicio simulado local |
| resolutor mal configurado | offline-catalog (fallback) | `200000002` | 200 | `resuelta` | IND | IND | 555 | True | offline-catalog:1.0.0 |

> Ninguna fila envia likes. `region = null` es el resultado correcto y esperado cuando el cluster agrupa varios codigos de region.
