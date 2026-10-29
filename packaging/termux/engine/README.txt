================================================================================
 LIKES 999 GALAXY - MOTOR (galaxy_engine) PARA TERMUX / ANDROID
================================================================================

Que es esto
-----------
El MOTOR de terminal del proyecto: gestiona cuentas (alias), una cola de tareas
persistente, observaciones de perfil y sus informes. Se ejecuta EN TU TELEFONO,
sin root y sin Shizuku.

IMPORTANTE: este motor NO envia likes. No existe ningun proveedor autorizado y
el modo dry-run sigue activo. El motor observa, gestiona y verifica; cuando algo
esta bloqueado lo dice con la palabra "bloqueado", nunca finge exito.

Dependencias: solo Python 3.10+ (stdlib). NO necesita fastapi, uvicorn, httpx ni
pydantic. El comando "observe --mode lab" usa un sandbox de loopback local.


--------------------------------------------------------------------------------
 PASO 0 - Instalar Termux
--------------------------------------------------------------------------------
Instala Termux desde F-Droid (recomendado) o GitHub, NO desde Play Store:
    https://f-droid.org/packages/com.termux/

Abre Termux y pega los comandos de los pasos siguientes.


--------------------------------------------------------------------------------
 PASO 1 - Instalar Python y descomprimir
--------------------------------------------------------------------------------
    pkg update && pkg install -y python unzip
    termux-setup-storage
    cd ~
    cp /sdcard/Download/LIKES999-termux-engine.zip .
    unzip -o LIKES999-termux-engine.zip
    cd likes999-termux-engine


--------------------------------------------------------------------------------
 PASO 2 - Comprobar el entorno (no modifica nada)
--------------------------------------------------------------------------------
    bash install.sh
    python -m scripts.galaxy_engine doctor

"doctor" informa de dependencias, permisos y configuracion. Es normal que el
chequeo "proveedor_autorizado" salga en rojo: es el bloqueo externo conocido.
Es normal que "android" salga en verde en el telefono (en un PC sale en rojo).


--------------------------------------------------------------------------------
 PASO 3 - Uso
--------------------------------------------------------------------------------
    # Estado general (modo, proveedor, cola)
    python -m scripts.galaxy_engine status

    # Registrar una cuenta propia por alias (NUNCA guarda contrasenas)
    python -m scripts.galaxy_engine accounts add ana --uid 100000001 --region BR
    python -m scripts.galaxy_engine accounts list

    # Observar un perfil (laboratorio local; etiquetado como sintetico)
    python -m scripts.galaxy_engine observe --uid 100000001 --region BR --mode lab

    # Observar contra una fuente real (se BLOQUEA si no hay fuente configurada)
    python -m scripts.galaxy_engine observe --uid 100000001 --region BR --mode real

    # Informe de la ultima observacion (JSON + Markdown)
    python -m scripts.galaxy_engine report --latest

    # Cola de tareas persistente
    python -m scripts.galaxy_engine tasks list
    python -m scripts.galaxy_engine tasks recover

El estado vive en ~/.likes999 (o en $LIKES999_HOME). No contiene secretos.


--------------------------------------------------------------------------------
 LABORATORIO DE TRAFICO (M60) - analiza capturas en el propio telefono
--------------------------------------------------------------------------------
Necesita SOLO Python estandar. NO usa scapy, ni tshark, ni tcpdump.

    # Analizar una captura (PCAP o PCAPNG)
    python -m scripts.traffic_lab_cli analyze --pcap /sdcard/Download/accion.pcap

    # Comparar control contra accion, con marcas manuales
    python -m scripts.traffic_lab_cli compare \
        --control /sdcard/Download/control.pcap \
        --action  /sdcard/Download/accion.pcap \
        --trial   ensayo1 \
        --mark    "2026-10-29T06:00:00Z:pulse el boton" \
        --out     ~/likes999/reports

    # Leer un informe ya generado
    python -m scripts.traffic_lab_cli report --json ~/likes999/reports/trial_ensayo1.json

    # Buscar patrones que se repiten entre ensayos
    python -m scripts.traffic_lab_cli patterns \
        --json ~/likes999/reports/trial_ensayo1.json \
        --json ~/likes999/reports/trial_ensayo2.json

Que significa cada nivel:
    observado      = leido directamente del archivo (puerto, conteo)
    correlacionado = cambio visto en las dos capturas, junto a una marca manual
    probable       = patron que se repite, pero no probado
    no_demostrado  = algo que los datos no pueden sostener

Aviso: una conexion cerca de una pulsacion NO demuestra que sea esa accion. El
contenido TLS/QUIC esta cifrado y el laboratorio lo dice, no lo adivina.


--------------------------------------------------------------------------------
 COMO CAPTURAR EN EL TELEFONO (sin root)
--------------------------------------------------------------------------------
Termux puede capturar solo lo que pasa por su propio espacio de red. Opciones:

1) Captura con tcpdump de Termux (requiere el paquete y privilegios):
       pkg install -y root-repo tcpdump
       # Solo funciona si el dispositivo permite capturar (root o una interfaz
       # propia). Si falla por permisos, el laboratorio sigue siendo util para
       # analizar capturas hechas en otro equipo.

