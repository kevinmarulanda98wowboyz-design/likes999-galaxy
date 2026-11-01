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
body[data-shell="app"] .tabbar button{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;
 padding:5px 2px 4px;background:none;border:0;color:var(--dim2);font-size:9.5px;
 font-weight:600;cursor:pointer;min-height:var(--tabh);transition:color .15s}
body[data-shell="app"] .tabbar button svg{width:19px;height:19px}
body[data-shell="app"] .tabbar button[aria-current="true"]{color:var(--primary)}
body[data-shell="app"] .tabbar button[aria-current="true"] svg{filter:drop-shadow(0 0 6px rgba(230,193,105,.6))}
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
body[data-shell="app"] .feedrow .fb{font-size:13px;color:var(--dim2);
 line-height:1.45;word-wrap:break-word}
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

body[data-shell="app"] .hero{position:relative;overflow:hidden;border-radius:var(--r-lg);
 border:1px solid rgba(230,193,105,.55);background:var(--card);
 aspect-ratio:477/399;box-shadow:var(--sh-2),var(--sh-in)}
body[data-shell="app"] .hero img{width:100%;height:100%;object-fit:cover;border-radius:inherit}
body[data-shell="app"] .hero .veil{position:absolute;inset:0;
 background:linear-gradient(180deg,rgba(5,8,11,.10) 0%,rgba(5,8,11,.42) 45%,rgba(4,6,9,.88) 78%,rgba(3,5,8,.97) 100%)}
body[data-shell="app"] .hero .tag-ff{position:absolute;left:16px;top:14px;font-family:var(--fcond);
 font-size:19px;font-weight:800;font-style:italic;
 text-shadow:0 2px 10px rgba(0,0,0,.9),0 0 16px rgba(0,0,0,.7)}
body[data-shell="app"] .hero .tag-ff span{color:var(--primary)}
body[data-shell="app"] .hero .booyah{position:absolute;right:14px;top:36px;transform:rotate(-16deg);
 font-family:var(--fcond);font-size:25px;font-weight:800;font-style:italic;
 color:var(--primary2);-webkit-text-stroke:.6px rgba(0,0,0,.75);
 text-shadow:0 2px 10px rgba(0,0,0,.9),0 0 18px rgba(230,193,105,.55)}
body[data-shell="app"] .hero .copy{position:absolute;left:18px;bottom:16px;right:18px;max-width:none;
 display:flex;flex-direction:column;align-items:flex-start;text-shadow:0 2px 12px rgba(0,0,0,.85),0 1px 3px rgba(0,0,0,.9)}
/* La cinta de bienvenida y el sello FREE FIRE son ambos absolutos: el sello
   arriba a la izquierda y la copia abajo. Si la copia crece demasiado en un
   movil estrecho, su borde superior alcanza el sello y los dos textos se
   montan. El sello se acota y la copia se dimensiona para dejarle hueco. */
body[data-shell="app"] .hero .tag-ff{max-width:calc(100% - 32px);overflow:hidden;
 text-overflow:ellipsis;white-space:nowrap}
body[data-shell="app"] .hero .kick{font-family:var(--fbody);font-size:11.5px;font-weight:800;
 letter-spacing:.16em;text-transform:uppercase;color:var(--accent);
 text-shadow:0 2px 10px rgba(0,0,0,.95),0 1px 2px rgba(0,0,0,.9)}
body[data-shell="app"] .hero h1{font-family:var(--fcond);font-size:34px;font-weight:800;font-style:italic;
 line-height:.84;letter-spacing:-.01em}
body[data-shell="app"] .hero h1 span{color:var(--primary);text-shadow:0 2px 14px rgba(0,0,0,.9),0 0 22px rgba(230,193,105,.35)}
body[data-shell="app"] .hero .sub{font-family:var(--fcond);font-size:18px;font-weight:800;
 letter-spacing:.3em;color:var(--primary);margin:6px 0 0;text-align:left;
 text-shadow:0 2px 12px rgba(0,0,0,.9),0 0 20px rgba(230,193,105,.3)}
