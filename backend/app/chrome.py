"""Single source of truth for the public web interface's visual identity.

Why this module exists
------
The project grew three palettes and two page "chrome" systems (header, footer,
test bar): the premium/cyberpunk skin on ``/galaxy`` and ``/vendedores``, an
older amber skin on the landing, portal and privacy pages, and a near-duplicate
dark-gold skin on ``/consulta`` and ``/planes``. Because the premium footer
links to ``/portal``, a visitor could walk from the new design into the old one
in a single click and reasonably read it as "the app shows two designs". That
inconsistency is what this module removes.

Everything visual is declared once, here:

* ``PREMIUM_STYLE`` -- the canonical stylesheet, including a small bridge that
  keeps the admin markup (``.card``, ``.row``, ``.pager`` ...) looking native
  on the premium palette.
* ``EMBLEM``, ``FAVICON`` -- the shared chrome fragments.
* ``head()``, ``header()``, ``footer()`` -- the shell every page builds on.

Modules that used to carry their own copy import from here instead, so a change
to the identity is a change in one file.
"""

from __future__ import annotations

import datetime as dt
from contextvars import ContextVar

from . import adsense
from .banners import DEVELOPER, social_bar_html
from .brand import BRAND
from .config import settings
from .hof_style import HOF_CSS
from .premium_frames import FRAMES_CSS
from .premium_aaa import AAA_CSS
from .premium_panels import PANELS_CSS
from .premium_social import SOCIAL_CSS
from .html import build_meta, esc

#: Ruta de la peticion en curso, para que la barra inferior global sepa que
#: destino marcar como activo sin tener que pasarsela a ``footer()`` desde cada
#: vista. La fija el middleware de seguridad, que ya recibe el ``Request``.
_ACTIVE_PATH: ContextVar[str] = ContextVar("chrome_active_path", default="")

#: Nonce CSP de la respuesta en curso. El pie lo necesita para autorizar el
#: push de la unidad manual de AdSense sin abrir `unsafe-inline`.
_CSP_NONCE: ContextVar[str] = ContextVar("chrome_csp_nonce", default="")


def set_active_path(path: str) -> None:
    """Fija la ruta activa de esta peticion (la llama el middleware)."""
    _ACTIVE_PATH.set(path or "")


def set_csp_nonce(nonce: str) -> None:
    """Fija el nonce CSP de esta peticion (la llama el middleware)."""
    _CSP_NONCE.set(nonce or "")


def reset_svg_uids() -> None:
    """Reinicia el contador de ids de SVG al empezar cada peticion.

    El contador (``profile_page._SVG_UID``) garantiza que dos avatares o
    insignias iguales en la misma pagina no compartan ``id``. Reiniciarlo por
    peticion hace ademas que dos respuestas de la misma vista salgan identicas:
    sin el reinicio, el sufijo del contador haria que ``/`` y ``/index`` no
    coincidieran byte a byte aunque sirvan el mismo documento.
    """
    from . import profile_page

    profile_page.reset_svg_uids()


