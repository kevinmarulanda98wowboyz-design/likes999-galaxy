"""Capa visual AAA de GRIID (M75): el ultimo pase de acabado sobre la hoja.

Que es esto
-----------
No es una segunda hoja de estilo que compita con ``chrome.PREMIUM_STYLE``: es un
pase de acabado que se anade **al final** de la cadena, para refinar lo que ya
existe sin reescribirlo. La regla de oro es no repintar nada que el sitio ya
haga bien (paleta obsidiana, oro, glassmorphism, tokens de color) y limitarse a
lo que de verdad faltaba:

* Una curva de movimiento comun (``--ease``) para que toda la app se mueva con
  el mismo gesto, en vez de que cada componente improvise su ``ease``.
* Elevacion 3D y resplandor reactivo en las tarjetas y en el feed, en un solo
  lugar, con la misma sombra en dos capas que usa el pase premium.
* El patron de "stream de datos HUD" que piden los banners y las cabeceras: una
  retícula tecnica sutil y una linea de barrido, ambas puro CSS.
* El marco HUD reutilizable (``.aaa-hud``) para subventanas y paneles.

Todo se apaga con ``prefers-reduced-motion``: la app se sigue viendo entera, sin
animacion. No hay peticiones externas, ni fuentes, ni imagenes: la CSP sigue en
``default-src 'none'``.

Vive en su propio modulo, sin importar nada, para que ``chrome`` lo incruste al
final de la hoja sin crear un ciclo.
"""

