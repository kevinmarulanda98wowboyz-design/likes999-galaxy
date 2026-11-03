================================================================================
 GRIID.online - KIT DE PRUEBA PARA REDMI (Android 16 + Termux)
================================================================================

Que es esto
-----------
Un portal web que se ejecuta EN TU PROPIO TELEFONO. Se abre en el navegador del
Redmi en http://127.0.0.1:8000/ y sirve para PROBAR el registro y el seguimiento
de una solicitud de likes por UID.

IMPORTANTE: NO se envian likes reales. No existe ningun proveedor autorizado.
El portal lo dice en pantalla. Esta prueba valida el SOFTWARE, no entrega likes.

No necesitas PC, ni ADB, ni root, ni Wi-Fi, ni Shizuku. Solo el telefono y
Termux. El servidor escucha SOLO en 127.0.0.1 (dentro del propio telefono): nada
de fuera puede entrar. Internet solo hace falta UNA vez, para instalar Python y
una dependencia.

No existe el panel de administracion en este servidor. Las rutas /admin, /api,
/docs, /redoc y /openapi.json devuelven 404 porque NO estan registradas.


--------------------------------------------------------------------------------
 PASO 0 - Instalar Termux
--------------------------------------------------------------------------------
Instala Termux desde F-Droid (recomendado) o GitHub, NO desde Play Store:
    https://f-droid.org/packages/com.termux/

Abre Termux y pega los comandos de los pasos siguientes.


--------------------------------------------------------------------------------
 PASO 1 - Descomprimir este paquete
--------------------------------------------------------------------------------
Copia el archivo likes999-termux-portal.zip a la memoria del telefono (por
ejemplo a la carpeta "Download"). Luego, en Termux:

    termux-setup-storage
    cd ~
    cp /sdcard/Download/likes999-termux-portal.zip .
    unzip -o likes999-termux-portal.zip
    cd likes999-termux-portal

Si `unzip` no existe, instalalo:

    pkg install -y unzip


--------------------------------------------------------------------------------
 PASO 2 - Instalar el portal (una sola vez, usa Internet)
--------------------------------------------------------------------------------
    bash install.sh

Instala Python y SQLAlchemy (una unica dependencia, rueda de Python puro). No
instala FastAPI, pydantic, uvloop ni httptools: no hacen falta y no tienen
binarios compatibles con Android.


--------------------------------------------------------------------------------
 PASO 3 - Arrancar el servidor
--------------------------------------------------------------------------------
    bash start.sh

Veras un aviso de que el envio real esta DESACTIVADO y que escucha en
127.0.0.1:8000. Deja esta ventana de Termux abierta.

Para usar otro puerto:   bash start.sh 8080


--------------------------------------------------------------------------------
 PASO 4 - Abrir el portal en el navegador del Redmi
--------------------------------------------------------------------------------
Abre el navegador y escribe exactamente:

    http://127.0.0.1:8000/

Si usaste otro puerto, cambia 8000 por el tuyo. La pagina muestra arriba, bien
visible, el estado honesto del despacho: modo simulacion activo, sin proveedor
autorizado, asi que no se envia ningun like real.


--------------------------------------------------------------------------------
 PASO 5 - Probar el portal
--------------------------------------------------------------------------------
En el navegador:

  1. "Registrar una solicitud": escribe un UID de PRUEBA (por ejemplo 999000001),
     elige region y marca el consentimiento. Pulsa "Registrar solicitud".
  2. Recibiras un TOKEN de seguimiento. Copialo (no se volvera a mostrar).
  3. "Consultar mi solicitud": pega el token para ver el estado.
  4. "Retirar consentimiento": pega el token para borrar los datos.

Aviso: usa UIDs inventados de prueba. No uses el UID real de otra persona.


--------------------------------------------------------------------------------
 PASO 6 - Comprobar el estado (opcional, en otra ventana de Termux)
--------------------------------------------------------------------------------
Abre una nueva sesion de Termux (desliza desde el borde izquierdo, "NEW SESSION")
y ve a la carpeta:

    cd ~/likes999-termux-portal
    bash status.sh

Muestra que las paginas publicas responden 200 y que /admin, /api y /docs dan
404 (no existen).


--------------------------------------------------------------------------------
 PASO 7 - Ejecutar las pruebas automaticas (opcional)
--------------------------------------------------------------------------------
    bash selftest.sh

Levanta un servidor temporal, ejecuta mas de 25 comprobaciones reales por HTTP y
lo detiene. Debe terminar con "TODAS LAS PRUEBAS PASARON".


--------------------------------------------------------------------------------
 PASO 8 - Detener el servidor
--------------------------------------------------------------------------------
En la ventana donde corre start.sh, pulsa:  Ctrl + C

O, desde otra sesion de Termux:

    bash stop.sh


--------------------------------------------------------------------------------
 PASO 9 - Borrar los datos de prueba
--------------------------------------------------------------------------------
    bash cleanup.sh

Borra la base de datos desechable y el registro de salida de esta prueba.
Para borrar tambien todo el paquete:

    rm -rf ~/likes999-termux-portal


--------------------------------------------------------------------------------
 Verificar la integridad de los archivos
--------------------------------------------------------------------------------
Dentro de la carpeta, cada archivo tiene su SHA-256 en MANIFEST.txt. Para
comprobarlos:

    sha256sum -c MANIFEST.txt

(Algunos gestores de archivos descomprimen sin conservar el permiso de ejecucion
de los .sh. Si `bash install.sh` diera error de permisos, usa siempre
`bash nombre.sh`, que no necesita permiso de ejecucion.)


--------------------------------------------------------------------------------
 Que NO hace esta prueba (para que no haya confusion)
--------------------------------------------------------------------------------
- NO envia likes reales. No hay proveedor autorizado ni verificado.
- NO pide ni guarda tu contrasena de Free Fire.
- NO incluye el panel de administracion ni rutas de datos.
- NO abre puertos a Internet ni usa tuneles.
- NO usa CDN ni servicios externos: todo el diseno va dentro del propio HTML.
- NO guarda tokens en claro: se guardan solo como hash.


--------------------------------------------------------------------------------
 Resumen de comandos (copiar y pegar)
--------------------------------------------------------------------------------
    termux-setup-storage
    cd ~ && cp /sdcard/Download/likes999-termux-portal.zip . && unzip -o likes999-termux-portal.zip && cd likes999-termux-portal
    bash install.sh
    bash start.sh
    # Abre en el navegador:  http://127.0.0.1:8000/
    # En otra sesion de Termux:
    bash status.sh
    bash selftest.sh
    bash stop.sh
    bash cleanup.sh

================================================================================
 GRIID.online - documento generado por el agente (OpenHands).
 Envio real desactivado. Sin proveedor autorizado.
================================================================================