PREMIUM_STYLE = r"""
@font-face{font-family:'Barlow Condensed';font-style:italic;font-weight:700;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-700-italic.woff2) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-style:italic;font-weight:800;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-800-italic.woff2) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-style:normal;font-weight:600;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-600-normal.woff2) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-style:normal;font-weight:700;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-700-normal.woff2) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-style:normal;font-weight:800;font-display:swap;src:url(/static/design/fonts/BarlowCondensed-800-normal.woff2) format('woff2')}
@font-face{font-family:'Inter';font-style:normal;font-weight:400;font-display:swap;src:url(/static/design/fonts/Inter-400-normal.woff2) format('woff2')}
@font-face{font-family:'Inter';font-style:normal;font-weight:600;font-display:swap;src:url(/static/design/fonts/Inter-600-normal.woff2) format('woff2')}
@font-face{font-family:'Inter';font-style:normal;font-weight:700;font-display:swap;src:url(/static/design/fonts/Inter-700-normal.woff2) format('woff2')}
@font-face{font-family:'Inter';font-style:normal;font-weight:800;font-display:swap;src:url(/static/design/fonts/Inter-800-normal.woff2) format('woff2')}
:root{
 --bg:#0a0b0e;--bg2:#101114;--panel:rgba(22,22,26,.66);--panel2:rgba(28,28,33,.72);
 --line:#26262c;--line2:#33333b;--gold:#c9a34d;--gold2:#e6c169;--gold3:#8a6f2f;
 --goldw:#e6c169;
 /* Acentos secundarios (M97). El dorado sigue siendo la identidad de marca,
    pero un unico color para todo aplanaba la jerarquia: el ojo dejaba de
    distinguir una herramienta de consola de un rango o de una llamada a la
    accion. Se anaden dos familias controladas y se reserva el dorado elite
    (--elite) para VIP, creditos y el CTA principal. */
 --cyan2:#dcb96a;--cyan3:#b08a3c;      /* herramientas de consola y conexiones */
 --violet:#a878e8;--violet2:#7c4fd0;   /* potenciadores y rangos */
 --elite:#FFD700;--elite2:#ffe873;     /* VIP, creditos y llamada a la accion */
 --vio:#b08a3c;--vio2:#dcb96a;--cyan:#d8b45e;
 --neon:#e6c169;--neon2:#f0d79b;
 --txt:#e9e6df;--dim:#a49e91;--dim2:#7a7469;
 --ok:#e6c169;--warn:#e8a33d;--bad:#e07a8b;--info:#d9a94d;
 --r:18px;--r-sm:12px;--sh:0 22px 55px -28px rgba(0,0,0,.6);
 /* Tokens del pase premium: radios mas generosos, sombras en dos capas (una
    profunda que separa la caja del fondo y una interior clara que simula el
    canto del cristal) y halos de color para los difuminados. */
 --r-lg:22px;--r-xl:26px;
 --sh-2:0 30px 70px -34px rgba(0,0,0,.98),0 2px 6px rgba(0,0,0,.5);
 --sh-in:inset 0 1px 0 rgba(255,255,255,.055);
 --halo-gold:rgba(230,193,105,.20);--halo-violet:rgba(168,120,232,.18);
 --halo-cyan:rgba(230,193,105,.16);--halo-amber:rgba(232,163,61,.17);
 --halo-rose:rgba(214,120,190,.15);
 /* Tokens del armazon y de la consola. Antes vivian en el :root propio de la
    consola; al compartir una sola hoja hay que declararlos aqui o cada var()
    que los use queda invalida (botones sin degradado, tarjetas sin fondo). */
 --nav:#0b0e11;--nav-item:#12161a;--card:#0f1215;--card2:#151a1e;
 --page:#0a0b0d;--ink:#f5f7f9;--primary:#e6c169;--primary2:#f0d79b;
 --primary3:#f6e6bd;--accent:#f0d79b;
 --grad-button:linear-gradient(180deg,#f6e0a6 0%,#e6c169 48%,#c9a34d 100%);
 --grad-warm:linear-gradient(135deg,#2a2418 0%,#0a0b0d 45%,#17120a 100%);
 --grad-dark:linear-gradient(180deg,#171a1d 0%,#0a0b0e 48%,#08090c 100%);
 --grad-feat:linear-gradient(145deg,#231d10 0%,#0b0b0a 48%,#241a0a 100%);
 --glow:0 0 12px rgba(230,193,105,.38);
 --tabh:56px;
 --fbody:'Inter','Plus Jakarta Sans','Roboto',system-ui,-apple-system,"Segoe UI",Arial,sans-serif;
 --fcond:'Inter','Plus Jakarta Sans','Roboto',system-ui,-apple-system,"Segoe UI",Arial,sans-serif;
 /* Escala tipografica unica (M75). Antes la hoja usaba 27 tamanos distintos
    (9, 9.5, 10, 10.5, 11, 11.5, 12, 12.5, 13, 13.5, ...) sin criterio: la misma
    jerarquia se pintaba a 12, 12.5 y 13 px segun la pantalla, que es lo que
    hacia que la app se viera desordenada. Ahora hay tres niveles de titulo y
    dos de texto, y cada regla cita un token en vez de un numero suelto.
      t-h1   titulo principal de pagina (lo mas importante)
      t-h2   titulo intermedio: secciones y tarjetas
      t-h3   titulo menor: rotulos y encabezados de fila
      t-body texto de lectura
      t-sm   texto secundario: apoyos y notas
      t-xs   micro: insignias, contadores y etiquetas */
 --t-h1:26px;--t-h2:19px;--t-h3:15px;
 --t-body:14.5px;--t-sm:12.5px;--t-xs:11px;
}
*{box-sizing:border-box}
/* Nada de zoom ni de "arrastrar para guardar" sobre las imagenes: el armazon y
   los dibujos son decorativos, y en movil un gesto de pinza sobre ellos
   descolocaba la pagina. El texto sigue siendo seleccionable. */
img,svg{-webkit-user-drag:none;user-drag:none;-webkit-touch-callout:none}
img{pointer-events:none}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
/* El brillo de esquina de las tarjetas (``.card::after``) sale unos 48 px del
   borde. En un movil eso anadia scroll horizontal a toda la pagina, asi que el
   recorte se hace en el documento y no se toca el efecto. */
html,body{overflow-x:clip}
/* Modo app nativa (M99): el meta viewport bloquea el zoom por pellizco, igual
   que una aplicacion instalada. ``manipulation`` quita ademas el zoom por doble
   toque, que en una app se dispara sin querer al tocar dos veces un boton. */
html,body{touch-action:manipulation}
html,body{margin:0;padding:0}
/* Desplazamiento suave en toda la app: los enlaces internos (``#personalizacion``
   en el perfil, los atajos de Ajustes) se mueven en lugar de saltar. El margen
   de scroll deja libre la barra superior, que es ``sticky``: sin el, el destino
   de un ancla nace debajo de la barra. Con ``prefers-reduced-motion`` el salto
   vuelve a ser instantaneo, que es lo que pide quien padece mareo por movimiento. */
html{scroll-behavior:smooth;scroll-padding-top:74px}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
/* Un <svg> inline sin width/height cae al tamano por defecto del elemento
   reemplazado (300x150) y desborda su caja. 1em como base y cada contenedor
   lo ajusta; asi ningun icono deforma su tarjeta. */
svg{width:1em;height:1em;flex:0 0 auto}
img{display:block;max-width:100%}
body{
 background:
  radial-gradient(1100px 620px at 82% -12%,rgba(201,163,77,.10),transparent 60%),
  radial-gradient(900px 520px at -8% 6%,rgba(230,193,105,.06),transparent 55%),
  radial-gradient(760px 420px at 50% 108%,rgba(230,193,105,.06),transparent 60%),
  linear-gradient(180deg,var(--bg),var(--bg2));
 background-attachment:fixed;color:var(--txt);min-height:100vh;
 font:15px/1.55 var(--fbody);
 -webkit-text-size-adjust:100%
}
/* La interfaz no es un documento para editar: es una aplicacion. Arrastrar
   sobre una tarjeta seleccionaba el texto y dejaba la pagina "pintada" de
   azul, como si fuera un editor. El texto sigue siendo copiable donde de
   verdad importa (codigo, UID, API keys, correo y saldo) porque esos bloques
   vuelven a habilitarlo mas abajo. */
body{-webkit-user-select:none;user-select:none}
input,textarea,select,[contenteditable]{-webkit-user-select:text;user-select:text}
/* Datos que el usuario tiene que poder copiar: claves de API, UID, correo,
   saldo y codigo. Todo lo demas (titulos, botones, etiquetas) queda fuera de
   la seleccion, que era lo que hacia parecer la web un editor de texto. */
.mono,.uid,.rval,.code,.codewrap,pre,code,kbd,samp,.copytext,
.pval,.pname,.cnum,table td,table th
 {-webkit-user-select:text;user-select:text}
a{color:var(--gold2);text-decoration:none}
a:hover{text-decoration:underline}
.emblem{width:42px;height:42px;flex:0 0 auto;
 filter:drop-shadow(0 6px 14px rgba(0,0,0,.45))}
.pill{display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border-radius:999px;
 border:1px solid var(--line2);background:rgba(255,255,255,.03);font-size:12.5px;color:var(--dim)}
.pill .dot{width:7px;height:7px;border-radius:50%;background:var(--dim2)}
.pill.ok .dot{background:var(--ok)}
.pill.warn .dot{background:var(--warn)}
.wrap{max-width:1160px;margin:0 auto;padding:18px 16px 40px}
/* Tarjetas de beneficios del canal mayorista (``/vendedores``). Mismo borde
   dorado tenue y mismo radio que el resto de tarjetas de la web. */
.pitchgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));
 gap:12px;margin:18px 0 6px}
.pitchcard{padding:16px;border-radius:16px;border:1px solid var(--line);
 background:linear-gradient(180deg,rgba(28,28,33,.55),rgba(18,18,22,.62))}
.pitchcard h3{margin:10px 0 6px;font-size:15px;font-weight:800;color:var(--gold2)}
.pitchcard p{margin:0;font-size:12.5px;line-height:1.55;color:var(--dim)}
.pitchcard code{font-size:12.5px;color:var(--gold2)}
.pitchic{display:inline-grid;place-items:center;width:38px;height:38px;border-radius:11px;
 border:1px solid rgba(230,193,105,.4);background:rgba(230,193,105,.10)}
.pitchic svg{width:19px;height:19px;color:var(--gold2)}
/* ---- tarjetas con icono e imagen (landing, portal, herramientas) ---- */
/* Rejilla de beneficios: icono dorado en su insignia, titulo y texto. Mismo
   borde tenue y radio que el resto de tarjetas de la web. */
.icgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));
 gap:12px;margin:16px 0 4px}
.icard{padding:16px;border-radius:16px;border:1px solid var(--line);
 background:linear-gradient(180deg,rgba(28,28,33,.55),rgba(18,18,22,.62));
 transition:border-color .18s ease,box-shadow .18s ease}
.icard:hover{border-color:var(--gold3);box-shadow:var(--gold-glow)}
.icard h3{margin:11px 0 6px;font-size:14.5px;font-weight:800;color:var(--gold2)}
.icard p{margin:0;font-size:12.5px;line-height:1.55;color:var(--dim)}
/* Insignia del icono: cuadro dorado con trazo, nunca un emoji. */
.icbadge{display:inline-grid;place-items:center;width:40px;height:40px;border-radius:12px;
 border:1px solid rgba(230,193,105,.42);background:rgba(230,193,105,.10);color:var(--gold2)}
.icbadge svg{width:20px;height:20px}
/* Marco de render: recorta la imagen a una caja fija sin deformarla
   (``object-fit:cover``) y centra el sujeto. ``aspect-ratio`` reserva el alto
   antes de que cargue la imagen, asi la rejilla no salta. */
.rframe{position:relative;width:100%;aspect-ratio:4/3;border-radius:16px;overflow:hidden;
 border:1px solid var(--line2);background:radial-gradient(circle at 50% 38%,#241d10,#0b0d12);
 display:grid;place-items:center}
.rframe img{width:100%;height:100%;object-fit:cover;object-position:center;display:block}
.rframe.sq{aspect-ratio:1/1}
.rframe .rveil{position:absolute;inset:0;pointer-events:none;
 background:linear-gradient(180deg,rgba(10,11,14,.05) 40%,rgba(10,11,14,.72) 100%)}
.rframe .rtag{position:absolute;left:12px;bottom:12px;z-index:2}
/* Escaparate: render a un lado y copy al otro, alineados al centro. */
.showcase{display:grid;grid-template-columns:minmax(0,300px) 1fr;gap:22px;
 align-items:center;margin:16px 0;padding:18px;border-radius:18px;
 border:1px solid var(--line);background:linear-gradient(145deg,rgba(230,193,105,.06),rgba(10,11,14,.9) 60%)}
.showcase h2{margin:0 0 8px;font-size:20px;font-weight:800;color:var(--gold2)}
.showcase p{margin:0;color:var(--dim);font-size:13.5px;line-height:1.6}
@media(max-width:640px){.showcase{grid-template-columns:1fr;gap:16px}
 .showcase .rframe{max-width:300px;margin:0 auto}}
/* ---- hero ---- */
.hero{text-align:center;padding:30px 8px 12px;position:relative}
.kicker{display:inline-block;font-size:11px;letter-spacing:3px;text-transform:uppercase;
 color:var(--vio2);border:1px solid var(--line2);border-radius:999px;padding:6px 14px;
 background:rgba(201,163,77,.08);margin-bottom:16px}
.title{font-size:clamp(34px,7vw,60px);line-height:1.02;margin:0 0 12px;font-weight:900;
 letter-spacing:-1.2px}
.title em{font-style:normal;
 background:linear-gradient(92deg,var(--gold2),var(--gold) 40%,var(--vio2));
 -webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--dim);max-width:640px;margin:0 auto 22px;font-size:16px}
.searchbar{display:flex;gap:10px;max-width:660px;margin:0 auto;flex-wrap:wrap}
.field{position:relative;flex:1 1 260px;min-width:0}
.field .ic{position:absolute;left:14px;top:50%;transform:translateY(-50%);width:20px;height:20px}
.field input{width:100%;padding:16px 16px 16px 44px;border-radius:14px;
 border:1px solid var(--line2);background:rgba(6,8,14,.85);color:var(--txt);font-size:16px;
 transition:border-color .18s,box-shadow .18s}
.field input:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 3px rgba(230,193,105,.12)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:9px;
 padding:16px 22px;border-radius:14px;border:none;cursor:pointer;font-weight:800;font-size:15px;
 background:linear-gradient(92deg,var(--gold2),var(--gold));color:#1a1408;
 box-shadow:0 10px 26px rgba(230,193,105,.22);white-space:nowrap}
.btn:hover{filter:brightness(1.05)}
.btn.sec{background:transparent;color:var(--txt);border:1px solid var(--line2);box-shadow:none}
.btn.vio{background:linear-gradient(92deg,var(--vio2),var(--vio));color:#1a1408;box-shadow:0 10px 26px rgba(201,163,77,.24)}
.btn:disabled{opacity:.5;cursor:not-allowed}
.autoreg{display:flex;align-items:center;gap:9px;justify-content:center;margin:16px auto 0;
 color:var(--dim);font-size:13.5px;max-width:640px;flex-wrap:wrap}
.tag{font-size:11px;letter-spacing:1.6px;text-transform:uppercase;color:var(--gold2);
 border:1px solid var(--gold3);border-radius:999px;padding:3px 9px;background:rgba(230,193,105,.08)}
.hint{text-align:center;color:var(--dim2);font-size:13.5px;margin:14px 0 0}
.hint strong{color:var(--gold2);cursor:pointer}
/* ---- banners ---- */
.banner{border-radius:var(--r-sm);padding:13px 16px;margin:16px 0;font-size:13.5px;
 border-left:3px solid var(--info);background:rgba(230,193,105,.08);color:var(--txt)}
.banner.warn{border-left-color:var(--warn);background:rgba(224,181,103,.09)}
.banner.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
.banner.ok{border-left-color:var(--ok);background:rgba(230,193,105,.09)}
/* ---- panels / cards ---- */
.panel{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);
 padding:18px;margin-bottom:16px;backdrop-filter:blur(8px);box-shadow:var(--sh)}
.galhead{display:flex;align-items:center;gap:11px;justify-content:space-between;
 margin-bottom:12px;flex-wrap:wrap}
.galhead h2{font-size:16px;margin:0;letter-spacing:.3px}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700}
.badge.ok,.confirmada{background:rgba(230,193,105,.16);color:var(--ok)}
.badge.warn,.ambigua,.declarada{background:rgba(224,181,103,.16);color:var(--warn)}
.badge.bad,.desconocida{background:rgba(224,122,139,.16);color:var(--bad)}
.badge.info{background:rgba(230,193,105,.16);color:var(--info)}
/* ---- recibo de envio (/cuenta) ---- */
.payline{display:flex;justify-content:space-between;gap:12px;padding:9px 0;
 border-bottom:1px solid var(--line);font-size:13.5px}
.payline:last-of-type{border-bottom:0}
.payline span{color:var(--dim)}
.payline b{color:var(--gold2);font-variant-numeric:tabular-nums;
 font-weight:800;word-break:break-all;text-align:right}
.honest{margin-top:12px;font-size:12.5px;color:var(--dim2);line-height:1.55;
 border-left:2px solid var(--gold3);padding-left:10px}
.card.receipt{border-color:var(--gold3);box-shadow:0 0 0 1px rgba(230,193,105,.10),
 0 14px 34px rgba(0,0,0,.34);background:linear-gradient(180deg,
 rgba(230,193,105,.05),rgba(255,255,255,0) 60%),var(--panel)}
/* ---- profile ---- */
.pcard{display:grid;grid-template-columns:auto 1fr;gap:20px;align-items:center}
@media(max-width:640px){.pcard{grid-template-columns:1fr}}
.avatar{width:96px;height:96px;border-radius:20px;object-fit:cover;
 border:1px solid var(--line2);background:rgba(6,8,14,.7)}
.avatar.ph{display:flex;align-items:center;justify-content:center;color:var(--dim2);font-size:11px;text-align:center}
.pname{font-size:26px;margin:0 0 4px;font-weight:800;letter-spacing:-.4px}
.uidrow{display:flex;align-items:center;gap:10px;margin:4px 0 8px;flex-wrap:wrap}
.uid{font-family:ui-monospace,Menlo,Consolas,monospace;color:var(--dim);font-size:13.5px}
.badges{display:flex;flex-wrap:wrap;gap:7px;margin-top:2px}
.btn.sm{padding:8px 12px;font-size:12.5px;border-radius:10px;box-shadow:none}
/* ---- gauges ---- */
.gauges{display:grid;grid-template-columns:repeat(auto-fit,minmax(148px,1fr));gap:12px;margin-top:18px}
.gauge{display:flex;align-items:center;gap:13px;background:var(--panel2);border:1px solid var(--line);
 border-radius:var(--r-sm);padding:12px}
.ring{--p:0;width:54px;height:54px;border-radius:50%;flex:0 0 auto;
 background:conic-gradient(var(--gold) calc(var(--p)*1%),rgba(255,255,255,.06) 0);
 display:grid;place-items:center;position:relative}
.ring::after{content:"";position:absolute;inset:6px;border-radius:50%;background:#16110a}
.ring b{position:relative;font-size:12.5px;color:var(--gold2)}
.gauge .k{font-size:11px;text-transform:uppercase;letter-spacing:.6px;color:var(--dim2)}
.gauge .v{font-size:15px;font-weight:700}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin-top:16px}
.stat{background:var(--panel2);border:1px solid var(--line);border-radius:var(--r-sm);padding:12px}
.stat .k{font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:var(--dim2)}
.stat .v{font-size:20px;font-weight:800;color:var(--gold2);margin-top:3px}
.stat .v.na{color:var(--dim2);font-size:14.5px;font-weight:600}
/* ---- centro galaxy (M76 dashboard) ---- */
.gxcard{position:relative;overflow:hidden;border-radius:var(--r);padding:16px;
 border:1px solid var(--line2);margin:0 0 16px;
 background:linear-gradient(120deg,rgba(201,163,77,.09),rgba(230,193,105,.05) 55%,rgba(230,193,105,.06));
 box-shadow:var(--sh)}
.gxcard .gxhead{display:flex;align-items:center;gap:12px;padding-bottom:13px}
.gxcard .gxhead .gxav{display:grid;place-items:center;width:44px;height:44px;border-radius:50%;
 background:rgba(5,6,11,.55);border:1px solid var(--line2);flex:0 0 auto}
.gxcard .gxhead .gxt{font-size:18px;font-weight:800;letter-spacing:.2px}
.gxcard .gxhead .gxs{font-size:12.5px;color:var(--dim)}
.gxstats{display:grid;grid-template-columns:repeat(3,1fr);border-radius:var(--r-sm);
 border:1px solid rgba(255,255,255,.14);background:rgba(5,6,11,.42);overflow:hidden}
.gxstat{display:flex;flex-direction:column;align-items:center;gap:2px;padding:10px 4px;
 text-align:center}
.gxstat+.gxstat{border-left:1px solid rgba(255,255,255,.14)}
.gxstat .k{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.5px}
.gxstat .v{font-size:18px;font-weight:800}
.gxstat .v.neon{color:var(--neon2)}
.gxstat .v.gold{color:var(--goldw)}
.gxgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:13px 0 0}
.gxlink{display:flex;align-items:center;gap:11px;padding:11px 13px;border-radius:var(--r-sm);
 border:1px solid var(--line2);background:rgba(255,255,255,.03);color:var(--txt);
 transition:border-color .18s,background .18s,transform .18s}
.gxlink:hover{text-decoration:none;border-color:rgba(230,193,105,.5);
 background:rgba(230,193,105,.06);transform:translateY(-1px)}
.gxlink .gxi{display:grid;place-items:center;width:36px;height:36px;border-radius:50%;
 border:1px solid var(--line2);flex:0 0 auto}
.gxlink .gxlt{display:block;font-size:13.5px;font-weight:700}
.gxlink .gxls{display:block;font-size:11px;color:var(--dim2)}
/* ---- equipment boxes ---- */
.chips{display:flex;gap:7px;flex-wrap:wrap;margin-bottom:14px}
.chip{padding:7px 13px;border-radius:999px;border:1px solid var(--line2);
 background:rgba(255,255,255,.03);color:var(--dim);font-size:12.5px;font-weight:600;cursor:pointer}
.chip.on{color:var(--gold2);border-color:var(--gold3);background:rgba(230,193,105,.1)}
.items{display:grid;grid-template-columns:repeat(auto-fill,minmax(126px,1fr));gap:12px}
.item{background:var(--panel2);border:1px solid var(--line);border-radius:var(--r-sm);
 padding:10px;cursor:pointer;transition:transform .16s,border-color .16s,box-shadow .16s;
 position:relative;overflow:hidden}
.item:hover{transform:translateY(-4px);border-color:var(--line2);box-shadow:0 14px 30px rgba(0,0,0,.5)}
.item .thumb{aspect-ratio:1/1;border-radius:10px;background:rgba(6,8,14,.7);
 display:grid;place-items:center;overflow:hidden;border:1px solid var(--line)}
.item .thumb img{width:100%;height:100%;object-fit:contain}
.item .thumb .ph{color:var(--dim2);font-size:11px;text-align:center;padding:6px}
.item .nm{font-size:12.5px;margin:8px 0 3px;font-weight:700;line-height:1.25;
 overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.item .sl{font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:var(--dim2)}
.item .rar{position:absolute;top:8px;left:8px;font-size:10.5px;font-weight:800;
 padding:2px 7px;border-radius:999px;letter-spacing:.4px}
.rar.BLUE{background:rgba(230,193,105,.9);color:#0d1420}
.rar.PURPLE{background:rgba(179,192,234,.9);color:#141a2c}
.rar.GOLD,.rar.RED{background:linear-gradient(92deg,var(--goldw),#c9a94f);color:#1a1408}
.rar.ORANGE{background:rgba(226,168,120,.9);color:#241a10}
.rar.GRAY,.rar.DEFAULT{background:rgba(176,166,140,.85);color:#16110a}
/* ---- modal ---- */
.modal{position:fixed;inset:0;background:rgba(3,4,8,.78);backdrop-filter:blur(6px);
 display:none;align-items:center;justify-content:center;padding:18px;z-index:60}
.modal.on{display:flex}
.modal .box{background:var(--panel2);border:1px solid var(--line2);border-radius:var(--r);
 max-width:440px;width:100%;padding:20px;box-shadow:var(--sh)}
.kv{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;font-size:13.5px;margin-top:10px}
.kv .k{color:var(--dim2)}.kv .v{text-align:right;word-break:break-word}
/* ---- loader ---- */
.load{display:none;flex-direction:column;align-items:center;gap:14px;padding:34px}
.load.on{display:flex}
.spin{width:44px;height:44px;border-radius:50%;border:3px solid rgba(255,255,255,.1);
 border-top-color:var(--gold);animation:sp 1s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.skel{height:12px;border-radius:8px;width:100%;max-width:420px;
 background:linear-gradient(90deg,rgba(255,255,255,.05),rgba(255,255,255,.12),rgba(255,255,255,.05));
 background-size:200% 100%;animation:sk 1.3s ease-in-out infinite}
@keyframes sk{0%{background-position:200% 0}100%{background-position:-200% 0}}
.empty{text-align:center;color:var(--dim);padding:30px 12px}
.empty h3{margin:0 0 8px;color:var(--txt)}
/* ---- forms (likes / vendor) ---- */
label{display:block;font-size:13.5px;color:var(--dim);margin:12px 0 5px}
/* 16px es el minimo de los campos, no una preferencia estetica: iOS hace zoom
   a toda la pagina cuando se enfoca un campo por debajo de esa medida. */
input,select,textarea{font:inherit;font-size:16px;width:100%;padding:13px 14px;border-radius:11px;
 border:1px solid var(--line2);background:rgba(6,8,14,.85);color:var(--txt)}
input:focus,select:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 3px rgba(230,193,105,.12)}
.check{display:flex;gap:10px;align-items:flex-start;margin-top:14px;font-size:13.5px;color:var(--dim)}
.check input{width:auto;min-width:22px;height:22px;padding:0;margin-top:2px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:560px){.grid2{grid-template-columns:1fr}}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--dim2);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.5px}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace;word-break:break-all}
.token{background:rgba(6,8,14,.8);border:1px dashed var(--gold);border-radius:11px;padding:13px;font-size:13.5px}
.note{border-left:3px solid var(--gold);background:rgba(230,193,105,.08);padding:11px 14px;
 border-radius:8px;font-size:13.5px;margin-bottom:12px}
.note.bad{border-left-color:var(--bad);background:rgba(224,122,139,.10)}
.note.ok{border-left-color:var(--ok);background:rgba(230,193,105,.09)}
.dim{color:var(--dim)}.dim2{color:var(--dim2)}
.small{font-size:12.5px}
.sq{border-left:3px solid var(--vio)}
footer.foot{border-top:1px solid var(--line);margin-top:14px;padding:12px 16px;
 color:var(--dim2);font-size:12.5px}
.footin{max-width:1160px;margin:0 auto;display:flex;flex-direction:column;gap:6px;
 text-align:center;align-items:center}
.footrow{display:flex;align-items:center;justify-content:center;gap:6px 14px;flex-wrap:wrap}
.footbrand{font-weight:800;font-size:12.5px;letter-spacing:.6px;color:var(--gold2);
 white-space:nowrap}
.footbrand b{color:var(--txt)}
.footlegal{justify-content:space-between;gap:10px;color:var(--dim2)}
.footnote{margin:0;color:var(--dim2);font-size:12.5px;line-height:1.4}
.footcopy{margin:0;color:#5B6068;font-size:11px;line-height:1.4}
/* Enlaces del pie: texto plano subrayado, nunca botones. El pie es una linea
   de servicio de dos renglones como maximo. */
.social{display:inline-flex;flex-wrap:wrap;gap:12px;margin:0}
.social a{color:var(--dim);font-size:12.5px;font-weight:600;text-decoration:underline;
 text-underline-offset:3px;text-decoration-color:rgba(230,193,105,.40);
 white-space:nowrap}
.social a:hover{color:var(--gold2);text-decoration-color:var(--gold2)}
.social a svg{display:none}
/* Chip del desarrollador: texto subrayado, sin caja. El relleno vertical sube
   el area tactil a 24 px, el minimo comodo para un dedo. */
.devtt{display:inline-flex;align-items:center;gap:6px;
 color:var(--dim);font-weight:700;font-size:12.5px;text-decoration:underline;
 text-underline-offset:3px;text-decoration-color:rgba(230,193,105,.45);
 white-space:nowrap;padding:5px 2px;min-height:24px}
.devtt:hover{color:var(--gold2);text-decoration-color:var(--gold2)}
.devtt svg{width:14px;height:14px;flex:0 0 auto;color:var(--gold2)}
.devtt .devt{font-variant-numeric:tabular-nums}
.devk{font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim2)}
@media(max-width:560px){
 /* En movil, marca + dev arriba y los enlaces debajo: dos filas, sin apilar
    cada enlace en su propio renglon. */
 .footrow{gap:8px 14px}
 .footbrand{flex:1 1 100%}
 .social{margin-left:0;gap:12px}
}
.sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;
 clip:rect(0 0 0 0);white-space:nowrap;border:0}
/* M72 — discreet sponsor slots. In normal flow only: no fixed position, no
   overlay, no z-index. They read as a quiet card, never a pop-up. */
.slot{position:relative;background:linear-gradient(180deg,rgba(28,28,33,.55),rgba(20,20,24,.60));
 border:1px dashed var(--line2);border-radius:var(--r-sm);padding:16px 18px;margin:18px 0;
 display:grid;gap:6px}
.slot .slabel{position:absolute;top:-9px;left:14px;background:var(--bg2);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:10.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
.slot .stitle{display:flex;align-items:center;gap:8px;margin:2px 0 0;font-weight:800;
 font-size:14.5px;color:var(--gold2)}
.slot .stitle svg{color:var(--gold);flex:0 0 auto}
.slot .stext{margin:0;color:var(--dim);font-size:12.5px}
.slot .scta{margin:6px 0 0}
.slot .scta a{color:var(--gold);font-weight:700;font-size:12.5px;text-decoration:none}
.slot .scta a:hover{text-decoration:underline}
/* Footer social bar: texto subrayado, no botones ni cajas. Con relleno vertical
   el area tactil llega a los 24 px minimos sin cambiar el aspecto del texto. */
.social{display:inline-flex;flex-wrap:wrap;gap:2px 12px;margin:0}
.social a{display:inline-flex;align-items:center;gap:6px;color:var(--dim);
 font-size:12.5px;font-weight:600;text-decoration:underline;text-underline-offset:3px;
 text-decoration-color:rgba(230,193,105,.40);white-space:nowrap;
 padding:5px 2px;min-height:24px}
.social a:hover{color:var(--gold2);text-decoration-color:var(--gold2)}
.social a svg{display:none}
/* M72 — premium card polish. Slightly stronger depth and a text-shadow on the
   name so it stays legible over a bright avatar. */
.pcard{position:relative}
.pname{text-shadow:0 2px 14px rgba(0,0,0,.55)}
.avatar{box-shadow:0 0 0 1px rgba(230,193,105,.20),0 14px 30px -18px rgba(0,0,0,.6)}
.item{transition:transform .14s,border-color .14s,box-shadow .14s;cursor:pointer}
.item:hover{transform:translateY(-3px);border-color:var(--line2);
 box-shadow:0 12px 26px rgba(0,0,0,.45)}
.item:focus-visible{outline:2px solid var(--vio2);outline-offset:2px}
@media(max-width:640px){.slot{padding:14px 14px}}

/* ------------ */
/* M75 — refinamiento visual. Bordes neon sutiles, tipografia nitida y una  */
/* composicion mas calmada. Solo CSS: no anade recursos ni scripts.          */
/* ------------ */
.emblem{width:38px;height:38px}

/* Hero mas ajustado: menos aire, mas foco. */
.hero{padding:24px 8px 8px}
/* Tarjeta de perfil: borde neon sutil y profundidad premium. */
.pcard{padding:20px;border-radius:var(--r);border:1px solid var(--line2);
 background:linear-gradient(180deg,rgba(28,28,33,.58),rgba(20,20,24,.64));
 box-shadow:var(--sh)}
.pname{letter-spacing:-.4px}
.avatar{box-shadow:0 0 0 1px rgba(230,193,105,.22),0 14px 30px -18px rgba(0,0,0,.6)}
/* Paneles y metricas: borde definido, brillo contenido. */
.panel{box-shadow:var(--sh)}
.stat,.gauge{border-color:var(--line2);box-shadow:none}
.stat .v{text-shadow:none}
.gauge .ring{box-shadow:0 10px 24px -18px rgba(0,0,0,.7)}
/* Inventario: borde neon al pasar el cursor. */
.item:hover{border-color:var(--line2);
 box-shadow:0 18px 34px -22px rgba(0,0,0,.75)}
/* Modales: borde neon y entrada suave. */
.modal .box{border-color:var(--line2);box-shadow:var(--sh)}
.modal.on .box{animation:pop .16s ease-out}
@keyframes pop{from{transform:translateY(6px) scale(.985);opacity:.6}to{transform:none;opacity:1}}
/* Botones y foco: brillo contenido. */
.btn{transition:transform .16s ease,box-shadow .16s ease,filter .16s ease;
 box-shadow:0 14px 30px -18px rgba(0,0,0,.7)}
.btn:hover{transform:translateY(-1px)}
.btn.vio{box-shadow:0 14px 30px -18px rgba(0,0,0,.7)}
.field input:focus{box-shadow:0 0 0 3px rgba(230,193,105,.14)}
/* Slots de patrocinio: mas discretos aun, sin ganar protagonismo. */
.slot:hover{border-color:var(--line2)}
h2,.galhead h2{letter-spacing:.2px}
/* M76 — Adsterra unit: same normal-flow contract as the house slots. Only
   rendered when the operator opts in; otherwise the markup is absent entirely. */
.adslot{position:relative;background:linear-gradient(180deg,rgba(28,28,33,.55),rgba(20,20,24,.60));
 border:1px dashed var(--line2);border-radius:var(--r-sm);padding:16px 18px;margin:18px 0;
 display:grid;gap:6px;min-height:60px}
.adslot .slabel{position:absolute;top:-9px;left:14px;background:var(--bg2);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;
 font-size:10.5px;letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
/* AdSense manual units: in-flow, compact, and absent when the fill is empty.
   :has is a progressive enhancement; the unit still stays small without it. */
.adslot.adsense-slot{padding:12px 14px;margin:14px 0;min-height:0}
.adsense-slot ins.adsbygoogle{display:block;min-height:0}
.adsense-slot:has(ins.adsbygoogle[data-ad-status="unfilled"]){display:none}
/* Unidad 120x50 del pie: centrada, sin caja ni overlay. Se oculta hasta que
   Google confirma que hay creatividad, para no dejar un hueco vacio. */
.footad{display:flex;flex-direction:column;align-items:center;gap:3px;margin:10px auto 2px;min-height:0}
.footad-label{font-size:9.5px;letter-spacing:1px;text-transform:uppercase;color:var(--dim2)}
.footad ins.adsbygoogle{display:inline-block;width:120px;height:50px}
.footad:has(ins.adsbygoogle:not([data-ad-status="filled"])){display:none}
/* M76 — result / status screen. A calm, high-contrast log: one row per fact,
   each with its icon, and a prominent status flag. */
.resultcard{position:relative;border:1px solid var(--line2);border-radius:var(--r);
 padding:24px 22px;background:linear-gradient(180deg,rgba(28,28,33,.58),rgba(20,20,24,.64));
 box-shadow:var(--sh)}
.rflag{display:inline-block;font-size:11px;letter-spacing:1.6px;text-transform:uppercase;
 font-weight:800;padding:5px 12px;border-radius:999px;margin-bottom:12px}
.rflag.ok{color:#1a1408;background:linear-gradient(92deg,var(--gold2),var(--gold))}
.rflag.warn{color:#1a1408;background:linear-gradient(92deg,var(--gold2),var(--gold))}
.rhead{font-size:26px;margin:0 0 14px;letter-spacing:-.4px;font-weight:800}
.rows{display:grid;gap:10px;margin:16px 0 6px}
.rrow{display:grid;grid-template-columns:34px 1fr auto;align-items:center;gap:12px;
 background:var(--panel2);border:1px solid var(--line2);border-radius:var(--r-sm);
 padding:13px 15px}
.ric{display:grid;place-items:center;width:34px;height:34px;border-radius:50%;
 border:1px solid var(--line2);background:rgba(230,193,105,.06);color:var(--gold2)}
.ric svg{width:17px;height:17px}
.rlabel{font-size:12.5px;letter-spacing:1.2px;text-transform:uppercase;color:var(--dim2);
 font-weight:700}
.rval{font-size:20px;font-weight:800;color:var(--gold2);font-family:ui-monospace,Menlo,Consolas,monospace}
.rval.na{color:var(--dim2);font-size:14.5px;font-family:inherit}
/* M85 — banda antes/despues. Solo se dibuja con dos contadores medidos; el
   resto del tiempo dice por que no hay numero en vez de fabricar un delta. */
.rdelta{display:flex;align-items:center;justify-content:center;gap:14px;flex-wrap:wrap;
 margin:14px 0 4px;padding:16px 18px;border:1px solid var(--line2);border-radius:var(--r);
 background:linear-gradient(135deg,rgba(230,193,105,.10),rgba(230,193,105,.02));
 box-shadow:inset 0 0 0 1px rgba(230,193,105,.06)}
.rdslot{display:flex;flex-direction:column;align-items:center;gap:2px;min-width:88px}
.rdk{font-size:11px;letter-spacing:1.4px;text-transform:uppercase;color:var(--dim2);
 font-weight:700}
.rdv{font-size:26px;font-weight:800;color:var(--txt);
 font-family:ui-monospace,Menlo,Consolas,monospace}
.rdarrow{color:var(--gold2);font-size:20px;opacity:.8}
.rdbadge{font-size:15px;font-weight:800;padding:4px 13px;border-radius:999px;
 font-family:ui-monospace,Menlo,Consolas,monospace;letter-spacing:.4px}
.rdbadge.up{color:#1a1408;background:linear-gradient(92deg,var(--gold2),var(--gold));
 box-shadow:0 0 16px rgba(240,215,155,.35)}
.rdbadge.down{color:#1a0808;background:linear-gradient(92deg,#e69a9a,#c96a6a)}
.rdbadge.flat{color:#1a1408;background:linear-gradient(92deg,var(--gold2),var(--gold))}
.rdelta.na{display:block;background:rgba(255,255,255,.02);border-style:dashed}
.rdna{margin:0;color:var(--dim2);font-size:12.5px;text-align:center;line-height:1.5}
.rdna b{color:var(--txt)}
.meta{display:flex;flex-wrap:wrap;gap:8px 18px;margin-top:16px;padding-top:14px;
 border-top:1px solid var(--line);font-size:12.5px;color:var(--dim2)}
.meta b{color:var(--txt);font-weight:600}
/* M76 — glassmorphism: cristal esmerilado en paneles y tarjetas, como la
   referencia. Solo se intensifica el desenfoque ya presente; no se anade
   ningun recurso, script ni fuente externa. */
.panel,.resultcard,.pcard,.stat,.gauge,.slot,.adslot{
 -webkit-backdrop-filter:blur(14px) saturate(140%);
 backdrop-filter:blur(14px) saturate(140%)}
/* Movil de gama baja: el desenfoque a pantalla completa al hacer scroll
   provoca jank en GPU modestas. Donde no hay ``backdrop-filter``, los paneles
   caen a un fondo opaco equivalente en vez de quedar translucidos y sucios. */
@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){
 .panel,.resultcard,.pcard,.stat,.gauge,.slot,.adslot{background:#14100a}
}
/* Acento neon cian en los bordes activos y el foco, junto al dorado. */
.field input:focus{border-color:var(--neon);box-shadow:0 0 0 3px rgba(230,193,105,.12)}
.chip.on{color:var(--neon2);border-color:rgba(230,193,105,.5);
 background:rgba(230,193,105,.10)}
@media(prefers-reduced-motion:reduce){
 .modal.on .box{animation:none}
 .item{transition:none}
}
/* ------------ */
/* Bridge: markup shared with the admin panel.                        */
/* The admin pages are built from generic classes (.card, .row, .grid, */
/* .pager) that predate this stylesheet. They are defined here so the  */
/* panel looks native on the premium palette instead of carrying a     */
/* second, older theme of its own.                                    */
/* ------------ */
/* Base elements the admin markup relies on but the premium shell declares
   only for its own components. Sized to match the premium scale. */
h1{font-size:20px;margin:0 0 10px}
h3{font-size:15px;margin:0 0 8px}
p{margin:0 0 10px}
ul{margin:0 0 10px;padding-left:20px}
li{margin:2px 0}
button{font:inherit;width:100%;padding:11px 12px;border-radius:9px;
border:1px solid var(--line);background:var(--gold);color:#1a1408;font-weight:700;
cursor:pointer;margin-top:12px}
button.ghost{background:transparent;color:var(--txt);border:1px solid var(--line)}
button.danger{background:var(--bad);color:#1a0f12}
button:disabled{opacity:.5;cursor:not-allowed}
.right{text-align:right}
/* WCAG 2.5.8: interactive targets should be at least 24x24 CSS pixels. */
header a,.card>a{display:inline-block;min-height:24px;line-height:24px}
input[type=checkbox]{width:24px;height:24px;min-width:24px;padding:0;
flex:0 0 auto;margin-top:1px}
.card,.panel{background:var(--panel);border:1px solid var(--line);
border-radius:var(--r-sm);padding:16px;margin-bottom:14px}
/* ---- Alas de color: fondo difuminado de las cajas sin imagen ----
   Cada caja lleva un halo radial tenue detras de su contenido. El halo se pinta
   con ``z-index:-1`` y ``isolation:isolate``: queda por encima del fondo de la
   tarjeta pero por debajo del texto, asi que nunca tapa nada. El degradado se
   desvanece antes del borde, de modo que no hace falta recortar la caja (y no
   se cortan los desplegables que viven dentro de algunas tarjetas).
   El tono se elige con ``--wing``; si una caja no dice nada, hereda el dorado. */
.card,.panel,.gxcard,.pcard,.plan,.appcard,.acard,.pact,.pstat,.apicard,.receipt{
 position:relative;isolation:isolate}
.card::before,.panel::before,.gxcard::before,.pcard::before,.plan::before,
.appcard::before,.acard::before,.pact::before,.pstat::before,.apicard::before{
 content:"";position:absolute;inset:0;z-index:-1;border-radius:inherit;
 pointer-events:none;background:var(--wing,none)}
.card.receipt::before,.card.receipt::after{content:none}
/* Tonos disponibles. Son deliberadamente suaves: el halo acompaña a la caja, no
   compite con el texto ni con el boton. */
.wing-gold{--wing:radial-gradient(120% 130% at 12% 0%,rgba(230,193,105,.16),transparent 62%),
 radial-gradient(100% 120% at 100% 100%,rgba(230,193,105,.07),transparent 60%)}
.wing-warm{--wing:radial-gradient(120% 130% at 88% 0%,rgba(232,163,61,.14),transparent 62%),
 radial-gradient(110% 120% at 0% 100%,rgba(201,163,77,.07),transparent 60%)}
.wing-neon{--wing:radial-gradient(120% 130% at 50% 0%,rgba(240,215,155,.15),transparent 64%),
 radial-gradient(100% 120% at 10% 100%,rgba(230,193,105,.06),transparent 60%)}
.wing-cyan{--wing:radial-gradient(120% 130% at 85% 5%,rgba(230,193,105,.14),transparent 62%),
 radial-gradient(110% 120% at 0% 100%,rgba(230,193,105,.06),transparent 60%)}
.wing-violet{--wing:radial-gradient(120% 130% at 15% 0%,rgba(176,138,60,.15),transparent 62%),
 radial-gradient(110% 120% at 100% 100%,rgba(200,150,220,.07),transparent 60%)}
.wing-rose{--wing:radial-gradient(120% 130% at 90% 0%,rgba(224,122,139,.13),transparent 62%),
 radial-gradient(110% 120% at 0% 100%,rgba(224,122,139,.05),transparent 60%)}
.wing-emerald{--wing:radial-gradient(120% 130% at 10% 0%,rgba(110,196,164,.13),transparent 62%),
 radial-gradient(110% 120% at 100% 100%,rgba(110,196,164,.05),transparent 60%)}
.wing-slate{--wing:radial-gradient(120% 130% at 50% 0%,rgba(150,170,200,.12),transparent 64%),
 radial-gradient(110% 120% at 100% 100%,rgba(150,170,200,.05),transparent 60%)}
/* Sin clase: las cajas de una misma columna rotan de tono para que la pagina no
   se vea monocroma. El rotado es por posicion, asi que no hay que tocar las
   plantillas una a una. */
.wrap>.card,.wrap>.panel,.wrap-app>.card,.wrap-app>.panel{
 --wing:radial-gradient(120% 130% at 12% 0%,rgba(230,193,105,.14),transparent 62%),
  radial-gradient(110% 120% at 100% 100%,rgba(230,193,105,.05),transparent 60%)}
.wrap>*:nth-child(5n+2).card,.wrap>*:nth-child(5n+2).panel,
.wrap-app>*:nth-child(5n+2).card,.wrap-app>*:nth-child(5n+2).panel{
 --wing:radial-gradient(120% 130% at 85% 5%,rgba(230,193,105,.13),transparent 62%),
  radial-gradient(110% 120% at 0% 100%,rgba(230,193,105,.05),transparent 60%)}
.wrap>*:nth-child(5n+3).card,.wrap>*:nth-child(5n+3).panel,
.wrap-app>*:nth-child(5n+3).card,.wrap-app>*:nth-child(5n+3).panel{
 --wing:radial-gradient(120% 130% at 12% 0%,rgba(110,196,164,.12),transparent 62%),
  radial-gradient(110% 120% at 100% 100%,rgba(110,196,164,.05),transparent 60%)}
.wrap>*:nth-child(5n+4).card,.wrap>*:nth-child(5n+4).panel,
.wrap-app>*:nth-child(5n+4).card,.wrap-app>*:nth-child(5n+4).panel{
 --wing:radial-gradient(120% 130% at 88% 0%,rgba(232,163,61,.12),transparent 62%),
  radial-gradient(110% 120% at 0% 100%,rgba(201,163,77,.05),transparent 60%)}
.wrap>*:nth-child(5n+5).card,.wrap>*:nth-child(5n+5).panel,
.wrap-app>*:nth-child(5n+5).card,.wrap-app>*:nth-child(5n+5).panel{
 --wing:radial-gradient(120% 130% at 15% 0%,rgba(200,150,220,.11),transparent 62%),
  radial-gradient(110% 120% at 100% 100%,rgba(200,150,220,.05),transparent 60%)}
/* La consola ya rotula sus propias cajas: ahi el halo solo añade textura. */
body[data-shell="app"] .appcard::before{opacity:.75}
body[data-shell="app"] .gxcard::before{opacity:.6}
/* Los botones anchos de una caja sin imagen tambien llevan su halo, para que el
   pie de la tarjeta no quede plano. */
.card .btn.sec{position:relative;isolation:isolate}
.card .btn.sec::before{content:"";position:absolute;inset:0;z-index:-1;border-radius:inherit;
 pointer-events:none;background:var(--wing,radial-gradient(120% 160% at 50% 0%,
 rgba(230,193,105,.10),transparent 70%))}
/* Banda grafica que abre la primera caja de una pagina del menu. La mascara
   radial desvanece los cuatro bordes del dibujo sobre el fondo de la tarjeta,
   de modo que la imagen no termina en un corte recto. */
.banner-art{position:relative;margin:-16px -16px 14px;border-radius:var(--r-sm) var(--r-sm) 0 0;
 overflow:hidden;background:
  radial-gradient(120% 90% at 50% 0%,rgba(230,193,105,.14),transparent 70%),
  linear-gradient(180deg,#161a1f,#0c0e11);border-bottom:1px solid var(--line)}
.banner-art svg{display:block;width:100%;height:132px;
 -webkit-mask-image:radial-gradient(125% 125% at 50% 45%,#000 52%,transparent 100%);
 mask-image:radial-gradient(125% 125% at 50% 45%,#000 52%,transparent 100%)}
@media(max-width:560px){.banner-art svg{height:112px}}
/* La consola tiene su propio relleno de tarjeta (``.appcard``), distinto del
   ``.card``/``.panel`` de las paginas publicas, asi que la banda se pega a sus
   bordes con su propio margen negativo. */
body[data-shell="app"] .appcard .banner-art{margin:-14px -14px 12px}
body[data-shell="app"] .appcard .banner-art svg{height:118px}
/* ---- Mi perfil (M88) ---- */
/* M89: perfil tipo red social */
/* Portada a sangre con el avatar circular montado encima. El anillo neon es un
   anillo real (dos sombras), no un borde: asi el recorte circular del SVG no
   queda recortado por un borde cuadrado. */
.pfw{max-width:720px}
/* Las tarjetas del perfil se apilan; la rejilla de dos columnas de .pcard
   pertenece al perfil antiguo y dejaba el selector de avatares en una sola. */
.pfw .pcard{display:block}
.pfhero{margin-top:12px;border-radius:var(--r);overflow:hidden;border:1px solid var(--line);
 background:linear-gradient(180deg,rgba(28,28,33,.72),rgba(16,17,20,.9));
 box-shadow:var(--sh)}
.pfcover{position:relative;aspect-ratio:3/1;overflow:hidden;background:#0d0f12}
.pfcover .covsvg{position:absolute;inset:0;width:100%;height:100%;display:block}
.pfcover-veil{position:absolute;inset:0;pointer-events:none;
 background:linear-gradient(180deg,transparent 45%,rgba(10,11,14,.55) 100%)}
.pfcover-tag{position:absolute;right:10px;top:10px;font-size:11px;font-weight:700;
 letter-spacing:.14em;text-transform:uppercase;color:var(--goldw);
 padding:4px 9px;border-radius:999px;background:rgba(10,11,14,.55);
 border:1px solid rgba(230,193,105,.35);backdrop-filter:blur(3px)}
.pfid{position:relative;display:flex;align-items:flex-end;gap:14px;
 padding:0 18px;margin-top:-48px}
.pfav{flex:0 0 auto;line-height:0;border-radius:50%;position:relative;
 /* Anillo neon: halo interior calido, borde dorado fino y sombra de profundidad.
    Dos capas de suavizado dan el efecto de cristal sin un borde duro. */
 box-shadow:0 0 0 3px rgba(10,11,14,.92),
            0 0 0 4.5px rgba(230,193,105,.75),
            0 0 22px 2px rgba(230,193,105,.42),
            0 18px 38px -14px rgba(0,0,0,.85);
 background:radial-gradient(circle at 50% 35%,#1b2026,#0b0d10)}
.pfav .avsvg{display:block;border-radius:50%}
.pfwho{min-width:0;padding-bottom:8px;flex:1 1 auto}
.pfname{display:flex;align-items:baseline;gap:9px;flex-wrap:wrap;margin:0;
 font-family:var(--fcond);font-size:30px;line-height:1.05;font-weight:800;
 letter-spacing:.5px;text-shadow:0 3px 18px rgba(0,0,0,.6)}
.pfhandle{font-family:var(--fbody);font-size:var(--t-sm);font-weight:600;
 color:var(--dim2);letter-spacing:0}
/* Medalla de rango en la cabecera del perfil: es el unico sitio donde se pinta
   el rango de actividad, para que el feed quede limpio. */
.pfrank{margin:7px 0 0}
.pfrank .gx-rankbadge{font-size:11px;padding:2px 9px 2px 6px}
.pfmeta{margin:6px 0 0;font-size:12.5px;color:var(--dim)}
.pffull{margin:3px 0 0;font-size:12.5px;color:var(--dim2)}
.pfbio{margin:14px 18px 0;font-size:13.5px;line-height:1.6;color:var(--txt);
 border-left:2px solid rgba(230,193,105,.45);padding-left:12px}
.pfbio.factory{color:var(--dim)}
.pfstats{display:grid;grid-template-columns:repeat(4,1fr);gap:9px;
 padding:16px 18px 18px}
.pfstats .pstat{margin:0}
/* Fila de contadores sociales, sobre la de creditos. Rejilla fluida: el perfil
   privado pinta 3 numeros y el publico 4, y con columnas fijas la cuarta caia
   sola a una fila huerfana. ``auto-fit`` reparte lo que haya sin dejar huecos. */
.pfsocial{display:grid;grid-template-columns:repeat(auto-fit,minmax(88px,1fr));gap:9px;
 padding:14px 18px 0}
.pfsocial .pstat{margin:0;border-color:rgba(230,193,105,.28);
 background:linear-gradient(180deg,rgba(230,193,105,.07),rgba(20,20,24,.55))}
/* Perfil publico de otra cuenta: acciones (seguir) y lista de publicaciones.
   El perfil privado no usa estas dos piezas. */
.pfactions{display:flex;gap:9px;padding:14px 18px 0;flex-wrap:wrap}
.pfactions form{margin:0}
/* Encabezado de seccion del perfil (p. ej. "Publicaciones"). El perfil publico
   lo usaba como ``.gx-sub`` suelto, sin el margen ni el filete que separan la
   seccion de la cabecera; aqui comparte un solo estilo en las dos variantes. */
.pfsec{margin:20px 0 0;padding-bottom:9px;font-family:var(--fcond);
 font-size:var(--t-h2);font-weight:800;letter-spacing:.3px;color:#f6e6bd;
 border-bottom:1px solid var(--line)}
.gx-posts{display:flex;flex-direction:column;gap:14px;margin-top:12px}
@media(max-width:560px){
 .pfstats{grid-template-columns:repeat(2,1fr)}
 .pfsocial{padding:12px 14px 0}
 .pfid{gap:12px;padding:0 14px;margin-top:-40px}
 .pfname{font-size:26px}
 .pfbio{margin:12px 14px 0}
}
/* Rejilla de portadas: 2 columnas, cada una con su boton POST. */
.covgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.covcell{margin:0}
.covcell button{display:flex;flex-direction:column;gap:8px;width:100%;padding:0;
 border:1px solid var(--line);border-radius:var(--r-sm);background:var(--nav-item);
 color:var(--dim);cursor:pointer;overflow:hidden;font:inherit;
 transition:transform .14s,border-color .14s,color .14s}
.covcell button:hover{transform:translateY(-2px);border-color:var(--gold2);color:var(--txt)}
.covcell .covsvg{display:block;width:100%;height:auto;aspect-ratio:3/1}
.covcell .covnm{font-size:12.5px;font-weight:700;padding:0 8px 9px;letter-spacing:.2px}
.covcell.on button{border-color:var(--gold2);color:var(--gold2);
 box-shadow:0 0 0 1px rgba(230,193,105,.4),0 0 18px -4px rgba(230,193,105,.5)}
@media(max-width:420px){.covgrid{grid-template-columns:1fr}}
.bioform{margin:0}
.bioform textarea{width:100%;box-sizing:border-box;resize:vertical;min-height:84px;
 padding:11px 12px;border-radius:var(--r-sm);border:1px solid var(--line2);
 background:rgba(5,8,11,.55);color:var(--txt);font:inherit;font-size:13.5px;
 line-height:1.55}
.bioform textarea:focus{outline:none;border-color:var(--gold2);
 box-shadow:0 0 0 3px rgba(230,193,105,.16)}
.bioform .pbtn{margin-top:10px}
/* Ficha de jugador: rejilla de dos columnas en escritorio, una en movil. */
.pfgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.pfcell{display:flex;flex-direction:column;gap:6px;min-width:0}
.pfcell label{display:flex;align-items:center;gap:6px;font-size:11px;font-weight:700;
 letter-spacing:.08em;text-transform:uppercase;color:var(--dim2)}
.pfcell label svg{width:14px;height:14px;color:var(--gold3)}
.pfcell select,.pfcell input{width:100%;box-sizing:border-box;padding:10px 11px;
 border-radius:var(--r-sm);border:1px solid var(--line2);background:rgba(5,8,11,.55);
 color:var(--txt);font:inherit;font-size:13.5px}
.pfcell select{appearance:none;cursor:pointer;
 background-image:linear-gradient(45deg,transparent 50%,var(--dim2) 50%),
                  linear-gradient(135deg,var(--dim2) 50%,transparent 50%);
 background-position:calc(100% - 16px) 50%,calc(100% - 11px) 50%;
 background-size:5px 5px,5px 5px;background-repeat:no-repeat;padding-right:32px}
.pfcell select:focus,.pfcell input:focus{outline:none;border-color:var(--gold2);
 box-shadow:0 0 0 3px rgba(230,193,105,.16)}
.pfform .pbtn{margin-top:12px}
@media(max-width:460px){.pfgrid{grid-template-columns:1fr}}
/* Chips de la ficha: solo los campos rellenos, bajo la descripcion. */
.pfchips{display:flex;flex-wrap:wrap;gap:7px;list-style:none;margin:12px 18px 0;
 padding:0}
.pfchip{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;
 border-radius:999px;border:1px solid rgba(230,193,105,.28);
 background:rgba(230,193,105,.07);font-size:12.5px;color:var(--dim)}
.pfchip svg{width:13px;height:13px;color:var(--gold3)}
.pfchip-k{text-transform:uppercase;letter-spacing:.08em;font-size:10.5px;
 font-weight:700;color:var(--dim2)}
.pfchip b{color:var(--goldw);font-weight:700}
@media(max-width:560px){.pfchips{margin:12px 14px 0}}
/* fin M89 */
.phero{display:flex;align-items:center;gap:15px;padding:16px;border-radius:var(--r);
 border:1px solid var(--line2);background:var(--grad-warm);
 box-shadow:0 3px 10px rgba(0,0,0,.5)}
.pav{position:relative;flex:0 0 auto;line-height:0;border-radius:22px;
 box-shadow:0 0 0 1px rgba(230,193,105,.35),0 6px 18px -8px rgba(0,0,0,.9)}
.pav .avsvg{display:block;border-radius:22px}
.pwho{min-width:0}
.pkick{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--dim2);
 font-weight:800}
.ptitle{margin:2px 0 3px;font-family:var(--fcond);font-size:30px;line-height:1;
 font-weight:800;letter-spacing:.5px}
.psub{margin:0;font-size:12.5px;color:var(--dim)}
.pstats{display:grid;grid-template-columns:repeat(3,1fr);gap:9px;margin-top:12px}
.pstat{display:flex;flex-direction:column;align-items:center;gap:3px;padding:12px 6px;
 border-radius:var(--r-sm);border:1px solid var(--line);background:var(--nav-item);
 text-align:center;min-width:0}
.pstat .pk{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--dim2);
 font-weight:700}
.pstat .pv{font-size:18px;font-weight:800;font-family:var(--fcond);letter-spacing:.4px}
.pstat .pv.gold{color:var(--gold2)}
.pstat .pv.neon{color:var(--neon)}
.pcard{margin-top:12px;padding:15px;border-radius:var(--r);border:1px solid var(--line);
 background:var(--card2)}
.pcard .phead{display:flex;align-items:center;justify-content:space-between;gap:10px;
 margin-bottom:9px}
.pcard .phead h2{margin:0;font-size:14.5px;font-weight:800;letter-spacing:.2px}
.ptag{font-size:11px;font-weight:700;padding:4px 9px;border-radius:999px;
 color:var(--gold2);border:1px solid rgba(230,193,105,.4);background:rgba(230,193,105,.09);
 white-space:nowrap}
.pdim{margin:0 0 10px;font-size:12.5px;color:var(--dim)}
.ptag.free{color:var(--ok);border-color:rgba(79,209,165,.4);background:rgba(79,209,165,.10)}
.pbar{height:8px;border-radius:999px;overflow:hidden;background:rgba(5,8,11,.6);
 border:1px solid var(--line)}
.pbar>span{display:block;height:100%;border-radius:999px;
 background:linear-gradient(90deg,var(--gold2),#ffd777);
 box-shadow:0 0 10px -2px var(--gold2)}
.ptiers{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.ptier{display:flex;flex-direction:column;gap:2px;padding:10px 9px;border-radius:var(--r-sm);
 border:1px solid var(--line);background:var(--nav-item);text-decoration:none;
 color:var(--dim);transition:border-color .18s,transform .18s}
.ptier:hover{border-color:var(--gold2);transform:translateY(-1px);text-decoration:none}
.ptier b{font-size:12.5px;color:var(--txt)}
.ptier span{font-size:15px;font-weight:800;font-family:var(--fcond);color:var(--gold2)}
.ptier i{font-style:normal;font-size:11px;color:var(--dim2)}
@media(max-width:420px){.ptiers{grid-template-columns:1fr}}
.ptable{display:flex;flex-direction:column}
.prow{display:flex;align-items:center;justify-content:space-between;gap:12px;
 padding:9px 0;border-top:1px solid var(--line);font-size:13.5px}
.prow:first-child{border-top:0}
.prow .pk{color:var(--dim);flex:0 0 auto}
.prow .pval{font-weight:700;text-align:right;overflow:hidden;text-overflow:ellipsis;
 white-space:nowrap;min-width:0}
/* Coleccion de avatares: cada celda es un formulario POST, no un boton JS. */
.avg{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.avcell{margin:0}
.avcell button{display:flex;flex-direction:column;align-items:center;gap:7px;width:100%;
 padding:11px 6px;border-radius:14px;cursor:pointer;color:var(--dim);
 border:1px solid var(--line);background:var(--nav-item);
 transition:border-color .18s,transform .18s,box-shadow .18s,color .18s}
.avcell button:hover{transform:translateY(-2px);color:var(--txt)}
.noir-shelf-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.noir-chip{display:flex;flex-direction:column;align-items:center;gap:5px;margin:0;
 padding:10px 6px;border:1px solid var(--line);border-radius:14px;
 background:linear-gradient(180deg,rgba(32,33,39,.86),rgba(12,13,17,.96));text-align:center}
.noir-chip-img{width:56px;height:56px;object-fit:contain;filter:drop-shadow(0 6px 12px rgba(0,0,0,.55))}
.noir-chip figcaption{display:flex;flex-direction:column;gap:1px;min-width:0}
.noir-chip b{font-size:11.5px;line-height:1.15;color:var(--txt)}
.noir-chip span{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--dim2)}
@media(max-width:520px){.noir-shelf-grid{grid-template-columns:repeat(4,minmax(0,1fr));gap:7px}
 .noir-chip{padding:8px 3px}.noir-chip-img{width:44px;height:44px}
 .noir-chip b{font-size:10px}}
.avcell .avsvg{width:44px;height:44px;display:block;border-radius:20px;
 transition:filter .2s}
.avcell button:hover .avsvg{filter:drop-shadow(0 0 9px rgba(255,255,255,.28))}
.avcell .avnm{font-size:12.5px;font-weight:700;letter-spacing:.2px}
.avcell.on button{border-color:var(--gold2);color:var(--gold2);
 box-shadow:0 0 0 1px rgba(230,193,105,.35),0 6px 16px -10px var(--gold2)}
.avcell.on .avsvg{filter:drop-shadow(0 0 8px rgba(230,193,105,.55))}
/* Muestra de marco: un anillo del color de la coleccion con el halo dentro.
   Es un adorno de la rejilla, no un avatar: solo comunica el color elegido. */
.avfrm{width:44px;height:44px;border-radius:50%;display:grid;place-items:center;
 background:radial-gradient(circle at 50% 35%,#241d10,#14100a)}
.avfrm-in{width:26px;height:26px;border-radius:50%;display:block;opacity:.85}
.avfrm-off{box-shadow:inset 0 0 0 1.5px rgba(255,255,255,.14)}
/* Marco de recompensa bloqueado: se ve la muestra y como se gana, pero no es
   un boton. El candado va en la etiqueta, no encima del aro. */
.avcell.locked{display:flex;flex-direction:column;align-items:center;gap:7px;
 padding:11px 6px;border-radius:14px;color:var(--dim2);
 border:1px dashed rgba(185,140,255,.35);
 background:linear-gradient(180deg,rgba(185,140,255,.06),rgba(0,0,0,.18))}
.avcell.locked .avnm{font-size:12.5px;font-weight:700;color:var(--dim)}
.avcell.locked .avlock{display:inline-flex;align-items:center;gap:4px;
 font-size:10.5px;line-height:1.3;text-align:center;color:#b98cff}
.avcell.locked .avlock svg{width:11px;height:11px}
.avcell.locked.on{border-style:solid;border-color:var(--gold2);
 box-shadow:0 0 0 1px rgba(230,193,105,.35),0 6px 16px -10px var(--gold2)}
/* Marca de "elegido" sobre la celda activa: un punto dorado con el visto.
   Va en CSS y no en el marcado para que el POST que guarda la clave siga
   siendo el unico contrato entre la rejilla y el servidor. */
.avcell.on button,.covcell.on button{position:relative}
.avcell.on button::after,.covcell.on button::after{
 content:"✓";position:absolute;top:7px;right:7px;width:19px;height:19px;
 display:grid;place-items:center;border-radius:50%;font-size:12.5px;font-weight:800;
 color:#231703;background:var(--grad-button);
 border:1px solid rgba(255,241,177,.6);box-shadow:0 4px 12px -4px rgba(0,0,0,.8)}
@media(max-width:420px){.avg{grid-template-columns:repeat(2,1fr)}}
.pacts{display:grid;grid-template-columns:repeat(2,1fr);gap:9px}
.pact{display:flex;align-items:center;gap:10px;padding:12px;border-radius:var(--r-sm);
 border:1px solid var(--line);background:var(--nav-item);color:var(--txt);
 font-size:12.5px;font-weight:700;text-decoration:none;
 transition:border-color .18s,background .18s,transform .18s}
.pact:hover{border-color:var(--gold2);background:rgba(230,193,105,.08);
 text-decoration:none;transform:translateY(-1px)}
.pact .pic{display:grid;place-items:center;width:32px;height:32px;border-radius:10px;
 flex:0 0 auto;color:var(--gold2);background:rgba(230,193,105,.09);
 border:1px solid rgba(230,193,105,.28)}
.pact .pic svg{width:17px;height:17px}
.plist{list-style:none;margin:0;padding:0}
.plit{display:flex;align-items:center;justify-content:space-between;gap:12px;
 padding:9px 0;border-top:1px solid var(--line);font-size:12.5px}
.plit:first-child{border-top:0}
.plit.empty{color:var(--dim);display:block;line-height:1.5}
.plit .plr{color:var(--dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.plit .pla{font-weight:800;font-family:var(--fcond);font-size:14.5px;letter-spacing:.4px}
.plit .pla.ok{color:var(--ok)}
.plit .pla.warn{color:#ffd166}
.plink{font-size:12.5px;font-weight:700;color:var(--gold2);text-decoration:none}
.pbtn{display:inline-flex;align-items:center;justify-content:center;gap:9px;width:100%;
 padding:13px;border-radius:var(--r-sm);cursor:pointer;font:inherit;font-size:13.5px;
 font-weight:800;border:1px solid var(--line2);background:var(--nav-item);color:var(--txt);
 transition:border-color .18s,background .18s,color .18s}
.pbtn svg{width:17px;height:17px}
.pbtn.danger{color:#ff9aa8;border-color:rgba(255,107,138,.4)}
.pbtn.danger:hover{background:rgba(255,107,138,.12);border-color:#ff6b8a}
.pcard.pout{margin-bottom:6px}
/* Sombreado difuminado delgado y colorido en los iconos del armazon. Cada
   superficie define su tono; el halo es tenue a proposito para no ensuciar. */
.gxi svg,.pic svg,.pact .pic svg{
 filter:drop-shadow(0 0 4px color-mix(in srgb,currentColor 55%,transparent))}
/* Entrada suave al cambiar de pagina o de pantalla. ``prefers-reduced-motion``
   la desactiva: la accesibilidad manda sobre la decoracion. */
@keyframes pagein{from{opacity:0;transform:translateY(9px)}to{opacity:1;transform:none}}
@keyframes screenin{from{opacity:0;transform:translateY(7px) scale(.995)}to{opacity:1;transform:none}}
.wrap,.wrap-app,.hero,.screen.active{animation:pagein .42s cubic-bezier(.22,.61,.36,1) both}
.screen.active{animation-name:screenin}
.appcard,.panel,.card,.gxcard,.pcard,.pstat,.plan,.pact,.gxlink,.avcell{
 animation:cardin .5s cubic-bezier(.22,.61,.36,1) both}
@keyframes cardin{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.appcard:nth-child(2),.pstat:nth-child(2),.gxlink:nth-child(2),.avcell:nth-child(2),
.pact:nth-child(2),.plan:nth-child(2){animation-delay:.05s}
.appcard:nth-child(3),.pstat:nth-child(3),.gxlink:nth-child(3),.avcell:nth-child(3),
.pact:nth-child(3),.plan:nth-child(3){animation-delay:.1s}
.appcard:nth-child(4),.gxlink:nth-child(4),.avcell:nth-child(4),.pact:nth-child(4),
.plan:nth-child(4){animation-delay:.15s}
.gxlink:nth-child(5),.avcell:nth-child(5){animation-delay:.2s}
.avcell:nth-child(6){animation-delay:.25s}
a,button,input,select,textarea{transition:color .16s,border-color .16s,background-color .16s}
@media (prefers-reduced-motion:reduce){
 .wrap,.wrap-app,.hero,.screen.active,.appcard,.panel,.card,.gxcard,.pcard,.pstat,
 .plan,.pact,.gxlink,.avcell{animation:none}
 a,button,input,select,textarea{transition:none}
}
/* ---- Acceso y alta (M88 / M101): una sola tarjeta, con el borde vivo y el
   formulario como protagonista. Los campos llevan icono y el foco dibuja un
   halo tenue; el resto de la pagina queda deliberadamente en silencio. ---- */
.authwrap{max-width:470px;margin:0 auto;padding:22px 16px 44px}
/* Cristal profundo (M106): fondo obsidiana translucido con desenfoque real. El
   borde interior claro simula el canto del vidrio y el halo dorado de la
   esquina da profundidad sin salir de la paleta de marca. */
.authcard{position:relative;overflow:hidden;padding:26px 22px 24px;border-radius:24px;
 border:1px solid rgba(230,193,105,.20);
 background:linear-gradient(168deg,rgba(30,28,22,.82),rgba(10,11,14,.92) 68%);
 backdrop-filter:blur(16px) saturate(1.2);
 -webkit-backdrop-filter:blur(16px) saturate(1.2);
 box-shadow:0 30px 70px -34px rgba(0,0,0,.98),
  inset 0 1px 0 rgba(255,255,255,.06),0 0 0 1px rgba(255,255,255,.02)}
.authcard::before{content:"";position:absolute;inset:-1px -1px auto;height:2px;
 background:linear-gradient(90deg,transparent,var(--gold2),transparent);opacity:.9}
.authcard::after{content:"";position:absolute;top:-80px;right:-70px;width:220px;height:220px;
 border-radius:50%;pointer-events:none;
 background:radial-gradient(circle,rgba(230,193,105,.20),transparent 66%)}
.authhead{position:relative;text-align:center;margin-bottom:18px}
.authemblem{position:relative;display:grid;place-items:center;width:60px;height:60px;
 margin:0 auto 12px;border-radius:20px;color:var(--gold2);
 border:1px solid rgba(230,193,105,.34);background:rgba(230,193,105,.08);
 box-shadow:0 0 26px -6px var(--gold2),inset 0 1px 0 rgba(255,255,255,.08);
 animation:authPulse 3.4s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
.authemblem svg{width:28px;height:28px}
@keyframes authPulse{0%,100%{box-shadow:0 0 22px -8px var(--gold2),
 inset 0 1px 0 rgba(255,255,255,.08)}50%{box-shadow:0 0 34px -4px var(--gold2),
 inset 0 1px 0 rgba(255,255,255,.08)}}
.authhead h1{margin:0 0 6px;font-family:var(--fcond);font-size:34px;line-height:1;
 font-weight:800;letter-spacing:.5px}
.authhead p{margin:0;font-size:13.5px;color:var(--dim);line-height:1.5}
/* ---- Alta premium (M101) ------------
   La tarjeta de registro era la mas pobre del sitio: un titulo y cuatro
   campos apilados. Aqui gana jerarquia sin cambiar de tema: una chapa con el
   bono real, el formulario en dos columnas donde cabe, y una barra de
   requisitos que informa antes de enviar. Nada de esto inventa un dato: el
   bono sale de la configuracion y los requisitos se comprueban en el servidor. */
.authhero{position:relative;text-align:center;margin-bottom:16px}
.authbadge{display:inline-flex;align-items:center;gap:8px;margin-bottom:12px;
 padding:6px 13px 6px 7px;border-radius:999px;font-size:12px;font-weight:800;
 letter-spacing:.04em;color:#241a02;
 background:linear-gradient(92deg,#ffe9b8,#e6c169 55%,#c9a34d);
 box-shadow:0 10px 24px -14px rgba(230,193,105,.9),
  inset 0 1px 0 rgba(255,255,255,.4)}
.authbadge .ai{display:grid;place-items:center;width:22px;height:22px;border-radius:50%;
 background:rgba(36,26,2,.16)}
.authbadge .ai svg{width:13px;height:13px}
.authhero h1{margin:0 0 7px;font-family:var(--fcond);font-size:33px;line-height:1.03;
 font-weight:800;letter-spacing:.4px;color:#f6e6bd}
.authhero p{margin:0 auto;max-width:40ch;font-size:13.5px;color:var(--dim);line-height:1.55}
.authgrid{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}
@media(max-width:520px){.authgrid{grid-template-columns:1fr}}
.authdiv{display:flex;align-items:center;gap:12px;margin:17px 0 3px;
 font-size:11.5px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;
 color:var(--dim2)}
.authdiv::before,.authdiv::after{content:"";flex:1;height:1px;
 background:linear-gradient(90deg,transparent,var(--line2),transparent)}
.authform .afield{margin-top:13px}
.authform label{display:block;margin-bottom:6px;font-size:12.5px;font-weight:700;
 letter-spacing:.08em;text-transform:uppercase;color:var(--dim2)}
.ainput{position:relative;display:flex;align-items:center}
.ainput>svg{position:absolute;left:13px;width:18px;height:18px;color:var(--dim2);
 pointer-events:none;transition:color .18s}
.ainput input{width:100%;padding:14px 46px 14px 41px;font-size:16px;border-radius:14px;
 color:var(--txt);border:1px solid var(--line2);
 background:linear-gradient(180deg,rgba(255,255,255,.035),rgba(6,9,12,.78));
 backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);
 transition:border-color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
  box-shadow var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.ainput input::placeholder{color:var(--dim2)}
.ainput input:focus{outline:none;border-color:var(--gold2);
 box-shadow:0 0 0 3px rgba(230,193,105,.13),0 0 20px -10px var(--gold2)}
.ainput:focus-within>svg{color:var(--gold2)}
.apeek{position:absolute;right:6px;display:grid;place-items:center;width:36px;height:36px;
 padding:0;cursor:pointer;border-radius:10px;color:var(--dim2);border:1px solid transparent;
 background:transparent;transition:color .18s,background .18s}
.apeek:hover{color:var(--gold2);background:rgba(230,193,105,.09)}
.apeek svg{width:18px;height:18px}
.apeek .off{display:none}
.apeek.on .on{display:none}
.apeek.on .off{display:block}
.arow{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:12px;
 font-size:12.5px;color:var(--dim)}
.arow a{color:var(--gold2);font-weight:700}
/* Requisitos de contrasena: cada linea se marca sola con :valid sobre el campo.
   Sin JS: si el script no corre, la lista sigue siendo informativa y el
   servidor es quien manda. */
.apassreq{display:grid;grid-template-columns:1fr 1fr;gap:6px 12px;margin-top:9px}
.apassreq span{display:flex;align-items:center;gap:6px;font-size:11.5px;color:var(--dim2);
 transition:color .18s}
.apassreq svg{width:13px;height:13px;opacity:.5;transition:opacity .18s,color .18s}
.apassreq span.ok{color:var(--gold2)}
.apassreq span.ok svg{opacity:1}
.afgrid{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}
@media(max-width:520px){.afgrid{grid-template-columns:1fr}}
/* Consentimiento: casilla real, con los dos enlaces legales al lado. La
   politica y los terminos abren en pestana nueva para no perder el alta. */
.acheck{display:flex;align-items:flex-start;gap:10px;margin-top:15px;padding:12px 13px;
 border-radius:13px;font-size:12.5px;color:var(--dim);cursor:pointer;line-height:1.5;
 border:1px solid var(--line);background:rgba(255,255,255,.02)}
.acheck:focus-within{border-color:var(--gold2);background:rgba(230,193,105,.06)}
.acheck input{flex:0 0 auto;width:18px;height:18px;margin-top:1px;accent-color:#e6c169;
 cursor:pointer}
.acheck a{color:var(--gold2);font-weight:700;text-decoration:underline;
 text-underline-offset:2px}
.acheck a:hover{color:#ffd777}
.abtn{position:relative;overflow:hidden;display:flex;align-items:center;
 justify-content:center;gap:9px;width:100%;
 margin-top:16px;padding:15px;border:0;border-radius:14px;cursor:pointer;font:inherit;
 font-size:14.5px;font-weight:800;letter-spacing:.3px;color:#17120a;
 background:linear-gradient(92deg,var(--gold2),#ffd777);
 box-shadow:0 14px 30px -16px rgba(230,193,105,.75);
 transition:transform var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
  box-shadow var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
  filter var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
/* Barrido de brillo al pasar el raton: un destello que cruza el boton, puro CSS.
   Refuerza la accion principal sin cambiar su color. */
.abtn::before{content:"";position:absolute;top:0;bottom:0;left:-60%;width:45%;
 pointer-events:none;transform:skewX(-18deg);
 background:linear-gradient(90deg,transparent,rgba(255,255,255,.55),transparent);
 transition:left .55s var(--ease,cubic-bezier(.22,.61,.36,1))}
.abtn:hover::before{left:120%}
.abtn:hover{filter:brightness(1.05);transform:translateY(-2px);
 box-shadow:0 20px 40px -16px rgba(230,193,105,.9)}
.abtn svg{width:18px;height:18px}
/* Separador con la palabra "o" entre el alta con Google y el alta con email. */
.aoauth{margin-top:14px}
.authsep{display:flex;align-items:center;gap:12px;margin:16px 0;font-size:11.5px;
 font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--dim2)}
.authsep::before,.authsep::after{content:"";flex:1;height:1px;
 background:linear-gradient(90deg,transparent,var(--line2),transparent)}
.gbtn{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;
 padding:14px;border-radius:14px;cursor:pointer;font:inherit;font-size:14px;
 font-weight:700;color:var(--txt);text-decoration:none;
 border:1px solid var(--line2);background:rgba(255,255,255,.04)}
.gbtn:hover{border-color:var(--gold2);background:rgba(230,193,105,.07);text-decoration:none}
.gbtn svg{width:19px;height:19px;flex:0 0 auto}
.afoot{margin:14px 0 0;text-align:center;font-size:12.5px;color:var(--dim)}
.afoot a{color:var(--gold2);font-weight:700}
.atrust{display:flex;align-items:center;justify-content:center;gap:7px;margin-top:14px;
 padding-top:13px;border-top:1px solid var(--line);font-size:12.5px;color:var(--dim2)}
.atrust svg{width:15px;height:15px;color:var(--gold2)}
.aside{max-width:470px;margin:0 auto}
.aside .acard{display:flex;align-items:center;gap:11px;margin-top:11px;padding:13px 14px;
 border-radius:var(--r-sm);border:1px solid var(--line);background:var(--card2)}
.aside .acard .ai{display:grid;place-items:center;width:34px;height:34px;flex:0 0 auto;
 border-radius:11px;color:var(--gold2);background:rgba(230,193,105,.08);
 border:1px solid rgba(230,193,105,.26)}
.aside .acard .ai svg{width:17px;height:17px}
.aside .acard b{display:block;font-size:13.5px}
.aside .acard span{font-size:12.5px;color:var(--dim)}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.row>*{flex:1 1 auto;min-width:0}
.row input,.row select,.row button,.row form{max-width:100%}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
/* Rejilla de tarjetas grandes (planes, herramientas). Columnas mas anchas y
   menos altas que la version anterior: el precio y las ventajas se leen de un
   vistazo sin que la tarjeta crezca en una lista larga. */
.grid-cards{grid-template-columns:repeat(auto-fit,minmax(260px,1fr));
 justify-content:center;gap:16px;align-items:start;max-width:1000px;margin:0 auto}
.grid-cards>.card{display:flex;flex-direction:column;margin-bottom:0;height:auto}
.grid-cards>.card>a.btn,.grid-cards>.card>span.btn{margin-top:auto}
.grid-cards>.card>a.btn:first-of-type,.grid-cards>.card>span.btn:first-of-type{margin-top:16px}
.pager{display:flex;gap:8px;align-items:center;justify-content:space-between;margin-top:12px}
.pager a,.pager span{padding:8px 12px;border:1px solid var(--line);border-radius:8px;
text-decoration:none;color:var(--txt)}
.danger{background:var(--bad);color:#1a0f12}
.ghost{background:transparent;color:var(--txt);border:1px solid var(--line)}
/* Request lifecycle states, used by the admin request table. */
.recibida,.en_cola{background:rgba(230,193,105,.16);color:var(--info)}
.enviada_por_proveedor{background:rgba(201,163,77,.18);color:var(--vio2)}
.incierta,.no_disponible,.paused{background:rgba(224,181,103,.16);color:var(--warn)}
.rechazada,.error{background:rgba(224,122,139,.16);color:var(--bad)}
.active{background:rgba(230,193,105,.16);color:var(--ok)}
.deleted{background:rgba(154,164,189,.16);color:var(--dim)}

/* ---- page components ported from the retired per-page stylesheets ---- */
.dot{width:8px;height:8px;border-radius:50%;background:var(--warn); box-shadow:none}
.hero::before{content:"";position:absolute;inset:0;pointer-events:none; background: radial-gradient(520px 200px at 15% 0%,rgba(230,193,105,.13),transparent 70%), radial-gradient(400px 180px at 100% 100%,rgba(230,193,105,.08),transparent 70%)}
.hero>*{position:relative}
h1.title{font-size:clamp(25px,6.2vw,40px);margin:0 0 8px;letter-spacing:.6px; font-weight:800;line-height:1.05}
h1.title em{font-style:normal;background:linear-gradient(90deg,var(--gold2),var(--gold)); -webkit-background-clip:text;background-clip:text;color:transparent}
.btn:active{transform:translateY(0)}
.btn.sec:hover{border-color:var(--gold);color:var(--gold2)}
.autoreg .tag{border:1px solid var(--line2);background:var(--panel);border-radius:999px; padding:4px 10px;font-weight:600}
.panel.sq{border-radius:6px}
.panel h2{font-size:15px;margin:0 0 12px;letter-spacing:.4px}
.pcard .cover{height:96px;background: linear-gradient(120deg,rgba(230,193,105,.22),transparent 60%), linear-gradient(300deg,rgba(230,193,105,.16),transparent 60%),#15110b; border-bottom:1px solid var(--line)}
.pcard .body{padding:0 18px 18px;margin-top:-46px}
.prow{display:flex;gap:16px;align-items:flex-end;flex-wrap:wrap}
.pid{min-width:0;flex:1 1 220px;padding-bottom:4px}
.badge.gold{border-color:#8a7442;color:var(--goldw);background:rgba(230,193,105,.08)}
.tile{border:1px solid var(--line);border-radius:15px;background:linear-gradient(180deg,#1a1408,#15110b); padding:11px;cursor:pointer;text-align:left;color:var(--txt);display:flex;flex-direction:column; gap:9px;transition:transform .12s ease,border-color .12s ease;font:inherit}
.tile:hover{transform:translateY(-2px);border-color:var(--gold3)}
.tile:active{transform:translateY(0)}
.tile .frame{position:relative;width:100%;aspect-ratio:1/1;border-radius:11px; background:radial-gradient(circle at 50% 40%,#241d10,#15110b);border:1px solid var(--line); display:flex;align-items:center;justify-content:center;overflow:hidden}
.tile .frame img{width:100%;height:100%;object-fit:contain;display:block; opacity:0;transition:opacity .35s ease}
.tile .frame img.on{opacity:1}
.tile .frame .noimg{color:var(--dim2);font-size:11px;text-align:center;padding:8px;line-height:1.35}
/* M94 — tarjeta de referidos del panel de cuenta. */
.refcode{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:10px 0}
.refcode code{
  font-family:var(--fcond);font-size:20px;font-weight:800;letter-spacing:2px;
  color:#f6e6bd;padding:7px 14px;border-radius:11px;
  background:rgba(230,193,105,.08);
  box-shadow:inset 0 0 0 1px rgba(230,193,105,.35)}
#referrals .tiles{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-top:10px}
#referrals .tile{cursor:default;gap:4px}
#referrals .tile:hover{transform:none}
#referrals .tile .k{font-size:12.5px;color:var(--dim2)}
#referrals .tile .v{font-size:22px;font-weight:800}
.tile .tname{font-size:13.5px;font-weight:700;line-height:1.3;margin:0; display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden; min-height:2.6em}
.tile .tmeta{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.tile .slot{font-size:11px;letter-spacing:.6px;text-transform:uppercase;color:var(--dim2); font-weight:700}
.r-PURPLE .frame{border-color:#9b8ce0}
.r-BLUE .frame{border-color:#d9a94d}
.r-GREEN .frame{border-color:var(--gold2)}
.r-GOLD .frame{border-color:var(--goldw)}
.r-RED .frame{border-color:#e07a8b}
.r-ORANGE .frame{border-color:#e2a878}
.empty svg{width:52px;height:52px;opacity:.5;margin-bottom:12px}
.modal .big{width:100%;aspect-ratio:1/1;border-radius:15px;background:#15110b; border:1px solid var(--line);display:flex;align-items:center;justify-content:center; overflow:hidden;margin-bottom:14px}
.modal .big img{width:100%;height:100%;object-fit:contain}
.modal h3{margin:0 0 4px;font-size:18px}
.top{position:sticky;top:0;z-index:20;backdrop-filter:blur(10px); background:rgba(14,17,22,.82);border-bottom:1px solid var(--line)}
.notice{max-width:820px;margin:20px auto 0;padding:14px 16px;border-radius:14px; border:1px solid var(--line2);background:linear-gradient(180deg,rgba(224,181,103,.07), rgba(224,181,103,.02));display:flex;gap:10px;align-items:flex-start;text-align:left}
.notice .ic{color:var(--warn);flex:none;margin-top:2px}
.notice strong{color:var(--warn)}
.card.rec{border-color:var(--gold);box-shadow:var(--sh)}
.card h2{margin:4px 0 2px;font-family:var(--fcond);font-size:22px;font-weight:800;
 letter-spacing:.4px}
.price{display:flex;align-items:baseline;gap:6px;margin:8px 0 2px}
.price b{font-family:var(--fcond);font-size:44px;letter-spacing:-.5px;
 color:var(--gold2);font-weight:800;line-height:1}
.price span{color:var(--dim);font-size:13.5px}
ul.feat{list-style:none;padding:0;margin:12px 0 16px;display:grid;gap:7px}
ul.feat li{display:flex;gap:9px;align-items:flex-start;font-size:13.5px;color:var(--txt);
 line-height:1.35}
ul.feat li .k{display:block;color:var(--dim2);font-size:12.5px;margin-top:2px}
ul.feat li .tick{color:var(--ok);flex:none;margin-top:2px}
.btn.off{border:1px dashed var(--line2);background:rgba(255,255,255,.02); color:var(--dim);cursor:not-allowed}
.btn.off:hover{filter:none}
.btnnote{font-size:12.5px;color:var(--dim2);text-align:center;margin-top:9px}
td.n{color:var(--gold2);font-weight:700}
.faq{display:grid;gap:10px}
.faq details{border:1px solid var(--line);border-radius:12px;padding:12px 14px; background:rgba(255,255,255,.015)}
.faq summary{cursor:pointer;font-weight:600;color:var(--txt)}
.faq p{color:var(--dim);margin:10px 0 0;font-size:13.5px}
/* M85 — tarjetas de herramientas propias. Mismo contrato que las de /planes:
   una tarjeta sin binario publicado no ofrece descarga, solo su estado. */
.card.tool{display:flex;flex-direction:column;gap:2px}
.card.tool .thead{display:flex;align-items:center;gap:9px}
.card.tool .tlic{color:var(--gold2);flex:none}
.card.tool h2{margin:0;font-size:18px}
.card.tool .tmeta{margin:10px 0 14px}
.card.tool .btn,.card.tool .btn.off{margin-top:auto;width:100%}
ul.chan{list-style:none;padding:0;margin:12px 0 0;display:grid;gap:8px}
ul.chan li{font-size:13.5px;color:var(--dim)}
ul.chan li a{color:var(--gold2)}
/* M85 — bloques de ejemplo copiables del panel de vendedores. */
pre.code{margin:6px 0 14px;padding:13px 14px;border-radius:12px;overflow-x:auto;
 border:1px solid var(--line);background:rgba(6,8,14,.72);
 font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12.5px;line-height:1.55;
 color:var(--txt)}
pre.code code{white-space:pre}
.panel code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12.5px;
 color:var(--gold2);background:rgba(230,193,105,.08);padding:1px 5px;border-radius:5px}


/* --- M86 / M107: moneda de creditos, pestañas de codigo y temporizador ----
   La capsula es ahora un contenedor HUD: cristal profundo con desenfoque real,
   canto de oro neon y un destello que la recorre al pasar el cursor. El icono
   es la moneda holografica (nucleo con bisel). Todo con tokens de movimiento. */
.coin{position:relative;overflow:hidden;display:inline-flex;align-items:center;gap:7px;
 border-radius:999px;padding:5px 13px 5px 9px;font-weight:800;
 font-size:12.5px;color:var(--gold2);
 border:1px solid rgba(230,193,105,.5);
 background:linear-gradient(180deg,rgba(230,193,105,.14),rgba(230,193,105,.05));
 backdrop-filter:blur(16px) saturate(1.25);
 -webkit-backdrop-filter:blur(16px) saturate(1.25);
 box-shadow:0 8px 20px -14px rgba(0,0,0,.9),
  inset 0 1px 0 rgba(255,246,216,.28);
 transition:box-shadow var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
  border-color var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1)),
  transform var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
/* Destello que cruza la capsula: realce, no neón. Solo ``left`` (no toca
   layout) y se apaga con menos movimiento. */
.coin::after{content:"";position:absolute;top:0;bottom:0;left:-60%;width:42%;
 pointer-events:none;transform:skewX(-18deg);opacity:0;
 background:linear-gradient(90deg,transparent,rgba(255,255,255,.5),transparent);
 transition:left .6s var(--ease,cubic-bezier(.22,.61,.36,1)),
  opacity var(--dur,.24s) var(--ease,cubic-bezier(.22,.61,.36,1))}
.coin:hover{border-color:var(--gold2);
 box-shadow:0 0 0 1px rgba(230,193,105,.4),0 10px 26px -12px rgba(230,193,105,.5),
  inset 0 1px 0 rgba(255,246,216,.35)}
.coin:hover::after{left:120%;opacity:1}
.coin:focus-visible{outline:2px solid var(--gold2);outline-offset:3px}
/* El icono flota despacio: lee como ficha viva, no como estampa fija. */
.coin .cicon{display:grid;place-items:center;width:22px;height:22px;line-height:0;
 filter:drop-shadow(0 0 7px rgba(230,193,105,.55));
 animation:coinFloat 4.6s var(--ease-soft,cubic-bezier(.4,0,.2,1)) infinite}
.coin .cicon svg{display:block}
@keyframes coinFloat{0%,100%{transform:translateY(0) rotate(0deg)}
 50%{transform:translateY(-2px) rotate(-4deg)}}
.coin .cnum{font-variant-numeric:tabular-nums}
.coin.hud .cnum{font-family:var(--fcond);font-size:14.5px;letter-spacing:.02em}
@media (prefers-reduced-motion:reduce){
 .coin .cicon{animation:none}
 .coin,.coin::after{transition:none}
 .coin:hover::after{opacity:0}}

/* Brillo dorado suave al pasar el cursor. Deliberadamente contenido: es un
   realce, no un neón que compita con el texto. */
:root{--gold-glow:0 0 0 1px rgba(230,193,105,.35),0 6px 22px rgba(230,193,105,.22)}
.btn:hover{box-shadow:var(--gold-glow)}
.card:hover,.apicard:hover{border-color:var(--gold3);box-shadow:var(--gold-glow)}

/* Tarjeta destacada del laboratorio de APKs (/herramientas). El brillo es un
   realce suave, no un neón: se nota al pasar el cursor y no compite con el texto. */
.lab{position:relative;overflow:hidden;margin:16px 0;padding:22px 20px;
 border:1px solid var(--gold3);border-radius:18px;
 background:linear-gradient(145deg,rgba(230,193,105,.10) 0%,rgba(10,11,14,.9) 55%,
 rgba(230,193,105,.05) 100%);transition:box-shadow .22s ease,border-color .22s ease}
.lab:hover{border-color:var(--gold2);box-shadow:var(--gold-glow)}
.labglow{position:absolute;inset:-40% -10% auto auto;width:220px;height:220px;
 border-radius:50%;background:radial-gradient(circle,rgba(230,193,105,.30),transparent 70%);
 pointer-events:none}
.labhead{position:relative;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.labhead h2{margin:0;font-size:20px;font-weight:800;letter-spacing:.2px;color:var(--gold2)}
.labic{display:inline-flex;align-items:center;justify-content:center;color:var(--gold2)}
.labtxt{position:relative;margin:12px 0 0;color:var(--dim);font-size:13.5px;line-height:1.6}
.labcta{position:relative;margin:12px 0 0;font-size:13.5px;font-weight:700;color:var(--gold2)}

/* Modal (overlay). Comparte forma con el de la consola, pero vive aqui para
   que las paginas que usan PREMIUM_STYLE no dependan del tema de la consola. */
.ov{position:fixed;inset:0;z-index:100;display:none;place-items:center;padding:16px;
 background:rgba(4,6,9,.72);backdrop-filter:blur(2px)}
.ov.on{display:grid}
.ov .card{width:100%;max-width:430px;background:linear-gradient(180deg,#171A1D,#090D10);
 border:1px solid var(--line2);border-radius:16px;padding:18px}

/* Pestañas de codigo (cURL / Python / Node) */
.codetabs{display:flex;gap:6px;margin:12px 0 0;flex-wrap:wrap;align-items:center}
.codetabs button{background:transparent;border:1px solid var(--line);color:var(--dim);
 border-radius:999px;padding:5px 13px;font-size:12.5px;font-weight:700;cursor:pointer}
.codetabs button[aria-selected="true"]{color:var(--gold2);border-color:var(--gold3);
 background:rgba(230,193,105,.10)}
.codetabs .copy{margin-left:auto;border-color:var(--gold3);color:var(--gold2)}
.codepanes pre{display:none}
.codepanes pre.on{display:block}

/* Temporizador del cooldown, con barra de progreso dorada */
.timer{margin-top:12px}
.timer .trow{display:flex;justify-content:space-between;font-size:12.5px;color:var(--dim);
 margin-bottom:6px}
.timer .tval{color:var(--gold2);font-weight:800;font-variant-numeric:tabular-nums}
.bar{height:8px;border-radius:999px;background:rgba(255,255,255,.07);overflow:hidden;
 border:1px solid var(--line)}
.bar i{display:block;height:100%;border-radius:999px;
 background:linear-gradient(92deg,var(--gold2),var(--gold));transition:width .9s linear}

/* Reproductor de anuncio recompensado (/cuenta). Es un marco simulado: la
   "escena" es un placeholder honesto, no un video real, y la barra usa el
   mismo dorado que el temporizador de cooldown. */
.adplay{margin-top:14px}
.adframe{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;
 height:120px;border-radius:14px;border:1px solid var(--gold3);
 background:radial-gradient(circle at 50% 40%,rgba(230,193,105,.16),rgba(10,11,14,.9) 70%);
 color:var(--gold2);font-weight:700}
.adplay.done .adframe{border-color:var(--gold2);color:var(--gold2)}
.adframe svg{width:34px;height:34px}
.adlabel{font-size:12.5px;letter-spacing:.4px;text-transform:uppercase;color:var(--dim)}
.adrow{display:flex;justify-content:space-between;font-size:12.5px;color:var(--dim);
 margin:10px 0 6px}
.adrow .tval{color:var(--gold2);font-weight:800;font-variant-numeric:tabular-nums}

/* ------
   M90 — pase premium. Cajas avanzadas con profundidad real y color variado.

   Tres capas por caja, y ninguna cuesta un recurso:
   1. el degradado de fondo, que da el "canto" claro arriba y oscuro abajo;
   2. el halo difuminado (``::before``, ya existente), que ahora rota de tono;
   3. el brillo de esquina (``::after``), que simula la luz entrando por el
      borde superior derecho.
   Las sombras van en dos capas: una profunda que despega la caja del fondo y
   otra interior clara que lee como el filo del cristal.
   ------ */
.card,.panel,.pcard,.plan,.acard,.apicard,.pitchcard,.authcard{
 border-radius:var(--r-lg);
 background:linear-gradient(180deg,rgba(30,30,36,.72),rgba(15,16,20,.88));
 border:1px solid var(--line);
 box-shadow:var(--sh-2),var(--sh-in)}
.pcard{border-radius:var(--r-lg)}
/* El brillo de esquina es el mismo truco de ``.authcard``, generalizado. */
.card::after,.panel::after,.pcard::after,.plan::after,.pitchcard::after{
 content:"";position:absolute;top:-56px;right:-48px;width:168px;height:168px;
 border-radius:50%;pointer-events:none;z-index:-1;
 background:radial-gradient(circle,var(--halo,var(--halo-gold)),transparent 68%)}
.card.receipt::after{content:none}
/* El tono del halo (``--wing``) y el del brillo (``--halo``) rotan juntos por
   posicion, asi que una columna de cajas deja de verse monocroma sin tocar
   ninguna plantilla. */
.wrap>.card,.wrap>.panel,.wrap-app>.card,.wrap-app>.panel{
 --halo:var(--halo-gold)}
.wrap>*:nth-child(5n+2).card,.wrap>*:nth-child(5n+2).panel,
.wrap-app>*:nth-child(5n+2).card,.wrap-app>*:nth-child(5n+2).panel{
 --halo:var(--halo-cyan)}
.wrap>*:nth-child(5n+3).card,.wrap>*:nth-child(5n+3).panel,
.wrap-app>*:nth-child(5n+3).card,.wrap-app>*:nth-child(5n+3).panel{
 --halo:var(--halo-violet)}
.wrap>*:nth-child(5n+4).card,.wrap>*:nth-child(5n+4).panel,
.wrap-app>*:nth-child(5n+4).card,.wrap-app>*:nth-child(5n+4).panel{
 --halo:var(--halo-amber)}
.wrap>*:nth-child(5n+5).card,.wrap>*:nth-child(5n+5).panel,
.wrap-app>*:nth-child(5n+5).card,.wrap-app>*:nth-child(5n+5).panel{
 --halo:var(--halo-rose)}
/* Los planes llevan su propio color: el dorado para el mas alto, el violeta
   para el de entrada. El degradado hace de banda superior. */
.plan{position:relative;overflow:hidden}
.plan::before{background:linear-gradient(180deg,var(--halo,var(--halo-gold)),transparent 42%)}
.plan.hot{border-color:rgba(230,193,105,.5);
 box-shadow:0 30px 70px -34px rgba(0,0,0,.98),0 0 26px -6px rgba(230,193,105,.42),var(--sh-in)}
/* La ficha de jugador y las tarjetas del perfil: mismo tratamiento con un
   filo mas marcado, porque ahi la caja es el contenido y no un marco. */
.pcard{box-shadow:0 26px 60px -34px rgba(0,0,0,.98),var(--sh-in)}
.pcard .phead h2{letter-spacing:.3px}
.pstat{border-radius:14px;
 background:linear-gradient(180deg,rgba(255,255,255,.045),rgba(255,255,255,.012));
 box-shadow:inset 0 1px 0 rgba(255,255,255,.06),0 10px 22px -18px rgba(0,0,0,.9)}
.pstat .pv{text-shadow:0 2px 12px rgba(0,0,0,.6)}
/* La cabecera del perfil: la portada se difumina hacia el cuerpo para que la
   costura entre las dos piezas no se lea como un corte recto. */
.pfhero{box-shadow:var(--sh-2),var(--sh-in)}
.pfhero::after{content:"";position:absolute;inset:auto 0 0;height:120px;
 pointer-events:none;background:linear-gradient(180deg,transparent,rgba(230,193,105,.06))}
/* Espacios de patrocinio: siguen en el flujo, sin ``position`` ni ``z-index``,
   pero dejan de ser un recuadro plano. El borde punteado se mantiene a
   proposito: dice que el hueco esta libre. */
.slot{border-radius:14px;background:
 radial-gradient(120% 130% at 12% 0%,rgba(230,193,105,.09),transparent 62%),
 linear-gradient(180deg,rgba(28,28,33,.62),rgba(18,18,22,.7));
 box-shadow:inset 0 1px 0 rgba(255,255,255,.05)}
/* El campo de texto de una caja (login, clave de API) tambien gana el filo. */
.panel input,.authcard input{border-radius:13px}
/* Cabecera: el emblema gana un halo que lo separa de la barra. */
.emblem{filter:drop-shadow(0 6px 14px rgba(0,0,0,.45))
 drop-shadow(0 0 10px rgba(230,193,105,.35))}
/* La imagen grande de la consola: radio generoso para que no lea cuadrada. */
body[data-shell="app"] .hero{border-radius:var(--r-lg)}
body[data-shell="app"] .hero img{border-radius:inherit}
/* La caja "sq" era un rectangulo de 6 px de radio, el unico cuadrado del
   sitio. Ahora es una caja como las demas. */
.panel.sq{border-radius:var(--r-lg)}
@media (prefers-reduced-motion:reduce){
 .card,.panel,.pcard,.plan,.slot{transition:none}
 .authemblem{animation:none}
 .abtn::before{display:none}
 .abtn,.ainput input{transition:none}
 .abtn:hover{transform:none}
}

/* ------------
   M91 — iconos 3D, borde animado y botones con difuminado premium.

   Tres piezas nuevas, todas en SVG/CSS puro (la CSP no deja cargar nada de
   fuera, asi que el "3D" se construye con degradados y sombras, no con
   imagenes):
   1. ``.i3d``  — una placa con volumen: canto claro arriba, canto oscuro
      abajo y un brillo diagonal. Al pasar el raton se inclina y sube.
   2. ``.ringspin`` — un borde de luz que recorre toda la caja. Es un
      pseudo-elemento con un degradado conico girando por detras del borde.
   3. ``.btn`` — algunos botones ganan un halo difuminado; el resto sigue
      sobrio para que el brillo no pierda sentido.
   ------------ */

/* --- Iconos 3D ------------ */
.i3d{position:relative;display:grid;place-items:center;flex:0 0 auto;
 width:52px;height:52px;border-radius:16px;isolation:isolate;
 background:
  radial-gradient(120% 120% at 30% 18%,rgba(255,255,255,.30),transparent 58%),
  linear-gradient(160deg,var(--i3a,#f0d79b),var(--i3b,#c9a34d) 62%,var(--i3c,#8a6a24));
 border:1px solid rgba(255,255,255,.20);
 box-shadow:
  0 12px 24px -14px rgba(0,0,0,.95),
  0 2px 0 rgba(255,255,255,.14) inset,
  0 -8px 16px -10px rgba(0,0,0,.55) inset,
  0 0 22px -6px var(--i3glow,rgba(230,193,105,.55));
 transition:transform .22s cubic-bezier(.2,.8,.3,1),box-shadow .22s;
 will-change:transform}
.i3d::before{content:"";position:absolute;inset:5px 5px 52% 5px;border-radius:12px;
 background:linear-gradient(180deg,rgba(255,255,255,.34),transparent);
 pointer-events:none}
.i3d::after{content:"";position:absolute;inset:0;border-radius:inherit;
 background:radial-gradient(60% 50% at 72% 82%,rgba(0,0,0,.28),transparent 70%);
 pointer-events:none;z-index:-1}
.i3d svg{position:relative;width:26px;height:26px;color:#241a06;
 filter:drop-shadow(0 2px 2px rgba(0,0,0,.35))}
.i3d:hover{transform:translateY(-3px) rotateX(9deg) rotateY(-9deg) scale(1.05)}
/* Paletas por tema. Cada icono 3D elige su color con estas tres variables, de
   modo que el mismo componente sirve para todos sin duplicar CSS. */
.i3d.violet{--i3a:#cbb2ff;--i3b:#8b5cf6;--i3c:#4c2a9e;
 --i3glow:rgba(168,120,232,.6)}
.i3d.cyan{--i3a:#b6e6ff;--i3b:#38a9e8;--i3c:#1c5f8c;
 --i3glow:rgba(230,193,105,.6)}
.i3d.rose{--i3a:#ffc3e0;--i3b:#e0629f;--i3c:#8e2f5e;
 --i3glow:rgba(214,120,190,.55)}
.i3d.emerald{--i3a:#b7f2d8;--i3b:#2fb587;--i3c:#136b52;
 --i3glow:rgba(90,210,165,.5)}
.i3d.gold{--i3a:#ffeec2;--i3b:#e6c169;--i3c:#a07d29;
 --i3glow:rgba(230,193,105,.62)}
.i3d.sm{width:38px;height:38px;border-radius:12px}
.i3d.sm svg{width:20px;height:20px}
.i3d.lg{width:64px;height:64px;border-radius:20px}
.i3d.lg svg{width:32px;height:32px}

/* --- Borde de luz que recorre toda la caja ------------ */
/* La luz es un aro pintado con una mascara que deja solo el filo, y el
   degradado conico gira. ``@property`` permite animar el angulo: sin el, un
   degradado conico no se puede interpolar y el aro quedaria quieto (que es
   justo lo que veran los navegadores antiguos, un filo dorado fijo). */
@property --ring{ syntax:"<angle>"; inherits:false; initial-value:0deg}
.ringspin{position:relative}
.ringspin::after{content:"";position:absolute;inset:0;border-radius:inherit;
 padding:1.8px;pointer-events:none;
 background:conic-gradient(from var(--ring),
  rgba(230,193,105,0) 0deg,#ffeec6 62deg,
  rgba(230,193,105,.28) 150deg,rgba(230,193,105,0) 230deg);
 filter:drop-shadow(0 0 6px rgba(230,193,105,.75));
 -webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);
 -webkit-mask-composite:xor;
 mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);
 mask-composite:exclude;
 animation:ringturn 5.5s linear infinite}
@keyframes ringturn{to{--ring:360deg}}
/* El plan mas caro recorre el borde mas rapido y con un tono mas claro, para
   que destaque sobre los otros dos sin gritar. */
.viprow.hot .ringspin::after{padding:2.2px;
 background:conic-gradient(from var(--ring),
  rgba(255,236,190,0) 0deg,#fff4d6 72deg,
  rgba(230,193,105,.3) 150deg,rgba(230,193,105,0) 230deg);
 filter:drop-shadow(0 0 9px rgba(255,230,168,.9));
 animation-duration:3.4s}
@media (prefers-reduced-motion:reduce){
 .ringspin::after{animation:none;
  background:linear-gradient(180deg,rgba(230,193,105,.55),rgba(230,193,105,.12))}
}

/* --- Botones: difuminado premium en algunos ------------ */
/* El halo se reserva para el boton principal de cada bloque (``.btn`` a
   secas y ``.btn.vio``). El secundario se queda plano a proposito: si todo
   brilla, nada destaca. */
.btn{position:relative;isolation:isolate;overflow:hidden}
.btn::after{content:"";position:absolute;inset:0;z-index:-1;border-radius:inherit;
 background:radial-gradient(70% 130% at 50% 120%,rgba(255,255,255,.34),transparent 70%);
 opacity:.85;pointer-events:none}
.btn.vio::after{background:radial-gradient(70% 130% at 50% 120%,rgba(255,255,255,.3),transparent 70%)}
.btn.sec::after{content:none}
.btn.off::after{content:none}
.btn:hover{box-shadow:0 16px 34px -18px rgba(230,193,105,.6),0 0 22px -8px rgba(230,193,105,.5)}
.btn.sec:hover{box-shadow:0 0 18px -6px rgba(230,193,105,.35)}
.btn.vio:hover{box-shadow:0 16px 34px -18px rgba(168,120,232,.7),0 0 22px -8px rgba(168,120,232,.55)}
.btn.sm::after{opacity:.6}
/* El boton de la accion principal del panel gana un aro de luz. */
.abtn{position:relative}
.abtn::after{content:"";position:absolute;inset:-1px;border-radius:inherit;z-index:-1;
 background:linear-gradient(180deg,rgba(255,255,255,.35),transparent 60%);
 pointer-events:none;opacity:.7}

/* --- Caja Potenciar cuenta (panel de cuenta) ------------ */
/* Color propio (violeta/cian) para que no se confunda con las cajas doradas
   del perfil: aqui el acento dice "accion", no "rango". */
.potcard{position:relative;border:1px solid rgba(139,124,255,.45);
 background:
  radial-gradient(120% 130% at 88% -10%,rgba(139,124,255,.20),transparent 58%),
  radial-gradient(90% 120% at 0% 100%,rgba(88,214,240,.13),transparent 60%),
  var(--grad-warm)}
.potcard .potico{display:inline-flex;flex:0 0 auto}
.potmore{margin-top:12px}
.potmore>summary{cursor:pointer;font-size:12.5px;font-weight:700;color:var(--dim);
 padding:8px 0;list-style:none}
.potmore>summary::-webkit-details-marker{display:none}
.potmore>summary::before{content:"+ ";font-weight:800;color:var(--violet,#8b7cff)}
.potmore[open]>summary::before{content:"- "}
.potmore>summary:hover{color:var(--txt)}

/* --- Caja "Potenciar cuenta" del perfil ------------ */
.pcard.potcard{margin-top:12px}
.potcard .potlead{margin:2px 0 12px;font-size:12.5px;line-height:1.5}
.potform{display:grid;gap:0}
.potcard .potfld{margin:0}
.potcard .potfld input{width:100%}
.potconsent{display:flex;gap:9px;align-items:flex-start;margin-top:12px}
.potconsent input{width:auto;margin-top:3px}
.potconsent span{font-size:12.5px;color:var(--dim)}
.potaction{margin-top:13px}
.pbtn.potgo{width:100%;gap:9px;font-weight:800;
 border:1px solid rgba(139,124,255,.55);
 background:linear-gradient(135deg,rgba(139,124,255,.30),rgba(88,214,240,.22));
 box-shadow:0 10px 26px -14px rgba(139,124,255,.85),var(--sh-in)}
.pbtn.potgo:hover{border-color:rgba(139,124,255,.9);transform:translateY(-1px)}
.pbtn.potgo.off{opacity:.6;cursor:not-allowed;transform:none}
.pbtn.potgo svg{width:18px;height:18px}
.potcost{margin:10px 0 0;font-size:12.5px}
/* En pantalla ancha el ID y el boton comparten renglon: la caja baja a la
   mitad de alto sin perder el campo de texto comodo. */
@media(min-width:640px){
 .potform{grid-template-columns:minmax(0,1fr) auto;align-items:end;
  column-gap:12px}
 .potform .potfld{grid-column:1}
 .potform .potmore,.potform .potconsent{grid-column:1/-1}
 .potform .potaction{grid-column:2;grid-row:1;margin-top:0}
 .pbtn.potgo{width:auto;white-space:nowrap}
}

/* --- Encabezado de caja con icono 3D (perfil) ------------ */
.phgroup{display:flex;align-items:center;gap:11px;min-width:0}
.pcard .phead h2{font-size:15px}
/* Las pestañas de plan del perfil son mas anchas y llevan su propio icono. */
.ptier{align-items:flex-start;gap:6px}
.ptier .i3d{margin-bottom:2px}
.pact{padding:11px 12px}
.pact .i3d{width:34px;height:34px;border-radius:11px}
.pact .i3d svg{width:18px;height:18px}
.pact:hover .i3d{transform:translateY(-2px) rotateX(8deg) rotateY(-8deg) scale(1.04)}

/* --- Planes: tarjetas compactas en tres columnas ------------
   Antes cada plan era una fila ancha (icono, texto y compra en linea), que en
   el movil se estiraba en vertical y obligaba a media pantalla de scroll por
   tarjeta. Ahora son tres tarjetas verticales cortas: el plan se lee entero de
   un vistazo, sin scroll de sobra. La de arriba (Pro) lleva el aro de luz. */
.viprows{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;
 margin:18px 0;align-items:stretch}
.viprow{position:relative;display:flex;flex-direction:column;gap:0;
 padding:16px;border-radius:var(--r-lg);
 /* Cristal esfumado: el fondo translucido deja pasar el halo de la pagina y el
    desenfoque lo funde, en vez de una caja opaca que tapa el ambiente. */
 border:1px solid rgba(230,193,105,.26);
 background:linear-gradient(180deg,rgba(34,34,40,.62),rgba(14,15,19,.78));
 backdrop-filter:blur(14px) saturate(1.2);
 -webkit-backdrop-filter:blur(14px) saturate(1.2);
 box-shadow:var(--sh-2),var(--sh-in)}
.viprow.rec{border-color:rgba(230,193,105,.46)}
.viprow.hot{border-color:rgba(230,193,105,.72);
 background:linear-gradient(180deg,rgba(46,40,24,.66),rgba(16,14,10,.82));
 box-shadow:0 30px 64px -34px rgba(0,0,0,.98),
  0 0 34px -10px rgba(230,193,105,.45),var(--sh-in)}
.viprow .pricon{line-height:0;margin-bottom:10px}
.viprow .prhead{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
.viprow h2{margin:0;font-family:var(--fcond);font-size:22px;font-weight:800;
 letter-spacing:.4px}
.viprow .prtag{margin:4px 0 0;font-size:12.5px;color:var(--dim);line-height:1.45}
.viprow ul.feat{margin:12px 0 0;display:grid;grid-template-columns:1fr;gap:7px}
.viprow .prbuy{display:flex;flex-direction:column;gap:9px;margin-top:auto;
 padding-top:14px}
.viprow .price{margin:0;display:flex;align-items:baseline;gap:7px}
.viprow .price b{font-size:34px}
.viprow .prbuy .btn,.viprow .prbuy .btn.off{width:100%;padding:12px 16px;font-size:14.5px}
.viprow .btnnote{font-size:11.5px;color:var(--dim2);text-align:center}
@media(max-width:820px){
 .viprows{grid-template-columns:1fr;gap:12px}
 .viprow{padding:15px}
 .viprow ul.feat{grid-template-columns:1fr}
}
/* La barra inferior de la consola es fija: sin este hueco el ultimo boton de
   plan quedaria debajo y no se podria pulsar. */
.viprows{padding-bottom:calc(var(--tabh) + 8px)}
/* --- Banda de planes: cabecera horizontal sobria ------------ */
.planband{position:relative;overflow:hidden;margin:0 0 16px;padding:16px 18px;
 border-radius:var(--r);border:1px solid rgba(230,193,105,.3);
 background:linear-gradient(115deg,rgba(32,30,24,.85),rgba(12,12,15,.92) 62%);
 display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.planband .pbmark{flex:none;line-height:0}
.planband .pbtx{min-width:0}
.planband .pbk{font-size:11px;font-weight:700;letter-spacing:.16em;
 text-transform:uppercase;color:var(--goldw)}
.planband .pbt{margin:3px 0 0;font-family:var(--fcond);font-size:20px;font-weight:800;
 letter-spacing:.3px;color:#f6e6bd}
.planband .pbs{margin:3px 0 0;font-size:12.5px;color:var(--dim)}

/* --- Banner cinematografico del Historial (M100) ------------
   Cabecera 3D de cristal esmerilado con filo metalico dorado y un haz de luz
   que la recorre. El fondo es un degradado propio, no una imagen: la CSP
   deny-by-default sigue cerrada y no se pide ningun recurso remoto. */
.hcinema{position:relative;overflow:hidden;isolation:isolate;
 margin:0 0 18px;padding:26px 22px 24px;border-radius:22px;
 border:1px solid rgba(230,193,105,.42);
 background:
  radial-gradient(120% 150% at 12% -20%,rgba(230,193,105,.20),transparent 58%),
  radial-gradient(90% 130% at 100% 0%,rgba(201,163,77,.14),transparent 62%),
  linear-gradient(160deg,rgba(30,30,36,.72),rgba(12,13,17,.86));
 -webkit-backdrop-filter:blur(16px) saturate(150%);
 backdrop-filter:blur(16px) saturate(150%);
 box-shadow:0 30px 66px -40px rgba(0,0,0,.98),
  0 0 0 1px rgba(255,240,200,.05) inset,
  0 1px 0 rgba(255,246,216,.16) inset}
/* Filo metalico: un degradado dorado que recorre el borde superior. */
.hcinema::before{content:"";position:absolute;left:0;right:0;top:0;height:1.5px;
 background:linear-gradient(90deg,transparent,rgba(255,236,158,.95) 22%,
  rgba(230,193,105,.85) 50%,rgba(255,236,158,.95) 78%,transparent);
 pointer-events:none}
/* Haz de luz diagonal que barre la tarjeta. Solo ``transform`` y ``opacity``:
   no provoca reflujo ni repintados de layout. */
.hcinema::after{content:"";position:absolute;top:-60%;left:-60%;width:60%;height:220%;
 transform:rotate(18deg) translateX(-120%);
 background:linear-gradient(90deg,transparent,rgba(255,246,216,.13),transparent);
 pointer-events:none;animation:hcsweep 9s ease-in-out infinite}
@keyframes hcsweep{
 0%,72%,100%{transform:rotate(18deg) translateX(-120%);opacity:0}
 78%{opacity:1}
 96%{transform:rotate(18deg) translateX(320%);opacity:0}}
.hcinema .hcmark{position:relative;z-index:2;display:grid;place-items:center;
 width:58px;height:58px;border-radius:17px;margin-bottom:14px;
 border:1px solid rgba(230,193,105,.5);
 background:linear-gradient(150deg,rgba(255,233,184,.22),rgba(230,193,105,.06));
 box-shadow:0 14px 30px -16px rgba(0,0,0,.9),
  0 0 22px -8px rgba(230,193,105,.55),inset 0 1px 0 rgba(255,246,216,.28)}
.hcinema .hcmark svg{width:27px;height:27px;color:var(--gold2)}
.hcinema .hck{position:relative;z-index:2;margin:0;font-size:11px;font-weight:800;
 letter-spacing:.2em;text-transform:uppercase;color:var(--goldw)}
.hcinema h1{position:relative;z-index:2;margin:6px 0 0;font-family:var(--fcond);
 font-size:34px;font-weight:800;font-style:italic;letter-spacing:-.01em;
 line-height:1.04;color:#f8ecc9;
 text-shadow:0 2px 16px rgba(0,0,0,.9),0 0 26px rgba(230,193,105,.28)}
.hcinema h1 em{color:var(--gold2);font-style:italic}
.hcinema .hcs{position:relative;z-index:2;margin:9px 0 0;font-size:13.5px;
 line-height:1.55;color:var(--dim);max-width:54ch}
.hcinema .hcstats{position:relative;z-index:2;display:flex;flex-wrap:wrap;gap:9px;
 margin-top:16px}
.hcinema .hcstat{display:flex;flex-direction:column;gap:1px;padding:9px 14px;
 border-radius:13px;border:1px solid rgba(230,193,105,.26);
 background:linear-gradient(180deg,rgba(255,255,255,.06),rgba(5,8,11,.4));
 box-shadow:inset 0 1px 0 rgba(255,246,216,.14)}
.hcinema .hcstat .k{font-size:10px;letter-spacing:.13em;text-transform:uppercase;
 color:var(--dim2);font-weight:700}
.hcinema .hcstat .v{font-family:var(--fcond);font-size:21px;font-weight:800;
 color:var(--goldw);font-variant-numeric:tabular-nums}
@media(max-width:520px){.hcinema{padding:22px 17px 20px;border-radius:19px}
 .hcinema h1{font-size:29px}}
@media(prefers-reduced-motion:reduce){.hcinema::after{animation:none;opacity:0}}

/* --- Cinta de noticias en vivo ------------
   Marquesina horizontal sin JS: la pista se duplica y se desplaza al 50%, asi
   el bucle es continuo y sin salto. ``overflow:hidden`` recorta lo que sale. */
.newsrail{position:relative;overflow:hidden;margin:0 0 18px;
 border:1px solid rgba(230,193,105,.28);border-radius:14px;
 background:linear-gradient(90deg,rgba(24,25,31,.72),rgba(12,13,17,.82));
 -webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);
 display:flex;align-items:center}
.newsrail .nrtag{flex:0 0 auto;display:inline-flex;align-items:center;gap:7px;
 padding:10px 13px;font-size:10.5px;font-weight:800;letter-spacing:.14em;
 text-transform:uppercase;color:#241a02;white-space:nowrap;
 background:linear-gradient(180deg,#ffe9b8,#e6c169 60%,#c9a34d);
 border-right:1px solid rgba(230,193,105,.4)}
.newsrail .nrtag .nrdot{width:7px;height:7px;border-radius:50%;background:#241a02;
 animation:nrpulse 1.8s ease-in-out infinite}
@keyframes nrpulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.35;transform:scale(.72)}}
.newsrail .nrtrack{display:flex;gap:38px;white-space:nowrap;
 padding:10px 0 10px 18px;animation:nrscroll 34s linear infinite;
 will-change:transform}
.newsrail:hover .nrtrack{animation-play-state:paused}
.newsrail .nritem{display:inline-flex;align-items:center;gap:9px;font-size:13px;
 color:var(--dim);white-space:nowrap}
.newsrail .nritem b{color:#f6e6bd;font-weight:700}
.newsrail .nritem .nric{color:var(--gold2);line-height:0;flex:0 0 auto}
.newsrail .nritem .nric svg{width:15px;height:15px}
@keyframes nrscroll{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media(prefers-reduced-motion:reduce){.newsrail .nrtrack{animation:none}
 .newsrail .nrtag .nrdot{animation:none}}

/* --- Moneda interactiva ------------
   El disco reacciona: gira al pasar el cursor, se hunde al pulsarlo y suelta
   un destello. Todo con ``transform``/``opacity`` para no tocar el layout.
   ``translateZ(0)`` lo promueve a su propia capa de composicion: sin esto el
   navegador lo repinta junto al documento en cada fotograma de scroll y el
   disco parece "bailar" unos pixeles mientras se desplaza la pagina. */
/* Destello que sale del disco al pulsarlo. */
@keyframes cfpop{from{opacity:.9;transform:scale(.7)}to{opacity:0;transform:scale(1.5)}}

/* --- Panel de notificaciones (rediseno) ------------
   Cabecera con contador, filas con avatar de color por tipo y punto de no
   leido, y un pie que lleva al historial completo. */
.bellpanel .bh{display:flex;align-items:center;justify-content:space-between;
 gap:10px;padding:2px 6px 12px}
.bellpanel .bh .bht{font-size:12.5px;font-weight:800;letter-spacing:.02em;
 color:#f6e6bd;text-transform:none}
.bellpanel .bh .bhc{font-size:10.5px;font-weight:800;letter-spacing:.1em;
 text-transform:uppercase;color:#241a02;padding:3px 9px;border-radius:999px;
 background:linear-gradient(180deg,#ffe9b8,#e6c169 60%,#c9a34d);
 box-shadow:0 0 12px -2px rgba(230,193,105,.6)}
.bellpanel .bitem{position:relative;transition:background .15s,transform .15s}
.bellpanel .bitem:hover{background:rgba(230,193,105,.09);transform:translateX(2px)}
.bellpanel .bitem.unread::before{content:"";position:absolute;left:3px;top:50%;
 margin-top:-3px;width:6px;height:6px;border-radius:50%;background:var(--elite);
 box-shadow:0 0 8px rgba(255,215,0,.7)}
.bellpanel .bav{color:#231703}
.bellpanel .bav.k-seguidor{background:linear-gradient(140deg,#bfe0ff,#5FB0FF 55%,#2A6BC4)}
.bellpanel .bav.k-comentario{background:linear-gradient(140deg,#ffe9b8,#e6c169 55%,#c9a34d)}
.bellpanel .bav.k-reaccion{background:linear-gradient(140deg,#ffc9d4,#e07a8b 55%,#b04a5c)}
.bellpanel .bfoot{display:block;text-align:center;margin-top:8px;padding:10px;
 border-radius:12px;border:1px solid var(--line);background:var(--nav-item);
 font-size:12.5px;font-weight:700;color:var(--gold2);text-decoration:none}
.bellpanel .bfoot:hover{border-color:var(--gold2);background:rgba(230,193,105,.1);
 text-decoration:none}

/* --- Perfil social tipo pagina: pestanas sin JavaScript ------------------ */
.pftabs{position:relative;margin-top:14px}
.pftabin{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}
.pftabbar{display:flex;gap:2px;overflow-x:auto;border-bottom:1px solid var(--line);
 scrollbar-width:none}
.pftabbar::-webkit-scrollbar{display:none}
.pftabbar label{cursor:pointer;flex:0 0 auto;padding:10px 13px;color:var(--dim);
 font-size:var(--t-sm,13.5px);font-weight:700;line-height:1.2;white-space:nowrap;
 border-bottom:2px solid transparent;transition:color .16s,border-color .16s}
.pftabbar label:hover{color:var(--gold2)}
@media(max-width:560px){
 /* Cuatro etiquetas completas caben en un telefono de 390 px si el texto
    baja un punto: "Actividad" deja de quedar fuera del carril. */
 .pftabbar label{font-size:11px;padding:9px 5px;letter-spacing:0}
}
#pftab-posts:checked~.pftabbar label[for="pftab-posts"],
#pftab-media:checked~.pftabbar label[for="pftab-media"],
#pftab-info:checked~.pftabbar label[for="pftab-info"],
#pftab-activity:checked~.pftabbar label[for="pftab-activity"]{
 color:var(--gold2);border-bottom-color:var(--gold2)}
.pfpanes{margin-top:14px}
.pfpane{display:none}
#pftab-posts:checked~.pfpanes #pane-posts,
#pftab-media:checked~.pfpanes #pane-media,
#pftab-info:checked~.pfpanes #pane-info,
#pftab-activity:checked~.pfpanes #pane-activity{display:block}
.pfmedia-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));
 gap:10px}
.pfmedia{position:relative;display:block;overflow:hidden;border-radius:14px;
 border:1px solid var(--line);background:var(--nav-item);text-decoration:none;
 color:var(--txt);min-height:120px}
.pfmedia img,.pfmedia video{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;
 background:#050608}
.pfmedia span{display:block;padding:8px 10px;font-size:var(--t-xs,12px);line-height:1.35;
 color:var(--dim);overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;
 -webkit-box-orient:vertical}
.pfmedia:hover{border-color:var(--gold2);text-decoration:none}
.pfinfo{display:grid;gap:8px}
.pfinfo-row{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;
 padding:10px 0;border-bottom:1px solid var(--line)}
.pfinfo-row:last-child{border-bottom:0}
.pfinfo-k{color:var(--dim);font-size:var(--t-xs,12px);font-weight:650}
.pfinfo-v{color:var(--txt);font-size:var(--t-sm,13.5px);font-weight:700;text-align:right;
 overflow-wrap:anywhere}
.pfactivity{display:grid;gap:2px}
.pfrow{display:flex;align-items:center;gap:11px;padding:10px 2px;
 border-bottom:1px solid var(--line)}
.pfrow:last-of-type{border-bottom:0}
.pfrow-ic{flex:0 0 30px;width:30px;height:30px;border-radius:9px;display:grid;
 place-items:center;background:rgba(230,193,105,.10);color:var(--gold2)}
.pfrow-ic svg{width:15px;height:15px}
.pfrow-tx{min-width:0;flex:1;display:flex;flex-direction:column}
.pfrow-n{font-size:var(--t-sm,12.5px);font-weight:700;color:var(--txt)}
.pfrow-b{font-size:var(--t-xs,11px);color:var(--dim2);overflow:hidden;
 text-overflow:ellipsis;white-space:nowrap}
.pfrow-when{margin-left:auto;color:var(--dim2);font-size:var(--t-xs,12px);
 font-variant-numeric:tabular-nums;white-space:nowrap}
.pf-bio{margin:10px 0 0;color:var(--dim);font-size:var(--t-sm,13.5px);line-height:1.55;
 max-width:70ch}
.pf-empty .abtn{margin-top:10px}
/* Muro: filtros superiores */
.gx-tabs{display:flex;gap:4px;overflow-x:auto;margin:0 0 14px;padding:4px;
 border:1px solid var(--gx-line-soft);border-radius:14px;background:var(--gx-card);
 scrollbar-width:none}
.gx-tabs::-webkit-scrollbar{display:none}
.gx-tabs a{flex:0 0 auto;padding:9px 14px;border-radius:10px;color:var(--gx-dim2);
 font-size:var(--t-sm,13.5px);font-weight:700;text-decoration:none;white-space:nowrap}
.gx-tabs a:hover{color:var(--gx-txt);background:rgba(255,255,255,.05)}
.gx-tabs a.on{color:#231703;background:linear-gradient(180deg,#ffe9b8,#e6c169 62%,#c9a34d);
 box-shadow:0 4px 14px -8px rgba(230,193,105,.8)}
@media(max-width:560px){.gx-tabs a{padding:8px 11px;font-size:var(--t-xs,12px)}}
/* --- Contadores estables y titulos limpios ------------------------------- */
.cnum,.coin,.pf-stat b,.pfsocial b,.gx-rtotal,.mscount b,.gxstat .v,
.wkpass-metric .v,.pfinfo-v,.pfrow-when{font-variant-numeric:tabular-nums}
.gx-title,.lvl1,.pfname,.pfsec,.pf-name{font-style:normal;letter-spacing:-.02em}
"""

