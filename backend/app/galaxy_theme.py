"""LIKES999 GALAXY — tema visual de la consola movil.

Una sola hoja de estilo para ``/galaxy``. Antes la consola cargaba
``chrome.PREMIUM_STYLE`` *y* ``chrome.APP_STYLE`` en la misma pagina: las dos
definian ``:root`` y compartian una quincena de selectores, asi que la paleta
azul antigua pisaba a la nueva. Ese era el choque visual.

La paleta y la composicion salen del boceto aprobado ("Likes 999 Galaxy"):
negro calido de fondo, acento ambar, tipografia condensada, bordes neon suaves
y gradientes calidos en los paneles destacados.

Solo CSS: no anade fuentes, scripts ni peticiones. Las imagenes son locales
(``/static/design/*.webp``), asi que la CSP sigue en ``default-src 'none'`` para
cualquier host remoto.
"""

from __future__ import annotations

from .html import esc

CONSOLE_CSS = r"""
:root{
 --bg:#050508;--page:#0A0B0D;--header:#080A0C;--nav:#0B0E11;--nav-item:#12161A;
 --card:#0F1215;--card2:#151A1E;--warm:#17110C;--warm2:#302012;
 --line:rgba(255,255,255,.14);--line2:rgba(255,255,255,.24);
 --primary:#FF9900;--primary2:#FFB326;--primary3:#FFD65C;--accent:#FFD84D;
 --ink:#F5F7F9;--dim:#A7B0B8;--dim2:#78828C;
 --ok:#5CC98E;--warn:#E0B567;--bad:#E07A8B;--info:#7AA9E8;
 /* Sello de marca compartido con el resto de superficies (M81): el wordmark
    "LIKES 999 GALAXY" usa este dorado canonico en toda la web, mientras que los
    acentos interactivos de esta consola van en la rampa ambar. Asi la identidad
    es una sola y la consola puede tener su propio caracter sin romperla. */
 --goldw:#e6c169;
 --r:18px;--r-sm:12px;--tabh:64px;
 --grad-button:linear-gradient(180deg,#FFD65C 0%,#FFB326 45%,#FF890B 100%);
 --grad-warm:linear-gradient(135deg,#302012 0%,#0A0B0C 45%,#17110C 100%);
 --grad-dark:linear-gradient(180deg,#171A1D 0%,#090D10 48%,#070A0D 100%);
 --grad-sel:linear-gradient(180deg,#FFD35A 0%,#FFB11F 52%,#FF8800 100%);
 --grad-feat:linear-gradient(145deg,#23190F 0%,#0B0B0A 48%,#29160A 100%);
 --grad-fade:linear-gradient(180deg,rgba(5,8,11,0) 0%,rgba(5,8,11,.78) 100%);
 --glow:0 0 12px rgba(255,153,0,.38);
 --fbody:'Roboto',system-ui,-apple-system,"Segoe UI",Arial,sans-serif;
 --fcond:'Roboto Condensed','Arial Narrow',system-ui,sans-serif;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:var(--bg);color:var(--ink);font:15px/1.5 var(--fbody);
 -webkit-text-size-adjust:100%;overflow-x:hidden}
img{display:block;max-width:100%}
a{color:var(--primary);text-decoration:none}
a:hover{text-decoration:underline}
h1,h2,h3{margin:0}
p{margin:0}
button{font:inherit;color:inherit}
/* Un <svg> inline sin width/height cae al tamano por defecto del elemento
   reemplazado (300x150) y desborda su caja. Se fija 1em como base y cada
   contenedor lo ajusta; asi ningun icono deforma su tarjeta. */
svg{width:1em;height:1em;flex:0 0 auto}
:focus-visible{outline:2px solid var(--primary);outline-offset:2px}

/* una pantalla a la vez, sin recargar */
.screen{display:none;padding-bottom:calc(var(--tabh) + 18px)}
.screen.active{display:block;animation:fade .22s ease}
@keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.screen.active{animation:none}}

/* lienzo: una columna centrada, sin huecos laterales */
.wrap-app{width:100%;max-width:480px;margin:0 auto;padding:12px 12px 0;
 display:flex;flex-direction:column;gap:12px}

/* cabecera compacta */
.appbar{position:sticky;top:0;z-index:60;background:rgba(8,10,12,.94);
 backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.appbar .row{max-width:480px;margin:0 auto;display:flex;align-items:center;
 gap:10px;padding:8px 12px}
.burger{width:40px;height:40px;flex:0 0 auto;display:grid;place-items:center;
 border:1px solid var(--line);border-radius:12px;background:var(--nav-item);
 cursor:pointer;transition:border-color .15s}
.burger:hover{border-color:var(--primary)}
.burger svg{width:20px;height:20px}
.bmark{display:flex;align-items:center;gap:8px;min-width:0}
.bmark img{width:38px;height:38px;object-fit:contain;flex:0 0 auto}
.bmark .bt{display:flex;flex-direction:column;line-height:1;min-width:0}
.bname{font-family:var(--fcond);font-size:20px;font-weight:800;letter-spacing:.02em;
 white-space:nowrap}
.bname i{font-style:normal;color:var(--goldw)}
.bsub{font-size:9px;letter-spacing:.42em;color:var(--ink);opacity:.85;margin-top:3px}
.appbar .right{margin-left:auto;display:flex;align-items:center;gap:8px}
.iconbtn{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;
 border:1px solid var(--line);background:var(--nav-item);cursor:pointer;
 position:relative;flex:0 0 auto}
.iconbtn:hover{border-color:var(--primary)}
.iconbtn svg{width:20px;height:20px}
.iconbtn .pip{position:absolute;top:-3px;right:-3px;min-width:16px;height:16px;
 display:grid;place-items:center;border-radius:999px;background:var(--primary);
 color:#231703;font-size:9.5px;font-weight:800;padding:0 3px}
.appbar .live{display:inline-flex;align-items:center;gap:6px;font-size:10px;
 font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--dim);
 border:1px solid var(--line);background:var(--nav-item);padding:6px 10px;
 border-radius:999px;white-space:nowrap}
.appbar .live .dot{width:6px;height:6px;border-radius:50%;background:var(--dim2)}
.appbar .live.on{color:var(--primary);border-color:rgba(255,153,0,.45)}
.appbar .live.on .dot{background:var(--primary);box-shadow:0 0 8px var(--primary);
 animation:pulse 1.8s ease-in-out infinite}
/* Fuente real pero sin credenciales: aviso, no un servicio vivo. */
.appbar .live.warn{color:#ffd166;border-color:rgba(255,209,102,.4)}
.appbar .live.warn .dot{background:#ffd166}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
@media (prefers-reduced-motion:reduce){.appbar .live.on .dot{animation:none}}

/* barra inferior fija */
.tabbar{position:fixed;left:0;right:0;bottom:0;z-index:70;display:flex;
 background:rgba(5,8,11,.96);backdrop-filter:blur(16px);
 border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom)}
.tabbar button{flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;
 padding:8px 2px 7px;background:none;border:0;color:var(--dim2);font-size:10px;
 font-weight:600;cursor:pointer;min-height:var(--tabh);transition:color .15s}
.tabbar button svg{width:21px;height:21px}
.tabbar button[aria-current="true"]{color:var(--primary)}
.tabbar button[aria-current="true"] svg{filter:drop-shadow(0 0 6px rgba(255,153,0,.6))}

/* menu lateral */
.scrim{position:fixed;inset:0;z-index:80;background:rgba(0,0,0,.66);
 opacity:0;pointer-events:none;transition:opacity .22s}
.scrim.on{opacity:1;pointer-events:auto}
.drawer{position:fixed;top:0;bottom:0;left:0;z-index:90;width:272px;max-width:82vw;
 background:var(--grad-dark);border-right:1px solid var(--line2);
 transform:translateX(-102%);transition:transform .26s cubic-bezier(.2,.8,.2,1);
 display:flex;flex-direction:column;box-shadow:22px 0 60px -30px #000}
.drawer.on{transform:none}
.drawer .dh{padding:15px 16px 12px;border-bottom:1px solid var(--line)}
.drawer .dh .nm{font-family:var(--fcond);font-size:19px;font-weight:800}
.drawer .dh .nm i{font-style:normal;color:var(--primary)}
.drawer .dh .sb{display:block;font-size:11px;color:var(--dim2);margin-top:2px}
.drawer nav{padding:6px 0;overflow-y:auto;flex:1}
.drawer nav a{display:flex;align-items:center;gap:11px;padding:12px 16px;
 color:#CFD7E3;font-size:13.5px;border-left:2px solid transparent}
.drawer nav a:hover{background:rgba(255,153,0,.08);border-left-color:var(--primary);
 color:#fff;text-decoration:none}
.drawer nav a svg{width:17px;height:17px;color:var(--primary)}
.drawer .df{padding:12px 16px;border-top:1px solid var(--line);font-size:10.5px;
 color:var(--dim2)}
@media (prefers-reduced-motion:reduce){.drawer,.scrim{transition:none}}

/* tarjeta base */
.appcard{background:var(--grad-dark);border:1px solid var(--line);
 border-radius:var(--r);padding:14px;box-shadow:0 3px 10px rgba(0,0,0,.55)}
.appcard.glow{border-color:rgba(255,153,0,.42);box-shadow:var(--glow)}
.appcard h2{font-size:15px;font-weight:700}
.appcard .lead{margin-top:5px;color:var(--dim);font-size:12.5px}

/* botones */
.abtn{display:inline-flex;align-items:center;justify-content:center;gap:8px;
 width:100%;padding:13px 16px;border-radius:14px;font-size:14px;font-weight:800;
 cursor:pointer;min-height:48px;background:var(--grad-button);color:#231703;
 border:1px solid rgba(255,241,177,.55);
 box-shadow:0 0 14px rgba(255,158,0,.36),inset 0 1px 0 rgba(255,241,177,.65)}
.abtn:hover{filter:brightness(1.06)}
.abtn.ghost{background:var(--nav-item);color:var(--ink);
 border:1px solid var(--line2);box-shadow:none}
.abtn.ghost:hover{border-color:var(--primary)}
.abtn:disabled{opacity:.5;cursor:not-allowed;filter:none}

/* hero con imagen del boceto */
.hero{position:relative;overflow:hidden;border-radius:var(--r);
 border:1px solid rgba(255,153,0,.55);background:var(--card);
 aspect-ratio:477/399;box-shadow:0 3px 10px rgba(0,0,0,.55)}
.hero img{width:100%;height:100%;object-fit:cover}
.hero .veil{position:absolute;inset:0;background:var(--grad-fade)}
.hero .tag-ff{position:absolute;left:16px;top:14px;font-family:var(--fcond);
 font-size:19px;font-weight:800;font-style:italic}
.hero .tag-ff span{color:var(--primary)}
.hero .booyah{position:absolute;right:14px;top:36px;transform:rotate(-16deg);
 font-family:var(--fcond);font-size:25px;font-weight:800;font-style:italic;
 color:var(--primary)}
.hero .copy{position:absolute;left:18px;bottom:16px;right:18px;max-width:none;
 display:flex;flex-direction:column;align-items:flex-start}
.hero .kick{font-family:var(--fcond);font-size:15px;font-weight:800;color:var(--accent)}
.hero h1{font-family:var(--fcond);font-size:34px;font-weight:800;font-style:italic;
 line-height:.84;letter-spacing:-.01em}
.hero h1 span{color:var(--primary)}
.hero .sub{font-family:var(--fcond);font-size:18px;font-weight:800;
 letter-spacing:.3em;color:var(--primary);margin-top:6px}
.hero .txt{margin-top:8px;font-size:12.5px;line-height:1.3;max-width:24ch}
.hero .pill{margin-top:9px;display:inline-flex;align-items:center;gap:7px;
 border:1px solid var(--primary);border-radius:999px;padding:4px 12px;
 font-size:11.5px;font-weight:700;color:var(--primary);white-space:nowrap}

/* accesos rapidos: 4 columnas parejas */
.quick{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.quick a{display:flex;flex-direction:column;align-items:center;justify-content:center;
 gap:8px;min-height:100px;padding:8px 4px;text-align:center;border-radius:14px;
 border:1px solid var(--line);background:var(--grad-dark);color:var(--ink);
 box-shadow:0 3px 10px rgba(0,0,0,.55);transition:border-color .18s,transform .18s}
.quick a:hover{text-decoration:none;border-color:var(--primary);transform:translateY(-1px)}
.quick a.hot{border-color:rgba(255,153,0,.5);background:var(--grad-warm)}
.quick svg{width:29px;height:29px;color:var(--primary)}
.quick .lb{font-size:12.5px;font-weight:600;line-height:1.15}

/* saldo */
.saldo{position:relative;overflow:hidden;display:flex;align-items:center;
 justify-content:space-between;gap:12px;border-radius:16px;padding:14px;
 border:1px solid var(--primary);background:var(--grad-warm);box-shadow:var(--glow)}
.saldo .wedge{position:absolute;left:-18px;top:0;height:100%;width:88px;
 transform:skewX(-12deg);background:rgba(255,153,0,.10)}
.saldo .l{position:relative;display:flex;align-items:center;gap:12px;min-width:0}
.saldo .ic{width:52px;height:52px;border-radius:50%;display:grid;place-items:center;
 border:1px solid rgba(255,153,0,.6);background:rgba(255,153,0,.12);flex:0 0 auto}
.saldo .ic svg{width:28px;height:28px;color:var(--primary)}
.saldo .k{font-size:12.5px;color:var(--dim)}
.saldo .v{font-family:var(--fcond);font-size:26px;font-weight:800;line-height:1}
.saldo .v span{color:var(--primary)}
.saldo button{position:relative;border-radius:14px;padding:10px 18px;font-size:13px;
 font-weight:800;background:var(--grad-button);color:#231703;cursor:pointer;
 border:1px solid rgba(255,241,177,.55);box-shadow:0 0 14px rgba(255,158,0,.36);
 white-space:nowrap;flex:0 0 auto}

/* tira de 3 celdas de estadisticas */
.stats3{border-radius:16px;border:1px solid var(--line);background:#0D141B;
 padding:12px;box-shadow:0 3px 10px rgba(0,0,0,.55)}
.stats3 .hd{display:flex;align-items:center;gap:8px;padding-bottom:9px;
 border-bottom:1px solid var(--line)}
.stats3 .hd svg{width:20px;height:20px;color:var(--primary)}
.stats3 .hd h2{font-size:13.5px;font-weight:700}
.stats3 .grid{display:grid;grid-template-columns:repeat(3,1fr);margin-top:11px}
.stats3 .cell{display:flex;align-items:center;gap:8px;padding:0 8px;min-width:0}
.stats3 .cell+.cell{border-left:1px solid var(--line)}
.stats3 .cell:first-child{padding-left:0}
.stats3 .cell:last-child{padding-right:0}
.stats3 .ic{width:32px;height:32px;border-radius:50%;display:grid;place-items:center;
 background:rgba(255,153,0,.12);flex:0 0 auto}
.stats3 .ic svg{width:17px;height:17px;color:var(--primary)}
.stats3 .k{font-size:10.5px;color:var(--dim);white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis}
.stats3 .v{font-size:15px;font-weight:800;line-height:1.1;overflow-wrap:anywhere}

/* tira de comunidad */
.comm{position:relative;display:flex;align-items:center;justify-content:space-between;
 gap:10px;overflow:hidden;border-radius:16px;padding:12px 14px;
 border:1px solid rgba(255,153,0,.45);background:var(--nav)}
.comm .wedge{position:absolute;left:0;top:0;height:100%;width:86px;
 background:rgba(255,153,0,.10)}
.comm .l{position:relative;display:flex;align-items:center;gap:11px;min-width:0}
.comm .ic{width:42px;height:42px;border-radius:50%;display:grid;place-items:center;
 background:var(--primary);color:#231703;flex:0 0 auto}
.comm .ic svg{width:22px;height:22px}
.comm .t{font-size:13.5px;font-weight:700}
.comm .s{font-size:11px;color:var(--dim)}
.comm .arw{position:relative;width:20px;height:20px;color:var(--primary);flex:0 0 auto}

/* campos */
.field-app{display:flex;gap:9px;margin-top:12px}
.field-app input{flex:1;min-width:0;padding:13px 14px;border-radius:14px;
 border:1px solid var(--line2);background:var(--nav-item);color:var(--ink);
 font-size:15px;min-height:48px}
.field-app input:focus{outline:0;border-color:var(--primary)}
.field-app input::placeholder{color:var(--dim2)}
.field-app .abtn{width:auto;flex:0 0 auto}
.fld{display:block;font-size:12.5px;color:var(--dim);margin-top:12px}
.fld+.fld{margin-top:10px}
.inp{width:100%;padding:13px 14px;border-radius:14px;margin-top:6px;
 border:1px solid var(--line2);background:var(--nav-item);color:var(--ink);
 font:inherit;font-size:15px;min-height:48px}
.inp:focus{outline:0;border-color:var(--primary)}
.consent{display:flex;gap:9px;align-items:flex-start;font-size:12.5px;color:#C9D2DA;
 margin-top:12px}
.consent input{margin-top:3px;flex:0 0 auto}

/* fila clave/valor */
.payline{display:flex;justify-content:space-between;gap:10px;padding:9px 0;
 border-bottom:1px solid var(--line);font-size:13px}
.payline:last-of-type{border-bottom:0}
.payline b{color:var(--primary);font-variant-numeric:tabular-nums;
 overflow-wrap:anywhere;text-align:right}
.honest{margin-top:12px;font-size:11px;color:var(--dim);line-height:1.5;
 border-left:2px solid var(--line2);padding-left:10px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);
 white-space:nowrap}
/* Espaciador explicito: cuando dos bloques dentro de una tarjeta necesitan aire
   sin cambiar el ritmo del contenedor. */
.sp12{height:13px}

/* espacio publicitario: en el flujo, nunca superpuesto */
.adslot{position:relative;display:flex;align-items:center;gap:12px;
 padding:13px 15px;border:1px dashed rgba(255,153,0,.35);border-radius:14px;
 background:rgba(255,153,0,.045);color:var(--dim);font-size:11.5px}
.adslot .tag{flex:0 0 auto;font-size:9.5px;font-weight:800;letter-spacing:.1em;
 text-transform:uppercase;color:#231703;background:var(--grad-button);
 padding:4px 9px;border-radius:7px}
.adslot .txt{line-height:1.4}
.demo{display:inline-block;font-size:9.5px;font-weight:800;letter-spacing:.1em;
 text-transform:uppercase;color:#231703;background:var(--grad-button);
 padding:4px 9px;border-radius:7px}

/* avisos */
.note{border-left:3px solid var(--primary);background:rgba(255,153,0,.08);
 padding:11px 14px;border-radius:10px;font-size:13px}
.note.ok{border-left-color:var(--ok);background:rgba(92,201,142,.09)}
.note.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
.note.warn{border-left-color:var(--warn);background:rgba(224,181,103,.10)}
.banner{border-radius:10px;padding:12px 14px;font-size:13px;
 border-left:3px solid var(--info);background:rgba(122,169,232,.08)}
.banner.warn{border-left-color:var(--warn);background:rgba(224,181,103,.10)}
.banner.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
.banner.ok{border-left-color:var(--ok);background:rgba(92,201,142,.09)}
.tbar{background:rgba(255,153,0,.10);border-bottom:1px solid rgba(255,153,0,.30);
 color:#FFD9A0;font-size:12.5px;font-weight:600;text-align:center;padding:8px 12px}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;
 font-weight:700}
.badge.ok{background:rgba(92,201,142,.16);color:var(--ok)}
.badge.warn{background:rgba(224,181,103,.16);color:var(--warn)}
.badge.bad{background:rgba(224,122,139,.16);color:var(--bad)}
.badge.info{background:rgba(122,169,232,.16);color:var(--info)}

/* mosaicos de contadores */
.tiles{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.tile{background:var(--nav-item);border:1px solid var(--line);border-radius:14px;
 padding:12px}
.tile .k{font-size:10px;text-transform:uppercase;letter-spacing:.09em;color:var(--dim2)}
.tile .v{font-size:19px;font-weight:800;margin-top:5px;color:var(--ink);
 overflow-wrap:anywhere}
.tile .v.gold{color:var(--primary)}
.kv{display:flex;justify-content:space-between;gap:10px;font-size:13px;padding:6px 0}
.kv b{color:var(--primary)}

/* centro Galaxy */
.gxcard{position:relative;overflow:hidden;border-radius:var(--r);padding:15px;
 border:1px solid var(--line2);background:var(--grad-warm);
 box-shadow:0 3px 10px rgba(0,0,0,.55)}
.gxcard .gxhead{display:flex;align-items:center;gap:12px;padding-bottom:12px}
.gxcard .gxhead .gxav{display:grid;place-items:center;width:44px;height:44px;
 border-radius:50%;background:rgba(255,153,0,.12);
 border:1px solid rgba(255,153,0,.5);flex:0 0 auto}
.gxcard .gxhead .gxt{font-size:16px;font-weight:800}
.gxcard .gxhead .gxs{font-size:12px;color:var(--dim)}
.gxstats{display:grid;grid-template-columns:repeat(3,1fr);border-radius:var(--r-sm);
 border:1px solid var(--line);background:rgba(5,8,11,.45);overflow:hidden}
.gxstat{display:flex;flex-direction:column;align-items:center;gap:2px;padding:10px 4px;
 text-align:center;min-width:0}
.gxstat+.gxstat{border-left:1px solid var(--line)}
.gxstat .k{font-size:10.5px;color:var(--dim);text-transform:uppercase;letter-spacing:.5px}
.gxstat .v{font-size:16px;font-weight:800}
.gxstat .v.neon{color:var(--primary)}
.gxstat .v.gold{color:var(--accent)}
.gxgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:9px;margin-top:12px}
.gxlink{display:flex;align-items:center;gap:10px;padding:11px 12px;border-radius:var(--r-sm);
 border:1px solid var(--line);background:var(--nav-item);color:var(--ink);
 transition:border-color .18s,transform .18s}
.gxlink:hover{text-decoration:none;border-color:var(--primary);transform:translateY(-1px)}
.gxlink .gxi{display:grid;place-items:center;width:34px;height:34px;border-radius:50%;
 border:1px solid rgba(255,153,0,.45);flex:0 0 auto}
.gxlink .gxi svg{stroke:var(--primary)}
.gxlink .gxlt{display:block;font-size:13px;font-weight:700}
.gxlink .gxls{display:block;font-size:11px;color:var(--dim2)}

/* planes */
.plan{position:relative;overflow:hidden;border-radius:var(--r);padding:15px;
 border:1px solid var(--line);background:var(--grad-dark);
 box-shadow:0 3px 10px rgba(0,0,0,.55);display:flex;flex-direction:column}
.plan.rec{border:2px solid var(--primary);background:var(--grad-feat);
 box-shadow:var(--glow)}
.plan .crown{display:grid;place-items:center;width:44px;height:44px;margin:0 auto;
 border-radius:50%;border:1px solid rgba(255,153,0,.5);background:rgba(255,153,0,.10)}
.plan .crown svg{width:24px;height:24px;color:var(--primary)}
.plan .pn{font-size:18px;font-weight:800;text-align:center;margin-top:8px}
.plan .pd{font-size:12.5px;color:var(--dim);text-align:center;margin-top:2px}
.plan .pp{font-family:var(--fcond);font-size:26px;font-weight:800;text-align:center;
 margin-top:10px;white-space:nowrap}
.plan .pp span{color:var(--primary)}
.plan .pp small{font-size:10.5px;font-weight:600;color:var(--dim2)}
.plan ul{list-style:none;margin:12px 0 14px;padding:0}
.plan li{display:flex;gap:7px;align-items:flex-start;padding:4px 0;font-size:12.5px;
 color:#C9D2DA}
.plan li svg{width:15px;height:15px;color:var(--primary);margin-top:2px}
.plan .abtn{margin-top:auto}
.plan .ribbon{position:absolute;top:0;left:50%;transform:translateX(-50%);
 font-size:9.5px;font-weight:800;letter-spacing:.1em;color:#231703;
 background:var(--grad-button);padding:4px 14px;border-bottom-left-radius:10px;
 border-bottom-right-radius:10px;white-space:nowrap}
.planhead{position:relative;min-height:210px;overflow:hidden;border-radius:16px;
 border:1px solid var(--line);background:var(--grad-dark)}
.planhead img{position:absolute;right:0;top:0;height:100%;width:52%;
 object-fit:cover;object-position:center}
.planhead .veil{position:absolute;inset:0;background:var(--grad-fade)}
.planhead .in{position:relative;z-index:1;max-width:66%;padding:18px 14px 16px}
.planhead .bar{width:8px;height:36px;transform:skewX(-34deg);background:var(--primary)}
.planhead h1{font-family:var(--fcond);font-size:40px;font-weight:800;font-style:italic;
 line-height:.82;letter-spacing:-.01em;margin-top:6px}
.planhead h2{font-family:var(--fcond);font-size:40px;font-weight:800;font-style:italic;
 line-height:.82;color:var(--primary);letter-spacing:-.01em}
.planhead p{margin-top:10px;font-size:13px;line-height:1.25}
.planhead .pill{margin-top:12px;display:inline-flex;align-items:center;gap:8px;
 border:1px solid var(--primary);border-radius:999px;background:rgba(5,8,11,.8);
 padding:8px 16px;font-size:13px;font-weight:700;color:var(--primary);
 box-shadow:var(--glow)}
.planhead .pill svg{width:17px;height:17px}

/* rejilla de planes: 3 columnas parejas sin deformar */
.planrow{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;align-items:stretch}
.planrow .plan{padding:11px 9px}
.planrow .pn{font-size:15px}
.planrow .pd{font-size:10.5px;line-height:1.2}
.planrow .pp{font-size:19px}
.planrow .pp small{display:block;font-size:9.5px;margin-left:0}
.planrow .crown{width:38px;height:38px}
.planrow .crown svg{width:21px;height:21px}
.planrow li{font-size:10.5px;padding:3px 0;line-height:1.2}
.planrow li svg{width:12px;height:12px}
.planrow .abtn{font-size:11px;padding:10px 6px;min-height:40px;border-radius:11px}
.planrow .ribbon{font-size:8.5px;padding:3px 9px}

/* inventario */
.seg{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;border-radius:16px;
 border:1px solid var(--line);background:var(--nav);padding:4px;font-size:12.5px}
.seg button{display:flex;align-items:center;justify-content:center;gap:7px;
 padding:10px 4px;border:0;border-radius:12px;background:none;color:var(--dim);
 cursor:pointer}
.seg button svg{width:16px;height:16px}
.seg button.on{background:linear-gradient(180deg,#6B3900 0%,#A65300 100%);
 color:var(--ink);font-weight:700;box-shadow:0 0 12px rgba(255,170,0,.45)}
.chips{display:flex;gap:7px;overflow-x:auto;scrollbar-width:none;padding-bottom:2px}
.chips::-webkit-scrollbar{display:none}
.chips button{flex:0 0 auto;border-radius:999px;padding:9px 18px;font-size:12px;
 border:1px solid var(--line);background:var(--nav);color:var(--ink);cursor:pointer}
.chips button.on{background:var(--grad-button);color:#231703;font-weight:700;
 border-color:rgba(255,241,177,.55);box-shadow:0 0 14px rgba(255,158,0,.36)}
.inv{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.inv article{overflow:hidden;border-radius:10px;border:1px solid var(--primary);
 background:#0C1218}
.inv article.b{border-color:var(--info)}
.inv article.p{border-color:#B06BE0}
.inv article.k{border-color:#E06B9A}
.inv .ph{aspect-ratio:1/1;display:grid;place-items:center;overflow:hidden}
.inv .ph img{width:100%;height:100%;object-fit:cover}
.inv .ph svg{width:38px;height:38px;color:var(--ink)}
.inv .lb{background:#080C10;padding:5px 4px;text-align:center;font-size:10px;
 line-height:1.3}
.inv .lb svg{width:11px;height:11px;color:var(--primary);vertical-align:-1px;
 margin-right:2px}
.inv .lb b{font-size:11.5px}

/* perfil consultado */
.pcard{position:relative;overflow:hidden;border-radius:var(--r);
 border:1px solid rgba(255,153,0,.6);background:var(--grad-warm);
 box-shadow:var(--glow);padding:12px}
.pcard .shape{position:absolute;right:0;top:0;height:112px;width:68%;
 border-bottom-left-radius:80px;background:rgba(255,153,0,.10)}
.pcard .row{position:relative;display:flex;gap:14px;align-items:flex-start}
.pcard .av{width:104px;height:104px;border-radius:50%;border:3px solid var(--primary);
 padding:3px;background:var(--card);flex:0 0 auto}
.pcard .av img{width:100%;height:100%;border-radius:50%;object-fit:cover}
.pcard .info{min-width:0;padding-top:6px}
.pcard .nm{font-family:var(--fcond);font-size:23px;font-weight:700;
 display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.pcard .nm svg{width:19px;height:19px;color:var(--primary)}
.pcard .uid{font-size:13px;color:var(--dim);display:flex;align-items:center;gap:7px;
 margin-top:4px;overflow-wrap:anywhere}
.pcard .quote{font-size:13px;line-height:1.3;margin-top:8px}
.pcard .region{display:flex;align-items:center;gap:9px;margin-top:9px;font-size:11.5px;
 color:var(--dim)}
.pcard .region .ic{width:28px;height:28px;border-radius:50%;display:grid;
 place-items:center;background:rgba(255,153,0,.12);flex:0 0 auto}
.pcard .region .ic svg{width:15px;height:15px;color:var(--primary)}
.pcard .region b{font-size:13px;color:var(--ink)}
.pcard .lvl{position:absolute;right:12px;bottom:12px;display:inline-flex;
 align-items:center;gap:7px;border-radius:999px;border:1px solid var(--primary);
 background:rgba(5,8,11,.85);padding:5px 13px;font-size:12.5px;font-weight:700;
 box-shadow:var(--glow)}
.pcard .lvl svg{width:14px;height:14px;color:var(--accent)}
.ranks{display:grid;grid-template-columns:repeat(3,1fr);text-align:center;
 border-radius:16px;border:1px solid rgba(255,153,0,.6);
 background:rgba(5,8,11,.85);padding:12px 0;box-shadow:var(--glow)}
.ranks>div{padding:0 6px;min-width:0}
.ranks>div+div{border-left:1px solid var(--line)}
.ranks .k{font-size:12.5px;color:var(--dim)}
.ranks b{font-size:19px;display:block;margin-top:2px;overflow-wrap:anywhere}
.ranks .hid{display:flex;align-items:center;justify-content:center;gap:5px;
 font-size:14px;color:var(--accent);font-weight:700}
.ranks .hid svg{width:14px;height:14px}

/* modal */
.ov{position:fixed;inset:0;z-index:100;display:none;place-items:center;padding:16px;
 background:rgba(3,5,8,.9);backdrop-filter:blur(6px)}
.ov.on{display:grid}
.ov .card{width:100%;max-width:430px;background:var(--grad-dark);
 border:1px solid var(--line2);border-radius:20px;padding:20px;
 box-shadow:0 30px 80px -40px #000;max-height:88vh;overflow-y:auto}
.ov .card h3{font-size:17px;font-weight:800;margin-bottom:6px}
.ov .card p{color:var(--dim);font-size:12.5px;line-height:1.55}
.adstage{aspect-ratio:16/9;margin:14px 0 12px;border-radius:14px;display:grid;
 place-items:center;gap:8px;text-align:center;color:var(--dim);font-size:11.5px;
 border:1px solid var(--line);
 background:radial-gradient(400px 200px at 50% 20%,rgba(255,153,0,.12),transparent 65%),#080C10}
.adstage .play{width:46px;height:46px;border-radius:50%;display:grid;place-items:center;
 background:var(--grad-button);color:#231703}
.prog{height:7px;border-radius:99px;background:rgba(255,255,255,.09);overflow:hidden}
.prog i{display:block;height:100%;width:0;border-radius:99px;
 background:var(--grad-button);transition:width .25s linear}
.count{font-variant-numeric:tabular-nums}
.ov .row2{display:flex;gap:9px;margin-top:14px}
.ov .row2 .abtn{width:auto;flex:1}

/* pie */
.foot{border-top:1px solid var(--line);margin-top:14px;padding:18px 14px}
.foot .inner{max-width:480px;margin:0 auto;display:flex;gap:10px;flex-wrap:wrap;
 justify-content:space-between;color:var(--dim2);font-size:12px}
.social{display:flex;flex-wrap:wrap;gap:9px;justify-content:center;
 max-width:480px;margin:0 auto 12px}
.social a{display:inline-flex;align-items:center;gap:7px;color:var(--dim);
 background:var(--nav-item);border:1px solid var(--line);border-radius:999px;
 padding:7px 13px;font-size:12px;font-weight:600}
.social a:hover{border-color:var(--primary);color:var(--ink);text-decoration:none}
.social a svg{color:var(--primary)}

/* espacio patrocinado (patrimonio de banners.py) */
.slot{position:relative;background:var(--grad-dark);border:1px dashed var(--line2);
 border-radius:var(--r-sm);padding:15px 16px;display:grid;gap:6px}
.slot .slabel{position:absolute;top:-9px;left:14px;background:var(--page);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:9.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
.slot .stitle{display:flex;align-items:center;gap:8px;font-weight:800;font-size:14px;
 color:var(--primary2)}
.slot .stitle svg{width:16px;height:16px;color:var(--primary)}
.slot .stext{color:var(--dim);font-size:12.5px}
.slot .scta a{color:var(--primary);font-weight:700;font-size:12.5px}
"""

__all__ = ["CONSOLE_CSS"]
