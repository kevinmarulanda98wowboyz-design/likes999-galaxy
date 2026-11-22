"""GRIID.online - hoja de la consola.

La consola ya no tiene un diseno propio: comparte la hoja unica de
:mod:`app.chrome` (``PREMIUM_STYLE``) para el armazon, la paleta y los
componentes comunes. Lo que queda aqui son solo las piezas exclusivas de la
consola movil (pantallas, rejilla del centro, barra inferior, reproductor de
anuncio), con ambito ``body[data-shell="app"]`` para que ninguna de sus reglas
pueda alcanzar a las paginas que no son la consola.

El ambito es la razon de que esto siga siendo una hoja aparte y no una
concatenacion a ciegas: las dos hojas definian 49 selectores comunes con
valores distintos (``.card``, ``.hero``, ``.coin``...). Con el ambito, la
consola puede conservar su maquetacion movil sin que la ultima hoja en
cargarse reescriba a la otra en silencio.
"""

from __future__ import annotations

#: CSS de la consola. Se carga DESPUES de ``chrome.PREMIUM_STYLE`` en la misma
#: etiqueta ``<style>``, asi que una sola hoja sirve el sitio entero.
CONSOLE_CSS = r"""
body[data-shell="app"] h1,body[data-shell="app"] h2,body[data-shell="app"] h3{margin:0}
body[data-shell="app"] svg{width:1em;height:1em;flex:0 0 auto}
body[data-shell="app"] :focus-visible{outline:2px solid var(--primary);outline-offset:2px}
body[data-shell="app"] .screen{display:none;padding-bottom:calc(var(--tabh) + 18px)}
/* Cambio de pestana instantaneo: una app nativa no anima la entrada de cada
   pantalla, y los 220 ms de fundido hacian que cada gesto se sintiera lento.
   El foco visual lo dan los propios estados (``aria-current``), no una espera. */
body[data-shell="app"] .screen.active{display:block}
body[data-shell="app"]{padding-bottom:calc(var(--tabh) + 12px)}
body[data-shell="app"] .wrap-app{width:100%;max-width:480px;margin:0 auto;padding:12px 12px 0;
 display:flex;flex-direction:column;gap:12px}
/* La consola es una columna estrecha (``.wrap-app``, 480px). La barra inferior
   tiene que medir lo mismo: si no, en un monitor ancho el contenido queda
   centrado y las pestañas se estiran de lado a lado (cientos de pixeles cada
   una, con el icono perdido en medio). Se ancla a la misma columna y pasa a ser
   una isla redondeada. El header de arriba si puede ocupar todo el ancho: es una
   barra de navegacion, no el contenido. */
body[data-shell="app"] .tabbar{position:fixed;left:50%;transform:translateX(-50%);
 width:100%;max-width:480px;bottom:0;z-index:70;display:flex;
 align-items:stretch;height:var(--tabh);
 border-radius:16px 16px 0 0;
 background:
  radial-gradient(130% 160% at 50% 132%,rgba(230,193,105,.15),transparent 62%),
  radial-gradient(90% 140% at 8% 120%,rgba(230,193,105,.10),transparent 60%),
  linear-gradient(180deg,rgba(23,27,33,.72),rgba(7,9,12,.94));
 -webkit-backdrop-filter:blur(18px) saturate(150%);backdrop-filter:blur(18px) saturate(150%);
 border-top:1px solid rgba(230,193,105,.15);
 box-shadow:0 -12px 32px -20px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,255,255,.04);
 box-sizing:border-box;padding-bottom:env(safe-area-inset-bottom)}
body[data-shell="app"] .tabbar button,body[data-shell="app"] .tabbar a{flex:1;display:flex;
 flex-direction:column;align-items:center;gap:2px;padding:5px 2px 4px;background:none;
 border:0;color:var(--dim2);font-size:10.5px;font-weight:600;cursor:pointer;
 min-height:var(--tabh);transition:color .15s;text-decoration:none;box-sizing:border-box}
body[data-shell="app"] .tabbar button svg,body[data-shell="app"] .tabbar a svg{width:19px;height:19px}
body[data-shell="app"] .tabbar button[aria-current="true"],
body[data-shell="app"] .tabbar a[aria-current="true"],
body[data-shell="app"] .tabbar a[aria-current="page"]{color:var(--primary)}
body[data-shell="app"] .tabbar button[aria-current="true"] svg,
body[data-shell="app"] .tabbar a[aria-current="true"] svg,
body[data-shell="app"] .tabbar a[aria-current="page"] svg{
 filter:drop-shadow(0 0 6px rgba(230,193,105,.6))}
/* La consola vive en una columna de 480px, pero el armazon decide su forma con
   media queries medidas contra la ventana. En un monitor ancho se activaba la
   cabecera de escritorio (buscador completo y chip de sesion de 200px) dentro
   de la columna estrecha, y la marca se aplastaba a 22px con el nombre a 0px:
   "GRIID" desaparecia. Aqui la cabecera de la consola usa siempre el armazon
   compacto, que es el que corresponde al ancho real de su columna. */
body[data-shell="app"] .appbar .inner{gap:8px;padding:8px 12px}
body[data-shell="app"] .appbar .hsearch{display:none}
body[data-shell="app"] .appbar .hsearch-mini{display:inline-flex}
body[data-shell="app"] .bmark{gap:8px}
body[data-shell="app"] .bmark img{width:32px;height:32px}
body[data-shell="app"] .bname{font-size:15px}
body[data-shell="app"] .bsub{letter-spacing:.22em}
body[data-shell="app"] .appbar .live{font-size:10.5px;padding:5px 8px}
body[data-shell="app"] .appbar .cta{padding:6px 9px;font-size:11px}
body[data-shell="app"] .uchip{max-width:44px;padding:3px;gap:0}
body[data-shell="app"] .uchip .uname,body[data-shell="app"] .uchip .urole{display:none}
body[data-shell="app"] .uchip .uava svg{width:28px;height:28px}
/* M92: fila de publicacion en la pantalla Feed de la consola. Avatar, autor y
   una linea del texto: es un vistazo, no el muro entero. */
body[data-shell="app"] .feedrow{display:flex;gap:11px;align-items:flex-start;
 padding:11px 0;border-bottom:1px solid rgba(255,255,255,.06)}
body[data-shell="app"] .feedrow:last-of-type{border-bottom:0}
body[data-shell="app"] .feedrow .fav{flex:0 0 34px;width:34px;height:34px;
 border-radius:50%;display:grid;place-items:center;color:#231703;
 background:linear-gradient(140deg,#ffe9b8,#e6c169 60%,#c9a34d)}
body[data-shell="app"] .feedrow .fav svg{width:17px;height:17px}
body[data-shell="app"] .feedrow .ftx{min-width:0;flex:1;display:flex;
 flex-direction:column;gap:2px}
body[data-shell="app"] .feedrow .fn{font-weight:700;font-size:13.5px;color:var(--txt)}
body[data-shell="app"] .feedrow .fn .gx-seal{vertical-align:-2px;margin-left:5px}
body[data-shell="app"] .gx-seal{display:inline-block;vertical-align:middle}
body[data-shell="app"] .feedrow .fb{font-size:13.5px;color:var(--dim2);
 line-height:1.45;word-wrap:break-word}
/* Anuncio oficial en la portada: se lee como un post destacado de red social
   VIP, no como una fila mas. Vidrio esmerilado, filo dorado fino y sombra
   profunda; la insignia verificada acompana al nombre. */
body[data-shell="app"] .offpost{display:flex;gap:12px;align-items:flex-start;
 padding:13px 14px;margin-top:10px;border-radius:15px;
 border:1px solid rgba(212,175,55,.38);
 background:
  linear-gradient(135deg,rgba(255,255,255,.05),rgba(255,255,255,0) 46%),
  radial-gradient(120% 150% at 92% -20%,rgba(230,193,105,.16),transparent 60%),
  linear-gradient(180deg,rgba(20,19,26,.70),rgba(9,10,15,.84));
 backdrop-filter:blur(14px) saturate(1.2);-webkit-backdrop-filter:blur(14px) saturate(1.2);
 box-shadow:0 20px 40px -30px rgba(0,0,0,.98),inset 0 1px 0 rgba(255,246,216,.12)}
body[data-shell="app"] .offpost .opav{flex:0 0 38px;width:38px;height:38px;border-radius:50%;
 display:grid;place-items:center;color:#231703;
 background:radial-gradient(circle at 34% 26%,#fffdf3,#ffe9b8 30%,#e6c169 62%,#b8892f);
 box-shadow:0 6px 14px -8px rgba(0,0,0,.9),0 0 14px -2px rgba(230,193,105,.6),
  inset 0 1px 0 rgba(255,255,255,.7)}
body[data-shell="app"] .offpost .opav svg{width:19px;height:19px}
body[data-shell="app"] .offpost .opbd{min-width:0;flex:1 1 auto}
body[data-shell="app"] .offpost .ophead{display:flex;align-items:center;gap:5px;flex-wrap:wrap;
 font-weight:800;font-size:13.5px;color:var(--gold2)}
body[data-shell="app"] .offpost .opbody{margin:4px 0 0;font-size:13px;line-height:1.5;
 color:var(--dim2);overflow-wrap:anywhere}
/* Los comunicados oficiales llevan su propio acento para no confundirse con el
   muro: el icono va en dorado y la fila queda marcada. */
body[data-shell="app"] .feedrow.off .fav{color:#231703}
body[data-shell="app"] .feedrow.off .fn{color:var(--gold2)}
body[data-shell="app"] .abtn.wide{display:block;width:100%;margin-top:14px;
 text-align:center;box-sizing:border-box}
/* M90: las cajas de la consola suben al mismo pase premium que las paginas
   publicas. Dos capas de sombra (profunda + filo interior claro) y un brillo
   de esquina que se difumina sobre el fondo. */
body[data-shell="app"] .appcard{background:linear-gradient(180deg,rgba(28,30,36,.78),rgba(12,13,17,.9));
 border:1px solid var(--line);
 border-radius:var(--r-lg);padding:14px;
 box-shadow:var(--sh-2),var(--sh-in);position:relative;overflow:hidden}
body[data-shell="app"] .appcard::after{content:"";position:absolute;top:-58px;right:-50px;
 width:172px;height:172px;border-radius:50%;pointer-events:none;
 background:radial-gradient(circle,rgba(230,193,105,.16),transparent 68%)}
body[data-shell="app"] .appcard.glow{border-color:rgba(230,193,105,.42);box-shadow:var(--glow)}
body[data-shell="app"] .appcard h2{font-size:15px;font-weight:700}
body[data-shell="app"] .appcard .lead{margin-top:5px;color:var(--dim);font-size:12.5px}
body[data-shell="app"] .abtn{display:inline-flex;align-items:center;justify-content:center;gap:8px;
 width:100%;padding:12px 16px;border-radius:13px;font-size:13.5px;font-weight:800;
 cursor:pointer;min-height:46px;background:var(--grad-button);color:#231703;
 border:1px solid rgba(255,241,177,.55);
 box-shadow:0 0 14px rgba(230,193,105,.36),inset 0 1px 0 rgba(255,241,177,.65)}
body[data-shell="app"] .abtn:hover{filter:brightness(1.06)}
body[data-shell="app"] .abtn.ghost{background:var(--nav-item);color:var(--ink);
 border:1px solid var(--line2);box-shadow:none}
body[data-shell="app"] .abtn.ghost:hover{border-color:var(--primary)}
body[data-shell="app"] .abtn:disabled{opacity:.5;cursor:not-allowed;filter:none}
/* Fila de acciones del inicio. Dos botones lado a lado en vez de dos barras
   apiladas de borde a borde: menos masa y nada que parezca estirado. */
body[data-shell="app"] .acts{display:grid;grid-template-columns:1fr 1fr;gap:9px}

/* Cinta de registro. Solo aparece cuando no hay sesion, y corre de izquierda a
   derecha en el flujo normal de la pagina: no tapa contenido ni se fija a la
   pantalla. Con "reduce motion" queda quieta y legible. */
body[data-shell="app"] .regbar{position:relative;overflow:hidden;margin:12px auto 0;
 max-width:480px;border-radius:12px;border:1px solid rgba(230,193,105,.5);
 background:linear-gradient(90deg,rgba(230,193,105,.14),rgba(230,193,105,.05));
 box-shadow:0 0 14px rgba(230,193,105,.18)}
body[data-shell="app"] .regbar a{display:block;text-decoration:none}
body[data-shell="app"] .regbar a:hover{text-decoration:none}
body[data-shell="app"] .regbar .track{display:inline-flex;white-space:nowrap;
 padding:9px 0;animation:regscroll 20s linear infinite;will-change:transform}
body[data-shell="app"] .regbar .it{display:inline-flex;align-items:center;gap:9px;
 padding:0 26px;font-size:12.5px;font-weight:700;color:var(--ink);letter-spacing:.2px}
body[data-shell="app"] .regbar .it b{color:var(--gold2)}
body[data-shell="app"] .regbar .it svg{width:15px;height:15px;color:var(--gold2);flex:0 0 auto}
body[data-shell="app"] .regbar .sep{color:rgba(230,193,105,.55);padding:0 4px}
@keyframes regscroll{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media (prefers-reduced-motion:reduce){
 /* La cinta de registro se mantiene en movimiento a proposito: es el unico
    acceso visible al alta para quien no ha entrado, y detenerla la convierte en
    un texto estatico recortado. Se alarga el ciclo en lugar de apagarlo, para
    respetar la preferencia sin perder el aviso. */
 body[data-shell="app"] .regbar .track{animation-duration:40s}
}
body[data-shell="app"] .acts .abtn{width:auto;min-width:0}
@media(max-width:360px){body[data-shell="app"] .acts{grid-template-columns:1fr}}

/* --- Portada inmersiva de ancho completo ---------------------------------
   El bloque sale de la columna de contenido y ocupa todo el ancho de la
   ventana. El degradado inferior (``::after``) funde el video con el fondo
   oscuro de la app: no queda un corte recto entre la portada y la primera
   tarjeta. En pantallas anchas se acota el alto para que la portada no se coma
   el primer scroll; en movil conserva su proporcion. */
body[data-shell="app"] .hero{position:relative;overflow:hidden;width:100%;
 border:0;border-bottom:1px solid rgba(230,193,105,.28);background:#05080b;
 border-radius:0;aspect-ratio:auto;height:clamp(300px,42vw,440px);
 box-shadow:0 22px 50px -34px rgba(0,0,0,.98)}
body[data-shell="app"] .hero img,body[data-shell="app"] .hero .herovid{width:100%;height:100%;object-fit:cover;border-radius:0}
/* El poster cubre la caja hasta que el bucle tiene datos: la portada nunca se
   ve en blanco mientras el video carga. */
body[data-shell="app"] .hero .herovid{position:absolute;inset:0;background:#05080b}
/* Control de sonido: arranca silenciado (autoplay) y alterna mute con el boton. */
body[data-shell="app"] .hero .soundbtn{position:absolute;right:14px;bottom:16px;z-index:4;
 display:grid;place-items:center;width:40px;height:40px;border-radius:50%;
 border:1px solid rgba(230,193,105,.55);background:rgba(5,8,11,.55);color:var(--primary);
 cursor:pointer;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}
body[data-shell="app"] .hero .soundbtn svg{width:19px;height:19px}
body[data-shell="app"] .hero .soundbtn:hover{border-color:var(--primary);background:rgba(5,8,11,.75)}
body[data-shell="app"] .hero .veil{position:absolute;inset:0;pointer-events:none;
 background:linear-gradient(180deg,rgba(5,8,11,.16) 0%,rgba(5,8,11,.44) 42%,rgba(4,6,9,.82) 74%,rgba(3,5,8,.94) 100%)}
/* Fusión con el fondo de la app: una banda que se desvanece hacia el mismo
   tono del cuerpo, para que la portada no termine en un corte recto. */
body[data-shell="app"] .hero::after{content:"";position:absolute;left:0;right:0;bottom:-1px;
 height:96px;pointer-events:none;z-index:2;
 background:linear-gradient(180deg,rgba(10,11,14,0),rgba(10,11,14,.75) 58%,var(--bg2) 100%)}
/* Columna interior: el copy se alinea con el contenido de la app (480 px),
   aunque el video ocupe toda la ventana. */
body[data-shell="app"] .hero .hero-inner{position:absolute;inset:0;z-index:3;
 width:100%;max-width:480px;margin:0 auto}
body[data-shell="app"] .hero .tag-ff{position:absolute;left:16px;top:14px;font-family:var(--fcond);
 font-size:20px;font-weight:800;font-style:italic;
 text-shadow:0 2px 10px rgba(0,0,0,.9),0 0 16px rgba(0,0,0,.7)}
body[data-shell="app"] .hero .tag-ff span{color:var(--primary)}
body[data-shell="app"] .hero .booyah{position:absolute;right:14px;top:36px;transform:rotate(-16deg);
 font-family:var(--fcond);font-size:26px;font-weight:800;font-style:italic;
 color:var(--primary2);-webkit-text-stroke:.6px rgba(0,0,0,.75);
 text-shadow:0 2px 10px rgba(0,0,0,.9),0 0 18px rgba(230,193,105,.55)}
body[data-shell="app"] .hero .copy{position:absolute;left:18px;bottom:16px;right:18px;max-width:none;
 padding-right:52px;
 display:flex;flex-direction:column;align-items:flex-start;text-shadow:0 2px 12px rgba(0,0,0,.85),0 1px 3px rgba(0,0,0,.9)}
/* En pantallas anchas la portada ocupa la ventana entera, asi que el copy se
   centra en la misma columna que el contenido: pegado al borde izquierdo de un
   monitor quedaria descolgado del resto de la app. */
@media(min-width:520px){
 body[data-shell="app"] .hero .copy{left:calc(50% - 240px + 18px);
  right:calc(50% - 240px + 18px)}
 body[data-shell="app"] .hero .tag-ff{left:calc(50% - 240px + 16px)}
 body[data-shell="app"] .hero .booyah{right:calc(50% - 240px + 14px)}
 body[data-shell="app"] .hero .soundbtn{right:calc(50% - 240px + 14px)}
}
/* La cinta de bienvenida y el sello FREE FIRE son ambos absolutos: el sello
   arriba a la izquierda y la copia abajo. Si la copia crece demasiado en un
   movil estrecho, su borde superior alcanza el sello y los dos textos se
   montan. El sello se acota y la copia se dimensiona para dejarle hueco. */
body[data-shell="app"] .hero .tag-ff{max-width:calc(100% - 32px);overflow:hidden;
 text-overflow:ellipsis;white-space:nowrap}
body[data-shell="app"] .hero .kick{font-family:var(--fbody);font-size:12.5px;font-weight:800;
 letter-spacing:.16em;text-transform:uppercase;color:var(--accent);
 text-shadow:0 2px 10px rgba(0,0,0,.95),0 1px 2px rgba(0,0,0,.9)}
/* ``line-height:.84`` recortaba el trazo de la fuente condensada: el glifo
   medía 34 px de alto pero la caja solo 29, asi que la parte baja de las
   letras se cortaba. Con ``1`` la caja envuelve el glifo entero. */
body[data-shell="app"] .hero h1{font-family:var(--fcond);font-size:34px;font-weight:800;font-style:italic;
 line-height:1;letter-spacing:-.01em}
body[data-shell="app"] .hero h1 span{color:var(--primary);text-shadow:0 2px 14px rgba(0,0,0,.9),0 0 22px rgba(230,193,105,.35)}
body[data-shell="app"] .hero .sub{font-family:var(--fcond);font-size:18px;font-weight:800;
 letter-spacing:.3em;color:var(--primary);margin:6px 0 0;text-align:left;
 text-shadow:0 2px 12px rgba(0,0,0,.9),0 0 20px rgba(230,193,105,.3)}
body[data-shell="app"] .hero .txt{margin-top:8px;font-size:12.5px;line-height:1.35;max-width:26ch;
 color:#EDE7DA}
/* Las pastillas del copy: cristal esmerilado flotante y filo dorado fino. */
body[data-shell="app"] .hero .pill{margin-top:9px;display:inline-flex;align-items:center;gap:7px;
 border:1px solid rgba(230,193,105,.55);border-radius:999px;padding:5px 13px;
 font-size:12.5px;font-weight:700;color:var(--primary2);white-space:nowrap;
 background:linear-gradient(180deg,rgba(255,255,255,.10),rgba(5,8,11,.42));
 backdrop-filter:blur(12px) saturate(1.2);-webkit-backdrop-filter:blur(12px) saturate(1.2);
 box-shadow:0 8px 20px -12px rgba(0,0,0,.9),inset 0 1px 0 rgba(255,246,216,.22);
 text-shadow:none}
/* En un movil estrecho la copia ocupa casi todo el alto del lienzo y su borde
   superior alcanzaba el sello FREE FIRE. Con una altura minima el bloque de
   texto cabe entero sin invadir la esquina. */
@media(max-width:430px){
 body[data-shell="app"] .hero{height:322px}
}
/* --- Barra de estado de la portada: pildora flotante ---------------------
   El aviso legal era un parrafo suelto a todo el ancho. Ahora es una pildora de
   consola: vidrio, punto de estado que late y el texto en dos niveles (titulo
   corto y detalle). El detalle se mantiene entero porque es informacion legal;
   lo que cambia es como se presenta. */
body[data-shell="app"] .statpill{display:flex;align-items:flex-start;gap:10px;
 padding:10px 14px;border-radius:999px;
 border:1px solid rgba(212,175,55,.30);
 background:linear-gradient(180deg,rgba(255,255,255,.05),rgba(255,255,255,.01)),
  linear-gradient(180deg,rgba(18,20,26,.62),rgba(8,10,14,.78));
 backdrop-filter:blur(12px) saturate(1.2);-webkit-backdrop-filter:blur(12px) saturate(1.2);
 box-shadow:0 14px 30px -24px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,246,216,.10)}
body[data-shell="app"] .statpill.warn{border-color:rgba(224,181,103,.42)}
body[data-shell="app"] .statpill.ok{border-color:rgba(79,209,165,.42)}
/* Sistema activo: el proceso funciona, pero sin enviar nada real. Comparte el
   acento vivo del estado conectado y lo distingue con un ambar claro, para que
   no se lea ni como "apagado" (que seria falso) ni como "envio real" (que
   tampoco seria cierto). */
body[data-shell="app"] .statpill.sim{border-color:rgba(230,193,105,.55);
 background:linear-gradient(180deg,rgba(230,193,105,.10),rgba(255,255,255,.01)),
  linear-gradient(180deg,rgba(18,20,26,.62),rgba(8,10,14,.78))}
body[data-shell="app"] .statpill .spdot{flex:0 0 auto;margin-top:6px;width:8px;height:8px;
 border-radius:50%;background:var(--warn);box-shadow:0 0 8px 1px rgba(224,181,103,.7);
 animation:pulse 1.8s ease-in-out infinite}
body[data-shell="app"] .statpill.ok .spdot{background:#4FD1A5;
 box-shadow:0 0 8px 1px rgba(79,209,165,.75)}
body[data-shell="app"] .statpill.sim .spdot{background:var(--gold2);
 box-shadow:0 0 8px 1px rgba(230,193,105,.75)}
body[data-shell="app"] .statpill .sptx{margin:0;min-width:0;font-size:12px;line-height:1.45;
 color:var(--dim2);overflow-wrap:anywhere}
body[data-shell="app"] .statpill .sptx b{display:block;font-size:12.5px;font-weight:800;
 letter-spacing:.02em;color:var(--gold2)}
body[data-shell="app"] .statpill.ok .sptx b{color:#7ee0ac}
body[data-shell="app"] .statpill.sim .sptx b{color:var(--gold2)}
body[data-shell="app"] .statpill .spbody{display:block}
@media (prefers-reduced-motion:reduce){body[data-shell="app"] .statpill .spdot{animation:none}}
/* Quienes somos: ilustracion 3D arriba y el texto debajo. La rejilla de datos
   pasa a dos columnas cuando hay ancho, y a una sola en el telefono. */
body[data-shell="app"] .about{position:relative;overflow:hidden;display:flex;flex-direction:column;gap:12px}
body[data-shell="app"] .about::after{content:"";position:absolute;inset:auto -30% -60% auto;width:220px;
 height:220px;border-radius:50%;pointer-events:none;
 background:radial-gradient(circle,rgba(230,193,105,.16),transparent 70%)}
body[data-shell="app"] .aboutart{position:relative;border-radius:16px;overflow:hidden;
 border:1px solid rgba(230,193,105,.24);background:#0a0812;
 box-shadow:0 14px 34px -22px rgba(0,0,0,.95)}
body[data-shell="app"] .aboutart svg{display:block;width:100%;height:auto}
body[data-shell="app"] .aboutheart{transform-box:fill-box;transform-origin:center;
 animation:heartup 3.4s ease-in-out infinite}
@keyframes heartup{0%,100%{transform:translateY(0)}50%{transform:translateY(-9px)}}
@media (prefers-reduced-motion:reduce){body[data-shell="app"] .aboutheart{animation:none}}
body[data-shell="app"] .abouttx{position:relative;display:flex;flex-direction:column;gap:9px}
body[data-shell="app"] .abouttx .kick{margin:0;font-size:11px;font-weight:800;letter-spacing:.16em;
 color:var(--primary)}
body[data-shell="app"] .abouttx h2{font-size:20px;font-weight:800;line-height:1.2}
body[data-shell="app"] .abouttx>p{margin:0;color:var(--dim);font-size:12.5px;line-height:1.55}
body[data-shell="app"] .abouttx>p b{color:var(--ink)}
body[data-shell="app"] .aboutgrid{display:grid;grid-template-columns:1fr;gap:9px;margin-top:2px}
body[data-shell="app"] .aboutgrid article{border:1px solid var(--line);border-radius:13px;
 padding:10px 12px;background:rgba(255,255,255,.02)}
body[data-shell="app"] .aboutgrid h3{display:flex;align-items:center;gap:8px;font-size:13.5px;
 font-weight:700;margin:0 0 5px}
body[data-shell="app"] .aboutgrid h3 svg{width:16px;height:16px;color:var(--primary);flex:0 0 auto}
body[data-shell="app"] .aboutgrid p{margin:0;color:var(--dim2);font-size:12.5px;line-height:1.5}
body[data-shell="app"] .aboutacts{display:flex;flex-wrap:wrap;gap:9px;margin-top:4px}
@media(min-width:520px){body[data-shell="app"] .aboutgrid{grid-template-columns:1fr 1fr}}
/* --- Tarjeta de saldo: pase fintech de vidrio esmerilado -----------------
   Fondo translucido con desenfoque, filo metalico dorado muy fino y una
   textura diagonal sutil. El emblema es una moneda 3D en SVG y la cifra va en
   tipografia condensada grande con resplandor dorado. */
body[data-shell="app"] .saldo{position:relative;overflow:hidden;display:flex;align-items:center;
 justify-content:space-between;gap:12px;border-radius:20px;padding:16px 17px;
 border:1px solid rgba(212,175,55,.42);
 background:
  linear-gradient(135deg,rgba(255,255,255,.06),rgba(255,255,255,0) 42%),
  radial-gradient(120% 160% at 92% -20%,rgba(230,193,105,.20),transparent 58%),
  radial-gradient(100% 140% at 0% 120%,rgba(168,120,232,.14),transparent 60%),
  linear-gradient(180deg,rgba(26,24,30,.74),rgba(9,11,15,.88));
 backdrop-filter:blur(16px) saturate(1.3);-webkit-backdrop-filter:blur(16px) saturate(1.3);
 box-shadow:0 24px 50px -30px rgba(0,0,0,.98),
  inset 0 1px 0 rgba(255,246,216,.16),
  0 0 0 1px rgba(230,193,105,.06);
 transition:box-shadow var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
  border-color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
body[data-shell="app"] .saldo:hover{border-color:rgba(230,193,105,.62);
 box-shadow:0 28px 58px -30px rgba(0,0,0,.98),
  inset 0 1px 0 rgba(255,246,216,.2),
  0 0 30px -8px rgba(230,193,105,.4)}
body[data-shell="app"] .saldo::before{content:"";position:absolute;inset:0;pointer-events:none;
 background:repeating-linear-gradient(115deg,rgba(255,255,255,.035) 0 1px,transparent 1px 9px);
 opacity:.6}
body[data-shell="app"] .saldo .l{position:relative;display:flex;align-items:center;gap:13px;min-width:0}
/* Moneda holografica: la ficha levita despacio y su canto brilla. El icono es
   un SVG multicapa (canto, bisel, faceta, nucleo, lustre); aqui solo se le da
   vida. El contenedor no recorta, asi que la levitacion no se corta. */
body[data-shell="app"] .saldo .coin{position:relative;width:56px;height:56px;flex:0 0 auto;line-height:0;
 filter:drop-shadow(0 10px 16px rgba(0,0,0,.72)) drop-shadow(0 0 14px rgba(230,193,105,.45));
 animation:tkLevitate 5s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
body[data-shell="app"] .saldo .coin svg{width:100%;height:100%;display:block;
 animation:tkPulse 3.6s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
@keyframes tkLevitate{0%,100%{transform:translateY(0)}
 50%{transform:translateY(-4px)}}
@keyframes tkPulse{0%,100%{filter:brightness(1)}
 50%{filter:brightness(1.14)}}
/* Destello de lustre: un barrido diagonal que cruza la ficha. Puro CSS,
   decorativo, y se apaga con menos movimiento. */
body[data-shell="app"] .saldo .coin .tk-sheen{position:absolute;inset:0;pointer-events:none;
 border-radius:50%;overflow:hidden}
body[data-shell="app"] .saldo .coin .tk-sheen::after{content:"";position:absolute;top:-40%;
 left:-70%;width:60%;height:180%;transform:rotate(24deg) skewX(-14deg);
 background:linear-gradient(90deg,transparent,rgba(255,255,255,.55),transparent);
 animation:tkSheen 5.4s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
@keyframes tkSheen{0%{left:-70%}45%,100%{left:130%}}
body[data-shell="app"] .saldo .tx{min-width:0}
body[data-shell="app"] .saldo .k{margin:0;font-size:10.5px;font-weight:800;letter-spacing:.16em;
 text-transform:uppercase;color:var(--dim2)}
body[data-shell="app"] .saldo .v{margin:3px 0 0;font-family:var(--fcond);font-size:30px;font-weight:800;
 line-height:1;letter-spacing:.01em;
 text-shadow:0 0 18px rgba(230,193,105,.45),0 2px 10px rgba(0,0,0,.8)}
body[data-shell="app"] .saldo .v span{color:var(--primary)}
/* Boton de accion: relieve 3D, sombra volumetrica y un brillo metalico que
   recorre el filo. El barrido es solo ``transform``/``opacity`` (no toca
   layout) y se apaga con ``prefers-reduced-motion``. */
body[data-shell="app"] .saldo .getcoins{position:relative;overflow:hidden;display:inline-flex;
 align-items:center;gap:8px;flex:0 0 auto;border-radius:14px;padding:11px 17px;font-size:13px;
 font-weight:800;background:linear-gradient(180deg,#FFE9A8,#E6C169 46%,#B8892F);color:#231703;
 cursor:pointer;border:1px solid rgba(255,241,177,.75);
 box-shadow:0 12px 24px -12px rgba(0,0,0,.95),0 0 18px rgba(230,193,105,.4),
  inset 0 1px 0 rgba(255,255,255,.75),inset 0 -3px 6px rgba(120,80,10,.4);
 white-space:nowrap;text-decoration:none;
 transition:transform .16s ease,box-shadow .16s ease,filter .16s ease}
body[data-shell="app"] .saldo .getcoins::after{content:"";position:absolute;top:0;bottom:0;left:-60%;
 width:45%;pointer-events:none;transform:skewX(-18deg);
 background:linear-gradient(90deg,rgba(255,255,255,0),rgba(255,255,255,.62),rgba(255,255,255,0));
 animation:sweep 3.6s ease-in-out infinite}
@keyframes sweep{0%{left:-60%}55%,100%{left:120%}}
body[data-shell="app"] .saldo .getcoins:hover{text-decoration:none;transform:translateY(-2px);
 filter:brightness(1.05);box-shadow:0 18px 30px -12px rgba(0,0,0,.95),
  0 0 26px rgba(230,193,105,.55),inset 0 1px 0 rgba(255,255,255,.8)}
body[data-shell="app"] .saldo .getcoins:active{transform:translateY(1px) scale(.99)}
body[data-shell="app"] .saldo .getcoins .ci{display:grid;place-items:center;width:20px;height:20px;
 border-radius:50%;background:rgba(35,23,3,.16)}
body[data-shell="app"] .saldo .getcoins svg{width:13px;height:13px;color:#231703}
body[data-shell="app"] .saldo button{position:relative;width:auto;border-radius:14px;padding:10px 18px;font-size:13.5px;
 font-weight:800;background:var(--grad-button);color:#231703;cursor:pointer;
 border:1px solid rgba(255,241,177,.55);box-shadow:0 0 14px rgba(230,193,105,.36);
 white-space:nowrap;flex:0 0 auto}
@media (prefers-reduced-motion:reduce){
 body[data-shell="app"] .saldo .getcoins::after{animation:none;opacity:0}
 body[data-shell="app"] .saldo .coin,
 body[data-shell="app"] .saldo .coin svg,
 body[data-shell="app"] .saldo .coin .tk-sheen::after{animation:none}
 body[data-shell="app"] .saldo{transition:none}
 body[data-shell="app"] .saldo:hover{box-shadow:0 24px 50px -30px rgba(0,0,0,.98),
  inset 0 1px 0 rgba(255,246,216,.16)}}
/* Con menos movimiento tambien se apaga el latido y el destello de la capsula
   de monedas de la barra. */
@media (prefers-reduced-motion:reduce){
 .coin .cicon,.coin::after{animation:none}
 .coin,.coin::after{transition:none}
 .coin:hover{transform:none}}
body[data-shell="app"] .stats3{border-radius:16px;border:1px solid var(--line);background:#0D141B;
 padding:12px;box-shadow:0 3px 10px rgba(0,0,0,.55)}
body[data-shell="app"] .stats3 .hd{display:flex;align-items:center;gap:8px;padding-bottom:9px;
 border-bottom:1px solid var(--line)}
body[data-shell="app"] .stats3 .hd svg{width:20px;height:20px;color:var(--primary)}
body[data-shell="app"] .stats3 .hd h2{font-size:13.5px;font-weight:700}
body[data-shell="app"] .stats3 .grid{display:grid;grid-template-columns:repeat(3,1fr);margin-top:11px}
body[data-shell="app"] .stats3 .cell{display:flex;align-items:center;gap:8px;padding:0 8px;min-width:0}
body[data-shell="app"] .stats3 .cell+.cell{border-left:1px solid var(--line)}
body[data-shell="app"] .stats3 .cell:first-child{padding-left:0}
body[data-shell="app"] .stats3 .cell:last-child{padding-right:0}
body[data-shell="app"] .stats3 .ic{width:32px;height:32px;border-radius:50%;display:grid;place-items:center;
 background:rgba(230,193,105,.12);flex:0 0 auto}
body[data-shell="app"] .stats3 .ic svg{width:17px;height:17px;color:var(--primary)}
body[data-shell="app"] .stats3 .k{font-size:11px;color:var(--dim);white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis}
body[data-shell="app"] .stats3 .v{font-size:15px;font-weight:800;line-height:1.1;overflow-wrap:anywhere}
/* --- Banner "Unete a nuestra comunidad": fila limpia ---------------------
   El texto se partia a dos lineas y el boton quedaba pegado: ahora la copia
   ocupa el espacio flexible (``min-width:0`` + ``overflow-wrap``) y el boton
   no se encoge. El icono va a la izquierda y el boton a la derecha. */
body[data-shell="app"] .comm{position:relative;display:flex;align-items:center;justify-content:space-between;
 gap:12px;overflow:hidden;border-radius:16px;padding:13px 15px;
 border:1px solid rgba(230,193,105,.45);background:var(--nav)}
body[data-shell="app"] .comm .wedge{position:absolute;left:0;top:0;height:100%;width:86px;
 background:rgba(230,193,105,.10)}
body[data-shell="app"] .comm .l{position:relative;display:flex;align-items:center;gap:11px;
 min-width:0;flex:1 1 auto}
body[data-shell="app"] .comm .ic{width:42px;height:42px;border-radius:50%;display:grid;place-items:center;
 background:var(--primary);color:#231703;flex:0 0 auto}
body[data-shell="app"] .comm .ic svg{width:22px;height:22px}
body[data-shell="app"] .comm .l>span:last-child{min-width:0}
body[data-shell="app"] .comm .t{display:block;font-size:13.5px;font-weight:700;line-height:1.25;
 overflow-wrap:anywhere}
body[data-shell="app"] .comm .s{display:block;margin-top:2px;font-size:11px;color:var(--dim);
 line-height:1.35;overflow-wrap:anywhere}
body[data-shell="app"] .comm .arw{position:relative;width:20px;height:20px;color:var(--primary);flex:0 0 auto}
body[data-shell="app"] .field-app{display:flex;gap:9px;margin-top:12px}
body[data-shell="app"] .field-app input{flex:1;min-width:0;padding:13px 14px;border-radius:14px;
 border:1px solid var(--line2);background:var(--nav-item);color:var(--ink);
 font-size:15px;min-height:48px}
body[data-shell="app"] .field-app input:focus{outline:0;border-color:var(--primary)}
body[data-shell="app"] .field-app input::placeholder{color:var(--dim2)}
body[data-shell="app"] .field-app .abtn{width:auto;flex:0 0 auto}
body[data-shell="app"] .fld{display:block;font-size:12.5px;color:var(--dim);margin-top:12px}
body[data-shell="app"] .fld+.fld{margin-top:10px}
body[data-shell="app"] .inp{width:100%;padding:13px 14px;border-radius:14px;margin-top:6px;
 border:1px solid var(--line2);background:var(--nav-item);color:var(--ink);
 font:inherit;font-size:16px;min-height:48px}
body[data-shell="app"] .inp:focus{outline:0;border-color:var(--primary)}
body[data-shell="app"] .consent{display:flex;gap:9px;align-items:flex-start;font-size:12.5px;color:#C9D2DA;
 margin-top:12px}
body[data-shell="app"] .consent input{margin-top:3px;flex:0 0 auto}
body[data-shell="app"] .payline{display:flex;justify-content:space-between;gap:10px;padding:9px 0;
 border-bottom:1px solid var(--line);font-size:13.5px}
body[data-shell="app"] .payline:last-of-type{border-bottom:0}
body[data-shell="app"] .payline b{color:var(--primary);font-variant-numeric:tabular-nums;
 overflow-wrap:anywhere;text-align:right}
body[data-shell="app"] .honest{margin-top:12px;font-size:11px;color:var(--dim);line-height:1.5;
 border-left:2px solid var(--line2);padding-left:10px}
body[data-shell="app"] .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);
 white-space:nowrap}
body[data-shell="app"] .sp12{height:13px}
body[data-shell="app"] .adslot{position:relative;display:flex;align-items:center;gap:12px;
 padding:13px 15px;border:1px dashed rgba(230,193,105,.35);border-radius:14px;
 background:rgba(230,193,105,.045);color:var(--dim);font-size:12.5px}
body[data-shell="app"] .adslot .tag{flex:0 0 auto;font-size:10.5px;font-weight:800;letter-spacing:.1em;
 text-transform:uppercase;color:#231703;background:var(--grad-button);
 padding:4px 9px;border-radius:7px}
body[data-shell="app"] .adslot .txt{line-height:1.4}
body[data-shell="app"] .gate{display:inline-block;font-size:10.5px;font-weight:800;letter-spacing:.1em;
 text-transform:uppercase;color:#231703;background:var(--grad-button);
 padding:4px 9px;border-radius:7px}
body[data-shell="app"] .note{border-left:3px solid var(--primary);background:rgba(230,193,105,.08);
 padding:11px 14px;border-radius:10px;font-size:13.5px}
body[data-shell="app"] .note.ok{border-left-color:var(--ok);background:rgba(230,193,105,.09)}
body[data-shell="app"] .note.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
body[data-shell="app"] .note.warn{border-left-color:var(--warn);background:rgba(224,181,103,.10)}
body[data-shell="app"] .banner{border-radius:10px;padding:12px 14px;font-size:13.5px;
 border-left:3px solid var(--info);background:rgba(230,193,105,.08)}
body[data-shell="app"] .banner.warn{border-left-color:var(--warn);background:rgba(224,181,103,.10)}
body[data-shell="app"] .banner.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
body[data-shell="app"] .banner.ok{border-left-color:var(--ok);background:rgba(230,193,105,.09)}
body[data-shell="app"] .badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;
 font-weight:700}
body[data-shell="app"] .badge.ok{background:rgba(230,193,105,.16);color:var(--ok)}
body[data-shell="app"] .badge.warn{background:rgba(224,181,103,.16);color:var(--warn)}
body[data-shell="app"] .badge.bad{background:rgba(224,122,139,.16);color:var(--bad)}
body[data-shell="app"] .badge.info{background:rgba(230,193,105,.16);color:var(--info)}
body[data-shell="app"] .tiles{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}

/* Galeria de equipamiento de la consulta. Cajas compactas con el mismo borde
   dorado tenue y el mismo radio que el resto de tarjetas: nada de celdas
   estiradas ni de alturas que cambian segun el nombre del objeto. */
body[data-shell="app"] .eqgrid{display:grid;
 grid-template-columns:repeat(auto-fill,minmax(132px,1fr));gap:10px;margin-top:12px}
body[data-shell="app"] .eqcard{display:flex;flex-direction:column;gap:6px;min-width:0;
 padding:11px 12px;border-radius:13px;border:1px solid var(--line);
 background:linear-gradient(180deg,rgba(28,28,33,.5),rgba(18,18,22,.62));
 cursor:pointer;transition:border-color .16s,transform .16s,box-shadow .16s}
body[data-shell="app"] .eqcard:hover,body[data-shell="app"] .eqcard:focus-visible{
 border-color:var(--primary);transform:translateY(-1px);box-shadow:var(--glow);outline:none}
body[data-shell="app"] .eqcard .eqslot{font-size:10.5px;letter-spacing:.12em;
 text-transform:uppercase;color:var(--dim2)}
body[data-shell="app"] .eqcard .eqnm{font-size:12.5px;font-weight:700;color:var(--ink);
 line-height:1.25;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;
 overflow:hidden;overflow-wrap:anywhere}
body[data-shell="app"] .eqcard .eqrar{font-size:11px;color:var(--accent);
 overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
body[data-shell="app"] .tile{background:var(--nav-item);border:1px solid var(--line);border-radius:14px;
 padding:12px}
body[data-shell="app"] .tile .k{font-size:11px;text-transform:uppercase;letter-spacing:.09em;color:var(--dim2)}
body[data-shell="app"] .tile .v{font-size:20px;font-weight:800;margin-top:5px;color:var(--ink);
 overflow-wrap:anywhere}
body[data-shell="app"] .tile .v.gold{color:var(--primary)}
body[data-shell="app"] .kv{display:flex;justify-content:space-between;gap:10px;font-size:13.5px;padding:6px 0}
body[data-shell="app"] .kv b{color:var(--primary)}
body[data-shell="app"] .gxcard{position:relative;overflow:hidden;border-radius:var(--r-lg);padding:15px;
 border:1px solid var(--line2);
 background:
  radial-gradient(130% 150% at 88% 0%,rgba(168,120,232,.14),transparent 62%),
  radial-gradient(120% 140% at 0% 100%,rgba(230,193,105,.08),transparent 60%),
  linear-gradient(180deg,rgba(26,24,38,.82),rgba(10,10,16,.92));
 box-shadow:var(--sh-2),var(--sh-in)}
body[data-shell="app"] .gxcard::after{content:"";position:absolute;top:-64px;left:-52px;
 width:180px;height:180px;border-radius:50%;pointer-events:none;
 background:radial-gradient(circle,rgba(230,193,105,.15),transparent 68%)}
body[data-shell="app"] .gxstats{box-shadow:inset 0 1px 0 rgba(255,255,255,.05)}
/* Cabecera del centro: emblema pequeno y titulo, sin masa extra. */
body[data-shell="app"] .gxcard .gxhead{display:flex;align-items:center;gap:11px;padding-bottom:12px}
body[data-shell="app"] .gxcard .gxhead .gxav{display:grid;place-items:center;width:38px;height:38px;
 border-radius:11px;background:rgba(230,193,105,.10);
 border:1px solid rgba(230,193,105,.42);flex:0 0 auto}
body[data-shell="app"] .gxcard .gxhead .gxav svg{width:20px;height:20px;color:var(--primary)}
body[data-shell="app"] .gxcard .gxhead .gxt{font-size:15px;font-weight:800;letter-spacing:.2px}
body[data-shell="app"] .gxcard .gxhead .gxs{font-size:12.5px;color:var(--dim)}
/* --- Metricas HUD: tres micro-tarjetas flotantes de cristal --------------
   Cada celda es una tarjeta suelta (no celdas pegadas con filetes), con
   desenfoque de fondo, filo dorado fino y una pildora de estado con LED. El
   LED y el texto van en linea, con ``min-width:0`` y sin ``nowrap`` en la
   clave: el rotulo se acorta con puntos suspensivos antes que montarse encima
   del valor. */
body[data-shell="app"] .gxstats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;
 margin-top:2px;border:0;background:none;box-shadow:none;border-radius:0;overflow:visible}
body[data-shell="app"] .gxstat{display:flex;flex-direction:column;align-items:flex-start;gap:6px;
 padding:11px 11px 12px;min-width:0;text-align:left;
 border:1px solid rgba(212,175,55,.30);border-radius:13px;
 background:linear-gradient(180deg,rgba(255,255,255,.045),rgba(255,255,255,.012)),
  linear-gradient(180deg,rgba(18,20,26,.66),rgba(8,10,14,.78));
 backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);
 box-shadow:0 14px 28px -22px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,246,216,.10)}
body[data-shell="app"] .gxstat+.gxstat{border-left:1px solid rgba(212,175,55,.30)}
body[data-shell="app"] .gxstat .k{display:block;max-width:100%;font-size:9.5px;color:var(--dim2);
 text-transform:uppercase;letter-spacing:.10em;font-weight:800;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
body[data-shell="app"] .gxstat .v{display:inline-flex;align-items:center;gap:6px;max-width:100%;
 font-size:13.5px;font-weight:800;line-height:1.15;overflow-wrap:anywhere}
body[data-shell="app"] .gxstat .v::before{content:"";width:7px;height:7px;border-radius:50%;
 flex:0 0 auto;background:var(--dim3,#6b7280);box-shadow:0 0 0 3px rgba(255,255,255,.05)}
body[data-shell="app"] .gxstat .v.gold{color:var(--accent)}
body[data-shell="app"] .gxstat .v.gold::before{background:#E6C169;
 box-shadow:0 0 8px 1px rgba(230,193,105,.75)}
body[data-shell="app"] .gxstat .v.neon{color:var(--primary)}
body[data-shell="app"] .gxstat .v.neon::before{background:#4FD1A5;
 box-shadow:0 0 8px 1px rgba(79,209,165,.75)}
/* Accesos directos: rejilla de tarjetas VIP con icono en relieve, titulo
   dorado y descripcion sutil. La flecha se ilumina al pasar o al tocar. */
body[data-shell="app"] .gxgrid{display:grid;grid-template-columns:1fr;gap:9px;margin-top:12px;
 border:0;background:none;border-radius:0;overflow:visible}
@media(min-width:560px){body[data-shell="app"] .gxgrid{grid-template-columns:repeat(3,minmax(0,1fr))}}
body[data-shell="app"] .gxlink{display:flex;align-items:center;gap:11px;padding:13px;border-radius:14px;
 color:var(--ink);min-width:0;
 border:1px solid rgba(212,175,55,.26);
 background:linear-gradient(180deg,rgba(255,255,255,.04),rgba(255,255,255,.008)),
  linear-gradient(180deg,rgba(20,20,28,.72),rgba(9,10,15,.82));
 box-shadow:0 16px 30px -24px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,246,216,.09);
 transition:border-color .18s,transform .18s,box-shadow .18s}
body[data-shell="app"] .gxlink+.gxlink{border-top:1px solid rgba(212,175,55,.26)}
body[data-shell="app"] .gxlink:hover,body[data-shell="app"] .gxlink:focus-visible{text-decoration:none;
 border-color:rgba(230,193,105,.62);transform:translateY(-2px);
 box-shadow:0 20px 34px -22px rgba(0,0,0,.98),0 0 22px -4px rgba(230,193,105,.45)}
body[data-shell="app"] .gxlink .gxi{display:grid;place-items:center;width:38px;height:38px;
 border-radius:11px;flex:0 0 auto;
 background:
  radial-gradient(120% 120% at 30% 20%,rgba(255,246,216,.22),transparent 62%),
  linear-gradient(180deg,rgba(230,193,105,.20),rgba(230,193,105,.06));
 border:1px solid rgba(230,193,105,.42);
 box-shadow:inset 0 1px 0 rgba(255,255,255,.28),0 8px 16px -10px rgba(0,0,0,.9)}
body[data-shell="app"] .gxlink .gxi svg{width:19px;height:19px;stroke:var(--primary);
 filter:drop-shadow(0 1px 2px rgba(0,0,0,.7))}
body[data-shell="app"] .gxlink .gxtx{flex:1 1 auto;min-width:0}
body[data-shell="app"] .gxlink .gxlt{display:block;font-size:13.5px;font-weight:800;color:var(--gold2);
 overflow-wrap:anywhere}
body[data-shell="app"] .gxlink .gxls{display:block;margin-top:2px;font-size:11px;color:var(--dim2);
 overflow-wrap:anywhere}
body[data-shell="app"] .gxlink .gxgo{display:grid;place-items:center;flex:0 0 auto;
 opacity:.5;transition:opacity .18s,transform .18s}
body[data-shell="app"] .gxlink .gxgo svg{width:15px;height:15px;stroke:var(--primary)}
body[data-shell="app"] .gxlink:hover .gxgo,body[data-shell="app"] .gxlink:focus-visible .gxgo{
 opacity:1;transform:translateX(3px);filter:drop-shadow(0 0 6px rgba(230,193,105,.7))}
/* Ilustracion del flujo de solicitud (pantalla de likes). Es un SVG en linea,
   sin peticion: la CSP no necesita abrir ningun host. */
body[data-shell="app"] .illus{display:block;width:100%;height:auto;margin:12px 0 2px}
/* --- Planes de la consola: banda sobria + tarjetas compactas -------------
   Antes esta pantalla abria con una ilustracion de personaje de 210 px de alto
   y tarjetas que se estiraban en vertical. Ahora la cabecera es una banda
   horizontal minima y las tarjetas son cortas: el plan se lee de un vistazo y
   el scroll es el justo. */
body[data-shell="app"] .planband{display:flex;align-items:center;gap:13px;
 margin:4px 0 14px;padding:13px 15px;border-radius:16px;
 border:1px solid rgba(230,193,105,.32);
 background:linear-gradient(115deg,rgba(32,30,24,.85),rgba(12,12,15,.92) 62%)}
body[data-shell="app"] .planband .pbmark{flex:none;display:grid;place-items:center;
 width:42px;height:42px;border-radius:13px;color:var(--primary);
 border:1px solid rgba(230,193,105,.45);background:rgba(230,193,105,.10)}
body[data-shell="app"] .planband .pbmark svg{width:23px;height:23px}
body[data-shell="app"] .planband .pbx{min-width:0}
body[data-shell="app"] .planband .pbk{font-size:10.5px;font-weight:700;
 letter-spacing:.16em;text-transform:uppercase;color:var(--primary)}
body[data-shell="app"] .planband .pbt{margin:3px 0 0;font-family:var(--fcond);
 font-size:23px;font-weight:800;font-style:italic;letter-spacing:.2px;line-height:1.05}
body[data-shell="app"] .planband .pbt em{color:var(--primary);font-style:italic}
body[data-shell="app"] .planband .pbs{margin:3px 0 0;font-size:12px;color:var(--dim)}
/* Tarjeta de plan: cristal esfumado, filete dorado y boton siempre al pie. */
body[data-shell="app"] .plan{position:relative;overflow:hidden;border-radius:var(--r);padding:13px;
 border:1px solid rgba(230,193,105,.24);background:var(--grad-dark);
 backdrop-filter:blur(12px) saturate(1.15);
 -webkit-backdrop-filter:blur(12px) saturate(1.15);
 box-shadow:0 3px 10px rgba(0,0,0,.55);display:flex;flex-direction:column}
body[data-shell="app"] .plan.rec{border:1.5px solid var(--primary);background:var(--grad-feat);
 box-shadow:var(--glow)}
body[data-shell="app"] .plan .crown{display:grid;place-items:center;width:40px;height:40px;margin:0 auto;
 border-radius:50%;border:1px solid rgba(230,193,105,.5);background:rgba(230,193,105,.10)}
body[data-shell="app"] .plan .crown svg{width:22px;height:22px;color:var(--primary)}
body[data-shell="app"] .plan .pn{font-size:17px;font-weight:800;text-align:center;margin-top:7px}
body[data-shell="app"] .plan .pd{font-size:12px;color:var(--dim);text-align:center;margin-top:2px;
 line-height:1.3}
body[data-shell="app"] .plan .pp{font-family:var(--fcond);font-size:25px;font-weight:800;text-align:center;
 margin-top:9px;white-space:nowrap}
body[data-shell="app"] .plan .pp span{color:var(--primary)}
body[data-shell="app"] .plan .pp small{font-size:11px;font-weight:600;color:var(--dim2)}
body[data-shell="app"] .plan ul{list-style:none;margin:11px 0 13px;padding:0}
body[data-shell="app"] .plan li{display:flex;gap:7px;align-items:flex-start;padding:3px 0;font-size:12px;
 color:#C9D2DA;line-height:1.3}
body[data-shell="app"] .plan li svg{width:14px;height:14px;color:var(--primary);margin-top:2px;flex:none}
body[data-shell="app"] .plan .abtn{margin-top:auto}
body[data-shell="app"] .plan .ribbon{position:absolute;top:0;left:50%;transform:translateX(-50%);
 font-size:10px;font-weight:800;letter-spacing:.1em;color:#231703;
 background:var(--grad-button);padding:3px 12px;border-bottom-left-radius:10px;
 border-bottom-right-radius:10px;white-space:nowrap}
/* Rejilla de tres columnas; en movil se apila sin alturas forzadas. */
body[data-shell="app"] .planrow{display:grid;grid-template-columns:repeat(3,1fr);gap:9px;align-items:stretch}
/* La barra inferior es fija: el hueco evita que el ultimo boton quede debajo. */
body[data-shell="app"] .planrow{margin-bottom:calc(var(--tabh) + 6px)}
body[data-shell="app"] .seg{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;border-radius:16px;
 border:1px solid var(--line);background:var(--nav);padding:4px;font-size:12.5px}
body[data-shell="app"] .seg button{display:flex;align-items:center;justify-content:center;gap:7px;
 padding:10px 4px;border:0;border-radius:12px;background:none;color:var(--dim);
 cursor:pointer}
body[data-shell="app"] .seg button svg{width:16px;height:16px}
body[data-shell="app"] .seg button.on{background:linear-gradient(180deg,#6B3900 0%,#A65300 100%);
 color:var(--ink);font-weight:700;box-shadow:0 0 12px rgba(230,193,105,.45)}
body[data-shell="app"] .chips{display:flex;gap:7px;overflow-x:auto;scrollbar-width:none;padding-bottom:2px}
body[data-shell="app"] .chips::-webkit-scrollbar{display:none}
body[data-shell="app"] .chips button{flex:0 0 auto;border-radius:999px;padding:9px 18px;font-size:12.5px;
 border:1px solid var(--line);background:var(--nav);color:var(--ink);cursor:pointer}
body[data-shell="app"] .chips button.on{background:var(--grad-button);color:#231703;font-weight:700;
 border-color:rgba(255,241,177,.55);box-shadow:0 0 14px rgba(230,193,105,.36)}
body[data-shell="app"] .inv{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
body[data-shell="app"] .inv article{overflow:hidden;border-radius:10px;border:1px solid var(--primary);
 background:#0C1218}
body[data-shell="app"] .inv article.b{border-color:var(--info)}
body[data-shell="app"] .inv article.p{border-color:#B06BE0}
body[data-shell="app"] .inv article.k{border-color:#E06B9A}
body[data-shell="app"] .inv .ph{aspect-ratio:1/1;display:grid;place-items:center;overflow:hidden}
body[data-shell="app"] .inv .ph img{width:100%;height:100%;object-fit:cover}
body[data-shell="app"] .inv .ph svg{width:38px;height:38px;color:var(--ink)}
body[data-shell="app"] .inv .lb{background:#080C10;padding:5px 4px;text-align:center;font-size:11px;
 line-height:1.3}
body[data-shell="app"] .inv .lb svg{width:11px;height:11px;color:var(--primary);vertical-align:-1px;
 margin-right:2px}
body[data-shell="app"] .inv .lb b{font-size:12.5px}
body[data-shell="app"] .pcard{position:relative;overflow:hidden;border-radius:var(--r);
 border:1px solid rgba(230,193,105,.6);background:var(--grad-warm);
 box-shadow:var(--glow);padding:12px}
body[data-shell="app"] .pcard .shape{position:absolute;right:0;top:0;height:112px;width:68%;
 border-bottom-left-radius:80px;background:rgba(230,193,105,.10)}
body[data-shell="app"] .pcard .row{position:relative;display:flex;gap:14px;align-items:flex-start}
body[data-shell="app"] .pcard .av{width:104px;height:104px;border-radius:50%;border:3px solid var(--primary);
 padding:3px;background:var(--card);flex:0 0 auto}
body[data-shell="app"] .pcard .av img{width:100%;height:100%;border-radius:50%;object-fit:cover}
body[data-shell="app"] .pcard .info{min-width:0;padding-top:6px}
body[data-shell="app"] .pcard .nm{font-family:var(--fcond);font-size:22px;font-weight:700;
 display:flex;align-items:center;gap:7px;flex-wrap:wrap}
body[data-shell="app"] .pcard .nm svg{width:19px;height:19px;color:var(--primary)}
body[data-shell="app"] .pcard .uid{font-size:13.5px;color:var(--dim);display:flex;align-items:center;gap:7px;
 margin-top:4px;overflow-wrap:anywhere}
body[data-shell="app"] .pcard .quote{font-size:13.5px;line-height:1.3;margin-top:8px}
body[data-shell="app"] .pcard .region{display:flex;align-items:center;gap:9px;margin-top:9px;font-size:12.5px;
 color:var(--dim)}
body[data-shell="app"] .pcard .region .ic{width:28px;height:28px;border-radius:50%;display:grid;
 place-items:center;background:rgba(230,193,105,.12);flex:0 0 auto}
body[data-shell="app"] .pcard .region .ic svg{width:15px;height:15px;color:var(--primary)}
body[data-shell="app"] .pcard .region b{font-size:13.5px;color:var(--ink)}
body[data-shell="app"] .pcard .lvl{position:absolute;right:12px;bottom:12px;display:inline-flex;
 align-items:center;gap:7px;border-radius:999px;border:1px solid var(--primary);
 background:rgba(5,8,11,.85);padding:5px 13px;font-size:12.5px;font-weight:700;
 box-shadow:var(--glow)}
body[data-shell="app"] .pcard .lvl svg{width:14px;height:14px;color:var(--accent)}
body[data-shell="app"] .ranks{display:grid;grid-template-columns:repeat(3,1fr);text-align:center;
 border-radius:16px;border:1px solid rgba(230,193,105,.6);
 background:rgba(5,8,11,.85);padding:12px 0;box-shadow:var(--glow)}
body[data-shell="app"] .ranks>div{padding:0 6px;min-width:0}
body[data-shell="app"] .ranks>div+div{border-left:1px solid var(--line)}
body[data-shell="app"] .ranks .k{font-size:12.5px;color:var(--dim)}
body[data-shell="app"] .ranks b{font-size:20px;display:block;margin-top:2px;overflow-wrap:anywhere}
body[data-shell="app"] .ranks .hid{display:flex;align-items:center;justify-content:center;gap:5px;
 font-size:14.5px;color:var(--accent);font-weight:700}
body[data-shell="app"] .ranks .hid svg{width:14px;height:14px}
body[data-shell="app"] .ov{position:fixed;inset:0;z-index:100;display:none;place-items:center;padding:16px;
 background:rgba(3,5,8,.9);backdrop-filter:blur(6px)}
body[data-shell="app"] .ov.on{display:grid}
body[data-shell="app"] .ov .card{width:100%;max-width:430px;background:var(--grad-dark);
 border:1px solid var(--line2);border-radius:20px;padding:20px;
 box-shadow:0 30px 80px -40px #000;max-height:88vh;overflow-y:auto}
body[data-shell="app"] .ov .card h3{font-size:18px;font-weight:800;margin-bottom:6px}
body[data-shell="app"] .ov .card p{color:var(--dim);font-size:12.5px;line-height:1.55}
body[data-shell="app"] .adstage{aspect-ratio:16/9;margin:14px 0 12px;border-radius:14px;display:grid;
 place-items:center;gap:8px;text-align:center;color:var(--dim);font-size:12.5px;
 border:1px solid var(--line);
 background:radial-gradient(400px 200px at 50% 20%,rgba(230,193,105,.12),transparent 65%),#080C10}
body[data-shell="app"] .adstage .play{width:46px;height:46px;border-radius:50%;display:grid;place-items:center;
 background:var(--grad-button);color:#231703}
body[data-shell="app"] .prog{height:7px;border-radius:99px;background:rgba(255,255,255,.09);overflow:hidden}
body[data-shell="app"] .prog i{display:block;height:100%;width:0;border-radius:99px;
 background:var(--grad-button);transition:width .25s linear}
body[data-shell="app"] .count{font-variant-numeric:tabular-nums}
body[data-shell="app"] .ov .row2{display:flex;gap:9px;margin-top:14px}
body[data-shell="app"] .ov .row2 .abtn{width:auto;flex:1}

/* ---------------- cajon de Ajustes (cristal flotante) ---------------- */
/* La tuerca de la consola es un <button> (abre el cajon), no el <a> del resto
   del sitio: aqui se le quita el aspecto de boton nativo para que se vea igual. */
body[data-shell="app"] button.mset{cursor:pointer;font:inherit;padding:0}
body[data-shell="app"] .drawer{position:fixed;inset:0;z-index:120}
body[data-shell="app"] .drawer[hidden]{display:none}
body[data-shell="app"] .dscrim{position:absolute;inset:0;background:rgba(3,5,8,.62);
 backdrop-filter:blur(7px);-webkit-backdrop-filter:blur(7px)}
body[data-shell="app"] .dpanel{position:absolute;top:0;right:0;bottom:0;width:min(430px,100%);
 display:flex;flex-direction:column;
 background:linear-gradient(180deg,rgba(23,26,29,.86),rgba(9,13,16,.94));
 border-left:1px solid rgba(230,193,105,.35);
 box-shadow:-30px 0 80px -40px #000;
 backdrop-filter:blur(18px) saturate(1.2);-webkit-backdrop-filter:blur(18px) saturate(1.2);
 animation:drawerIn .26s ease}
@keyframes drawerIn{from{transform:translateX(22px);opacity:.4}to{transform:none;opacity:1}}
body[data-shell="app"] .dhead{display:flex;align-items:center;justify-content:space-between;
 padding:16px 16px 12px;border-bottom:1px solid var(--line)}
body[data-shell="app"] .dtitle{font-family:var(--fcond);font-size:19px;font-weight:800;
 font-style:italic;letter-spacing:.02em}
body[data-shell="app"] .dclose{width:36px;height:36px;display:grid;place-items:center;border-radius:11px;
 border:1px solid var(--line);background:var(--nav-item);color:var(--txt);cursor:pointer}
body[data-shell="app"] .dclose svg{width:18px;height:18px}
body[data-shell="app"] .dclose:hover{border-color:var(--line2);color:var(--gold2)}
body[data-shell="app"] .dseg{display:flex;gap:8px;padding:12px 16px 0}
body[data-shell="app"] .dseg button{flex:1;padding:9px 10px;border-radius:11px;cursor:pointer;
 border:1px solid var(--line);background:var(--nav-item);color:var(--dim);
 font-family:var(--fbody);font-size:12.5px;font-weight:800}
body[data-shell="app"] .dseg button.on{border-color:rgba(230,193,105,.6);color:var(--ink);
 background:linear-gradient(180deg,rgba(230,193,105,.16),rgba(230,193,105,.05))}
body[data-shell="app"] .dbody{flex:1;overflow-y:auto;padding:14px 16px 22px}
body[data-shell="app"] .dpane[hidden]{display:none}
body[data-shell="app"] .dintro{margin:0 0 12px;color:var(--dim);font-size:12.5px;line-height:1.55}
body[data-shell="app"] .dacc{border:1px solid var(--line);border-radius:13px;margin-bottom:9px;
 background:rgba(255,255,255,.02);overflow:hidden}
body[data-shell="app"] .dacc summary{display:flex;align-items:center;gap:9px;cursor:pointer;
 padding:12px 13px;font-size:13.5px;font-weight:800;list-style:none}
body[data-shell="app"] .dacc summary::-webkit-details-marker{display:none}
body[data-shell="app"] .dacc summary svg{width:16px;height:16px;color:var(--gold2);flex:0 0 auto}
body[data-shell="app"] .dacc summary .dchev{margin-left:auto;transition:transform .18s}
body[data-shell="app"] .dacc[open] summary .dchev{transform:rotate(180deg)}
body[data-shell="app"] .dacc p{margin:0;padding:0 13px 13px;color:var(--dim);
 font-size:12.5px;line-height:1.6}
body[data-shell="app"] .drow{display:flex;align-items:center;justify-content:space-between;gap:10px;
 padding:12px 0;border-bottom:1px solid var(--line)}
body[data-shell="app"] .dk{font-size:13px;font-weight:700;color:var(--ink)}
body[data-shell="app"] .dv{font-size:13px;color:var(--dim);overflow-wrap:anywhere}
body[data-shell="app"] .dnote{margin:8px 0 14px;color:var(--dim);font-size:12px;line-height:1.55}
body[data-shell="app"] .dswitch{position:relative;width:46px;height:26px;flex:0 0 auto;border-radius:99px;
 border:1px solid var(--line2);background:var(--nav-item);cursor:pointer;transition:background .18s}
body[data-shell="app"] .dswitch span{position:absolute;top:2px;left:2px;width:20px;height:20px;
 border-radius:50%;background:var(--dim);transition:transform .18s,background .18s}
body[data-shell="app"] .dswitch[aria-pressed="true"]{background:linear-gradient(180deg,#e6c169,#b8892f);
 border-color:rgba(230,193,105,.6)}
body[data-shell="app"] .dswitch[aria-pressed="true"] span{transform:translateX(20px);background:#231703}
body[data-shell="app"] .dpane .abtn{display:block;text-align:center;margin-top:10px}
body[data-shell="app"] .foot{border-top:1px solid var(--line);margin-top:14px;padding:12px 14px}
/* El pie es texto de servicio en dos renglones, no otra barra de acciones: la
   consola hereda el mismo aspecto que el resto del sitio. */
body[data-shell="app"] .social{display:flex;flex-wrap:wrap;gap:12px;justify-content:flex-end;
 margin:0 0 0 auto}
body[data-shell="app"] .social a{display:inline-flex;align-items:center;gap:6px;color:var(--dim);
 background:none;border:0;padding:0;font-size:12.5px;font-weight:600;
 text-decoration:underline;text-underline-offset:3px;
 text-decoration-color:rgba(230,193,105,.40)}
body[data-shell="app"] .social a:hover{border:0;color:var(--gold2);text-decoration-color:var(--gold2)}
body[data-shell="app"] .social a svg{display:none}
body[data-shell="app"] .slot{position:relative;background:var(--grad-dark);border:1px dashed var(--line2);
 border-radius:var(--r-sm);padding:15px 16px;display:grid;gap:6px}
body[data-shell="app"] .slot .slabel{position:absolute;top:-9px;left:14px;background:var(--page);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:10.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
body[data-shell="app"] .slot .stitle{display:flex;align-items:center;gap:8px;font-weight:800;font-size:14.5px;
 color:var(--primary2)}
body[data-shell="app"] .slot .stitle svg{width:16px;height:16px;color:var(--primary)}
body[data-shell="app"] .slot .stext{color:var(--dim);font-size:12.5px}
body[data-shell="app"] .slot .scta a{color:var(--primary);font-weight:700;font-size:12.5px}

/* M94: campana del appbar y su panel. El globo del contador solo existe cuando
   hay algo sin leer; un "0" permanente seria ruido, no informacion. */
body[data-shell="app"] .nbell{position:relative;display:inline-flex;align-items:center;
 justify-content:center;width:38px;height:38px;padding:0;border-radius:12px;
 background:rgba(255,255,255,.06);border:1px solid var(--line2);color:var(--txt);
 cursor:pointer;flex:0 0 auto}
body[data-shell="app"] .nbell:hover{background:rgba(230,193,105,.14);border-color:var(--gold2);
 color:var(--gold2)}
body[data-shell="app"] .nbell svg{width:19px;height:19px}
body[data-shell="app"] .nbell .nbadge{position:absolute;top:-5px;right:-5px;min-width:18px;
 height:18px;padding:0 5px;border-radius:999px;background:linear-gradient(180deg,#ff6b6b,#d93b3b);
 color:#fff;font-size:11px;font-weight:800;display:inline-flex;align-items:center;
 justify-content:center;box-shadow:0 0 0 2px var(--page)}
body[data-shell="app"] #ov-notif .card{max-width:460px;max-height:min(70vh,560px);overflow:auto;
 text-align:left}
body[data-shell="app"] #ov-notif h3{font-size:18px;font-weight:800;color:var(--txt)}
body[data-shell="app"] .nrow{display:flex;align-items:flex-start;gap:11px;padding:11px 10px;
 border-radius:12px;text-decoration:none;color:var(--txt);border:1px solid transparent}
body[data-shell="app"] .nrow:hover{background:rgba(255,255,255,.05);border-color:var(--line2)}
body[data-shell="app"] .nrow .nico{display:inline-flex;align-items:center;justify-content:center;
 width:32px;height:32px;flex:0 0 auto;border-radius:10px;background:rgba(230,193,105,.12);
 color:var(--gold2)}
body[data-shell="app"] .nrow .nico svg{width:16px;height:16px}
body[data-shell="app"] .nrow .ntx{font-size:13.5px;line-height:1.45;color:var(--dim)}
body[data-shell="app"] .nrow .ntx b{color:var(--txt);font-weight:750}

/* --- Tarjeta de identidad de Perfiles (Dark & Gold) ------------------------ */
body[data-shell="app"] .pfid-card{gap:0}
body[data-shell="app"] .pfid-top{display:flex;align-items:center;gap:13px}
body[data-shell="app"] .pfid-av{flex:0 0 auto;width:72px;height:72px;border-radius:50%;
 display:grid;place-items:center;overflow:hidden;
 background:radial-gradient(circle at 50% 30%,rgba(230,193,105,.28),rgba(230,193,105,.06));
 border:1px solid rgba(230,193,105,.5);
 box-shadow:0 0 0 4px rgba(230,193,105,.1),0 0 22px -6px rgba(230,193,105,.6)}
body[data-shell="app"] .pfid-av .avsvg{display:block;border-radius:50%}
body[data-shell="app"] .pfid-av svg{width:32px;height:32px;color:var(--gold2)}
body[data-shell="app"] .pfid-av .pfav-ini{font-size:28px;font-weight:800;color:var(--gold2)}
body[data-shell="app"] .pfid-who{min-width:0}
body[data-shell="app"] .pfid-name{font-size:18px;font-weight:800;color:var(--txt);
 display:flex;align-items:center;gap:6px;margin:0}
body[data-shell="app"] .pfid-sub{margin:3px 0 0;font-size:12.5px;color:var(--dim)}
body[data-shell="app"] .pfid-stats{display:grid;grid-template-columns:repeat(2,1fr);
 gap:10px;margin-top:14px}
body[data-shell="app"] .pfid-ref{margin-top:14px;padding-top:13px;
 border-top:1px solid var(--line)}
body[data-shell="app"] .pfid-ref-k{display:block;font-size:11px;text-transform:uppercase;
 letter-spacing:.09em;color:var(--dim2);margin-bottom:2px}
body[data-shell="app"] .pfid-ref .refcode{margin:8px 0 6px}
body[data-shell="app"] .pfid-ref .refcode code{font-size:18px}
body[data-shell="app"] .pfid-ref-note{margin:0;font-size:12.5px;line-height:1.5;color:var(--dim)}
body[data-shell="app"] .pfacts{display:grid;grid-template-columns:1fr;gap:9px;margin-top:12px}
body[data-shell="app"] .pfacts .abtn{width:100%;justify-content:flex-start;gap:10px}
body[data-shell="app"] .pfacts .abtn svg{width:18px;height:18px}
body[data-shell="app"] .pf-likes{color:var(--gold2);font-weight:800}
/* Filas compactas de "Ultimos registros": delgadas, no tarjetas gigantes. */
body[data-shell="app"] .pfrow{display:flex;align-items:center;gap:11px;padding:10px 2px;
 border-bottom:1px solid var(--line)}
body[data-shell="app"] .pfrow:last-of-type{border-bottom:0}
body[data-shell="app"] .pfrow-ic{flex:0 0 30px;width:30px;height:30px;border-radius:9px;
 display:inline-flex;align-items:center;justify-content:center;
 background:rgba(230,193,105,.1);color:var(--gold2)}
body[data-shell="app"] .pfrow-ic svg{width:15px;height:15px}
body[data-shell="app"] .pfrow-tx{min-width:0;flex:1;display:flex;flex-direction:column}
body[data-shell="app"] .pfrow-n{font-size:13.5px;font-weight:700;color:var(--txt)}
body[data-shell="app"] .pfrow-b{font-size:12.5px;color:var(--dim2);overflow:hidden;
 text-overflow:ellipsis;white-space:nowrap}
/* --- Misiones: pestanas Dark & Gold ------------------------------------- */
body[data-shell="app"] .mstabs{display:flex;gap:6px;margin-top:12px;padding:4px;
 background:rgba(0,0,0,.32);border:1px solid var(--line);border-radius:13px}
body[data-shell="app"] .mstabs button{flex:1;min-width:0;padding:8px 4px;border:0;
 border-radius:10px;background:none;color:var(--dim);font-size:12.5px;font-weight:700;
 cursor:pointer;transition:color .15s,background .15s;white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis}
body[data-shell="app"] .mstabs button[aria-selected="true"]{color:#1a1408;
 background:linear-gradient(180deg,var(--gold2),var(--primary));
 box-shadow:0 4px 14px -6px rgba(230,193,105,.7)}
body[data-shell="app"] .mshead{display:flex;align-items:center;justify-content:space-between;
 gap:10px;margin:12px 0 2px}
body[data-shell="app"] .mscount{font-size:12.5px;color:var(--dim)}
body[data-shell="app"] .mscount b{color:var(--gold2)}
body[data-shell="app"] .msreset{font-size:11px;color:var(--dim2);font-variant-numeric:tabular-nums}
body[data-shell="app"] .mspanel{display:none}
body[data-shell="app"] .mspanel.active{display:block}
body[data-shell="app"] .msitem{display:flex;gap:11px;align-items:center;padding:11px 0;
 border-bottom:1px solid var(--line)}
body[data-shell="app"] .msitem:last-of-type{border-bottom:0}
body[data-shell="app"] .msitem-ic{flex:0 0 34px;width:34px;height:34px;border-radius:10px;
 display:inline-flex;align-items:center;justify-content:center;
 background:rgba(230,193,105,.1);color:var(--gold2)}
body[data-shell="app"] .msitem-ic svg{width:17px;height:17px}
body[data-shell="app"] .msitem-tx{flex:1;min-width:0}
body[data-shell="app"] .msitem-n{font-size:13.5px;font-weight:700;color:var(--txt)}
body[data-shell="app"] .msitem-d{font-size:12.5px;color:var(--dim2);margin-top:1px}
body[data-shell="app"] .msbar{height:5px;margin-top:6px;border-radius:4px;overflow:hidden;
 background:rgba(255,255,255,.09)}
body[data-shell="app"] .msbar i{display:block;height:100%;border-radius:4px;
 background:linear-gradient(90deg,var(--primary),var(--gold2))}
body[data-shell="app"] .msitem-cr{flex:0 0 auto;font-size:12.5px;font-weight:800;color:var(--gold2);
 white-space:nowrap}
body[data-shell="app"] .msitem .abtn{padding:7px 11px;font-size:12.5px;min-height:0}
body[data-shell="app"] .msitem.done .msitem-ic{background:rgba(95,176,255,.14);color:#7cc0ff}
body[data-shell="app"] .msitem.done .msitem-cr{color:var(--dim2)}
body[data-shell="app"] .msbadge{display:inline-block;margin-left:6px;padding:1px 7px;
 border-radius:20px;font-size:11px;font-weight:800;color:#1a1408;
 background:linear-gradient(180deg,var(--gold2),var(--primary))}
"""