SHELL_CSS = r"""
/* ---- Armazon unico de la aplicacion ------------
   Una sola barra superior para TODAS las superficies: marca, navegacion
   primaria, saldo y un menu desplegable con los accesos secundarios. La
   navegacion primaria va en linea; el desplegable (un <details>, sin JS) solo
   lleva destinos que no estan en la barra, para no duplicar. Al ser HTML+CSS
   puro funciona bajo la CSP deny-by-default de cualquier pagina. */
.appbar{position:sticky;top:0;z-index:60;background:rgba(8,10,12,.94);
 -webkit-backdrop-filter:blur(14px) saturate(140%);
 backdrop-filter:blur(14px) saturate(140%);border-bottom:1px solid var(--line);
 box-shadow:0 1px 0 rgba(255,255,255,.05),0 14px 34px -26px rgba(0,0,0,.85)}
.appbar .inner{position:relative;max-width:1160px;margin:0 auto;display:flex;
 align-items:center;gap:12px;padding:9px 16px;flex-wrap:nowrap}
/* La cabecera de la consola mide lo mismo que su columna de contenido: si
   ocupara el ancho de la ventana, en un monitor ancho la marca quedaria a
   cientos de pixeles del contenido que encabeza. */
body[data-shell="app"] .appbar .inner{max-width:var(--shellw)}
/* CTA y desplegable no se encogen nunca: si el ancho aprieta, lo que cede es
   el bloque de marca (min-width:0 + overflow), no el boton de acceso. Antes
   el CTA caia a una tercera fila entre 360 y 414 px. */
.appbar .cta,.appbar .live{flex:0 0 auto}
/* Chip de sesion: avatar, apodo y estilo del avatar elegido. Es el unico
   elemento que dice "estas dentro y este eres tu" en todas las pantallas. */
.uchip{display:inline-flex;align-items:center;gap:8px;flex:0 0 auto;min-width:0;
 padding:4px 10px 4px 4px;border:1px solid var(--line);border-radius:999px;
 background:var(--nav-item);text-decoration:none;color:var(--txt);
 max-width:200px}
.uchip:hover{text-decoration:none;border-color:var(--gold2)}
.uchip .uava{display:inline-flex;flex:0 0 auto}
.uchip .uava svg{width:26px;height:26px;display:block;border-radius:9px}
.uchip .uname{font-weight:800;font-size:12.5px;white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis;min-width:0}
.uchip .urole{font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;
 color:var(--dim2);white-space:nowrap;flex:0 0 auto}
@media(max-width:640px){
 /* En movil el chip se queda en el avatar: el apodo ya vive en el perfil y el
    ancho de la barra es el recurso mas escaso. */
 .uchip{max-width:44px;padding:3px;gap:0}
 .uchip .uname,.uchip .urole{display:none}
 .uchip .uava svg{width:28px;height:28px}
}
/* Mantener pulsada la marca no debe seleccionar texto ni abrir el menu del
   sistema (callout): la barra es un armazon, no contenido que se copie. */
.appbar,.appbar a,.appbar button{-webkit-user-select:none;user-select:none;
 -webkit-touch-callout:none;-webkit-user-drag:none}
.bmark{display:flex;align-items:center;gap:10px;min-width:0;flex:1 1 auto;
 text-decoration:none;overflow:hidden}
.bmark img{pointer-events:none}
.bmark:hover{text-decoration:none}
.bmark img{width:36px;height:36px;object-fit:contain;flex:0 0 auto}
.bmark .bt{display:flex;flex-direction:column;line-height:1;min-width:0;
 overflow:hidden}
.bname{font-weight:800;letter-spacing:.5px;font-size:16px;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis;max-width:100%;
 background:linear-gradient(92deg,var(--gold2),var(--gold) 45%,var(--vio2));
 -webkit-background-clip:text;background-clip:text;color:transparent}
.bname i{font-style:normal;-webkit-text-fill-color:var(--gold2);color:var(--gold2)}
.bsub{font-size:10.5px;letter-spacing:.3em;text-transform:uppercase;
 color:var(--dim2);margin-top:3px}
/* CTA de acceso/registro en la barra. Solo se pinta sin sesion, para que la
   entrada al alta sea visible y no viva unicamente en el desplegable. */
.appbar .cta{display:inline-flex;align-items:center;gap:6px;flex:0 0 auto;
 padding:7px 12px;border-radius:10px;font-size:12.5px;font-weight:700;
 color:#231703;background:var(--grad-button);white-space:nowrap;text-decoration:none;
 border:1px solid rgba(255,241,177,.5);box-shadow:0 0 10px rgba(230,193,105,.22)}
.appbar .cta:hover{filter:brightness(1.07);text-decoration:none}
/* Accesos de las paginas secundarias (portal, privacidad, planes, cuenta).
   Antes eran <a> sin estilo dentro de la barra: heredaban el azul y el
   subrayado del navegador y se veian como de otra web. */
.appbar .hback{display:inline-flex;align-items:center;gap:5px;flex:0 0 auto;
 padding:7px 11px;border-radius:10px;border:1px solid var(--line);
 background:var(--nav-item);color:var(--txt);font-size:12.5px;font-weight:700;
 white-space:nowrap;text-decoration:none;transition:border-color .15s,color .15s}
.appbar .hback:hover{border-color:var(--gold2);color:var(--gold2);text-decoration:none}
.appbar .hback svg{width:15px;height:15px}
.appbar .hsub{color:var(--dim);font-size:12.5px;white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis;max-width:22ch}
.appbar .hlinks{display:inline-flex;gap:14px;flex:0 0 auto}
.appbar .hlinks a{color:var(--dim);font-size:12.5px;font-weight:600;
 text-decoration:none;white-space:nowrap}
.appbar .hlinks a:hover{color:var(--gold2);text-decoration:none}
/* ---- Buscador de la barra ------------
   Una pastilla compacta entre la marca y la navegacion. Es un <form> GET a
   /buscar: funciona sin JavaScript y bajo la CSP mas estricta (default-src
   'none'), porque no ejecuta nada. En pantallas estrechas se encoge a un boton
   con la lupa que lleva a la misma pagina, en vez de robarle ancho al saldo y
   al chip de sesion, que son los datos que no pueden desaparecer. */
.hsearch{display:flex;align-items:center;gap:8px;flex:1 1 200px;min-width:0;
 max-width:300px;padding:6px 6px 6px 12px;border-radius:999px;
 border:1px solid var(--line);background:rgba(255,255,255,.035);
 transition:border-color .18s,background .18s}
.hsearch:focus-within{border-color:var(--gold2);background:rgba(230,193,105,.07)}
.hsearch svg{width:16px;height:16px;flex:0 0 auto;color:var(--dim2)}
.hsearch:focus-within svg{color:var(--gold2)}
.hsearch input{flex:1 1 auto;min-width:0;padding:4px 0;border:0;background:none;
 color:var(--txt);font-size:13.5px}
.hsearch input::placeholder{color:var(--dim2)}
.hsearch input:focus{outline:none}
.hsearch button{flex:0 0 auto;width:auto;padding:6px 13px;border:0;border-radius:999px;
 cursor:pointer;font:inherit;font-size:12px;font-weight:800;color:#231703;
 background:var(--grad-button);white-space:nowrap}
.hsearch button:hover{filter:brightness(1.07)}
/* Sin sesion la barra va mas cargada (marca + buscador + navegacion + entrar):
   el buscador cede ancho antes que cualquier boton. */
@media(max-width:1000px){.hsearch{max-width:210px}}
@media(max-width:899px){
 /* En pantallas estrechas el buscador es solo la lupa enlazada
    (``.hsearch-mini``). El campo colapsado dibujaba una segunda lupa
    identica que no enviaba nada: dos botones para lo mismo apretaban la
    marca hasta recortar "GRIID". */
 .hsearch{display:none}
}
/* La pastilla estrecha es un enlace a /buscar; su etiqueta se lee en el lector. */
.hsearch-mini{display:none}
@media(max-width:899px){.hsearch-mini{display:inline-flex}}
.sres{display:flex;align-items:center;gap:12px;padding:12px 14px;border-radius:14px;
 border:1px solid var(--line);background:var(--card2);text-decoration:none;color:var(--txt);
 margin-bottom:9px;transition:border-color .16s,transform .16s}
.sres:hover{border-color:var(--gold2);transform:translateX(2px);text-decoration:none}
.sres-ic{flex:0 0 auto;display:grid;place-items:center;width:38px;height:38px;
 border-radius:11px;color:var(--gold2);background:rgba(230,193,105,.1)}
.sres-ic svg{width:18px;height:18px}
.sres-tx{min-width:0;flex:1;display:flex;flex-direction:column;gap:2px}
.sres-t{font-size:14.5px;font-weight:700}
.sres-s{font-size:12.5px;color:var(--dim);line-height:1.4}
.sres-go{flex:0 0 auto;color:var(--dim2)}
.sres-go svg{width:17px;height:17px}
.sgroup{margin-bottom:22px}
.sgroup-h{margin:0 0 10px;font-size:11px;font-weight:800;letter-spacing:.11em;
 text-transform:uppercase;color:var(--gold2)}
@media(max-width:860px){.appbar .hsub{display:none}}
@media(max-width:640px){.appbar .hlinks{display:none}}
/* Acceso compacto a Ajustes: mismo tamano que el resto de controles de la
   barra, pero lleva a la pantalla dedicada en vez de abrir un panel encima. */
.mset{flex:0 0 auto;width:40px;height:40px;
 display:grid;place-items:center;border:1px solid var(--line);border-radius:12px;
 background:var(--nav-item);color:var(--txt);text-decoration:none;
 transition:border-color .15s,color .15s}
.mset:hover,.mset:focus-visible{border-color:var(--gold2);color:var(--gold2)}
.mset svg{width:20px;height:20px}
.appbar .live{display:inline-flex;align-items:center;gap:6px;font-size:11px;
 font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--dim);
 border:1px solid var(--line);background:var(--nav-item);padding:6px 10px;
 border-radius:999px;white-space:nowrap;flex:0 0 auto}
.appbar .live .dot{width:6px;height:6px;border-radius:50%;background:var(--dim2)}
.appbar .live.on{color:var(--gold2);border-color:rgba(230,193,105,.45)}
.appbar .live.on .dot{background:var(--gold2);box-shadow:0 0 8px var(--gold2);
 animation:pulse 1.8s ease-in-out infinite}
.appbar .live.warn{color:#ffd166;border-color:rgba(255,209,102,.4)}
.appbar .live.warn .dot{background:#ffd166}
.appbar .live.sim{color:var(--gold2);border-color:rgba(230,193,105,.45)}
.appbar .live.sim .dot{background:var(--gold2)}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
@media (prefers-reduced-motion:reduce){.appbar .live.on .dot{animation:none}}
@media(max-width:1140px){
 /* En las paginas secundarias (p. ej. /soporte) la fila suma marca, buscador,
    CTA y el chip "Atras". El texto del chip cede antes que la marca: el icono
    de volver se lee solo y la etiqueta sigue en el lector de pantalla. */
 .appbar .hback span{display:none}
 .appbar .hback{padding:7px 9px}
}
@media(max-width:640px){
 .appbar .inner{gap:8px;padding:8px 12px}
 .bname{font-size:15px}
 .bsub{letter-spacing:.22em}
 .appbar .live{font-size:10.5px;padding:5px 8px}
 .appbar .cta{padding:6px 9px;font-size:11px}
 .bmark{gap:8px}
 .bmark img{width:32px;height:32px}
}
@media(max-width:400px){
 /* Un solo renglon incluso en movil: el boton de acceso se acorta y la
    insignia de estado se reduce, pero nada baja a una segunda fila. */
 .appbar .live{padding:4px 7px;font-size:10.5px}
 .appbar .live .dot{width:5px;height:5px}
 .appbar .cta{padding:6px 8px;font-size:11px}
 .bname{font-size:14.5px}
 .bmark img{width:30px;height:30px}
}
@media(max-width:340px){
 /* Ultimo recurso: se oculta el texto del CTA dejando solo el icono de acceso
    implicito, para conservar el renglon unico. */
 .appbar .live{display:none}
}


/* Insignia de cuenta oficial verificada, reutilizable en cualquier pagina.
   El disco trae su propio azul en el SVG (marca de red social), asi que aqui
   solo se alinea y se le da un halo suave. Antes heredaba el dorado por
   ``currentColor`` y sobre fondo claro se perdia. */
.gx-verified{display:inline-flex;align-items:center;vertical-align:-.28em;
 filter:drop-shadow(0 1px 3px rgba(11,95,208,.45))}
.gx-verified svg{display:block}
.gx-verified-inline{display:inline-flex;align-items:center;vertical-align:-.28em}
.gx-seal{color:var(--gold2)}

/* --- Portada social (feed), tema Galaxy (Dark & Gold) ------------
   Vive aqui y no en su propio modulo porque la regla del proyecto es una sola
   hoja de estilo por pagina: dos hojas con clases solapadas se reescribirian en
   silencio. Todo va bajo body.gx-feed, que solo lleva la portada. La portada
   usa los mismos tokens que la consola, asi que cabecera, barra inferior y
   tarjetas leen como una sola pieza; no hay ninguna superficie clara que
   repintar y por eso no hace falta tocar la cabecera. */
body.gx-feed{
  background:
    radial-gradient(1100px 600px at 12% -8%, rgba(230,193,105,.10) 0%, transparent 60%),
    linear-gradient(180deg,#0a0b0e 0%,#100c07 100%);
  color:#efe8d8; min-height:100vh;
  /* Radio unico de la familia de tarjetas del feed: antes cada bloque eligio el
     suyo (14/18/20 px) y el conjunto se leia desigual. El hero conserva un
     radio mayor porque es la pieza destacada, no una tarjeta mas. */
  --gx-r:16px;
  /* Tokens del tema de la portada. Se declaran bajo body.gx-feed, no en :root,
     para que solo el feed los herede y ninguna otra vista cambie de color. */
  --gx-card:rgba(24,25,31,.62);
  --gx-line:rgba(230,193,105,.20);
  --gx-line-soft:rgba(255,255,255,.09);
  --gx-txt:#efe8d8;
  --gx-dim2:#b3a892;
  --gx-dim3:#8a8070;
}
body.gx-feed .foot{color:var(--gx-dim3)}
.gx-wrap{max-width:1120px;margin:0 auto;padding:22px 16px 64px}
.gx-hero{
  background:linear-gradient(180deg,rgba(30,30,36,.72),rgba(18,19,24,.78));
  backdrop-filter:blur(18px) saturate(140%);
  -webkit-backdrop-filter:blur(18px) saturate(140%);
  border:1px solid var(--gx-line);border-radius:24px;padding:30px 28px;
  box-shadow:0 24px 60px -34px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,255,255,.05);
}
/* Portada con imagen: el render del tema llena la caja y el copy va encima.
   El velo oscuro garantiza contraste del texto sobre cualquier zona de la
   imagen, sin depender de que el render sea oscuro en ese punto. */
.gx-hero:has(.gx-hero-img){
  position:relative;overflow:hidden;padding:0;min-height:340px;
  display:flex;align-items:flex-end;
}
.gx-hero-img{
  position:absolute;inset:0;width:100%;height:100%;object-fit:cover;
  object-position:center;display:block;z-index:0;
}
.gx-hero-veil{
  position:absolute;inset:0;z-index:1;
  background:linear-gradient(180deg,rgba(8,9,12,.30) 0%,rgba(8,9,12,.72) 58%,rgba(8,9,12,.94) 100%);
}
.gx-hero-copy{position:relative;z-index:2;padding:30px 28px}
@media(max-width:600px){.gx-hero-copy{padding:22px 18px}.gx-hero:has(.gx-hero-img){min-height:300px}}
.gx-kicker{
  display:inline-block;font-size:12.5px;font-weight:700;letter-spacing:.14em;
  text-transform:uppercase;color:var(--gold2);
  background:rgba(230,193,105,.12);border:1px solid rgba(230,193,105,.28);
  border-radius:999px;padding:5px 12px;
}
.gx-hero h1{
  margin:14px 0 8px;font-size:clamp(30px,5vw,46px);line-height:1.05;
  letter-spacing:-.02em;color:#f6e6bd;
}
.gx-lead{margin:0 0 18px;color:var(--gx-dim2);font-size:16px;max-width:62ch}
.gx-btn{
  display:inline-flex;align-items:center;gap:8px;border:0;cursor:pointer;
  font:inherit;font-weight:700;font-size:14.5px;padding:11px 18px;border-radius:12px;
  background:var(--grad-button);color:#231703;text-decoration:none;
  box-shadow:0 10px 24px -12px rgba(230,193,105,.85);
  transition:transform .12s ease,box-shadow .12s ease;
}
.gx-btn:hover{transform:translateY(-1px);box-shadow:0 14px 30px -12px rgba(230,193,105,.95)}
.gx-sec{
  background:rgba(255,255,255,.05);color:var(--gx-txt);
  border:1px solid var(--gx-line-soft);box-shadow:none;
}
.gx-note{
  margin:16px 0 0;padding:13px 16px;border-radius:14px;font-size:14.5px;
  background:var(--gx-card);border:1px solid var(--gx-line-soft);
  color:var(--gx-dim2);backdrop-filter:blur(12px);
}
.gx-note.gx-ok{
  background:rgba(34,181,115,.12);border-color:rgba(34,181,115,.34);color:#7ee0ac}
.gx-note.gx-warn{
  background:rgba(230,193,105,.12);border-color:rgba(230,193,105,.36);color:#f0d79b}
.gx-grid{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:20px;margin-top:20px}
@media(max-width:900px){.gx-grid{grid-template-columns:1fr}}
.gx-col{min-width:0}
.gx-compose{
  background:var(--gx-card);backdrop-filter:blur(16px) saturate(140%);
  -webkit-backdrop-filter:blur(16px) saturate(140%);
  border:1px solid var(--gx-line);border-radius:var(--gx-r);padding:16px;
  box-shadow:0 18px 44px -30px rgba(0,0,0,.95);margin-bottom:18px;
}
.gx-compose textarea{
  width:100%;box-sizing:border-box;resize:vertical;border-radius:14px;padding:12px 14px;
  border:1px solid var(--gx-line-soft);background:rgba(5,8,11,.55);
  font:inherit;font-size:15px;color:var(--gx-txt);min-height:76px;
}
.gx-compose textarea:focus,.gx-compose input:focus,.gx-compose select:focus{
  outline:2px solid rgba(230,193,105,.5);outline-offset:1px;
}
.gx-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:10px}
/* Composer con la cara del autor: el campo deja de ser anonimo y se lee como
   un muro social. La fila alinea avatar y caja; en movil el avatar se mantiene
   a la izquierda porque es lo que identifica quien publica. */
.gx-compose-row{display:flex;gap:12px;align-items:flex-start}
.gx-compose-main{flex:1;min-width:0}
.gx-cav-big{flex:0 0 44px;width:44px;height:44px;border-radius:50%;overflow:hidden;
  display:grid;place-items:center;border:1px solid var(--gx-line);
  background:radial-gradient(circle at 50% 35%,#241d10,#14100a)}
.gx-cav-big svg{width:44px;height:44px}
.gx-btn svg{vertical-align:-3px;margin-right:2px}
.gx-row input,.gx-row select{
  border-radius:11px;padding:10px 12px;border:1px solid var(--gx-line-soft);
  background:rgba(5,8,11,.55);font:inherit;font-size:14.5px;color:var(--gx-txt);
}
.gx-row input{width:150px}
.gx-row .gx-btn{margin-left:auto}
/* M94: fila de adjuntos del compositor. Los botones son etiquetas de un input
   de fichero oculto; el estado de la subida se anuncia en la nota. */
.gx-row-media{gap:8px}
.gx-attach{
  display:inline-flex;align-items:center;gap:6px;cursor:pointer;
  font-size:12.5px;font-weight:650;color:var(--gx-dim2);
  padding:7px 12px;border-radius:10px;
  box-shadow:inset 0 0 0 1px var(--gx-line-soft);
  transition:color .15s,box-shadow .15s}
.gx-attach:hover{color:var(--gold2);box-shadow:inset 0 0 0 1px rgba(230,193,105,.45)}
.gx-attach-note{font-size:12.5px;color:var(--gx-dim3);align-self:center}
.gx-attach-note:empty{display:none}
.gx-guest{display:flex;flex-direction:column;gap:12px}
.gx-guest p{margin:0;color:var(--gx-dim2);font-size:14.5px}
.gx-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.gx-post{
  display:block;padding:16px;margin-bottom:12px;position:relative;
  background:var(--gx-card);backdrop-filter:blur(14px) saturate(140%);
  -webkit-backdrop-filter:blur(14px) saturate(140%);
  border:1px solid var(--gx-line-soft);border-radius:var(--gx-r);
  box-shadow:0 18px 44px -32px rgba(0,0,0,.95);
}
.gx-av{
  flex:0 0 44px;width:44px;height:44px;border-radius:50%;display:grid;place-items:center;
  font-weight:750;font-size:15px;color:#231703;letter-spacing:.02em;
  background:linear-gradient(140deg,#ffe9b8,#e6c169 55%,#c9a34d);
}
.gx-av .avsvg,.gx-cav .avsvg{width:100%;height:100%;display:block;border-radius:50%}
.gx-av-ver{
  box-shadow:0 0 0 2px var(--gold2),0 0 12px var(--halo-gold);
}
.gx-cav .avsvg{width:26px;height:26px}
.gx-body{min-width:0;flex:1}
.gx-head{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
/* M94: la cabecera pasa a ser avatar + columna (nombre arriba, meta debajo).
   El nombre y el boton de seguir comparten linea, como en un muro social. */
.gx-head{align-items:flex-start;flex-wrap:nowrap;gap:11px}
.gx-who{min-width:0;flex:1}
.gx-nameline{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.gx-meta{margin-left:0}
.gx-follow{margin:0 0 0 auto;display:inline-flex}
.gx-fbtn{
  border:0;cursor:pointer;font:inherit;font-size:12.5px;font-weight:700;
  padding:5px 13px;border-radius:999px;color:#231703;
  background:linear-gradient(140deg,#ffe9b8,#e6c169 60%,#c9a34d);
  transition:filter .15s,transform .08s}
.gx-fbtn:hover{filter:brightness(1.08)}
.gx-fbtn:active{transform:scale(.97)}
.gx-fbtn-on{
  background:transparent;color:var(--gx-dim2);
  box-shadow:inset 0 0 0 1px var(--gx-line-soft)}
.gx-fbtn-on:hover{color:#ff9b9b;box-shadow:inset 0 0 0 1px rgba(214,80,80,.5)}
/* M94: la media sale del padding de la tarjeta (full-bleed) para que su borde
   toque el de la tarjeta. Es la division visual que separa una publicacion de
   la siguiente; el margen lateral se anula solo en este bloque. */
.gx-media{
  margin:12px -16px -4px;padding:0;overflow:hidden;
  background:rgba(0,0,0,.28)}
.gx-media img,.gx-media video{
  display:block;width:100%;height:auto;max-height:70vh;object-fit:cover}
.gx-media-clip video{background:#000}
@media(max-width:560px){.gx-media{margin:11px -14px -4px}}
.gx-name{font-weight:700;color:#f6e6bd;font-size:15px}
a.gx-name{text-decoration:none}
a.gx-name:hover{color:var(--goldw);text-decoration:underline}
.gx-handle{color:var(--gx-dim3);font-size:13.5px}
.gx-meta{color:var(--gx-dim3);font-size:12.5px;margin-left:auto}
.gx-text{margin:7px 0 0;color:#ddd3c0;font-size:15px;line-height:1.55;word-wrap:break-word}
.gx-del{margin:0}
.gx-del button{
  border:0;background:transparent;color:var(--gx-dim3);cursor:pointer;font-size:20px;
  line-height:1;padding:2px 6px;border-radius:8px;
}
.gx-del button:hover{background:rgba(214,80,80,.16);color:#ff9b9b}
.gx-empty{
  text-align:center;padding:38px 20px;border-radius:var(--gx-r);
  background:var(--gx-card);border:1px dashed rgba(230,193,105,.3);color:var(--gx-dim2);
}
.gx-empty h3{margin:0 0 6px;color:#f6e6bd}
.gx-empty p{margin:0;font-size:14.5px}
.gx-side{display:flex;flex-direction:column;gap:14px}
.gx-card{
  background:var(--gx-card);backdrop-filter:blur(14px);
  -webkit-backdrop-filter:blur(14px);
  border:1px solid var(--gx-line-soft);border-radius:var(--gx-r);padding:16px 18px;
  box-shadow:0 18px 44px -34px rgba(0,0,0,.95);
}
.gx-card h3{margin:0 0 7px;font-size:14.5px;color:#f6e6bd}
.gx-dim{margin:0;color:var(--gx-dim2);font-size:13.5px;line-height:1.5}

/* Barra de acciones: reaccionar, comentar y compartir. Los gestos viven bajo el
   texto, separados por un filete fino, como en cualquier muro moderno. */
.gx-actions{
  display:flex;align-items:center;gap:6px;margin-top:11px;padding-top:9px;
  flex-wrap:wrap;row-gap:4px;
  border-top:1px solid var(--gx-line-soft)}
.gx-act{margin:0;display:inline-flex}
.gx-rwrap{position:relative;display:inline-flex;margin:0}

/* El boton de reaccion toma el color de la reaccion puesta (--rc). En reposo es
   gris; con reaccion, su tono. La transicion es corta: la barra no debe bailar. */
.gx-like,.gx-act>span.gx-like{
  display:inline-flex;align-items:center;gap:6px;border:0;cursor:pointer;
  background:transparent;font:inherit;font-size:13.5px;font-weight:650;
  color:var(--gx-dim2);padding:5px 9px;border-radius:9px;
  transition:color .15s,background .15s,transform .1s}
.gx-like:hover{background:rgba(230,193,105,.10);color:var(--gold2)}
.gx-like.on{color:var(--rc,#e6c169)}
.gx-like.on svg{stroke:var(--rc,#e6c169)}
.gx-like.off{cursor:default}
.gx-like.gx-busy{opacity:.6;cursor:progress}
.gx-like.gx-busy svg{animation:gxpulse .9s ease-in-out infinite}
@keyframes gxpulse{0%,100%{transform:scale(1)}50%{transform:scale(1.18)}}

/* Selector de reacciones: una pildora que sube sobre el boton al posarse o al
   enfocar. Se controla por CSS (hover / focus-within) y, en tactil, por la
   clase .gx-open que pone el script: sin JS igual funciona el boton principal. */
.gx-rpick{
  position:absolute;bottom:calc(100% + 9px);left:0;z-index:40;
  display:flex;gap:3px;padding:7px 8px;border-radius:999px;
  background:linear-gradient(180deg,rgba(34,31,24,.98),rgba(17,16,13,.99));
  border:1px solid var(--gx-line);
  box-shadow:0 24px 48px -20px rgba(0,0,0,.96),
             0 1px 0 rgba(255,255,255,.05) inset;
  opacity:0;visibility:hidden;transform:translateY(7px) scale(.9);
  transform-origin:left bottom;
  transition:opacity .16s ease,transform .16s ease,visibility .16s}
.gx-rwrap:hover .gx-rpick,.gx-rwrap:focus-within .gx-rpick,.gx-rwrap.gx-open .gx-rpick{
  opacity:1;visibility:visible;transform:translateY(0) scale(1)}
.gx-rpick-form{margin:0;display:inline-flex}
.gx-rpick-b{
  width:38px;height:38px;border:0;border-radius:50%;cursor:pointer;
  display:grid;place-items:center;background:transparent;
  color:var(--rc,#e6c169);
  transition:transform .12s ease,background .12s ease}
.gx-rpick-b:hover{transform:translateY(-4px) scale(1.16);
  background:color-mix(in srgb,var(--rc,#e6c169) 18%,transparent)}
.gx-rpick-b:active{transform:scale(.94)}
.gx-rpick-b.on{background:color-mix(in srgb,var(--rc,#e6c169) 22%,transparent);
  box-shadow:0 0 0 1px color-mix(in srgb,var(--rc,#e6c169) 55%,transparent) inset}
.gx-rpick-b svg{width:21px;height:21px}

/* Resumen estilo Facebook: los emotes apilados y el total de personas. El
   numero es de personas, no de toques: el servidor guarda una reaccion por
   cuenta y publicacion. */
.gx-rsum{display:inline-flex;align-items:center;gap:7px;margin-top:9px}
.gx-rsum[hidden]{display:none}
.gx-rstack{display:inline-flex}
.gx-rico{
  width:22px;height:22px;border-radius:50%;display:grid;place-items:center;
  color:var(--rc,#e6c169);background:rgba(12,11,9,.9);
  box-shadow:0 0 0 1.5px rgba(10,9,7,.95);
  margin-left:-6px}
.gx-rico:first-child{margin-left:0}
.gx-rico svg{width:14px;height:14px}
.gx-rtotal{font-size:13px;font-weight:700;color:var(--gx-dim2)}
.gx-rx{display:block}

.gx-cmuted{color:var(--gx-dim3);font-size:13.5px;font-weight:600;
  display:inline-flex;align-items:center;gap:6px;padding:5px 9px}
.gx-share{text-decoration:none}
.gx-share:hover{color:var(--gold2);background:rgba(230,193,105,.10);border-radius:9px}
/* M101: compartir y guardar son formularios POST (registran el hecho real), no
   botones con JS. El formulario no debe romper la fila: se despoja de su caja. */
.gx-shareform,.gx-saveform{margin:0;display:inline-flex}
/* Guardar reutiliza el aspecto del boton de reaccion pero con su propio tono al
   estar activo: el guardado es un estado distinto del "me gusta", y pintarlos
   igual confundiria cual de los dos esta puesto. */
.gx-save.on{color:var(--gold2)}
.gx-save.on svg{stroke:var(--gold2);fill:rgba(230,193,105,.16)}
.gx-actions .gx-act+.gx-act,.gx-actions .gx-act+.gx-share,
.gx-actions .gx-act+.gx-shareform,.gx-actions .gx-act+.gx-saveform,
.gx-actions .gx-rwrap+.gx-act,.gx-actions .gx-rwrap+.gx-share,
.gx-actions .gx-rwrap+.gx-shareform,.gx-actions .gx-rwrap+.gx-saveform,
.gx-actions .gx-saveform+.gx-shareform,.gx-actions .gx-shareform+.gx-saveform{
  border-left:1px solid var(--gx-line-soft);padding-left:11px;margin-left:2px}
.gx-count{
  font-weight:750;font-size:12.5px;color:var(--gx-dim2);
  background:rgba(255,255,255,.07);border-radius:999px;padding:1px 7px;min-width:18px;
  text-align:center}
.gx-btn-sm{font-size:12.5px;padding:8px 13px;border-radius:10px}

/* M93: medalla de rango por actividad, junto al nombre del autor. El color lo
   trae la variable --rc desde el servidor, para que la tabla de rangos viva en
   un solo sitio (app/ranks.py) y no duplicada en la hoja. */
.gx-rankbadge{
  display:inline-flex;align-items:center;gap:4px;font-size:11px;font-weight:750;
  color:var(--rc,#e6c169);background:color-mix(in srgb,var(--rc,#e6c169) 14%,transparent);
  border:1px solid color-mix(in srgb,var(--rc,#e6c169) 38%,transparent);
  border-radius:999px;padding:1px 7px 1px 5px;letter-spacing:.2px;
  text-transform:uppercase;white-space:nowrap;vertical-align:middle}
.gx-rankbadge svg{width:12px;height:12px;flex:0 0 auto}

/* Hilo de comentarios: sangrado bajo la publicacion, cada uno con su avatar. */
.gx-thread{margin-top:10px;padding-top:10px;border-top:1px solid var(--gx-line-soft);
  display:flex;flex-direction:column;gap:9px}
.gx-comment{display:flex;gap:9px;align-items:flex-start}
.gx-cav{
  flex:0 0 26px;width:26px;height:26px;border-radius:50%;display:grid;
  place-items:center;font-size:11px;font-weight:750;color:#231703;
  background:linear-gradient(140deg,#ffe9b8,#e6c169 60%,#c9a34d)}
.gx-cbody{min-width:0;flex:1;display:flex;align-items:baseline;gap:6px;flex-wrap:wrap}
.gx-cname{font-weight:700;font-size:13.5px;color:#f6e6bd}
.gx-ctext{margin:0;font-size:13.5px;color:#ddd3c0;line-height:1.45;
  word-wrap:break-word;flex:1 1 100%}
.gx-cform{display:flex;gap:8px;align-items:center}
.gx-cform input{
  flex:1;min-width:0;border-radius:11px;padding:9px 12px;
  border:1px solid var(--gx-line-soft);background:rgba(5,8,11,.55);
  font:inherit;font-size:13.5px;color:var(--gx-txt)}
.gx-cform input:focus{outline:2px solid rgba(230,193,105,.5);outline-offset:1px}

/* Desglose de likes entregados. El verde brillante marca un dato real: solo se
   pinta cuando la publicacion nace de una orden con likes certificados. */
.gx-likesrow{display:flex;align-items:center;gap:9px;margin-top:9px}
.gx-likes{
  display:inline-block;font-weight:750;font-size:14.5px;letter-spacing:.01em;
  color:#7ee0ac;background:rgba(34,181,115,.14);
  border:1px solid rgba(34,181,115,.34);border-radius:999px;padding:3px 11px;
}
.gx-likes-total{color:var(--gx-dim3);font-size:12.5px}
.gx-rank{margin-top:9px;border-radius:7px;display:block}
/* Sello corporativo: solo lo llevan las publicaciones de la propia plataforma. */
.gx-official{
  font-size:11px;font-weight:750;letter-spacing:.09em;text-transform:uppercase;
  color:#f0d79b;background:rgba(230,193,105,.14);
  border:1px solid rgba(230,193,105,.34);border-radius:6px;padding:2px 7px;
}
/* Aviso de moderacion antes de enviar (el servidor decide igual). */
.gx-modwarn{
  margin-top:9px;font-size:13.5px;color:#f0d79b;background:rgba(230,193,105,.12);
  border:1px solid rgba(230,193,105,.36);border-radius:11px;padding:8px 11px;
}

/* Avisos flotantes de pedidos recientes (anonimizados). Esquina inferior
   izquierda, en el flujo del documento: sin overlay a pantalla completa y sin
   robar el foco, para no estorbar a quien esta leyendo o publicando. */
.gx-toasts{
  position:fixed;left:16px;bottom:16px;z-index:40;
  display:flex;flex-direction:column;gap:8px;max-width:min(340px,88vw);
  pointer-events:none;
}
.gx-toast{
  display:flex;align-items:center;gap:8px;flex-wrap:wrap;
  font-size:13.5px;color:#ddd3c0;
  background:linear-gradient(180deg,rgba(30,30,36,.95),rgba(16,17,21,.97));
  backdrop-filter:blur(14px);
  -webkit-backdrop-filter:blur(14px);
  border:1px solid rgba(230,193,105,.24);border-radius:13px;
  padding:9px 13px;box-shadow:0 24px 54px -28px rgba(0,0,0,.98);
  animation:gx-fade 6s ease forwards;
}
.gx-toast-dot{
  width:7px;height:7px;border-radius:50%;background:#22b573;flex:0 0 auto;
  box-shadow:0 0 0 3px rgba(34,181,115,.18);
}
.gx-toast-uid{color:var(--gx-dim3);font-size:12.5px}
.gx-toast-when{margin-left:auto;color:var(--gx-dim3);font-size:12.5px}
@keyframes gx-fade{
  0%{opacity:0;transform:translateY(8px)}
  10%,80%{opacity:1;transform:none}
  100%{opacity:0;transform:translateY(6px)}
}
@media(prefers-reduced-motion:reduce){
  .gx-toast{animation:none}
}
@media(max-width:640px){
  .gx-toasts{left:10px;right:10px;bottom:calc(var(--tabh) + 10px);max-width:none}
}
@media(prefers-reduced-motion:reduce){.gx-btn{transition:none}}"""