body[data-shell="app"] .hero .txt{margin-top:8px;font-size:12.5px;line-height:1.35;max-width:26ch;
 color:#EDE7DA}
body[data-shell="app"] .hero .pill{margin-top:9px;display:inline-flex;align-items:center;gap:7px;
 border:1px solid rgba(230,193,105,.6);border-radius:999px;padding:4px 12px;
 font-size:11.5px;font-weight:700;color:var(--primary2);white-space:nowrap;
 background:rgba(5,8,11,.72);backdrop-filter:blur(6px);text-shadow:none}
/* En un movil estrecho la copia ocupa casi todo el alto del lienzo y su borde
   superior alcanzaba el sello FREE FIRE. Con una altura minima el bloque de
   texto cabe entero sin invadir la esquina. */
@media(max-width:430px){
 body[data-shell="app"] .hero{aspect-ratio:auto;height:308px}
}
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
body[data-shell="app"] .abouttx h2{font-size:19px;font-weight:800;line-height:1.2}
body[data-shell="app"] .abouttx>p{margin:0;color:var(--dim);font-size:12.8px;line-height:1.55}
body[data-shell="app"] .abouttx>p b{color:var(--ink)}
body[data-shell="app"] .aboutgrid{display:grid;grid-template-columns:1fr;gap:9px;margin-top:2px}
body[data-shell="app"] .aboutgrid article{border:1px solid var(--line);border-radius:13px;
 padding:10px 12px;background:rgba(255,255,255,.02)}
body[data-shell="app"] .aboutgrid h3{display:flex;align-items:center;gap:8px;font-size:13px;
 font-weight:700;margin:0 0 5px}
body[data-shell="app"] .aboutgrid h3 svg{width:16px;height:16px;color:var(--primary);flex:0 0 auto}
body[data-shell="app"] .aboutgrid p{margin:0;color:var(--dim2);font-size:12px;line-height:1.5}
body[data-shell="app"] .aboutacts{display:flex;flex-wrap:wrap;gap:9px;margin-top:4px}
@media(min-width:520px){body[data-shell="app"] .aboutgrid{grid-template-columns:1fr 1fr}}
body[data-shell="app"] .saldo{position:relative;overflow:hidden;display:flex;align-items:center;
 justify-content:space-between;gap:12px;border-radius:16px;padding:14px;
 border:1px solid var(--primary);background:var(--grad-warm);box-shadow:var(--glow)}
body[data-shell="app"] .saldo .wedge{position:absolute;left:-18px;top:0;height:100%;width:88px;
 transform:skewX(-12deg);background:rgba(230,193,105,.10)}
body[data-shell="app"] .saldo .l{position:relative;display:flex;align-items:center;gap:12px;min-width:0}
body[data-shell="app"] .saldo .ic{width:52px;height:52px;border-radius:50%;display:grid;place-items:center;
 border:1px solid rgba(230,193,105,.6);background:rgba(230,193,105,.12);flex:0 0 auto}
body[data-shell="app"] .saldo .ic svg{width:28px;height:28px;color:var(--primary)}
body[data-shell="app"] .saldo .k{font-size:12.5px;color:var(--dim)}
body[data-shell="app"] .saldo .v{font-family:var(--fcond);font-size:26px;font-weight:800;line-height:1}
body[data-shell="app"] .saldo .v span{color:var(--primary)}
body[data-shell="app"] .saldo .getcoins{position:relative;display:inline-flex;align-items:center;
 gap:7px;flex:0 0 auto;border-radius:14px;padding:10px 16px;font-size:13px;
 font-weight:800;background:var(--grad-button);color:#231703;cursor:pointer;
 border:1px solid rgba(255,241,177,.55);box-shadow:0 0 14px rgba(230,193,105,.36);
 white-space:nowrap;text-decoration:none}
body[data-shell="app"] .saldo .getcoins:hover{filter:brightness(1.06);text-decoration:none}
body[data-shell="app"] .saldo .getcoins svg{width:16px;height:16px}
body[data-shell="app"] .saldo button{position:relative;width:auto;border-radius:14px;padding:10px 18px;font-size:13px;
 font-weight:800;background:var(--grad-button);color:#231703;cursor:pointer;
 border:1px solid rgba(255,241,177,.55);box-shadow:0 0 14px rgba(230,193,105,.36);
 white-space:nowrap;flex:0 0 auto}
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
body[data-shell="app"] .stats3 .k{font-size:10.5px;color:var(--dim);white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis}
body[data-shell="app"] .stats3 .v{font-size:15px;font-weight:800;line-height:1.1;overflow-wrap:anywhere}
body[data-shell="app"] .comm{position:relative;display:flex;align-items:center;justify-content:space-between;
 gap:10px;overflow:hidden;border-radius:16px;padding:12px 14px;
 border:1px solid rgba(230,193,105,.45);background:var(--nav)}
body[data-shell="app"] .comm .wedge{position:absolute;left:0;top:0;height:100%;width:86px;
 background:rgba(230,193,105,.10)}
body[data-shell="app"] .comm .l{position:relative;display:flex;align-items:center;gap:11px;min-width:0}
body[data-shell="app"] .comm .ic{width:42px;height:42px;border-radius:50%;display:grid;place-items:center;
 background:var(--primary);color:#231703;flex:0 0 auto}
body[data-shell="app"] .comm .ic svg{width:22px;height:22px}
body[data-shell="app"] .comm .t{font-size:13.5px;font-weight:700}
body[data-shell="app"] .comm .s{font-size:11px;color:var(--dim)}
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
 border-bottom:1px solid var(--line);font-size:13px}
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
 background:rgba(230,193,105,.045);color:var(--dim);font-size:11.5px}
