LIKES 999 - PAQUETE DE PRUEBA PARA TERMUX (Android)
===================================================

Que es
------
Un servidor minimo que sirve SOLO el portal publico de LIKES 999 en tu propio
telefono. Se ejecuta con Python y SQLAlchemy, sin FastAPI ni pydantic, porque
esas dependencias necesitan compilacion nativa que no esta disponible en Android.
No hay panel de administracion, ni API de datos, ni documentacion de API: esas
rutas no existen en este servidor.

Que NO hace
-----------
* NO envia likes reales. Arranca forzado en modo simulacion (dry-run) y con el
  proveedor "simulated". Si algo intentara activar un envio real, se niega a
  arrancar.
* NO se conecta a Internet. No hace ninguna llamada de red saliente.
* NO incluye datos reales, ni UIDs, ni contrasenas, ni tokens, ni bases de datos.
  La base se crea vacia en tu telefono y es desechable.
* NO incluye el panel administrativo.

Requisitos
----------
* Android 16 con la app Termux instalada (desde F-Droid, no desde Play Store).
* Conexion a Internet SOLO para instalar dependencias (una vez). Despues, el
  servidor funciona sin red.
* No requiere root.

Instalacion (en Termux)
-----------------------
1. Abre Termux y pega:

     pkg update -y && pkg install -y python
     pip install --only-binary :all: "sqlalchemy==2.1.6"

   Nota: "--only-binary :all:" obliga a usar la rueda Python pura de SQLAlchemy,
   que no necesita compilador. Si pip intentara compilar algo, fallara en vez de
   intentar una compilacion larga.

2. Descomprime este paquete y entra en su carpeta:

     cd ~/likes999-termux-portal

Ejecucion
---------
     python portal_server.py --port 8000

Veras en pantalla la direccion para abrir en el navegador:

     http://127.0.0.1:8000/

Abre esa direccion en el navegador del telefono. Ese es el portal publico.

Comprobacion rapida
-------------------
En otra sesion de Termux (o el mismo navegador):

  * http://127.0.0.1:8000/            -> portada
  * http://127.0.0.1:8000/portal      -> formulario de registro
  * http://127.0.0.1:8000/privacidad  -> que datos se guardan
  * http://127.0.0.1:8000/health      -> estado (dry_run true, simulated)

Las rutas /admin, /api y /docs NO existen aqui: devuelven "no encontrado".

Detener y limpiar
-----------------
1. Deten el servidor con Ctrl+C.
2. Borra la base de datos desechable:

     rm -f /tmp/likes999-termux.db /tmp/likes999-termux.db-wal /tmp/likes999-termux.db-shm

3. Si quieres borrar tambien el paquete:

     rm -rf ~/likes999-termux-portal

Aviso de alcance
----------------
Esta es una prueba de SOFTWARE, no de entrega de likes. El portal registra tu
solicitud en modo de prueba y te dice con honestidad que no hay ningun proveedor
autorizado: no se enviara ningun like y no hay nada que confirmar.