#: Barra inferior global y unica. La consola y las paginas publicas usan este
#: mismo componente (``chrome.bottom_nav``); solo cambia el ancho del armazon
#: que la contiene. Antes habia dos clases y dos hojas (``tabbar``/``tabdock``),
#: lo que hacia que la barra cambiara de forma y de estado activo segun la ruta.
_TABDOCK_CSS = r"""
body:not([data-shell="app"]){padding-bottom:calc(var(--tabh) + 10px)}
/* El ancho lo decide el armazon de la pagina, no una segunda barra. */
body[data-shell="app"],body.profile-standalone{--navw:var(--shellw)}
.tabdock{position:fixed;left:50%;transform:translateX(-50%);
 width:100%;max-width:var(--navw,760px);bottom:0;z-index:70;display:flex;align-items:stretch;
 height:var(--tabh);border-radius:16px 16px 0 0;
 background:
  radial-gradient(130% 160% at 50% 132%,rgba(230,193,105,.15),transparent 62%),
  radial-gradient(90% 140% at 8% 120%,rgba(230,193,105,.10),transparent 60%),
  linear-gradient(180deg,rgba(23,27,33,.72),rgba(7,9,12,.94));
 -webkit-backdrop-filter:blur(18px) saturate(150%);backdrop-filter:blur(18px) saturate(150%);
 border-top:1px solid rgba(230,193,105,.15);
 box-shadow:0 -12px 32px -20px rgba(0,0,0,.95),inset 0 1px 0 rgba(255,255,255,.04);
 box-sizing:border-box;padding-bottom:env(safe-area-inset-bottom)}
.tabdock a{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;
 padding:5px 2px 4px;color:#8a8070;font-size:10.5px;font-weight:600;
 text-decoration:none;min-height:var(--tabh);transition:color .15s}
.tabdock a svg{width:19px;height:19px}
.tabdock a[aria-current="page"]{color:#e6c169}
.tabdock a[aria-current="page"] svg{filter:drop-shadow(0 0 6px rgba(230,193,105,.6))}
/* El boton central es una accion, no una pestana: su icono va en amarillo
   siempre, pero la etiqueta solo se ilumina cuando la ruta es /publicar. */
.tabdock a[href="/publicar"] svg{width:30px;height:30px;padding:6px;border-radius:11px;
 background:var(--grad-button);color:#1a1408;
 box-shadow:0 0 16px rgba(230,193,105,.28),inset 0 1px 0 rgba(255,255,255,.35)}
@media(prefers-reduced-motion:reduce){.tabdock a{transition:none}}
"""