2) Captura en un PC y transfiere el archivo al telefono:
       # En el PC:  tcpdump -i any -w accion.pcap
       # Luego copia accion.pcap a /sdcard/Download/ y analizalo en Termux.

3) Registro de texto sin captura de red (siempre disponible):
       printf '2026-10-29T06:00:00Z pulsar uid=100000001\n' > ~/eventos.log
       python -m scripts.traffic_lab_cli analyze --pcap ~/eventos.log

Limite de tamano: por defecto 64 MB. Subelo con --max-mb si es intencional.
Un archivo vacio, corrupto o de otro formato se rechaza con un mensaje claro.


--------------------------------------------------------------------------------
 SESION GUIADA (M61) - registra un ensayo paso a paso
--------------------------------------------------------------------------------
Cada comando es un paso. El estado vive en ~/likes999/sessions/<ensayo>.json.

    # 1) Crear el ensayo (UID y version; no se guardan secretos)
    python -m scripts.galaxy_engine session begin --trial ensayo1 \
        --uid 100000001 --region BR --client-version 1.2.3

    # 2) Adjuntar la captura o el registro (se calcula su sha256)
    python -m scripts.galaxy_engine session capture --trial ensayo1 \
        --path /sdcard/Download/accion.pcap

    # 3) Marcar pasos DECLARADOS por el usuario (no son observaciones)
    python -m scripts.galaxy_engine session perfil_abierto  --trial ensayo1 --note "abri el perfil"
    python -m scripts.galaxy_engine session pulsacion_like  --trial ensayo1 --note "pulse like"

    # 4) Registrar el contador leido (indica la fuente)
    python -m scripts.galaxy_engine session contador_actualizado --trial ensayo1 \
        --likes 150 --source visual
    # o, si es de una fuente independiente:
    python -m scripts.galaxy_engine session contador_actualizado --trial ensayo1 \
        --likes 150 --source api_autorizada --independent

    # 5) Cerrar (o cancelar, conservando los pasos ya registrados)
    python -m scripts.galaxy_engine session finish --trial ensayo1
    python -m scripts.galaxy_engine session cancel --trial ensayo1

    # Reanudar un ensayo abierto sin duplicar pasos
    python -m scripts.galaxy_engine session begin --trial ensayo1 --uid 100000001 --resume
    python -m scripts.galaxy_engine session list
    python -m scripts.galaxy_engine session show --trial ensayo1

Un paso DECLARADO por el usuario (pulsacion_like) y un evento OBSERVADO
(contador_actualizado, sha256) se guardan por separado y nunca se mezclan. Una
pulsacion declarada NO prueba que el contador cambiara.


--------------------------------------------------------------------------------
 CLASIFICADOR DE DISCREPANCIAS Y CAUSA RAIZ (M61)
--------------------------------------------------------------------------------
    # Clasificar un ensayo ya registrado
    python -m scripts.galaxy_engine diagnose --session ensayo1

    # O un contexto directo, sin ensayo
    python -m scripts.galaxy_engine diagnose \
        --region BR --returned-region SAC \
        --http-status 200 --app-error rate_limit

    # Informe de causa raiz (hipotesis + matriz) en JSON y Markdown
    python -m scripts.galaxy_engine investigate --out ~/likes999/investigation

Cada discrepancia trae: codigo, gravedad, evidencia, explicaciones alternativas,
confianza y la siguiente prueba recomendada. Nunca se atribuye una causa a cache,
region, servidor o cliente sin una prueba que las distinga.


--------------------------------------------------------------------------------
 AGENTE DE DISPOSITIVO (opcional)
--------------------------------------------------------------------------------
    # Diagnostico de dispositivo (solo lectura: pm, getprop, ps)
    python -m scripts.android_agent diag

    # Una observacion con marca de tiempo, ligada a una captura
    python -m scripts.android_agent observe \
        --capture /sdcard/Download/accion.pcap --sha256 HASH --note "antes de pulsar"

    # Registrar un error visible del operador
    python -m scripts.android_agent error --source juego --code FF_ERR_42

    # Prueba de conectividad con un backend LIKES999 en ejecucion
    export LIKES999_BACKEND_URL=http://127.0.0.1:8000
    export LIKES999_API_KEY=...        # tu clave de API; no se imprime nunca
    python -m scripts.android_agent heartbeat

El agente NO lee contrasenas, tokens, cookies ni memoria del proceso, y no
confunde un proceso activo con una sesion autenticada ni con una entrega.


--------------------------------------------------------------------------------
 VARIABLES DE ENTORNO
--------------------------------------------------------------------------------
    LIKES999_HOME           directorio de estado (por defecto ~/.likes999)
    LIKES999_BACKEND_URL    URL del backend (por defecto http://127.0.0.1:8000)
    LIKES999_API_KEY        clave de API para el heartbeat (no se registra)

Nunca pongas secretos en el zip, en un archivo de ejemplo ni en Git.


--------------------------------------------------------------------------------
 LIMITACIONES
--------------------------------------------------------------------------------
* No hay envio real de likes: no existe proveedor autorizado (bloqueo externo).
* El agente lee el estado del dispositivo; NO lee datos internos de la app.
* En Android moderno, "ps -A" puede ocultar procesos de otras apps; si no ve el
  proceso de Free Fire, lo reporta como no disponible en vez de adivinar.
* Termux no requiere root para nada de lo anterior.