AAA_CSS = """
/* Tokens de movimiento. Un unico gesto para toda la app: el cubic-bezier
   "easeOutQuint" arranca rapido y frena largo, que es lo que se percibe como
   fluido sin sentirse lento. Antes cada componente improvisaba su curva. */
:root{
 --ease:cubic-bezier(.22,.61,.36,1);
 --ease-soft:cubic-bezier(.4,0,.2,1);
 --dur-fast:.16s;--dur:.24s;--dur-slow:.42s}

/* ------------
   Patron HUD: retícula de datos + linea de barrido.
   Se aplica con ``.aaa-hud`` sobre cualquier caja (banner, cabecera de
   subventana, panel). La retícula es un degradado repetido de 1px, no una
   imagen; la barra es una linea dorada que recorre la caja de arriba abajo muy
   despacio. Ambas son decorativas y no interceptan el puntero.
   ------------ */
.aaa-hud{position:relative;isolation:isolate}
/* La barra superior lleva la misma retícula sin tocar su marcado (su clase es
   contrato de otras vistas): se engancha por selector. */
.appbar{isolation:isolate}
.aaa-hud::before,.appbar::before{content:"";position:absolute;inset:0;
 pointer-events:none;z-index:-1;opacity:.5;
 background-image:
  linear-gradient(rgba(230,193,105,.055) 1px,transparent 1px),
  linear-gradient(90deg,rgba(230,193,105,.055) 1px,transparent 1px);
 background-size:26px 26px;
 -webkit-mask-image:radial-gradient(120% 100% at 50% 0%,#000 30%,transparent 78%);
 mask-image:radial-gradient(120% 100% at 50% 0%,#000 30%,transparent 78%)}
/* El barrido se pide aparte (``.aaa-scan``) porque no encaja en todas las
   cajas: en un banner grande da vida; en una barra compacta que siempre esta a
   la vista, una linea en movimiento cansa. */
.aaa-scan::after{content:"";position:absolute;left:0;right:0;height:34%;top:0;
 pointer-events:none;z-index:-1;
 background:linear-gradient(180deg,rgba(230,193,105,.14),transparent);
 animation:aaaScan 7s var(--ease-soft) infinite}
@keyframes aaaScan{0%{transform:translateY(-40%);opacity:0}
 20%{opacity:.9}80%{opacity:.9}100%{transform:translateY(300%);opacity:0}}

/* Esquinas HUD de oro neon, como la retícula de un visor. Reutilizable en
   cualquier contenedor: solo pide ``.aaa-corners``. */
.aaa-corners{position:relative}
.aaa-corners::before,.aaa-corners::after{content:"";position:absolute;
 width:20px;height:20px;pointer-events:none;
 border:2px solid var(--goldw,#e6c169);opacity:.8}
.aaa-corners::before{top:-1px;left:-1px;border-right:0;border-bottom:0;
 border-top-left-radius:8px}
.aaa-corners::after{bottom:-1px;right:-1px;border-left:0;border-top:0;
 border-bottom-right-radius:8px}

/* ------------
   Tarjetas: elevacion 3D y resplandor reactivo al pasar el raton.
   Se cubren las tarjetas del feed, del perfil y del panel lateral. El realce es
   leve a proposito: una tarjeta que salta mucho marea en un muro largo.
   ------------ */
.gx-card,.gx-post,.icard,.dcard{
 transition:transform var(--dur) var(--ease),
  box-shadow var(--dur) var(--ease),border-color var(--dur) var(--ease)}
.gx-post:hover,.gx-card:hover,.icard:hover{
 transform:translateY(-3px);
 border-color:rgba(230,193,105,.42);
 box-shadow:var(--sh-2,0 30px 70px -34px rgba(0,0,0,.98)),
  0 0 0 1px rgba(230,193,105,.14),var(--sh-in,inset 0 1px 0 rgba(255,255,255,.05))}

/* Botones y controles: mismo gesto en todo el sitio. */
.abtn,.gx-btn,.gx-act button,.gx-like{
 transition:transform var(--dur-fast) var(--ease),
  filter var(--dur-fast) var(--ease),color var(--dur-fast) var(--ease)}
.abtn:active,.gx-btn:active,.gx-like:active{transform:translateY(1px) scale(.99)}

/* Foco visible y homogeneo en toda la app: quien navega con teclado debe ver
   siempre donde esta, con el mismo aro dorado. */
:where(a,button,input,select,textarea,[tabindex]):focus-visible{
 outline:2px solid var(--goldw,#e6c169);outline-offset:2px;border-radius:8px}

/* ------------
   Modales: vidrio profundo. El velo de ``.ov`` pasa de un desenfoque de 2px a
   uno real, y la tarjeta gana el canto luminoso de 1px del pase premium. El
   contenido de debajo deja de competir con el dialogo.
   ------------ */
.ov{background:rgba(4,6,9,.68);
 -webkit-backdrop-filter:blur(14px) saturate(120%);
 backdrop-filter:blur(14px) saturate(120%)}
.ov .card{background:linear-gradient(180deg,rgba(23,26,29,.92),rgba(9,13,16,.96));
 border:1px solid rgba(230,193,105,.30);border-radius:var(--r-lg,22px);
 box-shadow:var(--sh-2,0 30px 70px -34px rgba(0,0,0,.98)),
  0 0 0 1px rgba(230,193,105,.10),var(--sh-in,inset 0 1px 0 rgba(255,255,255,.05))}

/* ------------
   Avisos flotantes con estetica de terminal: una barra vertical de oro a la
   izquierda (como un indicador de log), tipografia monoespaciada en el UID y
   un punto que late. El aviso sigue siendo el mismo dato real de antes; solo
   cambia como se ve.
   ------------ */
.gx-toast{position:relative;overflow:hidden;
 border-left:2px solid var(--goldw,#e6c169);
 font-variant-numeric:tabular-nums;
 backdrop-filter:blur(20px) saturate(1.25);
 -webkit-backdrop-filter:blur(20px) saturate(1.25);
 box-shadow:0 26px 60px -30px rgba(0,0,0,.98),
  inset 0 1px 0 rgba(255,255,255,.06);
 animation:gx-fade 6s var(--ease-soft,cubic-bezier(.4,0,.2,1)) forwards}
.gx-toast::before{content:"";position:absolute;inset:0;pointer-events:none;
 background-image:repeating-linear-gradient(0deg,
  rgba(230,193,105,.045) 0 1px,transparent 1px 3px);opacity:.6}
/* Barrido de datos: una linea tenue cruza el aviso una vez, como un eco de
   terminal. Decorativa, no intercepta el puntero y se apaga con menos
   movimiento. */
.gx-toast::after{content:"";position:absolute;top:0;bottom:0;left:-40%;width:38%;
 pointer-events:none;transform:skewX(-16deg);
 background:linear-gradient(90deg,transparent,rgba(230,193,105,.14),transparent);
 animation:gx-sweep 4.2s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
@keyframes gx-sweep{0%{left:-40%}55%,100%{left:130%}}
.gx-toast-uid{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
 letter-spacing:.02em}
.gx-toast-dot{animation:aaaPulse 2s var(--ease-soft) infinite}
@keyframes aaaPulse{0%,100%{box-shadow:0 0 0 3px rgba(34,181,115,.18)}
 50%{box-shadow:0 0 0 6px rgba(34,181,115,.06)}}

/* ------------
   Skeletons: bloques con destello que recorren el ancho mientras carga.
   Se anaden variantes de forma (``.skel-line``, ``.skel-avatar``,
   ``.skel-block``) para poder esbozar una tarjeta entera en vez de una sola
   barra. El destello es un degradado en movimiento, no una imagen.
   ------------ */
.skel{background:linear-gradient(90deg,
  rgba(255,255,255,.045),rgba(230,193,105,.14),rgba(255,255,255,.045));
 background-size:200% 100%;animation:sk 1.4s var(--ease-soft) infinite;
 max-width:none}
.skel-line{height:12px;border-radius:8px;margin:6px 0}
.skel-line.w60{max-width:60%}.skel-line.w40{max-width:40%}
.skel-avatar{width:40px;height:40px;border-radius:50%;flex:0 0 auto}
.skel-block{height:76px;border-radius:14px;margin:8px 0}
.skel-row{display:flex;gap:11px;align-items:center;margin:8px 0}

/* ------------
   Elevacion 3D en las tarjetas de misiones y de perfil, que quedaban planas.
   Mismo gesto que las tarjetas del muro: sube 3px y enciende el borde.
   ------------ */
.msitem{transition:transform var(--dur) var(--ease),
  background var(--dur) var(--ease),border-color var(--dur) var(--ease)}
.msitem:hover{transform:translateY(-2px);background:rgba(230,193,105,.045)}
.appcard,.icard{transition:transform var(--dur) var(--ease),
  box-shadow var(--dur) var(--ease),border-color var(--dur) var(--ease)}
.appcard:hover{transform:translateY(-3px);
 border-color:rgba(230,193,105,.38);
 box-shadow:var(--sh-2,0 30px 70px -34px rgba(0,0,0,.98)),
  var(--sh-in,inset 0 1px 0 rgba(255,255,255,.05))}

/* Con menos movimiento, se apaga lo que se mueve solo. Los estados y el color
   se mantienen: la interfaz no pierde informacion, solo animacion. */
@media (prefers-reduced-motion:reduce){
 .aaa-scan::after{animation:none;opacity:0}
 .gx-card,.gx-post,.icard,.dcard,.abtn,.gx-btn,.gx-act button,.gx-like,
 .msitem,.appcard{transition:none}
 .gx-post:hover,.gx-card:hover,.icard:hover,.msitem:hover,
 .appcard:hover{transform:none}
 .gx-toast-dot,.skel{animation:none}
 .gx-toast::after{animation:none;opacity:0}
}
"""

__all__ = ["AAA_CSS"]