#: M97 — capa de acabado global: jerarquia tipografica de 3 niveles, estabilidad
#: tactil en movil y los acentos secundarios (cian de consola, violeta de rango,
#: dorado elite). Se declara aparte y se concatena al final para que pueda
#: ajustar reglas anteriores sin tener que reescribirlas.
_M97_CSS = r"""
/* --- Tipografia: una sola familia y tres niveles ------------
   El cuerpo usa Inter (legible a tamano movil); los titulos, Barlow Condensed
   en cursiva, que es la voz de marca. Tres niveles, sin cuarto: si todo
   destacara, nada destacaria. */
body{font-family:var(--fbody);-webkit-tap-highlight-color:transparent}
/* Nivel 1: titulos principales, con brillo dorado. */
.gx-title,.lvl1{font-family:var(--fcond);font-style:italic;font-weight:800;
 font-size:var(--t-h1);
 letter-spacing:.4px;color:#f6e6bd;
 text-shadow:0 0 18px rgba(230,193,105,.35),0 1px 0 rgba(0,0,0,.5)}
/* Nivel 2: subtitulos y botones, peso medio y limpios. */
.gx-sub,.lvl2{font-family:var(--fbody);font-weight:600;letter-spacing:.2px;
 font-size:var(--t-h2);color:#efe8d8}
/* Nivel 3: cuerpo y descripciones, optimizado para lectura movil. */
.gx-body-text,.lvl3{font-family:var(--fbody);font-weight:400;
 font-size:var(--t-body);
 line-height:1.6;color:var(--dim)}
/* --- Estabilidad tactil en movil ------------
   Sin zoom al enfocar: los campos no bajan de 16 px, que es el umbral por
   debajo del cual iOS amplia la pagina al recibir el foco. El resaltado nativo
   de toque se apaga y las transiciones quedan cortas y estables. */
input,select,textarea{font-size:16px}
button,a,.gx-btn,.abtn,.tabdock a,.chip{-webkit-tap-highlight-color:transparent;
 touch-action:manipulation}
button:active,a:active,.gx-btn:active,.abtn:active{transition:transform .08s ease}
/* --- Acentos secundarios ------------ */
.tone-cyan{--tone:var(--cyan2);--tone2:var(--cyan3)}
.tone-violet{--tone:var(--violet);--tone2:var(--violet2)}
.tone-elite{--tone:var(--elite);--tone2:var(--elite2)}
.hud{border:1px solid color-mix(in srgb,var(--tone,var(--gold2)) 38%,transparent);
 box-shadow:inset 0 0 0 1px rgba(255,255,255,.03),
 0 0 22px -8px color-mix(in srgb,var(--tone,var(--gold2)) 55%,transparent)}
.hud-dot{display:inline-block;width:7px;height:7px;border-radius:50%;
 background:var(--tone,var(--gold2));box-shadow:0 0 8px var(--tone,var(--gold2));
 animation:hudpulse 1.8s ease-in-out infinite}
@keyframes hudpulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.45;transform:scale(.8)}}
@media(prefers-reduced-motion:reduce){.hud-dot{animation:none}}
/* --- Centro de notificaciones ------------ */
.bellwrap{position:relative;flex:0 0 auto}
.bellwrap>summary{list-style:none;width:40px;height:40px;display:grid;place-items:center;
 border:1px solid var(--line);border-radius:12px;background:var(--nav-item);
 color:var(--txt);cursor:pointer;position:relative}
.bellwrap>summary::-webkit-details-marker{display:none}
.bellwrap>summary:hover,.bellwrap[open]>summary{border-color:var(--gold2);color:var(--gold2)}
.bellwrap .bell-dot{position:absolute;top:6px;right:6px;min-width:16px;height:16px;
 padding:0 4px;border-radius:9px;background:var(--elite);color:#241a02;
 font-size:11px;font-weight:800;display:grid;place-items:center;
 box-shadow:0 0 10px rgba(255,215,0,.6)}
.bellpanel{position:absolute;top:calc(100% + 8px);right:0;z-index:80;
 width:min(360px,calc(100vw - 24px));max-height:min(70vh,460px);overflow-y:auto;
 background:var(--card2);border:1px solid var(--line);border-radius:18px;
 box-shadow:0 26px 60px -26px #000;padding:12px}
.bellpanel .bh{display:flex;align-items:center;justify-content:space-between;
 padding:2px 6px 10px;font-size:11px;letter-spacing:.14em;text-transform:uppercase;
 color:var(--dim2);font-weight:800}
.bellpanel .bitem{display:flex;gap:10px;padding:10px 10px;border-radius:13px;
 background:var(--nav-item);border:1px solid var(--line);margin-bottom:8px}
.bellpanel .bitem:last-child{margin-bottom:0}
.bellpanel .bav{width:34px;height:34px;border-radius:50%;flex:0 0 auto;display:grid;
 place-items:center;font-weight:800;font-size:13.5px;color:#231703;
 background:linear-gradient(140deg,#ffe9b8,#e6c169 55%,#c9a34d)}
.bellpanel .btx{min-width:0;font-size:13.5px;color:var(--txt);line-height:1.4}
.bellpanel .btx b{color:#f6e6bd}
.bellpanel .bmt{color:var(--dim2);font-size:11px;margin-top:2px}
.bellpanel .bempty{padding:22px 12px;text-align:center;color:var(--dim2);font-size:13.5px}
/* --- Paginas de comunidad: directorio, historial y soporte ---------------- */
.dgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px}
.dcard{display:flex;align-items:center;gap:13px;padding:14px 16px;
 background:var(--gx-card);border:1px solid var(--gx-line-soft);border-radius:var(--gx-r);
 box-shadow:0 18px 44px -34px rgba(0,0,0,.95)}
.dcard-av{flex:0 0 auto;width:64px;height:64px;border-radius:50%;overflow:hidden;
 display:grid;place-items:center}
.dcard-av .avsvg{width:100%;height:100%;display:block}
.dcard-id{min-width:0;flex:1}
.dcard-id h3{margin:0 0 3px;font-size:15px;color:#f6e6bd}
.dcard-link{color:inherit;text-decoration:none}
.dcard-link:hover{color:var(--goldw);text-decoration:underline}
.dcard-meta{margin:0;font-size:12.5px;color:var(--goldw);font-weight:600}
.dcard-bio{margin:5px 0 0;font-size:12.5px;color:var(--gx-dim2);line-height:1.45}
.drestricted{color:var(--violet,#8b7cff);font-weight:700}
/* Perfil restringido: mismo armazon que la ficha publica, con un velo y un
   candado que dejan claro que hay contenido detras, pero reservado. */
.pflock{position:relative;overflow:hidden}
.pflock-veil{position:absolute;inset:0;z-index:0;display:grid;place-items:center;
 background:
  radial-gradient(120% 90% at 50% 0%,rgba(139,124,255,.18),transparent 70%),
  repeating-linear-gradient(135deg,rgba(255,255,255,.03) 0 12px,transparent 12px 24px)}
.pflock-veil svg{width:74px;height:74px;color:rgba(230,193,105,.55);
 filter:drop-shadow(0 0 18px rgba(139,124,255,.5))}
.pflock>.pfid,.pflock>.pfbio,.pflock>.pfactions{position:relative;z-index:1}
.pflock .pfhandle{text-transform:lowercase}
.dcard form{margin:0}
.dcard .abtn{width:auto;padding:9px 15px;font-size:13.5px}
.hcard{margin-top:16px;padding:18px 20px;background:var(--gx-card);
 border:1px solid var(--gx-line-soft);border-radius:var(--gx-r)}
.hcard h2{margin:0 0 12px}
.hcard .plit{justify-content:flex-start}
.hcard .plit .plr{flex:1}
.hcard .plit .pld{margin-left:auto;font-size:12.5px;color:var(--gx-dim3)}
.faqlist{margin-top:14px;display:flex;flex-direction:column;gap:10px}
.faq{background:var(--gx-card);border:1px solid var(--gx-line-soft);
 border-radius:var(--gx-r);padding:2px 4px}
.faq>summary{list-style:none;cursor:pointer;padding:13px 14px;font-weight:650;
 font-size:14.5px;color:#f6e6bd;display:flex;align-items:center;gap:9px}
.faq>summary::-webkit-details-marker{display:none}
.faq>summary::before{content:"+";color:var(--gold2);font-weight:800;font-size:16px;
 width:16px;text-align:center;flex:0 0 auto}
.faq[open]>summary::before{content:"–"}
.faq>summary:hover{color:var(--goldw)}
.faq>p{margin:0;padding:0 14px 14px 39px}
/* --- Pantalla de Ajustes (/cuenta/ajustes) ------------ */
.settitle{margin:18px 0 6px;font-size:26px;font-weight:850;letter-spacing:-.5px;
 color:#f6e6bd}
/* Cabecera de pagina secundaria: titulo y apoyo centrados.
   Las paginas secundarias (ajustes, sesiones, perfiles, historial, soporte,
   herramientas) vivian cada una a su aire: titulo a la izquierda en una,
   centrado en otra. Este bloque unifica el criterio sin que cada vista repita
   estilos en linea. */
.pagehead{text-align:center;margin:6px 0 22px}
.pagehead h1{margin:0 0 6px}
.pagehead .pagehead-sub{color:var(--dim);font-size:14.5px;line-height:1.5;
 margin:0 auto;max-width:52ch}
.pagehead .abtn{margin-top:14px}
.setcard{padding:6px 4px 4px;margin-top:14px}
.setcard-h{margin:0;padding:14px 16px 8px;font-size:11px;font-weight:800;
 text-transform:uppercase;letter-spacing:.11em;color:var(--gold2)}
.setrow{display:flex;align-items:center;gap:13px;padding:13px 16px;
 text-decoration:none;color:var(--txt);border-top:1px solid var(--gx-line-soft);
 transition:background .15s,color .15s;-webkit-tap-highlight-color:transparent;
 touch-action:manipulation;cursor:pointer}
.setrow:first-of-type{border-top:0}
.setrow:hover,.setrow:focus-visible{background:rgba(230,193,105,.07);color:#fff}
/* La fila responde al toque en el mismo instante: sin esto, en movil el
   navegador espera a saber si hay doble toque (para el zoom) y la pulsacion
   parece no registrarse, que era el "retardo" que se notaba en Ajustes. */
.setrow:active{background:rgba(230,193,105,.13)}
.setrow:focus-visible{outline:2px solid var(--gold2);outline-offset:-2px}
.setrow-ic{flex:0 0 auto;width:38px;height:38px;border-radius:11px;display:grid;
 place-items:center;background:rgba(230,193,105,.11);color:var(--gold2)}
.setrow-ic svg{width:19px;height:19px}
.setrow-tx{min-width:0;flex:1;display:flex;flex-direction:column;gap:2px}
.setrow-t{font-size:14.5px;font-weight:700;color:var(--txt)}
.setrow-s{font-size:12.5px;color:var(--dim);line-height:1.4}
.setrow-arw{flex:0 0 auto;color:var(--dim2);display:grid;place-items:center}
.setrow-arw svg{width:18px;height:18px}
/* Herramientas propias dentro de Ajustes: rejilla de tarjetas con borde neon.
   Mismo lenguaje que /herramientas, pero mas compacto para caber en la columna
   de Ajustes y no obligar a saltar de pantalla para saber que existe. */
.settools{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));
 gap:12px;padding:6px 16px 16px}
.settool{position:relative;display:flex;flex-direction:column;gap:6px;
 padding:15px;border-radius:16px;border:1px solid var(--gx-line-soft);
 background:linear-gradient(160deg,rgba(230,193,105,.07),rgba(15,18,21,.9) 46%);
 overflow:hidden}
.settool::after{content:"";position:absolute;inset:0;border-radius:16px;
 pointer-events:none;box-shadow:inset 0 0 0 1px rgba(230,193,105,.14)}
.settool-h{display:flex;align-items:center;gap:10px}
.settool-h .setrow-ic{width:34px;height:34px;border-radius:10px}
.settool-n{font-size:14.5px;font-weight:800;color:var(--txt);line-height:1.25}
.settool-s{font-size:12.5px;color:var(--dim);line-height:1.5;margin:0}
.settool-m{display:flex;align-items:center;gap:8px;flex-wrap:wrap;
 margin-top:auto;padding-top:10px}
.settool-m .dim2{font-size:11.5px}
.settool-m .badge{font-size:10.5px;padding:3px 8px}
@media(max-width:420px){.setrow{padding:12px 13px;gap:11px}
 .setrow-ic{width:34px;height:34px}.settitle{font-size:26px}
 .settools{grid-template-columns:1fr;padding:6px 12px 14px}}
"""