_M110_CSS = r"""
/* --- M110: Comunidad social y Perfiles tipo pagina de perfil ------------- */

/* Cinta de registro: en movil deja de ser un marquesina que corta palabras.
   Se muestra una sola copia, envuelta y centrada; en escritorio sigue igual. */
@media(max-width:560px){
 body[data-shell="app"] .regbar{overflow:visible;max-width:calc(100% - 24px)}
 body[data-shell="app"] .regbar .track{display:block;white-space:normal;
  animation:none;padding:0}
 body[data-shell="app"] .regbar .it{display:block;padding:10px 12px;text-align:center;
  line-height:1.55;font-size:12px}
 body[data-shell="app"] .regbar .it + .it{display:none}

 /* La cabecera de la consola lleva marca, buscador, estado, moneda, avatar y
    campana. En movil el estado se queda en su punto de color: el texto no
    cabe y antes se derramaba sobre la marca. La moneda flotante tambien se
    retira en movil porque tapaba el muro y las misiones; el saldo sigue en la
    capsula de la cabecera. */
 body[data-shell="app"] .appbar .live{width:26px;height:26px;padding:5px;
  font-size:0;overflow:hidden;white-space:nowrap;justify-content:center;gap:0}
 body[data-shell="app"] .appbar .live .dot{width:7px;height:7px}
 body[data-shell="app"] .coinfab{display:none}

 /* Misiones: en una columna, el texto recupera el ancho y la accion baja a su
    propia fila. Antes el boton "Cobrar" estrangulaba la descripcion. */
 body[data-shell="app"] .msitem{display:grid;grid-template-columns:34px minmax(0,1fr);
  gap:8px 11px;align-items:start}
 body[data-shell="app"] .msitem-tx{grid-column:2}
 body[data-shell="app"] .msitem .abtn{grid-column:1/-1;width:100%;justify-content:center}
 body[data-shell="app"] .msitem-cr{grid-column:2;justify-self:end}

 /* "Mensuales / Logros" tampoco cabe en una linea: se envuelve, no se corta. */
 body[data-shell="app"] .mstabs button{white-space:normal;overflow:visible;
  text-overflow:clip;line-height:1.15;min-height:40px}
}
@media(max-width:480px){
 body[data-shell="app"] .bmark{margin-right:auto}
 body[data-shell="app"] .mstabs button{font-size:11.5px;padding:6px 3px}
}
@media(max-width:380px){
 body[data-shell="app"] .appbar .live{display:none}
}
@media(max-width:360px){
 body[data-shell="app"] .appbar .hsearch-mini{display:none}
}

/* Tarjetas del muro: texto, imagen o clip y autor, sin romper el ancho. */
body[data-shell="app"] .feedcard{border:1px solid var(--line);border-radius:var(--r-lg);
 padding:12px;margin:0 0 10px;background:
  linear-gradient(180deg,rgba(24,25,31,.72),rgba(10,12,16,.88));
 box-shadow:var(--sh-2,0 30px 70px -34px rgba(0,0,0,.98))}
body[data-shell="app"] .feedcard .fhead{display:flex;align-items:center;gap:10px}
body[data-shell="app"] .feedcard .fav{flex:0 0 38px;width:38px;height:38px;
 border-radius:50%;display:grid;place-items:center;color:#231703;
 background:linear-gradient(140deg,#ffe9b8,#e6c169 60%,#c9a34d)}
body[data-shell="app"] .feedcard .fav svg{width:19px;height:19px}
body[data-shell="app"] .feedcard .fwho{min-width:0;display:flex;flex-direction:column;gap:2px}
body[data-shell="app"] .feedcard .fn{font-weight:800;font-size:13.5px;color:var(--txt);
 display:flex;align-items:center;gap:5px;flex-wrap:wrap}
body[data-shell="app"] .feedcard .fwhen{font-size:11.5px;color:var(--dim2)}
body[data-shell="app"] .feedcard .fbody{margin:9px 0 0;font-size:13.5px;line-height:1.5;
 color:var(--txt);overflow-wrap:anywhere}
body[data-shell="app"] .feedcard .gx-media{margin:10px 0 0;border-radius:14px;
 overflow:hidden;border:1px solid var(--line)}
body[data-shell="app"] .feedcard .gx-media img,
body[data-shell="app"] .feedcard .gx-media video{display:block;width:100%;
 max-height:360px;object-fit:cover}
body[data-shell="app"] .feedcard .fmeta{display:flex;gap:12px;margin-top:8px;
 font-size:12px;color:var(--dim2)}
body[data-shell="app"] .feedcard.off{border-color:rgba(230,193,105,.34)}
body[data-shell="app"] .feedcard.off .fn{color:var(--gold2)}

/* Perfil: portada, avatar solapado, estadisticas y pestanas Muro/Informacion. */
.pf-page{padding:0;overflow:hidden}
.pf-cover{position:relative;height:150px;
 border-radius:var(--r-lg) var(--r-lg) 0 0;overflow:hidden;background:
  radial-gradient(120% 160% at 15% 0%,rgba(230,193,105,.30),transparent 60%),
  radial-gradient(100% 140% at 90% 10%,rgba(168,120,232,.25),transparent 60%),
  linear-gradient(140deg,#1a1408,#0a0b0e 60%,#120d18)}
.pf-cover::after{content:"";position:absolute;inset:0;
 background:linear-gradient(180deg,transparent 42%,rgba(8,10,14,.86))}
.pf-cover .emblem{position:absolute;right:16px;top:14px;
 width:64px;height:64px;opacity:.5}
.pf-cover-tag{position:absolute;right:16px;bottom:14px;z-index:1;
 padding:4px 10px;border-radius:999px;border:1px solid rgba(230,193,105,.35);
 background:rgba(10,11,14,.58);color:var(--goldw);font-size:10.5px;
 font-weight:800;letter-spacing:.14em;text-transform:uppercase;
 -webkit-backdrop-filter:blur(4px);backdrop-filter:blur(4px)}
.pf-actions{display:flex;gap:8px;flex-wrap:wrap;padding:14px 14px 18px}
.pf-actions form{margin:0}
body.profile-standalone .pf-actions{padding:16px 20px 20px}
.pf-head{position:relative;display:flex;align-items:flex-end;
 gap:12px;padding:0 14px;margin-top:-40px;z-index:1}
.pf-avatar{width:88px;height:88px;flex:0 0 auto;border-radius:50%;
 border:3px solid var(--gold2);background:radial-gradient(circle at 50% 30%,#241d10,#0b0d12);
 box-shadow:0 0 0 4px rgba(8,10,14,.9),0 10px 24px -12px #000;overflow:hidden;
 display:grid;place-items:center}
.pf-avatar svg{width:100%;height:100%}
.pf-id{min-width:0;padding-bottom:8px}
.pf-name{font-size:20px;font-weight:800;margin:0;color:var(--txt);
 display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.pf-handle{font-size:12px;color:var(--dim2);margin:2px 0 0}
.pf-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));
 gap:8px;padding:12px 14px 0}
.pf-stat{padding:9px 10px;border:1px solid var(--line);
 border-radius:12px;background:rgba(255,255,255,.025);min-width:0}
.pf-stat b{display:block;font-size:16px;color:var(--gold2);
 font-variant-numeric:tabular-nums}
.pf-stat span{display:block;font-size:10.5px;color:var(--dim2);
 margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pf-tabs{display:flex;gap:6px;padding:12px 14px 0;
 border-bottom:1px solid var(--line)}
.pf-tabs button{border:0;cursor:pointer;background:transparent;
 color:var(--dim2);font:inherit;font-size:12.5px;font-weight:800;padding:8px 12px;
 border-radius:10px 10px 0 0;white-space:nowrap}
.pf-tabs button.on{color:#231703;
 background:linear-gradient(180deg,#FFE9A8,#E6C169 52%,#C9A34D)}
.pf-panel{padding:12px 14px 14px}
.pf-panel[hidden]{display:none}
.pf-empty{padding:14px;border:1px dashed var(--line2);
 border-radius:12px;color:var(--dim2);font-size:13px;line-height:1.5}
.pf-empty .abtn{margin-top:10px}
@media(max-width:480px){
 .pf-cover{height:120px}
 .pf-avatar{width:74px;height:74px}
 .pf-name{font-size:18px}
 .pf-stats{grid-template-columns:repeat(2,minmax(0,1fr))}
 .pf-tabs button{font-size:12px;padding:8px 10px}
 body[data-shell="app"] .feedcard .gx-media img,
 body[data-shell="app"] .feedcard .gx-media video{max-height:300px}
}

/* /perfiles es una página completa, no la columna estrecha de la consola. */
body.profile-standalone .wrap-app{width:100%;max-width:780px;margin:0 auto;padding:16px 16px 0}
body.profile-standalone .pf-page{border-radius:22px}
body.profile-standalone .pf-cover{height:230px}
body.profile-standalone .pf-cover .covsvg{width:100%;height:100%}
body.profile-standalone .pf-head{margin-top:-58px;padding:0 20px;gap:16px}
body.profile-standalone .pf-avatar{width:112px;height:112px}
body.profile-standalone .pf-id{padding-bottom:12px}
body.profile-standalone .pf-name{font-size:26px}
body.profile-standalone .pf-handle{font-size:13px}
body.profile-standalone .pf-stats{padding:14px 20px 0;gap:10px}
body.profile-standalone .pf-stat{padding:11px 12px}
body.profile-standalone .pf-stat b{font-size:18px}
body.profile-standalone .pf-stat span{font-size:11px}
body.profile-standalone .pf-page>.pftabs{padding:0 20px 0}
body.profile-standalone .pf-page>.pfpanes{padding:0 20px 20px}
@media(max-width:560px){
 body.profile-standalone .wrap-app{padding:10px 10px 0}
 body.profile-standalone .pf-cover{height:160px}
 body.profile-standalone .pf-head{margin-top:-44px;padding:0 14px;gap:12px}
 body.profile-standalone .pf-avatar{width:88px;height:88px}
 body.profile-standalone .pf-name{font-size:20px}
 body.profile-standalone .pf-stats{grid-template-columns:repeat(2,minmax(0,1fr));
  padding:12px 14px 0}
 body.profile-standalone .pf-page>.pftabs{padding:0 14px}
 body.profile-standalone .pf-page>.pfpanes{padding:0 14px 14px}
}
"""

CONSOLE_CSS = CONSOLE_CSS + _M110_CSS

__all__ = ["CONSOLE_CSS"]