body[data-shell="app"] .adslot .tag{flex:0 0 auto;font-size:9.5px;font-weight:800;letter-spacing:.1em;
 text-transform:uppercase;color:#231703;background:var(--grad-button);
 padding:4px 9px;border-radius:7px}
body[data-shell="app"] .adslot .txt{line-height:1.4}
body[data-shell="app"] .gate{display:inline-block;font-size:9.5px;font-weight:800;letter-spacing:.1em;
 text-transform:uppercase;color:#231703;background:var(--grad-button);
 padding:4px 9px;border-radius:7px}
body[data-shell="app"] .note{border-left:3px solid var(--primary);background:rgba(230,193,105,.08);
 padding:11px 14px;border-radius:10px;font-size:13px}
body[data-shell="app"] .note.ok{border-left-color:var(--ok);background:rgba(230,193,105,.09)}
body[data-shell="app"] .note.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
body[data-shell="app"] .note.warn{border-left-color:var(--warn);background:rgba(224,181,103,.10)}
body[data-shell="app"] .banner{border-radius:10px;padding:12px 14px;font-size:13px;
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
body[data-shell="app"] .eqcard .eqslot{font-size:9.5px;letter-spacing:.12em;
 text-transform:uppercase;color:var(--dim2)}
body[data-shell="app"] .eqcard .eqnm{font-size:12.5px;font-weight:700;color:var(--ink);
 line-height:1.25;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;
 overflow:hidden;overflow-wrap:anywhere}
body[data-shell="app"] .eqcard .eqrar{font-size:10.5px;color:var(--accent);
 overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
body[data-shell="app"] .tile{background:var(--nav-item);border:1px solid var(--line);border-radius:14px;
 padding:12px}
body[data-shell="app"] .tile .k{font-size:10px;text-transform:uppercase;letter-spacing:.09em;color:var(--dim2)}
body[data-shell="app"] .tile .v{font-size:19px;font-weight:800;margin-top:5px;color:var(--ink);
 overflow-wrap:anywhere}
body[data-shell="app"] .tile .v.gold{color:var(--primary)}
body[data-shell="app"] .kv{display:flex;justify-content:space-between;gap:10px;font-size:13px;padding:6px 0}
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
body[data-shell="app"] .gxcard .gxhead .gxt{font-size:15.5px;font-weight:800;letter-spacing:.2px}
body[data-shell="app"] .gxcard .gxhead .gxs{font-size:11.5px;color:var(--dim)}
body[data-shell="app"] .gxstats{display:grid;grid-template-columns:repeat(3,1fr);border-radius:var(--r-sm);
 border:1px solid var(--line);background:rgba(5,8,11,.45);overflow:hidden}
body[data-shell="app"] .gxstat{display:flex;flex-direction:column;align-items:center;gap:2px;padding:10px 4px;
 text-align:center;min-width:0}
body[data-shell="app"] .gxstat+.gxstat{border-left:1px solid var(--line)}
body[data-shell="app"] .gxstat .k{font-size:10.5px;color:var(--dim);text-transform:uppercase;letter-spacing:.5px}
body[data-shell="app"] .gxstat .v{font-size:16px;font-weight:800}
body[data-shell="app"] .gxstat .v.neon{color:var(--primary)}
body[data-shell="app"] .gxstat .v.gold{color:var(--accent)}
/* Accesos directos en una sola columna de filas finas: mas faciles de leer que
   una rejilla de cajas y con un solo acento dorado, sin cuatro colores. */
body[data-shell="app"] .gxgrid{display:flex;flex-direction:column;margin-top:12px;
 border:1px solid var(--line);border-radius:var(--r-sm);overflow:hidden;
 background:rgba(5,8,11,.35)}
body[data-shell="app"] .gxlink{display:flex;align-items:center;gap:11px;padding:12px;
 color:var(--ink);transition:background .18s,padding-left .18s}
body[data-shell="app"] .gxlink+.gxlink{border-top:1px solid var(--line)}
body[data-shell="app"] .gxlink:hover{text-decoration:none;background:rgba(230,193,105,.06)}
body[data-shell="app"] .gxlink .gxi{display:grid;place-items:center;width:34px;height:34px;
 border-radius:10px;flex:0 0 auto;background:rgba(230,193,105,.09);
 border:1px solid rgba(230,193,105,.28)}
body[data-shell="app"] .gxlink .gxi svg{width:18px;height:18px;stroke:var(--primary)}
body[data-shell="app"] .gxlink .gxtx{flex:1 1 auto;min-width:0}
body[data-shell="app"] .gxlink .gxlt{display:block;font-size:13.5px;font-weight:700}
body[data-shell="app"] .gxlink .gxls{display:block;font-size:11px;color:var(--dim2)}
body[data-shell="app"] .gxlink .gxgo{display:grid;place-items:center;flex:0 0 auto;
 opacity:.5;transition:opacity .18s,transform .18s}
body[data-shell="app"] .gxlink .gxgo svg{width:15px;height:15px;stroke:var(--primary)}
body[data-shell="app"] .gxlink:hover .gxgo{opacity:1;transform:translateX(2px)}
/* Ilustracion del flujo de solicitud (pantalla de likes). Es un SVG en linea,
   sin peticion: la CSP no necesita abrir ningun host. */
body[data-shell="app"] .illus{display:block;width:100%;height:auto;margin:12px 0 2px}
body[data-shell="app"] .plan{position:relative;overflow:hidden;border-radius:var(--r);padding:15px;
 border:1px solid var(--line);background:var(--grad-dark);
 box-shadow:0 3px 10px rgba(0,0,0,.55);display:flex;flex-direction:column}
body[data-shell="app"] .plan.rec{border:2px solid var(--primary);background:var(--grad-feat);
 box-shadow:var(--glow)}
body[data-shell="app"] .plan .crown{display:grid;place-items:center;width:44px;height:44px;margin:0 auto;
 border-radius:50%;border:1px solid rgba(230,193,105,.5);background:rgba(230,193,105,.10)}
body[data-shell="app"] .plan .crown svg{width:24px;height:24px;color:var(--primary)}
body[data-shell="app"] .plan .pn{font-size:18px;font-weight:800;text-align:center;margin-top:8px}
body[data-shell="app"] .plan .pd{font-size:12.5px;color:var(--dim);text-align:center;margin-top:2px}
body[data-shell="app"] .plan .pp{font-family:var(--fcond);font-size:26px;font-weight:800;text-align:center;
 margin-top:10px;white-space:nowrap}
body[data-shell="app"] .plan .pp span{color:var(--primary)}
body[data-shell="app"] .plan .pp small{font-size:10.5px;font-weight:600;color:var(--dim2)}
body[data-shell="app"] .plan ul{list-style:none;margin:12px 0 14px;padding:0}
body[data-shell="app"] .plan li{display:flex;gap:7px;align-items:flex-start;padding:4px 0;font-size:12.5px;
 color:#C9D2DA}
body[data-shell="app"] .plan li svg{width:15px;height:15px;color:var(--primary);margin-top:2px}
body[data-shell="app"] .plan .abtn{margin-top:auto}
body[data-shell="app"] .plan .ribbon{position:absolute;top:0;left:50%;transform:translateX(-50%);
 font-size:9.5px;font-weight:800;letter-spacing:.1em;color:#231703;
 background:var(--grad-button);padding:4px 14px;border-bottom-left-radius:10px;
 border-bottom-right-radius:10px;white-space:nowrap}
body[data-shell="app"] .planhead{position:relative;display:flex;align-items:stretch;min-height:210px;
 overflow:hidden;border-radius:16px;border:1px solid var(--line);
 background:var(--grad-dark)}
body[data-shell="app"] .planhead img,body[data-shell="app"] .planhead .ffchar{position:relative;z-index:1;flex:0 0 auto;align-self:stretch;
 height:auto;width:auto;max-width:46%;aspect-ratio:720/754;
 object-fit:contain;object-position:center right}
body[data-shell="app"] .planhead .ffchar{aspect-ratio:300/330;max-width:48%;
 filter:drop-shadow(0 8px 22px rgba(0,0,0,.6))}
body[data-shell="app"] .planhead .veil{position:absolute;inset:0;z-index:2;pointer-events:none;
 background:linear-gradient(90deg,rgba(5,8,11,0) 42%,rgba(5,8,11,.72) 100%)}
body[data-shell="app"] .planhead .in{position:relative;z-index:3;flex:1 1 auto;min-width:0;
 align-self:center;padding:18px 14px 16px}
body[data-shell="app"] .planhead .bar{width:8px;height:36px;transform:skewX(-34deg);background:var(--primary)}
body[data-shell="app"] .planhead h1{font-family:var(--fcond);font-size:40px;font-weight:800;font-style:italic;
 line-height:.82;letter-spacing:-.01em;margin-top:6px}
body[data-shell="app"] .planhead h2{font-family:var(--fcond);font-size:40px;font-weight:800;font-style:italic;
 line-height:.82;color:var(--primary);letter-spacing:-.01em}
body[data-shell="app"] .planhead p{margin-top:10px;font-size:13px;line-height:1.25}
body[data-shell="app"] .planhead .pill{margin-top:12px;display:inline-flex;align-items:center;gap:8px;
 border:1px solid var(--primary);border-radius:999px;background:rgba(5,8,11,.8);
 padding:8px 16px;font-size:13px;font-weight:700;color:var(--primary);
 box-shadow:var(--glow)}
body[data-shell="app"] .planhead .pill svg{width:17px;height:17px}
body[data-shell="app"] .planrow{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;align-items:stretch}
body[data-shell="app"] .planrow .plan{padding:11px 9px}
body[data-shell="app"] .planrow .pn{font-size:15px}
body[data-shell="app"] .planrow .pd{font-size:10.5px;line-height:1.2}
body[data-shell="app"] .planrow .pp{font-size:19px}
body[data-shell="app"] .planrow .pp small{display:block;font-size:9.5px;margin-left:0}
body[data-shell="app"] .planrow .crown{width:38px;height:38px}
body[data-shell="app"] .planrow .crown svg{width:21px;height:21px}
body[data-shell="app"] .planrow li{font-size:10.5px;padding:3px 0;line-height:1.2}
body[data-shell="app"] .planrow li svg{width:12px;height:12px}
body[data-shell="app"] .planrow .abtn{font-size:11px;padding:10px 6px;min-height:40px;border-radius:11px}
body[data-shell="app"] .planrow .ribbon{font-size:8.5px;padding:3px 9px}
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
body[data-shell="app"] .chips button{flex:0 0 auto;border-radius:999px;padding:9px 18px;font-size:12px;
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
body[data-shell="app"] .inv .lb{background:#080C10;padding:5px 4px;text-align:center;font-size:10px;
 line-height:1.3}
body[data-shell="app"] .inv .lb svg{width:11px;height:11px;color:var(--primary);vertical-align:-1px;
 margin-right:2px}
body[data-shell="app"] .inv .lb b{font-size:11.5px}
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
body[data-shell="app"] .pcard .nm{font-family:var(--fcond);font-size:23px;font-weight:700;
 display:flex;align-items:center;gap:7px;flex-wrap:wrap}
body[data-shell="app"] .pcard .nm svg{width:19px;height:19px;color:var(--primary)}
body[data-shell="app"] .pcard .uid{font-size:13px;color:var(--dim);display:flex;align-items:center;gap:7px;
 margin-top:4px;overflow-wrap:anywhere}
body[data-shell="app"] .pcard .quote{font-size:13px;line-height:1.3;margin-top:8px}
body[data-shell="app"] .pcard .region{display:flex;align-items:center;gap:9px;margin-top:9px;font-size:11.5px;
 color:var(--dim)}
body[data-shell="app"] .pcard .region .ic{width:28px;height:28px;border-radius:50%;display:grid;
 place-items:center;background:rgba(230,193,105,.12);flex:0 0 auto}
body[data-shell="app"] .pcard .region .ic svg{width:15px;height:15px;color:var(--primary)}
body[data-shell="app"] .pcard .region b{font-size:13px;color:var(--ink)}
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
body[data-shell="app"] .ranks b{font-size:19px;display:block;margin-top:2px;overflow-wrap:anywhere}
body[data-shell="app"] .ranks .hid{display:flex;align-items:center;justify-content:center;gap:5px;
 font-size:14px;color:var(--accent);font-weight:700}
body[data-shell="app"] .ranks .hid svg{width:14px;height:14px}
body[data-shell="app"] .ov{position:fixed;inset:0;z-index:100;display:none;place-items:center;padding:16px;
 background:rgba(3,5,8,.9);backdrop-filter:blur(6px)}
body[data-shell="app"] .ov.on{display:grid}
body[data-shell="app"] .ov .card{width:100%;max-width:430px;background:var(--grad-dark);
 border:1px solid var(--line2);border-radius:20px;padding:20px;
 box-shadow:0 30px 80px -40px #000;max-height:88vh;overflow-y:auto}
body[data-shell="app"] .ov .card h3{font-size:17px;font-weight:800;margin-bottom:6px}
body[data-shell="app"] .ov .card p{color:var(--dim);font-size:12.5px;line-height:1.55}
body[data-shell="app"] .adstage{aspect-ratio:16/9;margin:14px 0 12px;border-radius:14px;display:grid;
 place-items:center;gap:8px;text-align:center;color:var(--dim);font-size:11.5px;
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
body[data-shell="app"] .foot{border-top:1px solid var(--line);margin-top:14px;padding:12px 14px}
/* El pie es texto de servicio en dos renglones, no otra barra de acciones: la
   consola hereda el mismo aspecto que el resto del sitio. */
body[data-shell="app"] .social{display:flex;flex-wrap:wrap;gap:12px;justify-content:flex-end;
 margin:0 0 0 auto}
body[data-shell="app"] .social a{display:inline-flex;align-items:center;gap:6px;color:var(--dim);
 background:none;border:0;padding:0;font-size:12px;font-weight:600;
 text-decoration:underline;text-underline-offset:3px;
 text-decoration-color:rgba(230,193,105,.40)}
body[data-shell="app"] .social a:hover{border:0;color:var(--gold2);text-decoration-color:var(--gold2)}
body[data-shell="app"] .social a svg{display:none}
body[data-shell="app"] .slot{position:relative;background:var(--grad-dark);border:1px dashed var(--line2);
 border-radius:var(--r-sm);padding:15px 16px;display:grid;gap:6px}
body[data-shell="app"] .slot .slabel{position:absolute;top:-9px;left:14px;background:var(--page);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:9.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
body[data-shell="app"] .slot .stitle{display:flex;align-items:center;gap:8px;font-weight:800;font-size:14px;
 color:var(--primary2)}
body[data-shell="app"] .slot .stitle svg{width:16px;height:16px;color:var(--primary)}
body[data-shell="app"] .slot .stext{color:var(--dim);font-size:12.5px}
body[data-shell="app"] .slot .scta a{color:var(--primary);font-weight:700;font-size:12.5px}

/* M94: campana del appbar y su panel. El globo del contador solo existe cuando
   hay algo sin leer; un "0" permanente seria ruido, no informacion. */
body[data-shell="app"] .nbell{position:relative;display:inline-flex;align-items:center;
 justify-content:center;width:38px;height:38px;padding:0;border-radius:12px;
 background:rgba(255,255,255,.06);border:1px solid var(--line2);color:var(--text);
 cursor:pointer;flex:0 0 auto}
body[data-shell="app"] .nbell:hover{background:rgba(230,193,105,.14);border-color:var(--gold2);
 color:var(--gold2)}
body[data-shell="app"] .nbell svg{width:19px;height:19px}
body[data-shell="app"] .nbell .nbadge{position:absolute;top:-5px;right:-5px;min-width:18px;
 height:18px;padding:0 5px;border-radius:999px;background:linear-gradient(180deg,#ff6b6b,#d93b3b);
 color:#fff;font-size:10.5px;font-weight:800;display:inline-flex;align-items:center;
 justify-content:center;box-shadow:0 0 0 2px var(--page)}
body[data-shell="app"] #ov-notif .card{max-width:460px;max-height:min(70vh,560px);overflow:auto;
 text-align:left}
body[data-shell="app"] #ov-notif h3{font-size:17px;font-weight:800;color:var(--text)}
body[data-shell="app"] .nrow{display:flex;align-items:flex-start;gap:11px;padding:11px 10px;
 border-radius:12px;text-decoration:none;color:var(--text);border:1px solid transparent}
body[data-shell="app"] .nrow:hover{background:rgba(255,255,255,.05);border-color:var(--line2)}
body[data-shell="app"] .nrow .nico{display:inline-flex;align-items:center;justify-content:center;
 width:32px;height:32px;flex:0 0 auto;border-radius:10px;background:rgba(230,193,105,.12);
 color:var(--gold2)}
body[data-shell="app"] .nrow .nico svg{width:16px;height:16px}
body[data-shell="app"] .nrow .ntx{font-size:13px;line-height:1.45;color:var(--dim)}
body[data-shell="app"] .nrow .ntx b{color:var(--text);font-weight:750}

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
body[data-shell="app"] .pfid-name{font-size:18px;font-weight:800;color:var(--text);
 display:flex;align-items:center;gap:6px;margin:0}
body[data-shell="app"] .pfid-sub{margin:3px 0 0;font-size:12.5px;color:var(--dim)}
body[data-shell="app"] .pfid-stats{display:grid;grid-template-columns:repeat(2,1fr);
 gap:10px;margin-top:14px}
body[data-shell="app"] .pfid-ref{margin-top:14px;padding-top:13px;
 border-top:1px solid var(--line)}
body[data-shell="app"] .pfid-ref-k{display:block;font-size:10px;text-transform:uppercase;
 letter-spacing:.09em;color:var(--dim2);margin-bottom:2px}
body[data-shell="app"] .pfid-ref .refcode{margin:8px 0 6px}
body[data-shell="app"] .pfid-ref .refcode code{font-size:17px}
body[data-shell="app"] .pfid-ref-note{margin:0;font-size:12px;line-height:1.5;color:var(--dim)}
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
body[data-shell="app"] .pfrow-n{font-size:13px;font-weight:700;color:var(--text)}
body[data-shell="app"] .pfrow-b{font-size:12px;color:var(--dim2);overflow:hidden;
 text-overflow:ellipsis;white-space:nowrap}
/* --- Misiones: pestanas Dark & Gold ------------------------------------- */
body[data-shell="app"] .mstabs{display:flex;gap:6px;margin-top:12px;padding:4px;
 background:rgba(0,0,0,.32);border:1px solid var(--line);border-radius:13px}
body[data-shell="app"] .mstabs button{flex:1;min-width:0;padding:8px 4px;border:0;
 border-radius:10px;background:none;color:var(--dim);font-size:11.5px;font-weight:700;
 cursor:pointer;transition:color .15s,background .15s;white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis}
body[data-shell="app"] .mstabs button[aria-selected="true"]{color:#1a1408;
 background:linear-gradient(180deg,var(--gold2),var(--primary));
 box-shadow:0 4px 14px -6px rgba(230,193,105,.7)}
body[data-shell="app"] .mshead{display:flex;align-items:center;justify-content:space-between;
 gap:10px;margin:12px 0 2px}
body[data-shell="app"] .mscount{font-size:12px;color:var(--dim)}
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
body[data-shell="app"] .msitem-n{font-size:13px;font-weight:700;color:var(--text)}
body[data-shell="app"] .msitem-d{font-size:11.5px;color:var(--dim2);margin-top:1px}
body[data-shell="app"] .msbar{height:5px;margin-top:6px;border-radius:4px;overflow:hidden;
 background:rgba(255,255,255,.09)}
body[data-shell="app"] .msbar i{display:block;height:100%;border-radius:4px;
 background:linear-gradient(90deg,var(--primary),var(--gold2))}
body[data-shell="app"] .msitem-cr{flex:0 0 auto;font-size:12px;font-weight:800;color:var(--gold2);
 white-space:nowrap}
body[data-shell="app"] .msitem .abtn{padding:7px 11px;font-size:11.5px;min-height:0}
body[data-shell="app"] .msitem.done .msitem-ic{background:rgba(95,176,255,.14);color:#7cc0ff}
body[data-shell="app"] .msitem.done .msitem-cr{color:var(--dim2)}
body[data-shell="app"] .msbadge{display:inline-block;margin-left:6px;padding:1px 7px;
 border-radius:20px;font-size:10px;font-weight:800;color:#1a1408;
 background:linear-gradient(180deg,var(--gold2),var(--primary))}
"""

__all__ = ["CONSOLE_CSS"]