_M110_CSS = r"""
/* --- M110: moneda PNG, marca y cabecera movil ---------------------------- */
.coin .cicon{width:28px;height:28px;border-radius:50%;
 box-shadow:0 0 12px 2px rgba(230,193,105,.32);
 filter:drop-shadow(0 3px 2px rgba(0,0,0,.6))
  drop-shadow(0 0 7px rgba(230,193,105,.55))}
.coin .cicon img{display:block;width:28px;height:28px;object-fit:contain;
 filter:saturate(1.12) contrast(1.06)}
/* La moneda real es el PNG 3D: el disco CSS queda solo como respaldo si la
   imagen no carga. El filtro separa la pieza del fondo sin tapar el contenido. */
.coin3d{display:inline-block;flex:0 0 auto;background-position:center;
 background-repeat:no-repeat;background-size:contain;vertical-align:middle}

/* La marca no cede ni se parte: "GRIID" tiene que leerse entero. Lo que se
   apaga en pantallas estrechas es el subtitulo y el texto de controles
   secundarios, nunca las letras de la marca. */
@media(max-width:480px){
 .bmark{flex:0 0 auto;gap:6px;overflow:visible}
 .bmark img{width:28px;height:28px}
 .bname{font-size:14px;overflow:visible;text-overflow:clip;max-width:none}
 .bsub{display:none}
 .coin{padding:5px 9px 5px 7px;gap:6px}
 .coin .dim2{display:none}
}
@media(max-width:400px){
 .appbar .live{font-size:0;padding:5px;width:26px;height:26px;justify-content:center}
 .appbar .live .dot{width:7px;height:7px}
 .appbar .cta span{display:none}
 .appbar .cta{padding:6px;width:30px;height:30px;justify-content:center}
}
"""

#: La hoja unica del sitio: el estilo premium mas el armazon compartido. El
#: ultimo pase es la capa AAA (movimiento comun, elevacion 3D, patron HUD), que
#: se anade al final para refinar lo anterior sin reescribirlo; detras van las
#: capas de paneles (Planes e Historial) y social (Comunidad y Perfil), que
#: consumen los tokens que define la AAA.
_GRIID2_CSS = r"""
.g2-page{max-width:760px;margin:0 auto;padding-bottom:96px}
.g2-hero{position:relative;padding:22px;border:1px solid rgba(230,193,105,.34);
 border-radius:var(--r-lg);background:
 radial-gradient(90% 120% at 100% 0%,rgba(230,193,105,.20),transparent 55%),
 linear-gradient(135deg,rgba(35,28,14,.94),rgba(13,14,18,.98));
 overflow:hidden;margin-bottom:14px}
.g2-hero::after{content:"";position:absolute;right:-28px;bottom:-40px;width:170px;
 height:170px;border:1px solid rgba(230,193,105,.18);border-radius:50%}
.g2-kicker{font-size:10px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;
 color:var(--gold2)}
.g2-hero h1{font-size:clamp(24px,5vw,34px);line-height:1.08;margin:7px 0 6px;
 color:var(--txt)}
.g2-hero p{margin:0;max-width:52ch;color:var(--dim);font-size:13.5px;line-height:1.6}
.g2-page .appcard{background:linear-gradient(180deg,rgba(24,25,30,.94),rgba(12,13,17,.98));
 border:1px solid var(--line);border-radius:var(--r-lg);padding:18px;margin:0 0 14px;
 position:relative;overflow:hidden;box-shadow:0 18px 40px -30px rgba(0,0,0,.9)}
/* El buscador de Explorar necesita aire antes de los filtros; con 14 px
   quedaba pegado a la barra inferior al abrir la vista en un telefono. */
.g2-page .g2-search{margin-bottom:22px}
.g2-page .appcard h2{font-size:16px;margin:0 0 6px;color:var(--txt)}
.g2-page .appcard .lead{color:var(--dim);font-size:13px;line-height:1.6;margin:0}
.g2-page .pfacts{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));
 gap:10px;margin-top:13px}
.g2-page .pfacts .abtn{width:100%;justify-content:center;text-align:center;min-height:42px}
.g2-page .field-label input{width:100%;margin-top:6px;padding:11px 12px;border-radius:10px;
 border:1px solid var(--line);background:rgba(8,9,12,.72);color:var(--txt)}
.g2-page .field-label{gap:4px}
.g2-page .pfrow{display:flex;align-items:center;gap:12px;padding:12px 0;
 border-bottom:1px solid var(--line)}
.g2-page .pfrow:last-child{border-bottom:0}
.g2-page .pfrow-tx{display:grid;gap:3px;flex:1;min-width:0}
.g2-page .pfrow-n{font-weight:700;color:var(--txt)}
.g2-page .pfrow-b{font-size:12px;color:var(--dim2)}
.g2-page .pfrow form{margin:0}
.g2-sec{margin:0 0 14px}
.g2-sec-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 6px}
.g2-sec-head h2{font-size:16px;margin:0;color:var(--txt)}
.g2-sec-head span{font-size:10px;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:var(--gold2)}
.g2-note{color:var(--dim2);font-size:12px;line-height:1.5;margin:0 0 10px}
.g2-missions{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}
.g2-mission{display:grid;gap:5px;padding:14px;border:1px solid var(--line);
 border-radius:var(--r-lg);background:rgba(18,19,24,.85)}
.g2-mission.locked{opacity:.85}
.g2-mission-top{display:flex;justify-content:space-between;gap:8px}
.g2-mission-name{font-weight:700;color:var(--txt)}
.g2-reward{color:var(--gold2);font-weight:800}
.g2-mission-detail{color:var(--dim);font-size:12.5px;line-height:1.45;margin:0}
.g2-mission-goal{margin:0;font-size:var(--fs-xs);color:var(--muted)}

/* --- Kit GRIID 2.0: tarjetas, historias, clips y estados ---------------- */
.g2-hero{isolation:isolate}
.g2-hero-mark{position:absolute;right:18px;top:16px;width:42px;height:42px;
 display:grid;place-items:center;border:1px solid rgba(230,193,105,.35);
 border-radius:14px;background:rgba(230,193,105,.08);color:var(--gold2);
 box-shadow:0 0 22px rgba(230,193,105,.12)}
.g2-hero-mark svg{width:23px;height:23px}
.g2-hero h1{max-width:12ch}
.g2-banner{display:flex;align-items:center;gap:12px;text-decoration:none;
 padding:13px 15px;margin:0 0 14px;border:1px solid rgba(230,193,105,.42);
 border-radius:var(--r-lg);background:
 radial-gradient(120% 160% at 100% 50%,rgba(230,193,105,.17),transparent 55%),
 linear-gradient(110deg,rgba(42,33,15,.96),rgba(15,16,20,.98));
 box-shadow:0 18px 40px -34px rgba(0,0,0,.95)}
.g2-banner-art{flex:0 0 42px;width:42px;height:42px;border-radius:13px;
 display:grid;place-items:center;background:var(--grad-button);color:#1a1408;
 box-shadow:0 0 18px rgba(230,193,105,.22)}
.g2-banner-art svg{width:22px;height:22px}
.g2-banner-copy{display:grid;gap:3px;flex:1;min-width:0}
.g2-banner-copy strong{color:var(--txt);font-size:var(--t-h3)}
.g2-banner-copy small{color:var(--dim);font-size:var(--t-sm);line-height:1.4}
.g2-banner-arrow{color:var(--gold2);font-size:var(--t-h1);line-height:1}
.g2-summary{padding:16px;margin:0 0 14px;border:1px solid rgba(230,193,105,.34);
 border-radius:var(--r-lg);background:linear-gradient(135deg,rgba(38,30,15,.9),rgba(13,14,18,.98))}
.g2-summary-top{display:flex;align-items:center;justify-content:space-between;gap:10px;
 margin-bottom:9px}
.g2-summary-top strong{color:var(--gold2);font-size:var(--t-h2);font-variant-numeric:tabular-nums}
.g2-summary-note{margin:8px 0 0;color:var(--dim);font-size:var(--t-sm);line-height:1.5}
.g2-progress{display:block;width:100%;height:9px;border:0;border-radius:999px;
 overflow:hidden;background:var(--line);appearance:none;-webkit-appearance:none}
.g2-progress::-webkit-progress-bar{background:var(--line);border-radius:999px}
.g2-progress::-webkit-progress-value{border-radius:999px;
 background:linear-gradient(90deg,var(--gold3),var(--gold2))}
.g2-progress::-moz-progress-bar{border-radius:999px;
 background:linear-gradient(90deg,var(--gold3),var(--gold2))}
.g2-stories-sec{margin-bottom:16px}
.g2-stories{display:flex;gap:13px;overflow:auto;padding:3px 1px 8px;scrollbar-width:none}
.g2-stories::-webkit-scrollbar{display:none}
.g2-story{flex:0 0 70px;display:grid;justify-items:center;gap:6px;text-decoration:none;color:var(--txt)}
.g2-story-ring{width:60px;height:60px;border-radius:50%;padding:3px;
 border:2px solid var(--gold2);box-shadow:0 0 15px rgba(230,193,105,.18);
 display:grid;place-items:center;overflow:hidden;background:rgba(8,9,12,.9)}
.g2-story-ring svg{width:100%;height:100%;border-radius:50%;display:block}
.g2-story small{font-size:var(--t-xs);color:var(--dim);max-width:68px;overflow:hidden;
 text-overflow:ellipsis;white-space:nowrap;text-align:center}
.g2-story:hover small{color:var(--gold2)}
.g2-link{color:var(--gold2);font-size:var(--t-xs);font-weight:700;text-decoration:none}
.g2-sec-tag{font-size:var(--t-xs);letter-spacing:.12em;text-transform:uppercase;
 color:var(--gold2);font-weight:800}
.g2-clip-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.g2-clip{position:relative;display:block;aspect-ratio:9/13;overflow:hidden;
 border:1px solid var(--line);border-radius:var(--r);background:
 radial-gradient(100% 120% at 50% 0%,rgba(230,193,105,.15),transparent 58%),
 linear-gradient(160deg,rgba(31,29,24,.96),rgba(9,10,13,.99));
 text-decoration:none;color:var(--txt);box-shadow:0 16px 34px -28px rgba(0,0,0,.95)}
.g2-clip img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.g2-clip::after{content:"";position:absolute;inset:38% 0 0;
 background:linear-gradient(transparent,rgba(0,0,0,.82))}
.g2-clip-ph{position:absolute;inset:0;display:grid;place-items:center;color:var(--gold2);
 opacity:.85}
.g2-clip-ph svg{width:38px;height:38px}
.g2-clip-body{position:absolute;z-index:1;inset:auto 0 0;display:grid;gap:3px;padding:11px}
.g2-clip-body b{font-size:var(--t-sm);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.g2-clip-body small{font-size:var(--t-xs);color:var(--dim);line-height:1.35;
 display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.g2-clip-meta{font-size:var(--t-xs);color:var(--gold2);font-weight:700}
.g2-empty{padding:22px 16px;border:1px dashed rgba(230,193,105,.32);
 border-radius:var(--r);background:rgba(18,19,24,.55);text-align:center}
.g2-empty b{color:var(--txt);font-size:var(--t-h3)}
.g2-empty p{margin:5px 0 0;color:var(--dim);font-size:var(--t-sm);line-height:1.5}
.g2-chips{display:flex;gap:8px;overflow:auto;margin:0 0 14px;padding:2px 0;
 scrollbar-width:none}
.g2-chips::-webkit-scrollbar{display:none}
.g2-chips a{flex:0 0 auto;border:1px solid var(--line);border-radius:999px;
 padding:8px 13px;color:var(--dim);font-size:var(--t-xs);font-weight:700;
 text-decoration:none;background:rgba(21,22,26,.8)}
.g2-chips a.on{border-color:rgba(230,193,105,.5);color:var(--gold2);
 background:rgba(230,193,105,.1);box-shadow:inset 0 0 0 1px rgba(230,193,105,.08)}
.g2-link-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}
.g2-link-card{margin:0}
.g2-mission-row{align-items:flex-start}
.g2-mission-ic{flex:0 0 36px;width:36px;height:36px;border-radius:11px;
 display:grid;place-items:center;background:rgba(230,193,105,.1);color:var(--gold2);
 border:1px solid rgba(230,193,105,.18)}
.g2-mission-ic svg{width:18px;height:18px}
.g2-mission{grid-template-columns:36px minmax(0,1fr);align-items:start}
.g2-mission>.g2-mission-ic{grid-row:1 / span 3}
.g2-mission-top{grid-column:2}
.g2-mission-detail,.g2-mission-goal{grid-column:2}
.g2-notif{display:flex;align-items:flex-start;gap:11px;padding:12px 0;
 border-bottom:1px solid var(--line);text-decoration:none;color:var(--txt)}
.g2-notif:last-child{border-bottom:0}
.g2-notif-ic{flex:0 0 34px;width:34px;height:34px;border-radius:11px;
 display:grid;place-items:center;background:rgba(230,193,105,.1);color:var(--gold2)}
.g2-notif-ic svg{width:17px;height:17px}
.g2-balance{padding:20px;margin:0 0 14px;border:1px solid rgba(230,193,105,.44);
 border-radius:var(--r-lg);background:
 radial-gradient(90% 130% at 95% 5%,rgba(230,193,105,.22),transparent 48%),
 linear-gradient(135deg,rgba(42,33,15,.95),rgba(13,14,18,.99))}
.g2-balance-num{display:flex;align-items:center;gap:11px;margin:8px 0 4px;
 color:var(--txt);font-size:clamp(30px,7vw,42px);font-weight:800;
 font-variant-numeric:tabular-nums;line-height:1}
.g2-balance-num img{width:38px;height:38px;border-radius:50%}
.g2-balance-note{margin:0;color:var(--dim);font-size:var(--t-sm)}
.g2-reward-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;
 margin:0 0 14px}
.g2-reward{display:grid;justify-items:start;gap:6px;padding:16px;border:1px solid var(--line);
 border-radius:var(--r);background:linear-gradient(150deg,rgba(25,26,31,.96),rgba(11,12,16,.99));
 text-decoration:none;color:var(--txt);transition:border-color .15s,transform .15s}
.g2-reward:hover{border-color:rgba(230,193,105,.42);transform:translateY(-1px)}
.g2-reward>span{color:var(--gold2)}
.g2-reward>span svg{width:24px;height:24px}
.g2-reward b{font-size:var(--t-sm)}
.g2-reward small{font-size:var(--t-xs);color:var(--dim)}
.g2-feature{padding:22px;border:1px solid rgba(230,193,105,.4);border-radius:var(--r-lg);
 background:radial-gradient(90% 130% at 92% 5%,rgba(230,193,105,.2),transparent 45%),
 linear-gradient(135deg,rgba(34,28,16,.96),rgba(13,14,18,.99));margin-bottom:14px}
.g2-feature h2{margin:7px 0 7px;color:var(--txt);font-size:clamp(22px,5vw,30px)}
.g2-feature p{margin:0;color:var(--dim);font-size:var(--t-sm);line-height:1.6;max-width:56ch}
.g2-meta-chips{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.g2-meta-chips span{border:1px solid var(--line);border-radius:999px;padding:6px 10px;
 color:var(--dim);font-size:var(--t-xs);background:rgba(255,255,255,.02)}
.g2-tile-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}
.g2-tile{display:grid;gap:5px;padding:16px;border:1px solid var(--line);
 border-radius:var(--r);background:linear-gradient(150deg,rgba(25,26,31,.96),rgba(11,12,16,.99));
 text-decoration:none;color:var(--txt)}
.g2-tile>span{color:var(--gold2)}
.g2-tile>span svg{width:24px;height:24px}
.g2-tile b{font-size:var(--t-sm)}
.g2-tile small{font-size:var(--t-xs);color:var(--dim);line-height:1.45}
.g2-notice{margin-top:0}

@media(max-width:520px){
 .g2-hero{padding:18px}
 .g2-page .appcard{padding:15px}
 .g2-page .pfacts{grid-template-columns:1fr}
}
"""

_LAYOUT_CSS = r"""
/* --- Un solo ancho de armazon, una sola navegacion ----------------------
   La consola era una columna de 480 px incluso en escritorio: la cabecera y la
   barra inferior quedaban estrechas mientras la portada ocupaba 1900 px. Aqui
   se declara el ancho una vez y lo leen cabecera, contenido, barra y portada.
   El perfil publico es la excepcion: su ficha necesita algo mas de aire. */
body[data-shell="app"]{--shellw:480px}
body.profile-standalone{--shellw:780px}
body[data-shell="app"] .appbar .inner,
body[data-shell="app"] .wrap-app,
body[data-shell="app"] .tabdock,
body[data-shell="app"] .regbar,
body.profile-standalone .appbar .inner,
body.profile-standalone .tabdock{max-width:var(--shellw)}
body[data-shell="app"] .hero .hero-inner{max-width:var(--shellw)}
@media(min-width:900px){
 body[data-shell="app"]{--shellw:960px}
 body.profile-standalone{--shellw:820px}
 /* La portada deja de ser una banda a sangre que no coincide con nada: se
    alinea con la columna y conserva su video dentro de la misma pieza. */
 body[data-shell="app"] .hero{max-width:var(--shellw);margin:14px auto 0;
  border:1px solid rgba(230,193,105,.24);border-radius:20px}
}
/* La marca nunca se recorta: si falta ancho, cede el buscador, no "GRIID". */
.appbar .bmark{min-width:0}
.appbar .bmark .bt{min-width:0}
.appbar .bname{white-space:nowrap}
.appbar .hsearch{flex:1 1 340px;max-width:340px}
@media(max-width:899px){.appbar .hsearch{max-width:none}}
@media(max-width:480px){
 /* El punto de estado sin texto no informa y ocupa el hueco que necesita la
    marca. El estado sigue visible en la pildora de la portada. */
 .appbar .live{display:none}
}
/* Las dos pantallas de cuenta comparten una columna mas ancha que la consola:
   antes 640 px dejaba dos franjas muertas en un monitor de escritorio. */
.wrap-account{max-width:820px}
.wrap-settings{max-width:720px}
/* El correo puede ser largo: el saludo parte en varias lineas en vez de
   empujar el nombre fuera de la tarjeta. */
.acct-title{font-size:clamp(22px,4vw,30px);line-height:1.15;
 overflow-wrap:anywhere;word-break:break-word}
.acct-title em{overflow-wrap:anywhere}
/* En un telefono las cuatro pestanas se quedan en un solo carril. La rejilla
   2x2 partia "Media / Videos" en dos alturas y ensuciaba la linea inferior. */
@media(max-width:400px){
 .pftabbar{display:flex;overflow-x:auto;overflow-y:hidden;
  -webkit-overflow-scrolling:touch}
 .pftabbar label{white-space:nowrap;text-align:center;padding:9px 4px;
  font-size:10.5px;letter-spacing:0;border-bottom:2px solid transparent}
}
"""

#: GRIID Noir v1: capa de fundaciones visuales. Vive en la misma hoja que el
#: resto del armazon; no abre una segunda cascada ni un segundo :root rival.
#: Solo consolida tokens, shell y hooks de Home/Comunidad. Las superficies que
#: aun no se han migrado conservan sus selectores legacy.
_NOIR_CSS = r"""
/* --- Tokens GRIID Noir v1 ------------------------------------------------ */
:root{
 --griid-bg:var(--bg);--griid-bg-raised:var(--bg2);
 --griid-surface:var(--card);--griid-surface-raised:var(--card2);
 --griid-border:var(--line);--griid-border-strong:var(--line2);
 --griid-text:var(--txt);--griid-muted:var(--dim);--griid-subtle:var(--dim2);
 --griid-gold:var(--gold);--griid-gold-bright:var(--gold2);--griid-gold-deep:var(--gold3);
 --griid-violet:var(--violet);--griid-warning:var(--warn);--griid-danger:var(--bad);
 --griid-space-1:4px;--griid-space-2:8px;--griid-space-3:12px;
 --griid-space-4:16px;--griid-space-5:20px;--griid-space-6:24px;
 --griid-space-8:32px;--griid-space-10:40px;--griid-space-12:48px;
 --griid-radius-control:12px;--griid-radius-card:16px;
 --griid-radius-panel:20px;--griid-radius-hero:24px;--griid-radius-pill:999px;
 --griid-shadow-card:0 14px 34px -24px rgba(0,0,0,.72);
 --griid-shadow-overlay:0 22px 55px -28px rgba(0,0,0,.78);
 --griid-touch:44px;
 /* KI-14: Barlow Condensed ya estaba descargada pero --fcond resolvia a Inter.
    Se usa solo para marca/titulos; el cuerpo sigue en Inter. */
 --fcond:'Barlow Condensed','Inter','Plus Jakarta Sans',Roboto,system-ui,sans-serif;
}
body{background:var(--griid-bg);color:var(--griid-text)}
body:not([data-shell="app"]){padding-bottom:calc(var(--tabh) + env(safe-area-inset-bottom) + 12px)}
body[data-shell="app"]{padding-bottom:calc(var(--tabh) + env(safe-area-inset-bottom) + 14px)}

/* --- Shell: cabecera compacta y legible en Android ---------------------- */
.appbar{background:rgba(8,9,11,.92);border-bottom-color:rgba(230,193,105,.12);
 box-shadow:0 1px 0 rgba(255,255,255,.04),0 18px 38px -30px rgba(0,0,0,.95)}
.appbar .inner{min-height:56px;padding:8px 14px;gap:10px}
.bmark img{width:34px;height:34px}
.bname{font-family:var(--fcond);font-style:italic;font-weight:800;
 font-size:18px;letter-spacing:.55px;line-height:1}
.bsub{font-size:9.5px;letter-spacing:.24em;margin-top:3px}
.appbar .coin.hud{min-height:36px;padding:4px 10px 4px 5px;
 border-color:rgba(230,193,105,.24);background:rgba(230,193,105,.07)}
.appbar .coin.hud .cnum{font-size:13px;font-weight:800}
.appbar .nbell,.appbar .mset{min-width:44px;min-height:44px;
 display:inline-flex;align-items:center;justify-content:center}
.appbar .cta{min-height:40px;padding:8px 13px}

/* --- Dock: una sola pieza, tactil y con safe-area ----------------------- */
nav.tabdock{
 width:100%;max-width:var(--navw,760px);height:calc(var(--tabh) + env(safe-area-inset-bottom));
 padding-bottom:env(safe-area-inset-bottom);
 background:linear-gradient(180deg,rgba(16,18,22,.96),rgba(7,8,10,.99));
 border-top:1px solid rgba(230,193,105,.18);
 box-shadow:0 -18px 38px -26px rgba(0,0,0,.98),inset 0 1px 0 rgba(255,255,255,.045);
 -webkit-backdrop-filter:blur(16px) saturate(130%);backdrop-filter:blur(16px) saturate(130%);
}
nav.tabdock a{min-height:44px;gap:3px;font-size:10px;letter-spacing:.01em;
 color:#8d8577}
nav.tabdock a[aria-current="page"]{color:var(--gold2)}
nav.tabdock a[aria-current="page"] svg{filter:drop-shadow(0 0 5px rgba(230,193,105,.42))}
nav.tabdock a[href="/publicar"] svg{width:30px;height:30px;padding:6px;border-radius:11px;
 background:var(--grad-button);color:#1a1408;box-shadow:0 8px 18px -10px rgba(230,193,105,.9)}

/* --- Home: hooks de composicion, sin reordenar el contrato actual ------- */
[data-noir="home"] .hero{border-radius:0 0 var(--griid-radius-hero) var(--griid-radius-hero);
 overflow:hidden}
[data-noir="home"] .hero .copy h1{font-family:var(--fcond);font-style:italic;
 letter-spacing:.2px;line-height:.92}
[data-noir="home"] .hero .copy .sub{letter-spacing:.18em}
[data-noir="home"] .wrap-app{gap:14px;padding:14px 14px 0}
[data-noir="home"] .appcard{border-radius:var(--griid-radius-card);
 border-color:rgba(255,255,255,.075);background:rgba(15,18,21,.92);
 box-shadow:var(--griid-shadow-card)}
[data-noir="home"] .statpill{border-radius:14px;background:rgba(15,18,21,.88)}
[data-noir="home"] .saldo{border-radius:var(--griid-radius-panel)}
[data-noir="home"] .gxlink,[data-noir="home"] .comm{border-radius:14px}
[data-noir="home"] .feedcard{border-radius:var(--griid-radius-card)}

/* --- Comunidad: tarjetas solidas y acciones tactiles -------------------- */
.griid-community{max-width:960px;padding:16px 14px calc(var(--tabh) + 24px)}
.griid-community .gx-hero{border-radius:var(--griid-radius-hero);
 border-color:rgba(255,255,255,.08);background:rgba(15,18,21,.9)}
.griid-community .gx-hero h1{font-family:var(--fcond);font-style:italic;
 letter-spacing:.2px}
[data-noir="tabs"]{border-radius:14px;background:rgba(15,18,21,.92);
 border-color:rgba(255,255,255,.08)}
[data-noir="tabs"] a{min-height:44px;display:inline-flex;align-items:center}
.griid-composer{border-radius:var(--griid-radius-card);
 border-color:rgba(255,255,255,.08);background:rgba(15,18,21,.94)}
.griid-post{border-radius:var(--griid-radius-card);
 border-color:rgba(255,255,255,.08);background:rgba(15,18,21,.94);
 box-shadow:var(--griid-shadow-card);backdrop-filter:none;-webkit-backdrop-filter:none}
.griid-post .gx-text{color:#e6dfd2;font-size:15.5px;line-height:1.58}
.griid-post .gx-media{border-radius:14px;background:#050506}
.griid-post .gx-media img{width:100%;height:auto;max-height:70vh;object-fit:contain}
.griid-video-frame{aspect-ratio:9/16;width:100%;display:flex;align-items:center;
 justify-content:center;background:#050506;overflow:hidden}
.griid-video-frame video{display:block;width:100%;height:100%;object-fit:contain;background:#050506}
.griid-post .gx-tabs a,.griid-post .gx-sbtn,.griid-post .gx-fbtn{min-height:44px}

/* --- GRIID Noir v2: paleta de categorias y arte por seccion ------------ */
:root{
 --griid-purple:#9B70E8;--griid-blue:#42A5F5;--griid-green:#38B98A;
 --griid-red:#E66A72;--griid-silver:#B9C0CC;--griid-elevated:#202127;
}
body[data-noir]{
 --noir-accent:var(--griid-gold);
 --noir-banner:url("/static/design/noir/banners/default.svg");
 --noir-empty:url("/static/design/noir/empty/default.svg");
}
body[data-noir="home"]{--noir-accent:var(--griid-gold);--noir-banner:url("/static/design/noir/banners/home.svg");--noir-empty:url("/static/design/noir/empty/feed.svg")}
body[data-noir="consulta"]{--noir-accent:var(--griid-blue);--noir-banner:url("/static/design/noir/banners/consulta.svg");--noir-empty:url("/static/design/noir/empty/search.svg")}
body[data-noir="comunidad"]{--noir-accent:var(--griid-purple);--noir-banner:url("/static/design/noir/banners/comunidad.svg");--noir-empty:url("/static/design/noir/empty/feed.svg")}
body[data-noir="explorar"]{--noir-accent:var(--griid-blue);--noir-banner:url("/static/design/noir/banners/explorar.svg");--noir-empty:url("/static/design/noir/empty/clips.svg")}
body[data-noir="buscar"]{--noir-accent:var(--griid-silver);--noir-banner:url("/static/design/noir/banners/buscar.svg");--noir-empty:url("/static/design/noir/empty/search.svg")}
body[data-noir="perfiles"]{--noir-accent:var(--griid-gold);--noir-banner:url("/static/design/noir/banners/perfiles.svg");--noir-empty:url("/static/design/noir/empty/directory.svg")}
body[data-noir="directorio"]{--noir-accent:var(--griid-green);--noir-banner:url("/static/design/noir/banners/directorio.svg");--noir-empty:url("/static/design/noir/empty/directory.svg")}
body[data-noir="historial"]{--noir-accent:var(--griid-silver);--noir-banner:url("/static/design/noir/banners/historial.svg");--noir-empty:url("/static/design/noir/empty/history.svg")}
body[data-noir="notificaciones"]{--noir-accent:var(--griid-red);--noir-banner:url("/static/design/noir/banners/notificaciones.svg");--noir-empty:url("/static/design/noir/empty/notifications.svg")}
body[data-noir="misiones"]{--noir-accent:var(--griid-purple);--noir-banner:url("/static/design/noir/banners/misiones.svg");--noir-empty:url("/static/design/noir/empty/missions.svg")}
body[data-noir="recompensas"]{--noir-accent:var(--griid-gold);--noir-banner:url("/static/design/noir/banners/recompensas.svg");--noir-empty:url("/static/design/noir/empty/rewards.svg")}
body[data-noir="planes"]{--noir-accent:var(--griid-gold);--noir-banner:url("/static/design/noir/banners/planes.svg");--noir-empty:url("/static/design/noir/empty/rewards.svg")}
body[data-noir="cuenta"],body[data-noir="monedas"]{--noir-accent:var(--griid-blue);--noir-banner:url("/static/design/noir/banners/cuenta.svg");--noir-empty:url("/static/design/noir/empty/default.svg")}
body[data-noir="ajustes"]{--noir-accent:var(--griid-silver);--noir-banner:url("/static/design/noir/banners/ajustes.svg");--noir-empty:url("/static/design/noir/empty/default.svg")}
body[data-noir="sesiones"]{--noir-accent:var(--griid-blue);--noir-banner:url("/static/design/noir/banners/sesiones.svg");--noir-empty:url("/static/design/noir/empty/default.svg")}
body[data-noir="herramientas"]{--noir-accent:var(--griid-green);--noir-banner:url("/static/design/noir/banners/herramientas.svg");--noir-empty:url("/static/design/noir/empty/default.svg")}
body[data-noir="servicios"]{--noir-accent:var(--griid-purple);--noir-banner:url("/static/design/noir/banners/servicios.svg");--noir-empty:url("/static/design/noir/empty/support.svg")}
body[data-noir="torneos"]{--noir-accent:var(--griid-red);--noir-banner:url("/static/design/noir/banners/torneos.svg");--noir-empty:url("/static/design/noir/empty/tournaments.svg")}
body[data-noir="soporte"]{--noir-accent:var(--griid-blue);--noir-banner:url("/static/design/noir/banners/soporte.svg");--noir-empty:url("/static/design/noir/empty/support.svg")}
body[data-noir="portal"]{--noir-accent:var(--griid-green);--noir-banner:url("/static/design/noir/banners/portal.svg");--noir-empty:url("/static/design/noir/empty/support.svg")}
body[data-noir="vendedores"]{--noir-accent:var(--griid-gold);--noir-banner:url("/static/design/noir/banners/vendedores.svg");--noir-empty:url("/static/design/noir/empty/default.svg")}
body[data-noir="admin"]{--noir-accent:var(--griid-red);--noir-banner:url("/static/design/noir/banners/admin.svg");--noir-empty:url("/static/design/noir/empty/default.svg")}
body[data-noir="legal"]{--noir-accent:var(--griid-silver);--noir-banner:url("/static/design/noir/banners/legal.svg");--noir-empty:url("/static/design/noir/empty/default.svg")}

body[data-noir] .pagehead{
 position:relative;overflow:hidden;text-align:left;margin:6px 0 20px;
 padding:22px 20px;border:1px solid rgba(255,255,255,.09);
 border-radius:var(--griid-radius-panel);
 background:linear-gradient(100deg,rgba(9,10,13,.98) 0%,rgba(9,10,13,.90) 48%,rgba(9,10,13,.42) 100%),
 var(--noir-banner) center/cover no-repeat;
 box-shadow:var(--griid-shadow-card);
}
body[data-noir] .pagehead::before{
 content:"";position:absolute;inset:0;pointer-events:none;
 background:radial-gradient(circle at 88% 26%,var(--noir-accent),transparent 46%);
 opacity:.13;
}
body[data-noir] .pagehead::after{
 content:"";position:absolute;right:12px;bottom:-10px;width:118px;height:118px;
 pointer-events:none;opacity:.10;
 background:url("/static/design/noir/brand/griid-mark-mono.svg") center/contain no-repeat;
}
body[data-noir] .pagehead>*{position:relative;z-index:1}
body[data-noir] .pagehead h1,body[data-noir] .pagehead .settitle{
 font-family:var(--fcond);font-style:italic;font-weight:800;letter-spacing:.3px;
 line-height:.98;color:var(--griid-text);text-align:left;
}
body[data-noir] .pagehead .pagehead-sub{max-width:52ch;margin-left:0;text-align:left}
body[data-noir] .pagehead .abtn{margin-top:14px}
body[data-noir] .g2-hero{border-color:rgba(255,255,255,.10);
 background:linear-gradient(135deg,rgba(24,26,32,.96),rgba(10,11,15,.98));
 box-shadow:var(--griid-shadow-card)}
body[data-noir] .g2-kicker,body[data-noir] .g2-tile>span,
body[data-noir] .g2-reward>span,body[data-noir] .g2-summary-top strong,
body[data-noir] .g2-mission-ic,body[data-noir] .g2-notif-ic{
 color:var(--noir-accent)}
body[data-noir] .g2-chips a.on{border-color:var(--noir-accent);color:var(--noir-accent)}
body[data-noir] .g2-tile,body[data-noir] .g2-reward,body[data-noir] .g2-mission{
 border-color:rgba(255,255,255,.09);background:linear-gradient(180deg,rgba(24,26,32,.94),rgba(11,12,16,.98))}
body[data-noir] .g2-tile:hover,body[data-noir] .g2-reward:hover{
 border-color:var(--noir-accent);transform:translateY(-1px)}
body[data-noir] .g2-progress{accent-color:var(--noir-accent)}
body[data-noir] .g2-summary{border-color:var(--noir-accent);
 background:linear-gradient(135deg,rgba(24,26,32,.96),rgba(10,11,15,.98))}
body[data-noir] .g2-empty,body[data-noir] .gx-empty{
 position:relative;overflow:hidden;
 background:linear-gradient(180deg,rgba(9,10,13,.92),rgba(9,10,13,.98)),
 var(--noir-empty) center/cover no-repeat;
 border-color:var(--noir-accent);
}
body[data-noir] .g2-empty>* ,body[data-noir] .gx-empty>*{position:relative;z-index:1}
body[data-noir="comunidad"] .gx-hero:not(:has(.gx-hero-img)){
 background:linear-gradient(135deg,rgba(24,26,32,.94),rgba(10,11,15,.98)),
 var(--noir-banner) center/cover no-repeat;
 border-color:rgba(255,255,255,.09);
}
body[data-noir="perfiles"] .pfhero{border-color:rgba(255,255,255,.10);
 box-shadow:var(--griid-shadow-card)}
body[data-noir] .wrap-account .appcard,body[data-noir] .wrap-settings .appcard{
 border-color:rgba(255,255,255,.09);
 background:linear-gradient(180deg,rgba(24,26,32,.94),rgba(11,12,16,.98));
}
body[data-noir] .avcell img.avsvg{object-fit:cover}
body[data-noir="planes"] .hero,
body[data-noir="herramientas"] .hero,
body[data-noir="servicios"] .hero,
body[data-noir="vendedores"] .hero{
 border:1px solid rgba(255,255,255,.09);border-radius:var(--griid-radius-hero);
 background:linear-gradient(110deg,rgba(9,10,13,.98),rgba(9,10,13,.84) 52%,rgba(9,10,13,.38)),
 var(--noir-banner) center/cover no-repeat;
 box-shadow:var(--griid-shadow-card);
}
body[data-noir="planes"] .hero .title,
body[data-noir="herramientas"] .hero .title,
body[data-noir="servicios"] .hero .title,
body[data-noir="vendedores"] .hero .title{font-family:var(--fcond);font-style:italic}

/* --- Android compacto: 320 px sin scroll horizontal -------------------- */
@media(max-width:360px){
 .appbar .inner{padding:7px 10px;gap:7px}
 .bmark img{width:30px;height:30px}
 .bname{font-size:15px;letter-spacing:.35px}
 .bsub{display:none}
 nav.tabdock a{font-size:9.5px;gap:2px}
 nav.tabdock a svg{width:18px;height:18px}
 .griid-community{padding-left:10px;padding-right:10px}
 .griid-post{padding:14px}
 .griid-post .gx-media{margin-left:-14px;margin-right:-14px}
 body[data-noir] .pagehead{padding:16px 14px;margin-bottom:16px}
 body[data-noir] .pagehead h1,body[data-noir] .pagehead .settitle{font-size:24px}
}
@media(prefers-reduced-motion:reduce){
 nav.tabdock a,.griid-post,.griid-video-frame{transition:none}
}
"""

