# Fase 7A — cierre de seguridad y preparación de retirada

> Fecha: 2026-11-22 (UTC).  
> Estado: **verificación completada; ninguna operación de retirada ejecutada**.  
> Producción: `griid.online` y `agente.griid.online` en el VPS, sin cambios.

> **Actualización posterior:** la decisión oficial es conservar Render y
> desacoplarlo sin destruirlo. El plan vigente está en
> `docs/RENDER_LEGACY_REUSE.md`. El plan de retirada de este documento queda como
> registro histórico y no debe ejecutarse.


## 1. Respaldo cifrado

| Comprobación | Resultado |
|---|---|
| Archivo existe | Sí |
| Ruta | `/workspace/project/render-retirement-2026-11-22/encrypted/likes999-render-retirement-2026-11-22.tar.gz.gpg` |
| Tamaño | 29.596 bytes |
| SHA-256 | `054db0a3e6dee3e1fb21b418ec491dc144b8e900932fc306422dd540fdc2d17e` |
| `SHA256SUMS` | Correcto |
| Cifrado | GPG simétrico AES-256 |
| Descifrado de prueba | Correcto |
| Manifiesto interno | 21 archivos, `sha256sum -c` correcto |
| Passphrase impresa | No |
| Passphrase copiada | No |

La passphrase existe en el entorno temporal, con permisos `600`, fuera del
repositorio y separada del archivo cifrado. **No se ha eliminado** porque falta
la confirmación explícita de Kevin de que ya la guardó fuera del entorno.

### Procedimiento de borrado preparado, no ejecutado

```bash
shred -u -z -n 3 /workspace/project/.render-secrets/render-backup-passphrase.txt
rmdir /workspace/project/.render-secrets
```

Solo se ejecutará después de que Kevin confirme que tiene una copia segura fuera
del entorno de trabajo.

## 2. Verificación de que el respaldo no contiene credenciales de IAN

Se descifró el respaldo en un directorio temporal privado y se compararon los
valores de las credenciales del env group `Cale API 3` contra todos los archivos
del respaldo.

| Resultado | Valor |
|---|---:|
| Valores de credenciales IAN comprobados | 28 |
| Coincidencias dentro del respaldo | 0 |
| Archivos del respaldo | 21 |
| Archivos de IAN incluidos | 0 |

El respaldo de GRIID **no contiene credenciales de IAN**. El directorio temporal
se destruyó con `shred` al terminar.

## 3. API Key de Render

La API pública de Render consultada **no expone endpoints para crear, listar o
revocar API keys**. La rotación debe hacerse desde el dashboard.

### Procedimiento exacto

1. Render Dashboard → Account Settings → API Keys.
2. Crear una key nueva, por ejemplo `openhands-griid-2026-11-22`.
3. Guardarla en el gestor de secretos de OpenHands como `RENDER_API_KEY`.
4. Validar la key nueva con `GET https://api.render.com/v1/owners`.
5. Revocar la key antigua expuesta.
6. Verificar que la key antigua devuelve `401`.
7. No escribir ninguna de las dos en el repositorio.

**Estado:** pendiente. No se puede ejecutar desde esta sesión sin acceso al
dashboard; no se ha creado ni revocado ninguna key.

## 4. Inventario de credenciales de IAN

El env group `Cale API 3` (`evg-dbl95b3ncjis73d5cdqg`) está vinculado solo a
`IAN-Inteligence-`. No pertenece a LIKES999.

Hay 29 claves: 27 credenciales que requieren rotación, 1 identificador público y
1 valor de configuración.

### Prioridad P0 — mayor impacto

| Clave | Tipo | Acción |
|---|---|---|
| `ADMIN_MASTER_PASSWORD` | Contraseña administrativa | Cambiar, actualizar el env group, reiniciar IAN y revocar la anterior |
| `DATABASE_URL` | Cadena de conexión con credenciales | Rotar la contraseña de la base, actualizar la URL y reiniciar IAN |
| `GITHUB_TOKEN` | Token de GitHub | Crear token fine-grained mínimo, actualizar y revocar el anterior |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Secreto OAuth | Crear secreto nuevo en Google Cloud, actualizar y revocar el anterior |

### Prioridad P1 — APIs de modelos y servicios

| Clave | Acción |
|---|---|
| `GOOGLE_API_KEY` | Crear key nueva, actualizar y revocar la anterior |
| `GOOGLE_API_KEY_2` | Crear key nueva, actualizar y revocar la anterior |
| `GOOGLE_API_KEY_3` | Crear key nueva, actualizar y revocar la anterior |
| `GOOGLE_API_KEY_4` | Crear key nueva, actualizar y revocar la anterior |
| `REPLICATE_API_TOKEN` | Crear token nuevo, actualizar y revocar el anterior |
| `HF_TOKEN` | Crear token nuevo, actualizar y revocar el anterior |
| `LUMA_API_KEY` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY1` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY2` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY3` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY4` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY5` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY6` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY7` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY8` | Crear key nueva, actualizar y revocar la anterior |
| `SILICONFLOW_API_KEY9` | Crear key nueva, actualizar y revocar la anterior |
| `VOZ-OPENAI` | Crear key nueva, actualizar y revocar la anterior |

