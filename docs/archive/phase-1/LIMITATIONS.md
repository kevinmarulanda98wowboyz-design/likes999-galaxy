# Limitaciones, riesgos y tareas pendientes

## Limitaciones (por diseño)

1. **No se envían likes reales.** No existe un proveedor autorizado; el envío
   está desactivado y solo hay un adaptador simulado. Ver `docs/RESEARCH.md`.
2. **No se deduce la región de un UID.** No hay un algoritmo público verificado
   para mapear UID → servidor; la región se pide explícitamente.
3. **La verificación requiere un proveedor que sepa leer.** Sin una lectura de
   contador independiente, el estado máximo alcanzable es `no_confirmado`.
4. **Límites y cooldown son en proceso/BD.** En un despliegue con varias
   instancias habría que mover el control de límites a un almacén compartido
   (Redis) para que sea global de verdad.
5. **Autenticación de la API sin implementar.** El backend no exige token a los
   clientes. Antes de exponerlo públicamente hay que añadir autenticación y
   autorización (ver tareas pendientes).
6. **Sin pruebas instrumentadas (Android) ni en dispositivo físico en esta
   sesión.** Se compiló el APK y se ejecutaron las pruebas unitarias; la
   instalación en un dispositivo concreto no se pudo verificar aquí.

## Riesgos

| Riesgo | Nivel | Mitigación |
|---|---|---|
| Exponer el backend sin auth | Alto | Añadir auth antes de publicar (pendiente) |
| Que alguien conecte un proveedor no autorizado | Medio | Solo se registra `simulated`; los adaptadores reales requieren revisión explícita |
| Uso del sistema para spam | Medio | Límites por UID/IP/global + cooldown + auditoría |
| Fuga de datos del panel admin | Medio | El panel no muestra secretos y redacta payloads; falta auth |
| SQLite no apto para alta concurrencia | Bajo | Suficiente para prototipo; migrar a Postgres en producción |

## Tareas pendientes

1. **Autenticación y autorización** de la API y del panel admin (API key o JWT).
2. **Rate limiting distribuido** (Redis) si se despliega en varias instancias.
3. **Migración a PostgreSQL** para producción (el código ya usa SQLAlchemy).
4. **Adaptador de proveedor real**, solo si aparece uno con ToS compatibles
   (checklist en `docs/PROVIDERS.md`).
5. **Identificación del servicio "Legacy7"**, si el usuario aporta la URL exacta,
   para un análisis de seguridad (no para integración).
6. **Pruebas instrumentadas en Android** y prueba en dispositivo físico.
7. **Firma de release** con el procedimiento de `docs/BUILD.md`.
8. **CI** que ejecute `pytest` y `gradlew test` en cada push.
9. **Integración con el bot de WhatsApp** (fase futura), hablando solo con este
   backend y sin almacenar credenciales.

## Lo que NO se hará

- No se implementará el envío no autorizado de likes.
- No se integrarán granjas de cuentas de invitado/bot.
- No se almacenarán contraseñas de Free Fire ni tokens de terceros.
- No se inventarán endpoints, claves ni resultados.