_NOIR_V2_CSS = r"""
/* ========================================================================== */
/* GRIID Visual System v2 — grafito/plata, acentos por superficie y arte real. */
/* Se carga al final para que las superficies antiguas hereden una sola piel.  */
/* ========================================================================== */
body[data-noir]{
 --v2-graphite:#0b0d10;--v2-graphite-2:#11151a;--v2-surface:#171b21;
 --v2-surface-2:#1d222a;--v2-line:rgba(255,255,255,.09);
 --v2-silver:#c7d3e3;--v2-text:#eef2f7;--v2-muted:#9aa6b5;--v2-subtle:#707c8b;
 --v2-gold:#d7b56d;--v2-blue:#5fb0ff;--v2-green:#4fd1a5;
 --v2-violet:#b58cff;--v2-coral:#ff7a45;--v2-red:#e66a72;
 --v2-radius:16px;--v2-radius-lg:22px;--v2-radius-xl:26px;
 --v2-shadow:0 24px 55px -34px rgba(0,0,0,.96),inset 0 1px 0 rgba(255,255,255,.045);
 --noir-accent:var(--v2-silver);
 background:
  radial-gradient(1100px 560px at 82% -12%,rgba(215,181,109,.10),transparent 62%),
  radial-gradient(900px 520px at -8% 22%,rgba(95,176,255,.065),transparent 58%),
  url("/static/design/noir/v2/backgrounds/background-graphite.svg") center/cover no-repeat,
  var(--v2-graphite);
 color:var(--v2-text);
}
body[data-noir="home"]{--noir-accent:var(--v2-gold);--noir-banner:url("/static/design/noir/v2/banners/banner-home.svg")}
body[data-noir="comunidad"]{--noir-accent:var(--v2-blue);--noir-banner:url("/static/design/noir/v2/banners/banner-community.svg")}
body[data-noir="explorar"]{--noir-accent:var(--v2-blue);--noir-banner:url("/static/design/noir/v2/banners/banner-explore.svg")}
body[data-noir="buscar"],body[data-noir="consulta"]{--noir-accent:var(--v2-silver)}
body[data-noir="perfiles"],body[data-noir="directorio"]{--noir-accent:var(--v2-gold);--noir-banner:url("/static/design/noir/v2/banners/banner-community.svg")}
body[data-noir="misiones"]{--noir-accent:var(--v2-violet);--noir-banner:url("/static/design/noir/v2/banners/banner-missions.svg")}
body[data-noir="recompensas"],body[data-noir="planes"],body[data-noir="monedas"]{--noir-accent:var(--v2-gold);--noir-banner:url("/static/design/noir/v2/banners/banner-rewards.svg")}
body[data-noir="notificaciones"]{--noir-accent:var(--v2-coral);--noir-banner:url("/static/design/noir/v2/banners/banner-notifications.svg")}
body[data-noir="ajustes"],body[data-noir="sesiones"],body[data-noir="historial"]{--noir-accent:var(--v2-silver)}
body[data-noir="torneos"]{--noir-accent:var(--v2-coral);--noir-banner:url("/static/design/noir/v2/banners/banner-tournaments.svg")}
body[data-noir="servicios"],body[data-noir="herramientas"],body[data-noir="portal"]{--noir-accent:var(--v2-green);--noir-banner:url("/static/design/noir/v2/banners/banner-marketplace.svg")}
body[data-noir="vendedores"]{--noir-accent:var(--v2-gold);--noir-banner:url("/static/design/noir/v2/banners/banner-marketplace.svg")}
body[data-noir="soporte"]{--noir-accent:var(--v2-blue);--noir-banner:url("/static/design/noir/v2/banners/banner-support.svg")}
body[data-noir="admin"]{--noir-accent:var(--v2-red);--noir-banner:url("/static/design/noir/v2/banners/banner-notifications.svg")}
body[data-noir="legal"]{--noir-accent:var(--v2-silver)}
body[data-noir="cuenta"]{--noir-accent:var(--v2-blue);--noir-banner:url("/static/design/noir/v2/banners/banner-community.svg")}

body[data-noir] ::selection{background:rgba(215,181,109,.28);color:#fff}
body[data-noir] a{color:var(--noir-accent);text-decoration-color:color-mix(in srgb,var(--noir-accent) 45%,transparent)}
body[data-noir] .appbar{background:rgba(8,10,13,.94);border-bottom-color:rgba(199,211,227,.13);
 box-shadow:0 1px 0 rgba(255,255,255,.045),0 22px 46px -32px #000}
body[data-noir] nav.tabdock{background:linear-gradient(180deg,rgba(20,24,30,.97),rgba(7,9,12,.995));
 border-top-color:rgba(199,211,227,.16)}
body[data-noir] nav.tabdock a[aria-current="page"]{color:var(--noir-accent)}
body[data-noir] nav.tabdock a[href="/publicar"] svg{background:linear-gradient(145deg,var(--v2-gold),#b48b45);color:#17120a}

/* Tipografía editorial: la marca y los titulares usan Barlow; el cuerpo, Inter. */
body[data-noir] .pagehead h1,
body[data-noir] .pagehead .settitle,
body[data-noir] .g2-hero h1,
body[data-noir] .hero .copy h1,
body[data-noir] .title,
body[data-noir] .gx-title,
body[data-noir] .pfname,
body[data-noir] .pcard>h2,
body[data-noir] .viprow .prhead h2{
 font-family:var(--fcond);font-style:italic;font-weight:800;letter-spacing:.02em;
 line-height:.98;color:var(--v2-text)
}
body[data-noir] .pagehead h1,body[data-noir] .pagehead .settitle{
 font-size:clamp(28px,8vw,44px);text-align:left
}
body[data-noir] .pagehead{
 margin:8px 0 20px;padding:26px 22px;text-align:left;
 border:1px solid var(--v2-line);border-radius:var(--v2-radius-xl);
 background:
  linear-gradient(100deg,rgba(8,10,13,.98) 0%,rgba(8,10,13,.84) 52%,rgba(8,10,13,.34) 100%),
  var(--noir-banner) center/cover no-repeat;
 box-shadow:var(--v2-shadow)
}
body[data-noir] .pagehead::before{background:radial-gradient(circle at 88% 24%,var(--noir-accent),transparent 48%);opacity:.18}
body[data-noir] .pagehead .pagehead-sub{color:var(--v2-muted);font-size:14.5px;line-height:1.55;max-width:58ch}

/* Superficies: una sola receta para tarjetas, paneles, filas y formularios. */
body[data-noir] .appcard,
body[data-noir] .panel,
body[data-noir] .card,
body[data-noir] .gxcard,
body[data-noir] .gx-card,
body[data-noir] .pcard,
body[data-noir] .pact,
body[data-noir] .pstat,
body[data-noir] .viprow,
body[data-noir] .dcard,
body[data-noir] .setcard,
body[data-noir] .authcard,
body[data-noir] .planband,
body[data-noir] .g2-summary,
body[data-noir] .g2-mission,
body[data-noir] .g2-reward,
body[data-noir] .g2-tile,
body[data-noir] .g2-notice,
body[data-noir] .g2-link-card{
 border:1px solid var(--v2-line);border-radius:var(--v2-radius);
 background:linear-gradient(180deg,rgba(28,33,41,.92),rgba(13,16,21,.97));
 box-shadow:var(--v2-shadow);
}
body[data-noir] .appcard::after,
body[data-noir] .pcard::after,
body[data-noir] .viprow::after{background:radial-gradient(circle,var(--noir-accent),transparent 68%);opacity:.10}
body[data-noir] .appcard.glow{border-color:color-mix(in srgb,var(--noir-accent) 48%,transparent)}
body[data-noir] .appcard h2,body[data-noir] .pcard>h2,body[data-noir] .gx-card h3{
 color:var(--v2-text);font-weight:800;letter-spacing:.01em
}
body[data-noir] .lead,body[data-noir] .pdim,body[data-noir] .gx-dim,body[data-noir] .pagehead-sub{
 color:var(--v2-muted)
}

/* Botones, campos, chips y tabs. */
body[data-noir] .abtn,body[data-noir] .pbtn,body[data-noir] .btn,body[data-noir] .gx-btn,
body[data-noir] .gx-fbtn,body[data-noir] .gx-sbtn,body[data-noir] .cta{
 border-radius:12px;font-weight:750;letter-spacing:.01em
}
body[data-noir] .abtn:not(.ghost),body[data-noir] .pbtn:not(.ghost),body[data-noir] .btn:not(.off){
 background:linear-gradient(135deg,var(--v2-gold),#b48b45);color:#17120a;
 box-shadow:0 12px 26px -16px rgba(215,181,109,.85)
}
body[data-noir] .abtn.ghost,body[data-noir] .pbtn.ghost,body[data-noir] .gx-btn,body[data-noir] .gx-fbtn{
 background:rgba(255,255,255,.035);border-color:var(--v2-line);color:var(--v2-silver)
}
body[data-noir] input,body[data-noir] select,body[data-noir] textarea{
 background:rgba(8,10,13,.72);border:1px solid var(--v2-line);border-radius:12px;
 color:var(--v2-text);min-height:44px
}
body[data-noir] input:focus,body[data-noir] select:focus,body[data-noir] textarea:focus{
 border-color:var(--noir-accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--noir-accent) 18%,transparent)
}
body[data-noir] .gx-tabs,body[data-noir] [data-noir="tabs"]{background:rgba(10,13,17,.72);border-color:var(--v2-line);border-radius:14px}
body[data-noir] .gx-tabs a,body[data-noir] [data-noir="tabs"] a{min-height:44px;color:var(--v2-muted)}
body[data-noir] .gx-tabs a[aria-current="page"],body[data-noir] [data-noir="tabs"] a[aria-current="page"]{color:var(--noir-accent)}

/* Inicio: la portada conserva su video; debajo, una piel editorial. */
body[data-noir="home"] .wrap-app{gap:16px;padding:16px 14px calc(var(--tabh) + 26px)}
body[data-noir="home"] .hero{border-radius:0 0 var(--v2-radius-xl) var(--v2-radius-xl)}
body[data-noir="home"] .hero .copy h1{font-size:clamp(46px,14vw,84px);color:var(--v2-text)}
body[data-noir="home"] .hero .copy h1 span{color:var(--v2-gold)}
body[data-noir="home"] .hero .copy .kick{color:var(--v2-silver);letter-spacing:.24em}
body[data-noir="home"] .hero .copy .sub{color:var(--v2-silver)}
body[data-noir="home"] .hero .copy .txt{color:#cbd4df}
body[data-noir="home"] .hero .copy .pill{background:rgba(8,10,13,.62);border-color:rgba(199,211,227,.26);color:var(--v2-silver)}
body[data-noir="home"] .hero .tag-ff{color:var(--v2-silver);border-color:rgba(199,211,227,.28)}
body[data-noir="home"] .hero .tag-ff span{color:var(--v2-gold)}
body[data-noir="home"] .hero .booyah{color:var(--v2-gold);opacity:.72}
body[data-noir="home"] .hero .veil{background:linear-gradient(90deg,rgba(7,9,12,.94) 0%,rgba(7,9,12,.62) 46%,rgba(7,9,12,.12) 100%),linear-gradient(0deg,rgba(7,9,12,.92),transparent 42%)}
body[data-noir="home"] .statpill{border-radius:16px;background:rgba(17,21,26,.9);border-color:var(--v2-line)}
body[data-noir="home"] .tile{border-radius:14px;background:rgba(255,255,255,.035);border:1px solid var(--v2-line)}
body[data-noir="home"] .saldo{border-radius:var(--v2-radius-lg);background:
 linear-gradient(135deg,rgba(215,181,109,.15),rgba(13,16,21,.96) 58%),
 radial-gradient(circle at 90% 20%,rgba(215,181,109,.20),transparent 55%)}

/* Comunidad: hero con arte, tarjetas limpias y acciones táctiles. */
body[data-noir="comunidad"] .griid-community{max-width:1080px;padding:16px 14px calc(var(--tabh) + 26px)}
body[data-noir="comunidad"] .gx-hero{
 border:1px solid var(--v2-line);border-radius:var(--v2-radius-xl);overflow:hidden;
 background:
  linear-gradient(105deg,rgba(8,10,13,.94),rgba(8,10,13,.64) 55%,rgba(8,10,13,.24)),
  var(--noir-banner) center/cover no-repeat;
 box-shadow:var(--v2-shadow)
}
body[data-noir="comunidad"] .gx-hero .gx-hero-img{opacity:.42;mix-blend-mode:luminosity}
body[data-noir="comunidad"] .gx-hero .gx-hero-veil{background:linear-gradient(95deg,rgba(7,9,12,.95) 0%,rgba(7,9,12,.74) 48%,rgba(7,9,12,.22) 100%)}
body[data-noir] .bmark .emblem{color:var(--v2-text)}
body[data-noir] .bmark .bname{color:var(--v2-text)}
body[data-noir] .bmark .bsub{color:var(--v2-muted)}
body[data-noir] .gx-hero h1{color:var(--v2-text)}
body[data-noir] .gx-kicker{color:var(--noir-accent);border-color:color-mix(in srgb,var(--noir-accent) 32%,transparent);background:color-mix(in srgb,var(--noir-accent) 10%,transparent)}
body[data-noir] .gx-lead{color:var(--v2-muted)}
body[data-noir="comunidad"] .gx-btn{background:linear-gradient(135deg,var(--v2-blue),#2f7fbf);color:#07121c;box-shadow:0 12px 26px -16px rgba(95,176,255,.85)}
body[data-noir="comunidad"] .gx-btn.gx-sec{background:rgba(255,255,255,.045);color:var(--v2-text);border:1px solid var(--v2-line);box-shadow:none}
body[data-noir] .gx-tabs a.on,body[data-noir] .gx-tabs a[aria-current="page"]{background:var(--noir-accent);color:#08111a;box-shadow:0 8px 18px -12px var(--noir-accent)}
body[data-noir="comunidad"] .gx-post{padding:16px;border-radius:var(--v2-radius);background:linear-gradient(180deg,rgba(26,31,38,.94),rgba(12,15,19,.98))}
body[data-noir="comunidad"] .gx-av,body[data-noir] .gx-cav{position:relative;isolation:isolate}
body[data-noir="comunidad"] .gx-av .avsvg,body[data-noir] .gx-cav .avsvg{object-fit:cover;border-radius:50%}
body[data-noir="comunidad"] .gx-name{color:var(--v2-text);font-weight:800}
body[data-noir="comunidad"] .gx-meta{color:var(--v2-subtle)}
body[data-noir="comunidad"] .gx-text{color:#e7edf5}
body[data-noir="comunidad"] .gx-media{border-radius:14px;border:1px solid var(--v2-line);background:#050607}
body[data-noir="comunidad"] .gx-side .gx-card{padding:16px}
body[data-noir="comunidad"] .gx-card h3{font-family:var(--fcond);font-style:italic;font-size:20px}

/* Perfil compartido: /perfiles, /u/{id} y /cuenta/perfil usan la misma piel. */
body[data-noir] .pfw{max-width:780px;padding:14px 14px calc(var(--tabh) + 24px)}
body[data-noir] .pfhero{margin-top:8px;border:1px solid var(--v2-line);border-radius:var(--v2-radius-xl);
 background:linear-gradient(180deg,rgba(27,32,40,.96),rgba(11,14,18,.99));box-shadow:var(--v2-shadow)}
body[data-noir] .pfcover{aspect-ratio:1200/520;background:#0a0c10}
body[data-noir] .pfcover .covsvg,body[data-noir] .pfcover img,
body[data-noir] .pfcover > svg{width:100%;height:100%;object-fit:cover;display:block}
body[data-noir] .pfav > svg{width:100%;height:100%;display:block;border-radius:50%}
body[data-noir] .pfid{padding:0 20px;margin-top:-54px;gap:16px}
body[data-noir] .pfav{width:104px;height:104px;flex:0 0 104px;border-radius:50%;position:relative;
 display:grid;place-items:center;background:var(--v2-graphite-2);isolation:isolate}
body[data-noir] .pfav .avsvg{width:100%;height:100%;object-fit:cover;border-radius:50%;display:block}
body[data-noir] .pfname{font-size:clamp(28px,8.5vw,40px);gap:10px;color:var(--v2-text)}
body[data-noir] .pfhandle{color:var(--v2-muted);font-family:Inter,sans-serif;font-style:normal;font-size:13px;letter-spacing:0}
body[data-noir] .pfmeta{color:var(--v2-muted);font-size:12.5px}
body[data-noir] .pfbio{margin:14px 20px 0;color:#d7dee8;font-size:14px;line-height:1.65}
body[data-noir] .pfstats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;padding:14px 20px 18px}
body[data-noir] .pfstats .pstat{margin:0;border-radius:14px;background:rgba(255,255,255,.035);border:1px solid var(--v2-line)}
body[data-noir] .pfstats .pk{color:var(--v2-subtle)}
body[data-noir] .pfstats .pv{color:var(--v2-text)}
body[data-noir] .pfstats .pv.gold{color:var(--v2-gold)}
body[data-noir] .pfactions{display:flex;flex-wrap:wrap;gap:9px;padding:0 20px 18px}
body[data-noir] .pcard{padding:16px}
body[data-noir] .pcard>h2{font-size:24px;margin-bottom:8px}
body[data-noir] .avcell img.avsvg{object-fit:cover;border-radius:18px;width:44px;height:44px}
body[data-noir] .pav .avsvg{object-fit:cover;border-radius:50%}

/* Marcos v2: el SVG se superpone al retrato, nunca lo sustituye. */
body[data-noir] [data-frame^="v2-"]{position:relative;isolation:isolate}
body[data-noir] [data-frame^="v2-"]::after{
 content:"";position:absolute;inset:-8%;z-index:4;pointer-events:none;
 background:var(--frame-art) center/contain no-repeat;
 filter:drop-shadow(0 0 8px rgba(0,0,0,.55))
}

/* Planes: la banda, las filas y la comparativa dejan de ser una tabla antigua. */
body[data-noir="planes"] .hero{
 border:1px solid var(--v2-line);border-radius:var(--v2-radius-xl);
 background:
  linear-gradient(110deg,rgba(8,10,13,.98),rgba(8,10,13,.80) 55%,rgba(8,10,13,.30)),
  var(--noir-banner) center/cover no-repeat;
 box-shadow:var(--v2-shadow)
}
body[data-noir="planes"] .hero .title{font-size:clamp(34px,10vw,62px)}
body[data-noir="planes"] .viprows{gap:14px}
body[data-noir="planes"] .viprow{padding:18px;overflow:hidden}
body[data-noir="planes"] .viprow.rec{border-color:color-mix(in srgb,var(--v2-gold) 55%,transparent)}
body[data-noir="planes"] .viprow .prhead h2{font-size:30px}
body[data-noir="planes"] .viprow .prtag{color:var(--v2-muted)}
body[data-noir="planes"] .viprow .price b{font-family:var(--fcond);font-size:46px;color:var(--v2-gold)}
body[data-noir="planes"] .viprow .feat li{border-color:rgba(255,255,255,.07)}
body[data-noir="planes"] .viprow .tick{color:var(--v2-green)}
body[data-noir="planes"] .planband{display:flex;gap:14px;align-items:center;padding:18px;margin:18px 0}
body[data-noir="planes"] .planband .pbmark{filter:drop-shadow(0 0 12px rgba(215,181,109,.35))}
body[data-noir="planes"] .panel{padding:20px}
body[data-noir="planes"] .faq details{border-color:var(--v2-line);background:rgba(255,255,255,.025);border-radius:12px;margin-bottom:8px}
body[data-noir="planes"] .faq summary{min-height:44px;display:flex;align-items:center;color:var(--v2-text)}

/* Ajustes, notificaciones, misiones y recompensas: filas y estados coherentes. */
body[data-noir="ajustes"] .setrow{border-radius:14px;border:1px solid transparent;padding:10px 12px;min-height:56px}
body[data-noir="ajustes"] .setrow:hover{background:rgba(255,255,255,.035);border-color:var(--v2-line)}
body[data-noir="ajustes"] .setrow-ic{width:42px;height:42px;border-radius:13px;display:grid;place-items:center;
 background:rgba(199,211,227,.08);color:var(--noir-accent)}
.v2ic{display:block;width:20px;height:20px;flex:0 0 20px}
.setrow-ic .v2ic{width:22px;height:22px}
.setrow-ic .v2ic g{stroke-width:11}
body[data-noir="ajustes"] .setrow-t{color:var(--v2-text);font-weight:750}
body[data-noir="ajustes"] .setrow-s{color:var(--v2-muted)}
body[data-noir] .g2-notif{display:flex;gap:12px;align-items:flex-start;padding:12px;border-radius:14px;border:1px solid transparent}
body[data-noir] .g2-notif:hover{background:rgba(255,255,255,.035);border-color:var(--v2-line)}
body[data-noir] .g2-notif-ic{width:38px;height:38px;border-radius:12px;display:grid;place-items:center;
 background:rgba(255,122,69,.12);color:var(--v2-coral);flex:0 0 38px}
body[data-noir] .g2-mission,body[data-noir] .g2-reward{padding:16px}
body[data-noir] .g2-reward img{width:42px;height:42px;object-fit:contain;display:block;margin:0 auto}
body[data-noir] .g2-balance-num img{width:42px;height:42px;object-fit:contain}
body[data-noir] .g2-banner-art img{width:54px;height:54px;object-fit:contain}
body[data-noir] .g2-mission-ic,body[data-noir] .g2-reward>span{color:var(--noir-accent)}
body[data-noir] .g2-mission-name,body[data-noir] .g2-reward strong{color:var(--v2-text)}
body[data-noir] .g2-mission-goal,body[data-noir] .g2-mission-detail{color:var(--v2-muted)}
body[data-noir] .g2-progress{accent-color:var(--noir-accent)}

/* Directorio, búsqueda, historial y tablas. */
body[data-noir] .dgrid{gap:12px}
body[data-noir] .dcard{padding:14px;border-radius:var(--v2-radius)}
body[data-noir] .dcard-av{background:rgba(255,255,255,.04);border:1px solid var(--v2-line)}
body[data-noir] .sres,body[data-noir] .srow,body[data-noir] .hrow{border-color:var(--v2-line)}
body[data-noir] table{border-color:var(--v2-line)}
body[data-noir] th{color:var(--v2-subtle);font-size:11px;letter-spacing:.08em;text-transform:uppercase}
body[data-noir] td{border-color:rgba(255,255,255,.06);color:var(--v2-text)}

/* Cuenta, login y formularios. */
body[data-noir] .authwrap{background:
 radial-gradient(800px 420px at 80% 0%,rgba(95,176,255,.10),transparent 60%),
 var(--v2-graphite)}
body[data-noir] .authcard{padding:22px;border-radius:var(--v2-radius-lg)}
body[data-noir] .authcard h1{font-family:var(--fcond);font-style:italic;font-size:clamp(32px,9vw,46px)}

/* Componentes nuevos: pasarela visual de personajes y arte. */
.noir-showcase{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:2px 0 4px}
.noir-showcase a{display:flex;flex-direction:column;gap:8px;align-items:center;text-align:center;
 padding:12px 8px;border:1px solid var(--v2-line);border-radius:16px;
 background:linear-gradient(180deg,rgba(28,33,41,.9),rgba(13,16,21,.97));
 color:var(--v2-text);text-decoration:none;box-shadow:var(--v2-shadow)}
.noir-showcase img{width:52px;height:52px;object-fit:contain;display:block}
.noir-showcase .ns-avatar{width:56px;height:56px;border-radius:50%;object-fit:cover;border:1px solid var(--v2-line)}
.noir-showcase b{font-size:12px;line-height:1.2;color:var(--v2-text)}
.noir-showcase span{font-size:10.5px;line-height:1.3;color:var(--v2-muted)}
.noir-cast{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:4px 0}
.noir-cast figure{position:relative;margin:0;border-radius:16px;overflow:hidden;border:1px solid var(--v2-line);
 background:#0a0c10;aspect-ratio:1/1;box-shadow:var(--v2-shadow)}
.noir-cast img{width:100%;height:100%;object-fit:cover;display:block}
.noir-cast figcaption{position:absolute;left:0;right:0;bottom:0;padding:18px 8px 7px;
 font-size:10px;font-weight:750;color:#fff;background:linear-gradient(180deg,transparent,rgba(0,0,0,.78))}
.noir-ribbon{display:flex;gap:10px;align-items:center;padding:14px 16px;border-radius:16px;
 border:1px solid var(--v2-line);background:linear-gradient(110deg,rgba(215,181,109,.14),rgba(13,16,21,.96));
 color:var(--v2-muted);font-size:12.5px;line-height:1.45}
.noir-ribbon img{width:44px;height:44px;object-fit:contain;flex:0 0 44px}
.noir-ribbon b{color:var(--v2-text)}
@media(max-width:420px){
 .noir-showcase{grid-template-columns:repeat(2,minmax(0,1fr))}
 .noir-cast{grid-template-columns:repeat(2,minmax(0,1fr))}
 body[data-noir] .pfstats{grid-template-columns:repeat(2,minmax(0,1fr))}
 body[data-noir] .pfid{padding:0 14px;margin-top:-44px;gap:12px}
 body[data-noir] .pfav{width:88px;height:88px;flex-basis:88px}
 body[data-noir] .pfname{font-size:28px}
}
@media(prefers-reduced-motion:reduce){
 .noir-showcase a,.noir-cast figure{transition:none}
}
"""

PREMIUM_STYLE = (
    PREMIUM_STYLE
    + _LAYOUT_CSS
    + SHELL_CSS
    + _TABDOCK_CSS
    + _M97_CSS
    + HOF_CSS
    + AAA_CSS
    + PANELS_CSS
    + SOCIAL_CSS
    + FRAMES_CSS
    + _M110_CSS
    + _GRIID2_CSS
    + _NOIR_CSS
    + _NOIR_V2_CSS
)


EMBLEM = (
    '<svg class="emblem" viewBox="0 0 256 256" role="img" aria-label="GRIID.online">'
    '<rect x="8" y="8" width="240" height="240" rx="58" fill="#18212B"/>'
    '<circle cx="128" cy="128" r="86" fill="none" stroke="#D7B56D" stroke-width="3"/>'
    '<path d="M72 62h79c35 0 57 19 57 50 0 22-12 38-31 45l39 58h-48l-34-51h-19v51H72V62z'
    'm43 37v29h33c11 0 17-5 17-15s-6-14-17-14h-33z" fill="#F7F8FA"/></svg>'
)

#: Self-contained favicon: the current GRIID monogram on the dark theme.
#: Inline so the page makes no request for it and nothing extra needs deploying.
FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 256 256'%3E"
    "%3Crect x='8' y='8' width='240' height='240' rx='58' fill='%2318212B'/%3E"
    "%3Ccircle cx='128' cy='128' r='86' fill='none' stroke='%23D7B56D' "
    "stroke-width='3'/%3E%3Cpath d='M72 62h79c35 0 57 19 57 50 0 22-12 38-31 45l39 58h-48"
    "l-34-51h-19v51H72V62zm43 37v29h33c11 0 17-5 17-15s-6-14-17-14h-33z' "
    "fill='%23F7F8FA'/%3E%3C/svg%3E"
)


#: Renders locales del tema. Se sirven desde el propio despliegue (montado en
#: ``/static/design``), asi que ninguna pagina necesita un host externo y la CSP
#: sigue cerrada. El nombre es el del archivo sin extension.
DESIGN_ASSETS = "/static/design"

#: Trazos de los iconos del armazon compartido, en el mismo 24x24 sin relleno.
_ICONS: dict[str, str] = {
    "bolt": "M13 2 4 14h6l-1 8 9-12h-6l1-8Z",
    "crown": "M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8Z",
    "chart": "M4 20V9m5 11V4m5 16v-7m5 7V7",
    "heart": "M12 20s-7.5-4.6-7.5-9.4A4.1 4.1 0 0 1 12 8a4.1 4.1 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20Z",
    "shield": "M12 3l7.5 3v5.5c0 4.3-3 8.2-7.5 9.5-4.5-1.3-7.5-5.2-7.5-9.5V6L12 3Z",
    "clock": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7.5V12l3 2",
    "user": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0",
    "search": "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm6.5-1.5L22 22",
    "gift": "M4 11h16v10H4V11Zm0-4h16v4H4V7Zm8 0v14M8 7a2.5 2.5 0 1 1 4-2c1.5-1.5 4-1 4 .8 0 1.4-1.6 1.2-4 1.2",
    "check": "M4 12.5l5 5L20 6.5",
    "shieldstar": "M12 3l7.5 3v5.5c0 4.3-3 8.2-7.5 9.5-4.5-1.3-7.5-5.2-7.5-9.5V6L12 3Zm0 5l1.4 2.8 3.1.4-2.2 2.2.5 3.1-2.8-1.5-2.8 1.5.5-3.1-2.2-2.2 3.1-.4L12 8Z",
    "back": "M15 6l-6 6 6 6",
    "cart": "M4 5h2l2.2 10.5h9.6L20 8H7M9.5 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2Zm8 0a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z",
    "logout": "M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h9",
    "spark": "M12 3v4m0 10v4M3 12h4m10 0h4M6.3 6.3l2.8 2.8m5.8 5.8l2.8 2.8m0-11.4l-2.8 2.8m-5.8 5.8l-2.8 2.8",
    "home": "M3 10.5 12 3l9 7.5M5.5 9.5V21h13V9.5M10 21v-6h4v6",
    "users": "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm7 0a3 3 0 1 0 0-6M2 20a7 7 0 0 1 14 0M17 20a6 6 0 0 0-2-4.5",
    "bubble": "M4 5h16v11H9l-5 4V5Z",
    "bell": "M18 9a6 6 0 1 0-12 0c0 5-2 6-2 6h16s-2-1-2-6M13.7 20a2 2 0 0 1-3.4 0",
    "help": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.6 9.4a2.5 2.5 0 0 1 4.9.6c0 1.7-2.5 2.5-2.5 2.5M12 16.5h.01",
    "eye": "M12 5.5c5 0 8.7 4.3 9.8 6.5-1.1 2.2-4.8 6.5-9.8 6.5S3.3 14.2 2.2 12C3.3 9.8 7 5.5 12 5.5Zm0 2a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9Z",
    "lock": "M6 10V8a6 6 0 0 1 12 0v2M5 10h14v10H5V10Zm7 4v3",
    "mail": "M3 6h18v12H3V6Zm0 0l9 7 9-7",
    "eyeoff": "M4 4l16 16M10.6 6.1A8.8 8.8 0 0 1 12 6c5 0 8.7 4 9.8 6a13 13 0 0 1-3.4 4.1M6.6 7.9A13.4 13.4 0 0 0 2.2 12C3.3 14 7 18 12 18c1.3 0 2.5-.2 3.6-.6M9.9 9.9a3 3 0 0 0 4.2 4.2",
    "crosshair": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-6.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM12 1.5v4m0 13v4M1.5 12h4m13 0h4",
    "plus": "M12 5v14M5 12h14",
}


def icon(name: str, *, cls: str = "") -> str:
    """Un icono inline del armazon, sin relleno: hereda el color del contenedor.

    Devuelve cadena vacia si el nombre no existe, para no dibujar una caja
    rota donde falte el trazo.
    """
    d = _ICONS.get(name, "")
    if not d:
        return ""
    c = f' class="{cls}"' if cls else ""
    return (
        f'<svg{c} viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true"><path d="{d}"/></svg>'
    )