### Prioridad P2 — voz

| Clave | Acción |
|---|---|
| `ELEVEN-KEY` | Crear key nueva, actualizar y revocar la anterior |
| `ELEVENLABS_API_KEY` | Crear key nueva, actualizar y revocar la anterior |
| `SK_ELEVEN-KEY` | Crear key nueva, actualizar y revocar la anterior |
| `sk_elevenlabs1sk_` | Crear key nueva, actualizar y revocar la anterior |
| `sk_voceskey` | Crear key nueva, actualizar y revocar la anterior |

### No rotar

| Clave | Motivo |
|---|---|
| `GOOGLE_OAUTH_CLIENT_ID` | Identificador público; no es un secreto |
| `GALAXY_REQUIRE_LOGIN` | Valor de configuración |

### Orden de rotación recomendado

1. Crear las credenciales nuevas.
2. Actualizar el env group `Cale API 3`.
3. Reiniciar `IAN-Inteligence-` y verificar su salud.
4. Revocar las credenciales antiguas.
5. Repetir por grupos, no todas a la vez.

No se ha modificado ninguna credencial de IAN.

## 5. Plan histórico de retirada — no vigente

> La decisión oficial es conservar Render. Este plan queda como registro
> histórico; el procedimiento vigente es `docs/RENDER_LEGACY_REUSE.md`.

### Orden seguro

1. Desactivar Auto-Sync del Blueprint.
2. Desactivar Auto-Deploy del servicio.
3. Revocar Deploy Hooks.
4. Desconectar GitHub.
5. Retirar dominios personalizados de Render.
6. Suspender `likes999-galaxy`.
7. Observar 24–48 horas.
8. Eliminar el servicio y el entorno GitHub solo con autorización posterior.

### Operaciones exactas y consecuencias

| Operación | API / dashboard | Consecuencia | Reversión |
|---|---|---|---|
| Desactivar Auto-Sync | `PATCH /v1/blueprints/exs-dbhrbhbbc2fs73a3tthg` con `{"autoSync": false}` | `render.yaml` deja de recrear o sincronizar recursos en cada push | `{"autoSync": true}` |
| Desactivar Auto-Deploy | `PATCH /v1/services/srv-dbhrdbkipgvc73dhkerg` con `{"autoDeployTrigger": "off"}` | No se crean deploys nuevos; el deploy live actual se conserva | `{"autoDeployTrigger": "checksPass"}` |
| Revocar Deploy Hooks | Dashboard → servicio → Settings → Deploy Hook → Revoke/Delete | Las URLs de hook dejan de funcionar; no afecta al VPS | Crear un hook nuevo |
| Desconectar GitHub | Dashboard → servicio → Settings → Build & Deploy → Repository → Disconnect | Render deja de recibir eventos del repo; el servicio permanece | Volver a conectar el repo |
| Retirar dominio `griid.online` | `DELETE /v1/services/srv-dbhrdbkipgvc73dhkerg/custom-domains/cdm-dbir3mnb9u1s73c9spq0` | Render deja de reclamar el dominio; el DNS sigue apuntando al VPS | Volver a añadir y verificar |
| Retirar dominio `www.griid.online` | `DELETE /v1/services/srv-dbhrdbkipgvc73dhkerg/custom-domains/cdm-dbir3mnb9u1s73c9sppg` | Igual que el anterior | Volver a añadir y verificar |
| Suspender servicio | `POST /v1/services/srv-dbhrdbkipgvc73dhkerg/suspend` | `onrender.com` deja de servir; el deploy y la configuración se conservan | `POST /v1/services/srv-dbhrdbkipgvc73dhkerg/resume` |

### Comprobaciones previas obligatorias

- Respaldo cifrado verificado.
- `griid.online/health` en 200.
- `agente.griid.online` en 200.
- DNS de `griid.online` y `www.griid.online` apuntando al VPS.
- Sin deploy de Render en curso.
- Sin consumidores conocidos de Deploy Hooks.
- Confirmación de que `IAN-Inteligence-` y `escuta-ai` no dependen del servicio
  `likes999-galaxy`.

### Impacto esperado

- `griid.online`: **sin impacto**, sigue en el VPS.
- `agente.griid.online`: **sin impacto**.
- Base de datos del VPS: **sin impacto**.
- Variables del VPS: **sin impacto**.
- Render: deja de actualizar y luego deja de servir `likes999-galaxy`.
- Rollback: Auto-Sync/Auto-Deploy son reversibles; los dominios se pueden
  volver a añadir; el servicio se puede reanudar. Un Deploy Hook revocado no se
  puede recuperar, solo reemplazar.

## 6. Estado de la fase

| Elemento | Estado |
|---|---|
| Respaldo verificado | Completado |
| Descifrado de prueba | Completado |
| Fuga de credenciales IAN al respaldo | No detectada |
| Passphrase fuera del entorno | **Pendiente de confirmación de Kevin** |
| Borrado de passphrase temporal | **No ejecutado** |
| Rotación de API Key de Render | **Pendiente; requiere dashboard** |
| Inventario de credenciales IAN | Completado |
| Plan de retirada | Preparado |
| Operaciones de retirada | **No ejecutadas** |
| VPS / DNS / DB / producción | **Sin cambios** |