#: Temas de color de los iconos 3D. Se asignan por posicion en una lista para
#: que dos cajas seguidas nunca compartan tono, sin tener que etiquetar cada
#: llamada a mano.
ICON_TONES = ("gold", "violet", "cyan", "rose", "emerald")


def icon3d(name: str, *, tone: str = "", size: str = "") -> str:
    """Icono con volumen (M91): placa con degradado, cantos y halo.

    Es SVG mas CSS, no una imagen: la CSP es ``default-src 'none'`` y un
    fichero externo no cargaria. ``tone`` elige la paleta; vacio usa el dorado.
    Devuelve cadena vacia si el nombre no existe, para no dejar un hueco.
    """
    if not _ICONS.get(name):
        return ""
    cls = "i3d"
    if tone:
        cls += f" {tone}"
    if size:
        cls += f" {size}"
    return f'<span class="{cls}" aria-hidden="true">{icon(name)}</span>'


def tone_for(index: int) -> str:
    """Tono estable para el elemento ``index`` de una lista."""
    return ICON_TONES[index % len(ICON_TONES)]


#: Composiciones de la banda grafica que abre cada pagina del menu. Cada una es
#: un motivo abstracto (rejilla, radar, escudo) dibujado en SVG: la CSP es
#: ``default-src 'none'``, asi que una imagen de fichero externa no cargaria, y
#: un SVG en linea escala sin deformarse en cualquier ancho de tarjeta.
_BANNER_ART: dict[str, str] = {
    "consulta": (
        '<circle cx="118" cy="62" r="34" fill="none" stroke="#E6C169" stroke-opacity=".55" stroke-width="1.6"/>'
        '<circle cx="118" cy="62" r="22" fill="none" stroke="#E6C169" stroke-opacity=".35" stroke-width="1.4"/>'
        '<path d="M118 24v12M118 88v12M80 62h12M144 62h12" stroke="#E6C169" stroke-width="1.6" stroke-linecap="round" stroke-opacity=".7"/>'
        '<circle cx="118" cy="62" r="5" fill="#FFC94D"/>'
        '<path d="M18 20h56M18 32h38M18 104h48M18 92h30" stroke="#5FB0FF" stroke-width="2.4" stroke-linecap="round" stroke-opacity=".5"/>'
        '<rect x="168" y="26" width="96" height="72" rx="12" fill="none" stroke="#4FD1A5" stroke-opacity=".45" stroke-width="1.6"/>'
        '<path d="M180 78l16-18 12 12 14-20 16 26" fill="none" stroke="#4FD1A5" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "portal": (
        '<path d="M14 96c26-40 52-40 78 0s52 40 78 0" fill="none" stroke="#E6C169" stroke-width="2" stroke-opacity=".5"/>'
        '<circle cx="92" cy="44" r="20" fill="none" stroke="#5FB0FF" stroke-opacity=".6" stroke-width="1.8"/>'
        '<circle cx="152" cy="44" r="20" fill="none" stroke="#FF6B8A" stroke-opacity=".6" stroke-width="1.8"/>'
        '<circle cx="122" cy="86" r="20" fill="none" stroke="#4FD1A5" stroke-opacity=".6" stroke-width="1.8"/>'
        '<path d="M104 56l12 20M140 56l-12 20M92 64v6M152 64v6" stroke="#E6C169" stroke-width="1.6" stroke-opacity=".7"/>'
        '<circle cx="92" cy="44" r="6" fill="#5FB0FF"/><circle cx="152" cy="44" r="6" fill="#FF6B8A"/>'
        '<circle cx="122" cy="86" r="6" fill="#4FD1A5"/>'
    ),
    "cuenta": (
        '<rect x="34" y="30" width="176" height="68" rx="14" fill="none" stroke="#E6C169" stroke-opacity=".55" stroke-width="1.8"/>'
        '<rect x="34" y="30" width="176" height="22" rx="11" fill="#E6C169" fill-opacity=".18"/>'
        '<circle cx="52" cy="41" r="3.4" fill="#FF6B8A"/><circle cx="64" cy="41" r="3.4" fill="#FFC94D"/>'
        '<circle cx="76" cy="41" r="3.4" fill="#4FD1A5"/>'
        '<path d="M52 74h44M52 84h26" stroke="#5FB0FF" stroke-width="2.4" stroke-linecap="round" stroke-opacity=".6"/>'
        '<circle cx="182" cy="76" r="18" fill="#FFC94D" fill-opacity=".16" stroke="#FFC94D" stroke-opacity=".7" stroke-width="1.8"/>'
        '<path d="M182 66v20M172 76h20" stroke="#FFC94D" stroke-width="2" stroke-linecap="round"/>'
    ),
    "tienda": (
        '<path d="M40 52h160l-14 54H54L40 52Z" fill="none" stroke="#4FD1A5" stroke-opacity=".6" stroke-width="1.8"/>'
        '<path d="M40 52c0-14 12-22 24-22s24 8 24 22M152 52c0-14 12-22 24-22s24 8 24 22" fill="none" stroke="#E6C169" stroke-width="1.8" stroke-opacity=".7"/>'
        '<path d="M96 78h48M104 92h32" stroke="#5FB0FF" stroke-width="2.4" stroke-linecap="round" stroke-opacity=".6"/>'
        '<circle cx="72" cy="70" r="4" fill="#FF6B8A"/><circle cx="168" cy="70" r="4" fill="#FFC94D"/>'
    ),
    "privacidad": (
        '<path d="M120 18l46 18v34c0 28-20 52-46 60-26-8-46-32-46-60V36l46-18Z" fill="#E6C169" fill-opacity=".12" stroke="#E6C169" stroke-opacity=".7" stroke-width="2"/>'
        '<path d="M120 44v30M120 92h.01" stroke="#FFC94D" stroke-width="3.4" stroke-linecap="round"/>'
        '<path d="M30 34h34M30 48h22M176 96h34M188 110h22" stroke="#5FB0FF" stroke-width="2.2" stroke-linecap="round" stroke-opacity=".5"/>'
        '<circle cx="62" cy="96" r="14" fill="none" stroke="#4FD1A5" stroke-opacity=".5" stroke-width="1.6"/>'
        '<circle cx="180" cy="34" r="14" fill="none" stroke="#FF6B8A" stroke-opacity=".5" stroke-width="1.6"/>'
    ),
    "herramientas": (
        '<rect x="34" y="36" width="172" height="60" rx="12" fill="none" stroke="#5FB0FF" stroke-opacity=".55" stroke-width="1.8"/>'
        '<path d="M34 56h172" stroke="#5FB0FF" stroke-opacity=".4" stroke-width="1.6"/>'
        '<path d="M62 74l14-14 12 12 18-22 14 18 16-12" fill="none" stroke="#4FD1A5" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="52" cy="46" r="3.4" fill="#FF6B8A"/><circle cx="64" cy="46" r="3.4" fill="#FFC94D"/>'
        '<path d="M120 108v14M92 122h56" stroke="#E6C169" stroke-width="2.4" stroke-linecap="round" stroke-opacity=".7"/>'
    ),
    "planes": (
        '<path d="M62 84l26 18 32-46 32 46 26-18-14 34H76L62 84Z" fill="#E6C169" fill-opacity=".16" stroke="#E6C169" stroke-opacity=".7" stroke-width="2"/>'
        '<circle cx="88" cy="102" r="4" fill="#FFC94D"/><circle cx="120" cy="102" r="4" fill="#FFC94D"/>'
        '<circle cx="152" cy="102" r="4" fill="#FFC94D"/>'
        '<path d="M120 30l6 12 13 2-9.5 9 2.3 13-11.8-6.2L108.2 66l2.3-13-9.5-9 13-2 6-12Z" fill="#FFC94D" fill-opacity=".85"/>'
        '<path d="M22 40h34M22 54h20M186 96h32M196 110h22" stroke="#5FB0FF" stroke-width="2.2" stroke-linecap="round" stroke-opacity=".45"/>'
    ),
    "inicio": (
        '<circle cx="120" cy="70" r="40" fill="none" stroke="#E6C169" stroke-opacity=".5" stroke-width="1.8"/>'
        '<ellipse cx="120" cy="70" rx="40" ry="16" fill="none" stroke="#E6C169" stroke-opacity=".35" stroke-width="1.4"/>'
        '<path d="M120 30v80" stroke="#E6C169" stroke-opacity=".35" stroke-width="1.4"/>'
        '<path d="M120 52l9 8 13 2-9.5 9 2.3 13L120 96l-14.8-7.8L107.5 71 98 62l13-2 9-8Z" fill="#FFC94D"/>'
        '<circle cx="44" cy="40" r="10" fill="none" stroke="#5FB0FF" stroke-opacity=".55" stroke-width="1.8"/>'
        '<circle cx="196" cy="100" r="10" fill="none" stroke="#4FD1A5" stroke-opacity=".55" stroke-width="1.8"/>'
        '<circle cx="196" cy="40" r="6" fill="#FF6B8A" fill-opacity=".75"/>'
        '<circle cx="44" cy="102" r="6" fill="#FFC94D" fill-opacity=".75"/>'
    ),
}


def banner_art(kind: str, *, label: str = "") -> str:
    """Banda grafica premium que abre la primera caja de una pagina del menu.

    Es decorativa: ``aria-hidden`` por defecto para no anunciar un dibujo sin
    texto, y se omite del todo si ``kind`` no tiene composicion, en lugar de
    pintar un hueco vacio.
    """
    art = _BANNER_ART.get(kind, "")
    if not art:
        return ""
    aria = f' role="img" aria-label="{esc(label)}"' if label else ' aria-hidden="true"'
    return (
        f'<div class="banner-art"{aria}>'
        '<svg viewBox="0 0 240 140" preserveAspectRatio="xMidYMid slice">'
        f"{art}</svg></div>"
    )


def badge(name: str) -> str:
    """Insignia cuadrada dorada con el icono dentro (tarjetas de beneficios)."""
    return f'<span class="icbadge" aria-hidden="true">{icon(name)}</span>'


#: Renders con transparencia o detalle fino que se sirven como PNG optimizado.
#: Las portadas fotograficas siguen en WebP, que es el formato mas eficiente
#: para ese contenido; los iconos, el avatar y la moneda no.
_PNG_ASSETS = frozenset(
    {
        "brand-logo-emblem",
        "coin-3d",
        "inventory-item-backpack",
        "inventory-item-cap",
        "inventory-item-jacket",
        "inventory-item-motorcycle",
        "profile-avatar-character",
    }
)


def asset(name: str) -> str:
    """Ruta de un render local del tema, sin host externo ni extension.

    Lleva el hash de build como query (``?v=``) para que un render sustituido se
    vuelva a pedir en vez de servirse de una cache de meses: el nombre del fichero
    no cambia al reexportarlo, asi que sin la marca el navegador reutilizaria la
    version vieja.
    """
    ext = "png" if name in _PNG_ASSETS else "webp"
    return f"{DESIGN_ASSETS}/{name}.{ext}?v={esc(settings.revision)}"


def render(name: str, *, alt: str, cls: str = "rframe", tag: str = "") -> str:
    """Render en un marco que lo recorta sin deformarlo.

    ``object-fit:cover`` sobre un ``aspect-ratio`` fijo: la imagen llena la caja
    centrada, sin estirarse, y la rejilla no salta al cargar. El ``alt`` es
    obligatorio porque estas imagenes transmiten informacion, no son adorno.
    """
    label = f'<span class="tag rtag">{esc(tag)}</span>' if tag else ""
    return (
        f'<div class="{cls}"><img src="{asset(name)}" alt="{esc(alt)}" '
        f'loading="lazy" decoding="async"><span class="rveil"></span>{label}</div>'
    )


def head(
    title: str,
    *,
    body_attrs: str = "",
    description: str = "",
    extra_css: str = "",
    include_adsense: bool = False,
) -> str:
    # La tarjeta social usa el dominio declarado en la marca y el icono nuevo;
    # nunca el logo antiguo que quedó cacheado en algunos navegadores.
    share_image = f"https://{BRAND.domain}/v2/assets/stitch/griid-share.png?v=20261213c"
    desc = (
        f'<meta name="description" content="{esc(description)}">'
        f'<meta property="og:description" content="{esc(description)}">'
        f'<meta name="twitter:description" content="{esc(description)}">'
        if description
        else ""
    )
    social = (
        f'<meta property="og:site_name" content="{esc(BRAND.full_name)}">'
        f'<meta property="og:title" content="{esc(title)}">'
        '<meta property="og:type" content="website">'
        f'<meta property="og:image" content="{share_image}">'
        '<meta property="og:image:width" content="1200">'
        '<meta property="og:image:height" content="630">'
        f'<meta property="og:image:alt" content="{esc(BRAND.full_name)}">'
        '<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{esc(title)}">'
        f'<meta name="twitter:image" content="{share_image}">'
    )
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0, '
        'maximum-scale=1.0, user-scalable=no, viewport-fit=cover">'
        '<meta name="color-scheme" content="dark">'
        '<meta name="theme-color" content="#0a0b0e">'
        # Self-contained favicon: an inline SVG data URI. No request, no file to
        # deploy, and it removes the "/favicon.ico 404" noise on every page load.
        f'<link rel="icon" href="{FAVICON}">'
        f"{desc}{social}"
        # Build marker, shared with every other page so "is this deploy current?"
        # is one grep away and cannot drift between surfaces.
        + build_meta()
        + f"<title>{esc(title)}</title><style>{PREMIUM_STYLE}{extra_css}</style>"
        + (adsense.script_tag() if include_adsense else "")
        + "</head>"
        f"<body{body_attrs}>"
    )


#: Iconos de los accesos de Ajustes, en el mismo trazo de 24x24 que el resto
#: del tema. La navegacion vive solo en la barra inferior; este mapa no
#: alimenta ningun menu duplicado.
_MNAV_ICONS: dict[str, str] = {
    "user": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0",
    "crown": "M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8Z",
    "cart": "M4 5h2l2.2 10.5h9.6L20 8H7M9.5 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2Zm8 0a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z",
    "chart": "M4 20V9m5 11V4m5 16v-7m5 7V7",
    "help": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.6 9.2a2.5 2.5 0 1 1 3.6 2.2c-.8.5-1.2 1-1.2 1.9M12 17h.01",
    "shield": "M12 3l7 3v5.5c0 4.3-3 8-7 9.5-4-1.5-7-5.2-7-9.5V6l7-3Z",
    "star": "M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9L12 3Z",
    "gear": "M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4ZM19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2 2 2 0 1 1-4 0 1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 2.6 15a2 2 0 1 1 0-4 1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 9.5 4.1a2 2 0 1 1 4 0A1.7 1.7 0 0 0 16.4 5.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21.4 11a2 2 0 1 1 0 4Z",
    "shieldstar": "M12 3l7.5 3v5.5c0 4.3-3 8.2-7.5 9.5-4.5-1.3-7.5-5.2-7.5-9.5V6L12 3Zm0 5l1.4 2.8 3.1.4-2.2 2.2.5 3.1-2.8-1.5-2.8 1.5.5-3.1-2.2-2.2 3.1-.4L12 8Z",
    "clock": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7.5V12l3 2",
    "users": "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm7 0a3 3 0 1 0 0-6M2 20a7 7 0 0 1 14 0M17 20a6 6 0 0 0-2-4.5",
    "bell": "M18 9a6 6 0 1 0-12 0c0 5-2 6-2 6h16s-2-1-2-6M13.7 20a2 2 0 0 1-3.4 0",
    "search": "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16ZM21 21l-4.3-4.3",
    "arrow": "M5 12h14M13 6l6 6-6 6",
}


def _mnav_icon(name: str) -> str:
    d = _MNAV_ICONS.get(name, "")
    if not d:
        return ""
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f'<path d="{d}"/></svg>'
    )


#: Alias publico: la pantalla de Ajustes dibuja los mismos iconos que el antiguo
#: desplegable, en el mismo trazo de 24x24 que el resto del tema.
mnav_icon = _mnav_icon


def _ago(value) -> str:
    """Etiqueta relativa de un instante, o vacio si no hay fecha.

    ``notifications.collect`` devuelve el ``datetime`` en ``at``; aqui se
    traduce a texto para el panel. Se calcula en el momento de pintar y no se
    guarda: "hace 5 min" deja de ser cierto en cuanto pasa un minuto.
    """
    if not isinstance(value, dt.datetime):
        return ""
    moment = value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)
    secs = max(0, int((dt.datetime.now(dt.timezone.utc) - moment).total_seconds()))
    if secs < 60:
        return "hace un momento"
    if secs < 3600:
        return f"hace {secs // 60} min"
    if secs < 86400:
        return f"hace {secs // 3600} h"
    return f"hace {secs // 86400} d"


def notification_bell(
    *, notifications: list[dict] | None = None, unread: int = 0
) -> str:
    """Centro de notificaciones: campanita con panel desplegable (M97).

    Es un ``<details>``: funciona sin JS y bajo cualquier CSP, igual que el menu
    lateral. Solo se pinta con sesion (``notifications is not None``): a un
    visitante sin cuenta no le corresponde ningun aviso, y un panel vacio solo
    ocuparia sitio. El numero del globo sale de ``unread``, que cuenta hechos
    reales (seguidores, comentarios, reacciones), no un valor decorativo.
    """
    if notifications is None:
        return ""
    if notifications:
        rows = ""
        for n in notifications:
            actor = n.get("actor") or {}
            name = actor.get("display_name") or "Jugador"
            kind = str(n.get("kind") or "")
            cls = {
                "seguidor": "k-seguidor",
                "comentario": "k-comentario",
                "reaccion": "k-reaccion",
            }.get(kind, "")
            rows += (
                '<a class="bitem' + (" unread" if not n.get("seen", True) else "")
                + '" href="' + esc(n.get("href") or "/cuenta") + '">'
                f'<span class="bav {cls}" aria-hidden="true">'
                f"{esc((name or '?')[:1].upper())}</span>"
                f'<span class="btx"><b>{esc(name)}</b> {esc(n.get("text"))}'
                f'<span class="bmt">{esc(_ago(n.get("at")))}</span></span></a>'
            )
        foot = '<a class="bfoot" href="/notificaciones">Ver todas las notificaciones</a>'
    else:
        rows = (
            '<p class="bempty">No tienes avisos por ahora. Cuando alguien te '
            "siga, comente o reaccione a una publicacion tuya, aparecera aqui.</p>"
        )
        foot = ""
    dot = (
        f'<span class="bell-dot">{int(unread) if unread < 100 else "99+"}</span>'
        if unread
        else ""
    )
    count = (
        f'<span class="bhc">{int(unread)} sin ver</span>'
        if unread
        else '<span class="bhc">Al dia</span>'
    )
    return (
        '<details class="bellwrap" id="notif">'
        '<summary aria-label="Notificaciones" title="Notificaciones">'
        + icon("bell")
        + dot
        + "</summary>"
        '<div class="bellpanel" role="dialog" aria-label="Notificaciones">'
        f'<p class="bh"><span class="bht">Avisos</span>{count}</p>'
        + rows
        + foot
        + "</div></details>"
    )


def back_chip(href: str = "/", label: str = "Atras") -> str:
    """Chip de "volver" para las paginas secundarias, con una sola definicion.

    Antes cada familia de paginas lo pintaba (o no) por su cuenta: las vistas de
    ``views`` lo incluian y apuntaban a ``/galaxy``, mientras que las paginas de
    comunidad (``/soporte``, ``/u/<id>``) no tenian ninguna forma de volver. Con
    la raiz unificada, ``/galaxy`` ya no es una superficie aparte: el destino
    natural es ``/``. Tenerlo en un solo sitio evita que un cambio futuro deje a
    unas paginas con boton y a otras sin el.
    """
    return (
        f'<a class="hback" href="{esc(href)}" aria-label="{esc(label)}">'
        f'{icon("back")}<span>{esc(label)}</span></a>'
    )


def search_box(*, query: str = "") -> str:
    """Buscador de la barra superior.

    Es un ``<form>`` con metodo GET a ``/buscar``: se envia con Enter, sin
    JavaScript, y funciona bajo la CSP ``default-src 'none'``. El campo se
    rellena con la consulta actual en la pagina de resultados, para poder
    afinarla sin volver a escribirla.

    En pantallas estrechas el campo se oculta y queda la lupa como enlace a la
    misma pagina: el ancho de la barra es el recurso mas escaso y el buscador no
    puede desplazar al saldo ni al chip de sesion.
    """
    return (
        '<form class="hsearch" method="get" action="/buscar" role="search">'
        + _mnav_icon("search")
        + '<label class="sr" for="hq">Buscar en GRIID</label>'
        f'<input id="hq" name="q" type="search" value="{esc(query)}" '
        'placeholder="Buscar paginas, cuentas…" autocomplete="off" '
        'maxlength="80">'
        "<button type=\"submit\">Buscar</button>"
        "</form>"
        '<a class="hsearch-mini mset" href="/buscar" aria-label="Buscar" '
        'title="Buscar">'
        + _mnav_icon("search")
        + "</a>"
    )


def header(
    *,
    active: str,
    right: str = "",
    credits: int | None = None,
    live: str = "",
    user: dict | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
    search_query: str = "",
    search: bool = True,
) -> str:
    """La barra superior unica de toda la plataforma.

    La navegacion primaria vive **solo** en la barra inferior (``tabdock``).
    Antes la cabecera repetia los mismos cinco destinos y, en
    escritorio, las dos barras competian por el ancho hasta recortar la marca.
    Aqui quedan marca, buscador, estado, saldo, avisos, sesion y el acceso
    unico a Ajustes (``/cuenta/ajustes``).

    ``credits=None`` no pinta saldo: mostrar "0" a quien no ha entrado seria
    inventar un importe. Sin sesion la barra lleva la entrada al acceso.
    """
    return (
        '<header class="appbar"><div class="inner">'
        '<a class="mset" href="/cuenta/ajustes" aria-label="Ajustes" '
        'title="Ajustes">'
        + _mnav_icon("gear")
        + "</a>"
        + '<a class="bmark" href="/">' + EMBLEM
        + '<span class="bt"><span class="bname">GRIID</span>'
        '<span class="bsub">ONLINE</span></span></a>'
        + (search_box(query=search_query) if search else "")
        + live
        + (coin_html(credits, href="/cuenta") if credits is not None else "")
        + notification_bell(notifications=notifications, unread=unread)
        + (
            ""
            if user
            else '<a class="cta" href="/cuenta/entrar">'
            + icon("user")
            + "<span>Entrar</span></a>"
        )
        + session_chip(user)
        + right
        + "</div></header>"
    )


def session_chip(user: dict | None) -> str:
    """Chip de sesion: avatar y apodo de quien ha entrado, visible en toda la web.

    Sin sesion no se pinta nada: un hueco vacio o un "Invitado" decorativo
    dirian menos que la ausencia del chip. Es un enlace a ``/cuenta/perfil``,
    para que el nombre sea tambien la via de entrada al perfil.
    """
    if not user:
        return ""
    from .accounts import display_name_for
    from .db import User as _User
    from .profile_page import DEFAULT_AVATAR, avatar_svg, resolve_avatar

    if isinstance(user, _User):
        name = display_name_for(user)
        key = str(user.avatar or "") or DEFAULT_AVATAR
    else:
        data = dict(user)
        name = next(
            (
                " ".join(str(data.get(k) or "").split())
                for k in ("display_name", "first_name")
                if " ".join(str(data.get(k) or "").split())
            ),
            str(data.get("email", "")).split("@")[0],
        )
        key = str(data.get("avatar") or "") or DEFAULT_AVATAR
    label = resolve_avatar(key).label
    return (
        '<a class="uchip" href="/cuenta/perfil" '
        f'title="Sesion iniciada como {esc(name)}">'
        f'<span class="uava">{avatar_svg(key, size=26)}</span>'
        f'<span class="uname">{esc(name)}</span>'
        f'<span class="urole">{esc(label)}</span></a>'
    )


def coin_html(balance: int, *, href: str = "", label: str = "Creditos") -> str:
    """Capsula HUD de monedas con el saldo de creditos.

    El icono es la misma moneda holografica de la capsula de saldo, reducida a
    un nucleo con bisel y brillo (ver ``.coin .cicon`` en la hoja). Es un enlace
    cuando se pasa ``href``, para que la moneda sea la via de entrada al modal de
    creditos en lugar de un adorno inerte. El numero se escapa y se marca
    ``tabular-nums`` para que no "baile" al cambiar.
    """
    inner = (
        '<span class="cicon" aria-hidden="true">'
        f'<img src="{asset("coin-3d")}" width="26" height="26" alt="" '
        'decoding="async">'
        "</span>"
        f'<span class="cnum">{int(balance)}</span>'
        f'<span class="dim2 small">{esc(label)}</span>'
    )
    attrs = f' href="{esc(href)}"' if href else ""
    tag = "a" if href else "span"
    return f'<{tag} class="coin hud"{attrs}>{inner}</{tag}>'



def code_tabs(tabs: dict[str, str], *, tab_id: str = "api") -> str:
    """Pestañas de codigo con boton de copiar, sin dependencias.

    ``tabs`` mapea etiqueta -> codigo. La primera pestaña queda activa. El
    cambio de pestaña y el copiado los maneja el script que acompaña a este
    bloque (ver :func:`code_tabs_script`), autorizado por el nonce de la CSP.
    """
    if not tabs:
        return ""
    labels = list(tabs.keys())
    buttons = ""
    panes = ""
    for index, label in enumerate(labels):
        slug = f"{tab_id}-{index}"
        selected = "true" if index == 0 else "false"
        buttons += (
            f'<button type="button" role="tab" id="tab-{slug}" '
            f'aria-controls="pane-{slug}" aria-selected="{selected}">{esc(label)}</button>'
        )
        cls = "code on" if index == 0 else "code"
        panes += (
            f'<pre class="{cls}" id="pane-{slug}" role="tabpanel" '
            f'aria-labelledby="tab-{slug}"><code>{esc(tabs[label])}</code></pre>'
        )
    return (
        f'<div class="codetabs" role="tablist" data-tabs="{esc(tab_id)}">'
        + buttons
        + '<button type="button" class="copy" data-copy="'
        + esc(tab_id)
        + '">Copiar</button></div>'
        + f'<div class="codepanes">{panes}</div>'
    )


def code_tabs_script() -> str:
    """JS de las pestañas y el copiado. Se inyecta dentro de un ``<script>``.

    Sin estado en el servidor: alterna clases y usa ``navigator.clipboard`` con
    un respaldo silencioso. Si el portapapeles no esta disponible no se muestra
    un error tecnico, simplemente el texto sigue seleccionable a mano.
    """
    return (
        "(function(){"
        "document.querySelectorAll('.codetabs').forEach(function(bar){"
        "var id=bar.getAttribute('data-tabs');"
        "bar.querySelectorAll('[role=tab]').forEach(function(btn){"
        "btn.addEventListener('click',function(){"
        "bar.querySelectorAll('[role=tab]').forEach(function(b){"
        "b.setAttribute('aria-selected', b===btn ? 'true':'false');});"
        "var slug=btn.id.replace('tab-','');"
        "var panes=bar.parentNode.querySelectorAll('.codepanes pre');"
        "panes.forEach(function(p){p.classList.toggle('on', p.id==='pane-'+slug);});"
        "});});"
        "var cp=bar.querySelector('.copy');"
        "if(cp){cp.addEventListener('click',function(){"
        "var pane=bar.parentNode.querySelector('.codepanes pre.on code');"
        "if(!pane)return;"
        "var text=pane.textContent;"
        "if(navigator.clipboard&&navigator.clipboard.writeText){"
        "navigator.clipboard.writeText(text).then(function(){"
        "cp.textContent='Copiado';setTimeout(function(){cp.textContent='Copiar';},1600);"
        "},function(){});}"
        "else{try{var t=document.createElement('textarea');t.value=text;"
        "document.body.appendChild(t);t.select();document.execCommand('copy');"
        "document.body.removeChild(t);cp.textContent='Copiado';"
        "setTimeout(function(){cp.textContent='Copiar';},1600);}catch(e){}}"
        "});}"
        "});})();"
    )


def cooldown_timer(*, seconds: int, total: int, label: str = "Proximo envio") -> str:
    """Temporizador del cooldown con barra de progreso dorada.

    La barra avanza segun el tiempo restante. El texto se formatea como
    ``mm:ss`` y se actualiza en el cliente con ``data-until`` (epoch en
    segundos), de modo que un reloj desajustado del navegador no invente una
    cuenta atras: se usa el valor que calculo el servidor.
    """
    import time as _time

    remaining = max(0, int(seconds))
    total = max(1, int(total))
    pct = int(round((total - remaining) * 100 / total)) if remaining else 100
    until = int(_time.time()) + remaining
    mins, secs = divmod(remaining, 60)
    return (
        '<div class="timer" data-timer data-until="{}" data-total="{}">'.format(
            until, total
        )
        + f'<div class="trow"><span>{esc(label)}</span>'
        + f'<span class="tval" data-clock>{mins:02d}:{secs:02d}</span></div>'
        + f'<div class="bar"><i style="width:{pct}%"></i></div></div>'
    )


def cooldown_timer_script() -> str:
    """JS que anima los temporizadores de cooldown ya renderizados."""
    return (
        "(function(){"
        "var nodes=document.querySelectorAll('[data-timer]');"
        "if(!nodes.length)return;"
        "function pad(n){return (n<10?'0':'')+n;}"
        "function tick(){"
        "nodes.forEach(function(n){"
        "var until=parseInt(n.getAttribute('data-until'),10)||0;"
        "var total=parseInt(n.getAttribute('data-total'),10)||3600;"
        "var now=Math.floor(Date.now()/1000);"
        "var left=Math.max(0,until-now);"
        "var clock=n.querySelector('[data-clock]');"
        "if(clock){var m=Math.floor(left/60),s=left%60;"
        "clock.textContent=pad(m)+':'+pad(s);}"
        "var bar=n.querySelector('.bar i');"
        "if(bar){var pct=Math.round((total-left)*100/total);"
        "bar.style.width=Math.max(0,Math.min(100,pct))+'%';}"
        "});}"
        "tick();setInterval(tick,1000);})();"
    )


def confirm_script() -> str:
    """JS que pide confirmacion antes de enviar los formularios marcados.

    Sustituye a los ``onsubmit="return confirm(...)"`` en linea, que la CSP
    (``script-src 'nonce-...'``, sin ``unsafe-inline``) bloqueaba: el dialogo
    nunca aparecia y la accion destructiva se ejecutaba sin preguntar. Se
    engancha a ``[data-confirm]`` y solo cancela si el usuario dice que no; el
    texto viaja en el atributo, no en el codigo.
    """
    return (
        "(function(){"
        "document.querySelectorAll('form[data-confirm]').forEach(function(f){"
        "f.addEventListener('submit',function(e){"
        "if(!window.confirm(f.getAttribute('data-confirm'))){e.preventDefault();}"
        "});});})();"
    )


def developer_html() -> str:
    """Chip compacto del desarrollador para el pie.

    El unico perfil externo que el sitio enlaza es la cuenta declarada por el
    responsable del proyecto. El enlace sale con ``rel="noopener noreferrer"``
    y en pestana nueva, para no entregar la pestana actual a un tercero.
    """
    handle = esc(DEVELOPER["handle"])
    user = esc(DEVELOPER["tiktok_user"])
    return (
        '<a class="devtt" href="/tiktok" aria-label="Desarrollador" '
        f'title="TikTok oficial de {handle}">'
        '<span class="devk">Dev</span>'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true">'
        '<path d="M13.6 3.5v10.4a3.6 3.6 0 1 1-3.2-3.58"/>'
        '<path d="M13.6 3.5c.4 2.7 2.1 4.4 4.9 4.7"/></svg>'
        f'<span class="devt">@{user}</span></a>'
    )


def bottom_nav(*, active: str = "") -> str:
    """Barra inferior unica: cinco destinos reales, sin duplicar la cabecera.

    La consola y las paginas publicas comparten esta lista, este marcado y la
    clase ``tabdock``. El ancho lo adapta el armazon de cada pagina; la ruta
    activa la resuelve :func:`_tabdock_active_key`.
    """
    tabs = (
        ("inicio", "/", "home", "Inicio"),
        ("explorar", "/explorar", "search", "Explorar"),
        ("publicar", "/publicar", "plus", "Publicar"),
        ("monedas", "/monedas", "crown", "Monedas"),
        ("perfiles", "/perfiles", "user", "Perfil"),
    )
    items = []
    for key, href, ico, label in tabs:
        cur = ' aria-current="page"' if key == active else ""
        items.append(
            f'<a href="{esc(href)}"{cur}>{icon(ico)}<span>{esc(label)}</span></a>'
        )
    return (
        '<nav class="tabdock" aria-label="Navegacion inferior">'
        + "".join(items)
        + "</nav>"
    )


def _tabdock_active_key() -> str:
    """Que destino de la barra inferior corresponde a la ruta en curso.

    Devuelve ``""`` cuando la ruta no pertenece a ninguno de los cinco destinos:
    un perfil publico (``/u/<id>``), el buscador, el alta o las paginas legales
    no son "Inicio". Marcarlos como Inicio era una afirmacion falsa que ademas
    contradecia a la cabecera, que en ``/u/<id>`` si marcaba "Perfiles". Sin
    coincidencia no se resalta nada: es honesto y deja la barra como navegacion,
    no como un indicador que miente.
    """
    path = _ACTIVE_PATH.get() or "/"
    if path == "/":
        return "inicio"
    if path.startswith("/explorar") or path.startswith("/buscar"):
        return "explorar"
    if path.startswith("/publicar"):
        return "publicar"
    if path.startswith("/monedas") or path == "/cuenta":
        return "monedas"
    if path.startswith("/perfiles") or path.startswith("/u/"):
        return "perfiles"
    if path.startswith("/planes"):
        return "planes"
    if path.startswith("/comunidad"):
        return "comunidad"
    if path.startswith("/historial"):
        return "historial"
    # La consulta de UID es una herramienta, no una cuarta copia de Perfiles.
    if path.startswith("/consulta"):
        return "consulta"
    return ""


def tabdock() -> str:
    """Barra inferior comun a la consola y a todas las paginas publicas.

    Es la pieza que hace que la web se lea como una sola app: la misma barra
    fija (Inicio, Explorar, Publicar, Monedas, Perfil) acompania al visitante en
    todas las superficies. Cada destino es una ruta real y se marca con
    ``aria-current="page"`` el que corresponde a la ruta en curso; las rutas que
    no son uno de los cinco destinos no resaltan ninguno.
    """
    return bottom_nav(active=_tabdock_active_key())


def footer(*, tabdock_bar: bool = True, note: str | None = None) -> str:
    """Pie compacto: dos renglones como maximo en cualquier ancho.

    Antes eran tres bloques apilados (barra social, tarjeta alta del
    desarrollador y linea legal), lo que estiraba el final de todas las paginas.
    Ahora la marca, el chip del desarrollador y los accesos comparten el primer
    renglon, y la nota legal ocupa el segundo. En movil la barra de accesos baja
    sola a su propia linea sin crecer mas.

    ``tabdock_bar=False`` omite la barra cuando la pagina ya la ha montado en
    otro punto del documento. La barra es una sola: no hay una version de
    consola y otra publica que puedan convivir.

    ``note`` sustituye la nota legal por HTML ya escapado. Sirve para paginas
    cuyo estado real no es "envio simulado", como el envio publico con medidor.
    """
    note_html = note or (
        "Envio simulado mientras la puerta de despacho este cerrada. "
        "Free Fire LATAM y Brasil. "
        '<a href="/herramientas">Herramientas</a>'
    )
    footer_ad = (
        adsense.footer_unit_html(nonce=_CSP_NONCE.get())
        if adsense.allowed_path(_ACTIVE_PATH.get())
        else ""
    )
    return (
        '<footer class="foot"><div class="footin">'
        '<div class="footrow">'
        '<span class="footbrand">GRIID<b>.online</b></span>'
        + developer_html()
        + social_bar_html()
        + "</div>"
        f'<p class="footnote">{note_html}</p>'
        f'<p class="footcopy">{BRAND.copyright_line}</p>'
        + footer_ad
        + "</div></footer>"
        + (tabdock() if tabdock_bar else "")
    )
