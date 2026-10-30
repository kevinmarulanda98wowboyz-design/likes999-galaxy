"""LIKES 999 GALAXY — premium public profile page.

A single self-contained page: one inline stylesheet, one inline script. No
framework, no bundler, no external font, no remote script. That is a deliberate
constraint, not a limitation:

* the page loads in one round trip on a slow phone connection;
* the CSP can stay deny-by-default (``default-src 'none'``) with the script
  authorised by a per-response nonce, so nothing injected can execute;
* the only remote host allowed is the documented public icon CDN, and only for
  images we explicitly reference.

Honesty rules encoded in the markup and the script
--------------------------------------------------
* A region is shown as ``confirmada`` only when the backend resolved a single
  code. ``ambigua`` and ``desconocida`` are rendered as exactly that — the page
  never falls back to a plausible-looking default.
* When the active profile source returns sample data (``is_real_source`` is
  false), the page says so in a banner and labels the card as demonstration
  data. It is never presented as a real player's profile.
* Equipment items are tagged ``equipado``, ``catalogo`` or ``desconocido`` from
  the backend's own flags. A catalog icon is never shown as proof of ownership.
* Every value that is absent is rendered as "no disponible", never filled in.

All dynamic values are inserted with ``textContent``/``setAttribute`` — never
``innerHTML`` — so a hostile UID or item name cannot inject markup.
"""

from __future__ import annotations

from .html import build_meta, esc

# --------------------------------------------------------------------------- #
# Styles. Inline and small: no CDN, no external font, no build step.
# --------------------------------------------------------------------------- #
_STYLE = """
:root{
 --bg:#07080c;--bg2:#0a0c12;--panel:#101319;--panel2:#151924;--line:#232a38;
 --line2:#2d3547;--gold:#d9b45b;--gold2:#f0d38a;--gold3:#8a6a25;
 --txt:#eef1f6;--dim:#98a2b3;--dim2:#6b7486;
 --ok:#39d98a;--warn:#f0b429;--bad:#f2637e;--info:#6ea8fe;
 --r:16px;--r-sm:10px;--shadow:0 10px 30px rgba(0,0,0,.45);
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
 background:
  radial-gradient(1200px 600px at 80% -10%,rgba(217,180,91,.10),transparent 60%),
  radial-gradient(900px 500px at -10% 10%,rgba(110,168,254,.07),transparent 55%),
  linear-gradient(180deg,var(--bg),var(--bg2));
 background-attachment:fixed;color:var(--txt);min-height:100vh;
 font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
 -webkit-text-size-adjust:100%
}
a{color:var(--gold2);text-decoration:none}
a:hover{text-decoration:underline}
/* ---- Header ---- */
header.top{
 position:sticky;top:0;z-index:20;backdrop-filter:blur(10px);
 background:linear-gradient(180deg,rgba(9,11,16,.94),rgba(9,11,16,.78));
 border-bottom:1px solid var(--line)
}
.top .inner{max-width:1120px;margin:0 auto;padding:11px 16px;display:flex;
 align-items:center;gap:14px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:11px;min-width:0}
.emblem{width:40px;height:40px;flex:0 0 auto;filter:drop-shadow(0 0 7px rgba(217,180,91,.35))}
.brand .bt{display:flex;flex-direction:column;line-height:1.12;min-width:0}
.brand .nm{font-weight:800;letter-spacing:.6px;font-size:17px;white-space:nowrap}
.brand .nm i{color:var(--gold);font-style:normal}
.brand .nm u{color:var(--gold2);text-decoration:none}
.brand .sb{font-size:11px;color:var(--dim);letter-spacing:.9px;text-transform:uppercase}
nav.menu{display:flex;gap:4px;align-items:center;margin-left:auto;flex-wrap:wrap}
nav.menu a{padding:8px 11px;border-radius:9px;color:var(--dim);font-size:13px;
 font-weight:600;min-height:36px;display:inline-flex;align-items:center}
nav.menu a:hover{background:var(--panel2);color:var(--txt);text-decoration:none}
nav.menu a.on{color:var(--gold2);background:rgba(217,180,91,.10)}
nav.menu a.soon{color:var(--dim2);cursor:default}
.pill{display:inline-flex;align-items:center;gap:7px;font-size:11.5px;font-weight:700;
 padding:6px 11px;border-radius:999px;border:1px solid var(--line2);
 background:var(--panel);color:var(--dim)}
.dot{width:8px;height:8px;border-radius:50%;background:var(--warn);
 box-shadow:0 0 8px rgba(240,180,41,.6)}
.pill.ok .dot{background:var(--ok);box-shadow:0 0 8px rgba(57,217,138,.6)}
/* ---- Layout ---- */
.wrap{max-width:1120px;margin:0 auto;padding:20px 16px 60px}
.hero{position:relative;border:1px solid var(--line);border-radius:22px;overflow:hidden;
 background:linear-gradient(160deg,var(--panel),var(--bg2));padding:26px 22px;
 box-shadow:var(--shadow);margin-bottom:18px}
.hero::before{content:"";position:absolute;inset:0;pointer-events:none;
 background:
  radial-gradient(520px 200px at 15% 0%,rgba(217,180,91,.13),transparent 70%),
  radial-gradient(400px 180px at 100% 100%,rgba(110,168,254,.08),transparent 70%)}
.hero>*{position:relative}
.kicker{font-size:11px;letter-spacing:2.4px;text-transform:uppercase;color:var(--gold);
 font-weight:800;margin-bottom:8px}
h1.title{font-size:clamp(25px,6.2vw,40px);margin:0 0 8px;letter-spacing:.6px;
 font-weight:800;line-height:1.05}
h1.title em{font-style:normal;background:linear-gradient(90deg,var(--gold2),var(--gold));
 -webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--dim);margin:0 0 18px;max-width:56ch;font-size:14.5px}
/* ---- Search ---- */
.searchbar{display:flex;gap:10px;flex-wrap:wrap;align-items:stretch}
.field{position:relative;flex:1 1 260px;min-width:0}
.field .ic{position:absolute;left:14px;top:50%;transform:translateY(-50%);
 width:18px;height:18px;opacity:.6;pointer-events:none}
.field input{
 width:100%;padding:16px 14px 16px 44px;border-radius:13px;border:1px solid var(--line2);
 background:#0b0e14;color:var(--txt);font-size:17px;letter-spacing:1.2px;
 font-variant-numeric:tabular-nums;min-height:54px
}
.field input:focus{outline:none;border-color:var(--gold);box-shadow:0 0 0 3px rgba(217,180,91,.16)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:9px;
 border:1px solid transparent;border-radius:13px;font-weight:800;font-size:15px;
 padding:15px 22px;min-height:54px;cursor:pointer;color:#14110a;
 background:linear-gradient(180deg,var(--gold2),var(--gold));
 box-shadow:0 6px 18px rgba(217,180,91,.22);transition:transform .12s ease,box-shadow .12s ease;
 white-space:nowrap}
.btn:hover{transform:translateY(-1px);box-shadow:0 9px 24px rgba(217,180,91,.3)}
.btn:active{transform:translateY(0)}
.btn:disabled{opacity:.55;cursor:not-allowed;transform:none;box-shadow:none}
.btn.sec{background:transparent;color:var(--txt);border-color:var(--line2);box-shadow:none}
.btn.sec:hover{border-color:var(--gold);color:var(--gold2)}
.btn.sm{padding:9px 13px;min-height:38px;font-size:13px;border-radius:10px}
.autoreg{display:flex;align-items:center;gap:8px;color:var(--dim);font-size:12.5px;
 margin-top:12px;flex-wrap:wrap}
.autoreg .tag{border:1px solid var(--line2);background:var(--panel);border-radius:999px;
 padding:4px 10px;font-weight:600}
.hint{color:var(--dim2);font-size:12px;margin-top:9px}
/* ---- Panels ---- */
.panel{border:1px solid var(--line);border-radius:var(--r);background:var(--panel);
 padding:18px;margin-bottom:16px;box-shadow:var(--shadow)}
.panel.sq{border-radius:6px}                 /* slightly angular: technical blocks */
.panel h2{font-size:15px;margin:0 0 12px;letter-spacing:.4px}
.dim{color:var(--dim)}
.small{font-size:12.5px}
/* ---- Banners ---- */
.banner{border-left:3px solid var(--gold);background:rgba(217,180,91,.08);
 border-radius:var(--r-sm);padding:11px 14px;font-size:13px;margin-bottom:14px}
.banner.warn{border-left-color:var(--warn);background:rgba(240,180,41,.09)}
.banner.bad{border-left-color:var(--bad);background:rgba(242,99,126,.09)}
.banner.ok{border-left-color:var(--ok);background:rgba(57,217,138,.09)}
/* ---- Loading ---- */
.load{display:none;padding:26px 4px;text-align:center}
.load.on{display:block}
.spin{width:44px;height:44px;margin:0 auto 12px;border-radius:50%;
 border:3px solid var(--line2);border-top-color:var(--gold);animation:sp 1s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.skel{height:13px;border-radius:7px;background:linear-gradient(90deg,#161b26,#1e2534,#161b26);
 background-size:200% 100%;animation:sh 1.4s ease-in-out infinite;margin:9px auto;max-width:340px}
@keyframes sh{0%{background-position:200% 0}100%{background-position:-200% 0}}
/* ---- Player card ---- */
.pcard{border:1px solid var(--line2);border-radius:20px;overflow:hidden;
 background:linear-gradient(165deg,var(--panel2),var(--panel));box-shadow:var(--shadow)}
.pcard .cover{height:96px;background:
 linear-gradient(120deg,rgba(217,180,91,.22),transparent 60%),
 linear-gradient(300deg,rgba(110,168,254,.16),transparent 60%),#0d1017;
 border-bottom:1px solid var(--line)}
.pcard .body{padding:0 18px 18px;margin-top:-46px}
.prow{display:flex;gap:16px;align-items:flex-end;flex-wrap:wrap}
.avatar{width:92px;height:92px;border-radius:18px;border:2px solid var(--gold);
 background:#0b0e14;object-fit:cover;flex:0 0 auto;
 box-shadow:0 8px 22px rgba(0,0,0,.5)}
.avatar.ph{display:flex;align-items:center;justify-content:center;color:var(--dim2);
 font-size:11px;text-align:center;padding:6px}
.pid{min-width:0;flex:1 1 220px;padding-bottom:4px}
.pname{font-size:23px;font-weight:800;margin:0;line-height:1.15;word-break:break-word}
.uidrow{display:flex;align-items:center;gap:8px;margin-top:6px;flex-wrap:wrap}
.uid{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13.5px;color:var(--dim);
 letter-spacing:.6px;word-break:break-all}
.badges{display:flex;gap:7px;flex-wrap:wrap;margin-top:11px}
.badge{font-size:11px;font-weight:700;padding:4px 10px;border-radius:999px;
 border:1px solid var(--line2);background:#0b0e14;color:var(--dim)}
.badge.gold{border-color:var(--gold3);color:var(--gold2);background:rgba(217,180,91,.09)}
.badge.ok{border-color:#1d6b47;color:var(--ok);background:rgba(57,217,138,.09)}
.badge.warn{border-color:#6b5512;color:var(--warn);background:rgba(240,180,41,.09)}
.badge.bad{border-color:#6b2536;color:var(--bad);background:rgba(242,99,126,.09)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:11px;
 margin-top:18px}
.stat{border:1px solid var(--line);border-radius:13px;background:#0d1117;padding:12px 13px;
 min-width:0}
.stat .k{font-size:10.5px;letter-spacing:1px;text-transform:uppercase;color:var(--dim2)}
.stat .v{font-size:20px;font-weight:800;color:var(--gold2);margin-top:3px;
 font-variant-numeric:tabular-nums;word-break:break-word}
.stat .v.na{color:var(--dim2);font-size:13px;font-weight:600}
/* ---- Gallery ---- */
.galhead{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:4px}
.chips{display:flex;gap:7px;flex-wrap:wrap;margin:12px 0 4px}
.chip{font-size:12px;font-weight:600;padding:7px 12px;border-radius:999px;
 border:1px solid var(--line2);background:#0b0e14;color:var(--dim);cursor:pointer;
 min-height:34px;display:inline-flex;align-items:center}
.chip.on{border-color:var(--gold3);color:var(--gold2);background:rgba(217,180,91,.1)}
.grid{display:grid;gap:12px;margin-top:14px;
 grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}
.tile{border:1px solid var(--line);border-radius:15px;background:linear-gradient(180deg,#12161f,#0d1117);
 padding:11px;cursor:pointer;text-align:left;color:var(--txt);display:flex;flex-direction:column;
 gap:9px;transition:transform .12s ease,border-color .12s ease;font:inherit}
.tile:hover{transform:translateY(-2px);border-color:var(--gold3)}
.tile:active{transform:translateY(0)}
.tile .frame{position:relative;width:100%;aspect-ratio:1/1;border-radius:11px;
 background:radial-gradient(circle at 50% 40%,#1a2030,#0b0e14);border:1px solid var(--line);
 display:flex;align-items:center;justify-content:center;overflow:hidden}
.tile .frame img{width:100%;height:100%;object-fit:contain;display:block;
 opacity:0;transition:opacity .35s ease}
.tile .frame img.on{opacity:1}
.tile .frame .noimg{color:var(--dim2);font-size:10.5px;text-align:center;padding:8px;line-height:1.35}
.tile .tname{font-size:13px;font-weight:700;line-height:1.3;margin:0;
 display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;
 min-height:2.6em}
.tile .tmeta{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.tile .slot{font-size:10px;letter-spacing:.6px;text-transform:uppercase;color:var(--dim2);
 font-weight:700}
/* rarity accents, only when the catalog provides a rarity */
.r-PURPLE .frame{border-color:#7c5cff}.r-BLUE .frame{border-color:#4f7cff}
.r-GREEN .frame{border-color:#39d98a}.r-GOLD .frame{border-color:var(--gold)}
.r-RED .frame{border-color:#f2637e}.r-ORANGE .frame{border-color:#f0973a}
/* ---- Empty / error ---- */
.empty{text-align:center;padding:34px 14px;color:var(--dim)}
.empty svg{width:52px;height:52px;opacity:.5;margin-bottom:12px}
.empty h3{margin:0 0 6px;color:var(--txt);font-size:16px}
/* ---- Modal ---- */
.modal{position:fixed;inset:0;z-index:60;display:none;align-items:center;justify-content:center;
 padding:16px;background:rgba(4,5,8,.82);backdrop-filter:blur(4px)}
.modal.on{display:flex}
.modal .box{width:100%;max-width:460px;max-height:90vh;overflow:auto;border:1px solid var(--gold3);
 border-radius:20px;background:linear-gradient(180deg,#141823,#0d1017);box-shadow:var(--shadow);
 padding:18px}
.modal .big{width:100%;aspect-ratio:1/1;border-radius:15px;background:#0b0e14;
 border:1px solid var(--line);display:flex;align-items:center;justify-content:center;
 overflow:hidden;margin-bottom:14px}
.modal .big img{width:100%;height:100%;object-fit:contain}
.modal h3{margin:0 0 4px;font-size:18px}
.kv{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;font-size:13px;margin:12px 0 4px}
.kv .k{color:var(--dim2)}
.kv .v{color:var(--txt);word-break:break-word}
/* ---- Footer ---- */
footer.foot{border-top:1px solid var(--line);margin-top:10px;padding:22px 16px 40px;
 color:var(--dim2);font-size:12.5px}
footer.foot .inner{max-width:1120px;margin:0 auto;display:flex;gap:14px;
 justify-content:space-between;flex-wrap:wrap}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
@media(max-width:640px){
 .wrap{padding:14px 12px 50px}.hero{padding:20px 15px;border-radius:18px}
 .grid{grid-template-columns:repeat(2,1fr);gap:10px}
 .pcard .body{padding:0 14px 16px}
 .btn{width:100%}
}
@media(prefers-reduced-motion:reduce){
 *{animation-duration:.001ms!important;animation-iteration-count:1!important;
  transition-duration:.001ms!important}
}
"""

_EMBLEM = (
    '<svg class="emblem" viewBox="0 0 64 64" role="img" aria-label="LIKES999 GALAXY">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#f0d38a"/><stop offset="1" stop-color="#8a6a25"/>'
    "</linearGradient></defs>"
    '<path d="M32 3l25 14.5v29L32 61 7 46.5v-29z" fill="none" stroke="url(#g)" '
    'stroke-width="2.5"/>'
    '<path d="M32 14l4.6 10.4L47 26l-7.6 7.3 1.8 10.7L32 39.4 22.8 44l1.8-10.7L17 26l10.4-1.6z" '
    'fill="url(#g)"/>'
    '<circle cx="32" cy="32" r="2.6" fill="#0b0e14"/></svg>'
)

#: The one inline script. Authorised by the CSP nonce, not by 'unsafe-inline'.
_SCRIPT = r"""
(function(){
 "use strict";
 var $ = function(id){ return document.getElementById(id); };
 var form=$("uidform"), input=$("uid"), btn=$("go"), msg=$("msg"),
     load=$("load"), result=$("result"), hint=$("hint");
 var MODE = document.body.dataset.source;      /* sample | real */
 var last = null;
 var lastQuery = null;   /* {uid, region} of the most recent attempt, for retry */

 function esc(s){ return String(s==null?"":s); }
 function el(tag,cls,txt){
   var n=document.createElement(tag);
   if(cls) n.className=cls;
   if(txt!=null) n.textContent=txt;
   return n;
 }
 function clear(node){ while(node.firstChild) node.removeChild(node.firstChild); }

 /* --- region vocabulary: never upgrade an uncertain answer to "confirmed" --- */
 var REGION_LABEL={
   confirmada:["Region confirmada","badge ok"],
   declarada:["Region indicada","badge warn"],
   ambigua:["Region ambigua","badge warn"],
   desconocida:["Region desconocida","badge"]
 };
 function regionBadge(status,region){
   var spec=REGION_LABEL[status]||REGION_LABEL.desconocida;
   var b=el("span",spec[1]);
   if(status==="confirmada"&&region){ b.textContent=spec[0]+": "+region; }
   else { b.textContent=spec[0]; }
   return b;
 }

 function show(el,on){ if(el) el.classList.toggle("on",!!on); }
 function setMsg(text,kind){
   clear(msg);
   if(!text){ msg.style.display="none"; return; }
   msg.className="banner "+(kind||"");
   msg.textContent=text;
   msg.style.display="block";
 }
 /* Error states offer a one-tap retry instead of asking the user to retype the
    UID. It re-runs the last query with the same UID and region. */
 function setMsgRetry(text,kind){
   setMsg(text,kind);
   var b=el("button","btn sec sm","Reintentar");
   b.type="button";
   b.style.marginTop="10px";
   b.addEventListener("click",function(){ if(lastQuery) fetchProfile(lastQuery.uid,lastQuery.region); });
   msg.appendChild(b);
   msg.appendChild(el("span","dim small"," "));
 }
 /* Provenance line: where the data came from and when it was read, so nothing
    on the page implies a live feed. */
 function provenance(resp){
   var s=el("span","dim small");
   var when=resp.consulted_at? new Date(resp.consulted_at) : null;
   var whenTxt=(when&&!isNaN(when.getTime()))?
     when.toLocaleString() : "fecha no disponible";
   s.textContent="Fuente: "+(resp.data_origin||resp.source||"desconocida")+
     " · Consultado: "+whenTxt;
   return s;
 }
 function busy(on){
   show(load,on);
   btn.disabled=on;
   input.disabled=on;
   if(on){ clear(result); setMsg("",null); }
 }

 /* --- field helpers --- */
 function fieldValue(section,key){
   if(!section||!section[key]) return null;
   return section[key].value;
 }
 function num(v){ return (typeof v==="number")? v : null; }

 function statCard(label,value,unit){
   var s=el("div","stat");
   s.appendChild(el("div","k",label));
   var v=el("div","v"+(value==null?" na":""));
   v.textContent=(value==null?"no disponible":String(value)+(unit||""));
   s.appendChild(v);
   return s;
 }

 /* --- player card --- */
 function playerCard(p,resp){
   var card=el("div","pcard");
   card.appendChild(el("div","cover"));
   var body=el("div","body");
   var row=el("div","prow");

   var basic=(p&&p.basic)||{};
   var avatarId=fieldValue(p&&p.cosmetics,"avatar_id");
   var img=el("img","avatar");
   img.alt=""; img.loading="lazy"; img.decoding="async";
   var src=null;
   /* the avatar id is only an image when the catalog resolves it to a URL */
   var eq=(p&&p.equipped)||[];
   for(var i=0;i<eq.length;i++){
     if(eq[i].slot==="avatar"&&eq[i].image_url){ src=eq[i].image_url; break; }
   }
   if(src){
     img.src=src;
     img.addEventListener("error",function(){
       img.replaceWith(el("div","avatar ph","Sin imagen"));
     });
     row.appendChild(img);
   } else {
     row.appendChild(el("div","avatar ph","Sin imagen"));
   }

   var pid=el("div","pid");
   var nm=fieldValue(basic,"nickname");
   pid.appendChild(el("h2","pname",nm||"Jugador "+esc(resp.uid)));

   var uidrow=el("div","uidrow");
   uidrow.appendChild(el("span","uid","UID "+esc(resp.uid)));
   var copy=el("button","btn sec sm","Copiar");
   copy.type="button";
   copy.addEventListener("click",function(){
     var done=function(){ copy.textContent="Copiado"; setTimeout(function(){copy.textContent="Copiar";},1400); };
     if(navigator.clipboard&&navigator.clipboard.writeText){
       navigator.clipboard.writeText(esc(resp.uid)).then(done,function(){ copy.textContent="No se pudo"; });
     } else { copy.textContent="No disponible"; }
   });
   uidrow.appendChild(copy);
   pid.appendChild(uidrow);

   var badges=el("div","badges");
   badges.appendChild(regionBadge(resp.region_status,resp.region));
   if(MODE!=="real") badges.appendChild(el("span","badge warn","Datos de demostracion"));
   /* Prime is a raw service code, not a translated tier name: show it verbatim
      so nothing implies a meaning the service did not confirm. */
   var prime=fieldValue(basic,"prime_privilege");
   if(prime!=null) badges.appendChild(el("span","badge","Prime: "+esc(prime)));
   if(p&&p.sections){
     var total=Object.keys(p.sections).length;
     badges.appendChild(el("span","badge","Secciones: "+total));
   }
   pid.appendChild(badges);
   /* Why the region is what it is: the evidence trail, verbatim from the API. */
   if(resp.region_note){
     pid.appendChild(el("p","dim small",resp.region_note));
   }

   row.appendChild(pid);
   body.appendChild(row);

   /* stats: only real, observed values. Absent -> "no disponible". */
   var stats=el("div","stats");
   var ranks=(p&&p.ranks)||{};
   var credit=(p&&p.credit)||{};
   var lvl=fieldValue(basic,"level");
   stats.appendChild(statCard("Nivel", num(lvl)));
   stats.appendChild(statCard("Rango BR", fieldValue(ranks,"br_rank")));
   stats.appendChild(statCard("Puntos BR", fieldValue(ranks,"br_points")));
   stats.appendChild(statCard("Puntos CS", fieldValue(ranks,"cs_points")));
   stats.appendChild(statCard("Partidas", fieldValue(ranks,"matches")));
   stats.appendChild(statCard("Victorias", fieldValue(ranks,"wins")));
   stats.appendChild(statCard("Kills", fieldValue(ranks,"kills")));
   stats.appendChild(statCard("Likes", fieldValue(basic,"likes")));
   stats.appendChild(statCard("Credito", fieldValue(credit,"credit_score")));
   body.appendChild(stats);

   /* Rank visibility: the game returns whether each rank is shown. When a flag
      says "hidden" we say so, instead of presenting a rank the player conceals
      as if it were public. A flag we did not receive is not treated as hidden:
      we test for an explicit numeric 0, never for a missing value. */
   var hidden=[];
   var brShow=fieldValue(ranks,"show_br_rank");
   var csShow=fieldValue(ranks,"show_cs_rank");
   if(typeof brShow==="number"&&brShow===0) hidden.push("BR");
   if(typeof csShow==="number"&&csShow===0) hidden.push("CS");
   if(hidden.length){
     body.appendChild(el("p","dim small",
       "El jugador oculta su rango: "+hidden.join(", ")+"."));
   }

   card.appendChild(body);
   return card;
 }

 /* --- equipment gallery --- */
 var SLOT_LABEL={cabeza:"Cabeza",rostro:"Rostro",torso:"Torso",piernas:"Piernas",
   zapatos:"Calzado",accesorio:"Accesorios",mochila:"Mochilas",paracaidas:"Paracaidas",
   tabla:"Tablas",arma:"Skins de armas",mascota:"Mascotas",banner:"Banners",
   avatar:"Avatar",titulo:"Titulos",conjunto:"Conjuntos",otro:"Otros"};

 function slotLabel(s){ return SLOT_LABEL[s]||s||"Otros"; }

 function tile(item,kind){
   var t=el("button","tile"+(item.rarity?(" r-"+String(item.rarity).toUpperCase()):""));
   t.type="button";
   var frame=el("div","frame");
   var shown=false;
   if(item.image_url){
     var im=el("img");
     im.alt=""; im.loading="lazy"; im.decoding="async";
     im.addEventListener("load",function(){ im.classList.add("on"); });
     im.addEventListener("error",function(){
       im.remove();
       frame.appendChild(el("div","noimg","Imagen no disponible"));
     });
     im.src=item.image_url;
     frame.appendChild(im);
     shown=true;
   }
   if(!shown) frame.appendChild(el("div","noimg","Sin imagen en el catalogo"));
   t.appendChild(frame);

   t.appendChild(el("div","tname",item.name||("Objeto "+item.item_id)));
   var meta=el("div","tmeta");
   meta.appendChild(el("span","slot",slotLabel(item.slot)));
   var kb=el("span","badge"+(kind==="equipado"?" ok":""),
     kind==="equipado"?"Equipado":(kind==="catalogo"?"Catalogo":"Estado desconocido"));
   meta.appendChild(kb);
   t.appendChild(meta);

   t.addEventListener("click",function(){ openModal(item,kind); });
   return t;
 }

 function gallery(p,resp){
   var panel=el("div","panel");
   var head=el("div","galhead");
   head.appendChild(el("h2",null,"Equipamiento y objetos"));
   panel.appendChild(head);

   var eq=(p&&p.equipped)||[];
   if(!eq.length){
     var e=el("div","empty");
     e.appendChild(el("h3",null,"Sin equipamiento disponible"));
     e.appendChild(el("p","dim small",
       "La fuente activa no proporciona el equipamiento de este perfil. "+
       "No se muestran objetos inventados."));
     panel.appendChild(e);
     return panel;
   }

   panel.appendChild(el("p","dim small",
     "Los objetos marcados como \"Equipado\" los confirma la fuente. Los marcados "+
     "como \"Catalogo\" solo indican que el objeto existe en el catalogo, no que "+
     "el jugador lo tenga."));

   var chips=el("div","chips");
   var slots=[]; eq.forEach(function(it){ if(slots.indexOf(it.slot)<0) slots.push(it.slot); });
   slots.sort();
   var all=el("button","chip on","Todos ("+eq.length+")");
   all.type="button";
   chips.appendChild(all);
   var chipFor={};
   slots.forEach(function(s){
     var n=eq.filter(function(i){return i.slot===s;}).length;
     var c=el("button","chip",slotLabel(s)+" ("+n+")");
     c.type="button";
     chipFor[s]=c; chips.appendChild(c);
   });
   panel.appendChild(chips);

   var grid=el("div","grid");
   panel.appendChild(grid);

   function render(filter){
     clear(grid);
     eq.forEach(function(it){
       if(filter&&it.slot!==filter) return;
       /* Ownership is only ever claimed when the source returned real data:
          that is the only case where "equipped" is a verified statement. With
          sample data the item is at best catalog-known, and we say so. */
       var kind = (resp.is_real_data===true) ? "equipado"
                : (it.catalog_known? "catalogo":"desconocido");
       grid.appendChild(tile(it,kind));
     });
   }
   render(null);

   all.addEventListener("click",function(){
     Object.keys(chipFor).forEach(function(k){ chipFor[k].classList.remove("on"); });
     all.classList.add("on"); render(null);
   });
   slots.forEach(function(s){
     chipFor[s].addEventListener("click",function(){
       all.classList.remove("on");
       Object.keys(chipFor).forEach(function(k){ chipFor[k].classList.toggle("on",k===s); });
       render(s);
     });
   });
   return panel;
 }

 /* --- modal --- */
 var modal=$("modal"), mbody=$("modalbody");
 function openModal(item,kind){
   clear(mbody);
   var big=el("div","big");
   if(item.image_url){
     var im=el("img"); im.alt=""; im.decoding="async"; im.src=item.image_url;
     im.addEventListener("error",function(){ im.remove();
       big.appendChild(el("div","noimg","Imagen no disponible")); });
     big.appendChild(im);
   } else {
     big.appendChild(el("div","noimg","Sin imagen en el catalogo"));
   }
   mbody.appendChild(big);
   mbody.appendChild(el("h3",null,item.name||("Objeto "+item.item_id)));
   mbody.appendChild(el("p","dim small",slotLabel(item.slot)+
     (item.rarity?(" · Rareza: "+item.rarity):"")));
   var kv=el("div","kv");
   function kvRow(k,v){ kv.appendChild(el("div","k",k)); kv.appendChild(el("div","v",v)); }
   kvRow("Identificador", item.item_id);
   kvRow("Categoria", item.category||"no disponible");
   kvRow("Ranura", slotLabel(item.slot));
   kvRow("Estado", kind==="equipado"?"Confirmado como equipado":
     (kind==="catalogo"?"Presente en el catalogo (no confirma propiedad)":
      "Estado de equipamiento desconocido"));
   mbody.appendChild(kv);
   var close=el("button","btn sec","Cerrar");
   close.type="button";
   close.style.marginTop="14px";
   close.addEventListener("click",function(){ modal.classList.remove("on"); });
   mbody.appendChild(close);
   modal.classList.add("on");
 }
 modal.addEventListener("click",function(ev){ if(ev.target===modal) modal.classList.remove("on"); });
 document.addEventListener("keydown",function(ev){ if(ev.key==="Escape") modal.classList.remove("on"); });

 /* --- render one response --- */
 function renderResponse(resp){
   clear(result);
   var status=resp.status||"";

   if(status==="error"||status==="uid_invalido"){
     setMsg(resp.detail||"No se pudo completar la consulta.","bad"); return;
   }
   if(resp.region_status==="ambigua"){
     var b=el("div","banner warn");
     b.appendChild(el("strong",null,"Region ambigua. "));
     b.appendChild(document.createTextNode(
       (resp.detail||"El cluster agrupa varias regiones.")+
       (resp.candidate_regions&&resp.candidate_regions.length?
        (" Posibles: "+resp.candidate_regions.join(", ")+"."):"")));
     result.appendChild(b);
     if(!resp.profile) return;
     /* The source can still answer without a region: show what it has, clearly
        labelled ambiguous, rather than hiding a usable result. */
   }
   /* The region asked for and the region the service reported disagree. Show
      both; never pick one silently. */
   if(resp.region_mismatch){
     var m=el("div","banner warn");
     m.appendChild(el("strong",null,"Region no coincidente. "));
     m.appendChild(document.createTextNode(
       "Solicitaste "+(resp.requested_region||"sin region")+" y el servicio "+
       "respondio "+(resp.region||"sin region")+". Se muestran ambos datos."));
     result.appendChild(m);
   }
   if(status==="no_encontrado"){
     var n=el("div","empty");
     n.appendChild(el("h3",null,"Perfil no encontrado"));
     n.appendChild(el("p","dim small", resp.detail||"El UID no existe en ninguna fuente consultable."));
     result.appendChild(n); return;
   }
   if(status==="no_consultado"){
     setMsgRetry(resp.detail||"La consulta no se pudo realizar.","warn"); return;
   }
   if(!resp.profile){
     /* The source answered but carried no profile: "insufficient data", not an
        error and not a fake card. */
     var u=el("div","empty");
     u.appendChild(el("h3",null,"Datos insuficientes"));
     u.appendChild(el("p","dim small", resp.detail||
       "La fuente respondio pero no devolvio un perfil para este UID."));
     u.appendChild(provenance(resp));
     result.appendChild(u); return;
   }

   if(MODE!=="real"){
     var w=el("div","banner warn");
     w.appendChild(el("strong",null,"Datos de demostracion. "));
     w.appendChild(document.createTextNode(
       "La fuente activa ("+resp.source+") devuelve datos de ejemplo, no el perfil real "+
       "de este UID. El equipamiento mostrado sirve para comprobar la presentacion."));
     result.appendChild(w);
   }
   if(resp.region_status==="desconocida"){
     setMsg("No se pudo determinar la region a partir del UID. Se muestran los datos "+
       "que la fuente puede dar sin fijar region.","");
   }
   result.appendChild(playerCard(resp.profile,resp));
   result.appendChild(gallery(resp.profile,resp));
   result.appendChild(provenance(resp));
 }

 function fetchProfile(uid,region){
   lastQuery={uid:uid,region:region||""};
   busy(true);
   var body={uid:uid};
   if(region) body.region=region;
   fetch("/api/public/profile",{
     method:"POST",
     headers:{"Content-Type":"application/json","Accept":"application/json"},
     body:JSON.stringify(body)
   }).then(function(r){
     return r.json().then(function(j){ return {ok:r.ok,status:r.status,json:j}; })
       .catch(function(){ return {ok:r.ok,status:r.status,json:{}}; });
   }).then(function(res){
     busy(false);
     if(!res.ok){
       var d=res.json&&res.json.detail;
       if(res.status===429) setMsgRetry(typeof d==="string"?d:
         "Demasiadas consultas. Espera un momento e intentalo de nuevo.","warn");
       else setMsgRetry(typeof d==="string"?d:"El servicio no esta disponible ahora mismo.","bad");
       return;
     }
     last=res.json;
     renderResponse(res.json);
   }).catch(function(){
     busy(false);
     setMsgRetry("No se pudo conectar con el servicio. Comprueba tu conexion e intentalo de nuevo.","bad");
   });
 }

 form.addEventListener("submit",function(ev){
   ev.preventDefault();
   var uid=input.value.trim();
   if(!/^[0-9]{4,20}$/.test(uid)){
     setMsg("Introduce un UID numerico valido (solo digitos).","bad");
     input.focus(); return;
   }
   fetchProfile(uid,"");
 });

 /* optional manual region fallback, shown only when auto-detection fails */
 var regionSel=$("region");
 if(regionSel){
   regionSel.addEventListener("change",function(){
     if(!last) return;
     fetchProfile(last.uid, regionSel.value||"");
   });
 }
})();
"""


def _availability(source_key: str, is_real: bool) -> str:
    """Header pill. Never claims to be operational when it is not."""
    if is_real:
        return (
            '<span class="pill ok"><span class="dot"></span>Perfiles: fuente real</span>'
        )
    return (
        '<span class="pill"><span class="dot"></span>Perfiles: datos de demostracion</span>'
    )


def public_profile_page(
    *,
    nonce: str,
    allowed_regions: list[str],
    source_key: str,
    is_real_source: bool,
) -> str:
    """Render the public profile page.

    ``nonce`` authorises the single inline script under a strict CSP. The
    ``source_key``/``is_real_source`` pair drives the honesty banner: when the
    active source returns sample data, the page says so up front.
    """
    nonce_attr = esc(nonce)
    region_opts = "".join(
        f'<option value="{esc(r)}">{esc(r)}</option>' for r in allowed_regions
    )
    mode = "real" if is_real_source else "sample"

    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<meta name="color-scheme" content="dark">'
        '<meta name="theme-color" content="#07080c">'
        + build_meta()
        + "<title>LIKES999 GALAXY — Consulta de perfil</title>"
        f"<style>{_STYLE}</style></head>"
        f'<body data-source="{esc(mode)}">'
        # ---- header ----
        '<header class="top"><div class="inner">'
        '<div class="brand">'
        + _EMBLEM
        + '<div class="bt"><span class="nm">LIKES <i>999</i> <u>GALAXY</u></span>'
        '<span class="sb">Perfil Intelligence</span></div></div>'
        '<nav class="menu" aria-label="Navegacion principal">'
        '<a class="on" href="/consulta">Consulta</a>'
        '<a class="soon" aria-disabled="true" title="En preparacion">Objetos</a>'
        '<a class="soon" aria-disabled="true" title="En preparacion">Like Boost</a>'
        '<a href="/privacidad">Privacidad</a>'
        "</nav>"
        + _availability(source_key, is_real_source)
        + "</div></header>"
        # ---- body ----
        '<div class="wrap">'
        # hero / search
        '<section class="hero">'
        '<div class="kicker">Perfil Intelligence</div>'
        '<h1 class="title">DESCUBRE <em>EL PERFIL</em></h1>'
        '<p class="sub">Explora la informacion y el equipamiento disponible de un '
        "jugador a partir de su UID publico. Sin registro y sin contrasena.</p>"
        '<form id="uidform" class="searchbar" autocomplete="off">'
        '<label class="sr" for="uid">UID del jugador</label>'
        '<div class="field">'
        '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="#98a2b3" stroke-width="2" '
        'aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.2-3.2"/></svg>'
        '<input id="uid" name="uid" type="text" inputmode="numeric" pattern="[0-9]*" '
        'maxlength="20" placeholder="Introduce el ID del jugador" aria-label="UID del jugador">'
        "</div>"
        '<button id="go" class="btn" type="submit">'
        '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#14110a" '
        'stroke-width="2.4" aria-hidden="true"><circle cx="11" cy="11" r="7"/>'
        '<path d="M20 20l-3.2-3.2"/></svg>Consultar perfil</button>'
        "</form>"
        '<div class="autoreg"><span class="tag">Region automatica</span>'
        "<span>La region se detecta a partir del UID cuando hay evidencia. Nunca se "
        "inventa.</span></div>"
        '<p id="hint" class="hint">Solo digitos. Ejemplo de demostracion: '
        "<strong>100000001</strong>.</p>"
        # optional manual fallback, collapsed by default
        '<details class="small" style="margin-top:12px">'
        "<summary class=\"dim\" style=\"cursor:pointer\">La region no se detecta: "
        "indicarla manualmente (opcional)</summary>"
        '<label class="dim small" for="region" style="display:block;margin:10px 0 4px">'
        "Region (no verificada)</label>"
        '<select id="region" style="width:100%;padding:12px;border-radius:10px;'
        'border:1px solid var(--line2);background:#0b0e14;color:var(--txt)">'
        '<option value="">Sin region</option>' + region_opts + "</select>"
        "</details>"
        "</section>"
        # status message
        '<div id="msg" class="banner" style="display:none" role="status" aria-live="polite"></div>'
        # loading
        '<div id="load" class="load" aria-hidden="true">'
        '<div class="spin"></div><div class="dim small">Consultando el perfil...</div>'
        '<div class="skel"></div><div class="skel" style="max-width:260px"></div></div>'
        # results
        '<div id="result"></div>'
        # future module, explicitly not operational
        '<section class="panel sq" id="likeboost">'
        '<div class="galhead"><h2>Like Boost</h2>'
        '<span class="badge warn">No operativo</span></div>'
        '<p class="dim small">Modulo independiente de la consulta de perfiles, ya '
        "separado por adaptador. El envio real de likes esta desactivado en esta "
        "version: no se realiza ninguna accion sobre ninguna cuenta y no hay boton "
        "de envio.</p>"
        '<p class="dim small"><strong>Para activarlo hace falta un proveedor '
        "autorizado.</strong> Requisitos pendientes:</p>"
        '<ul class="dim small">'
        "<li>Documentacion publica del proveedor (endpoint, campos y formato de "
        "respuesta).</li>"
        "<li>Autorizacion explicita, registrada en "
        "<code>authorization_reference</code> del adaptador.</li>"
        "<li>Regiones admitidas por el proveedor y codigos reales que acepta.</li>"
        "<li>Limites, cuotas y estados de respuesta confirmados.</li>"
        "<li>Forma de <em>verificar</em> el contador antes/despues.</li>"
        "</ul>"
        '<p class="dim small">Mientras falte cualquiera de estos puntos, el sistema '
        "no envia likes y no declara ninguna entrega como confirmada. Cualquier "
        "resultado sin contador verificado se marca como no confirmado.</p>"
        "</section>"
        # honest note about what is available
        '<section class="panel sq">'
        '<div class="galhead"><h2>Fuente de datos</h2></div>'
        f'<p class="dim small">Fuente de perfiles activa: <strong>{esc(source_key)}</strong>. '
        + (
            "Devuelve datos de ejemplo, no perfiles reales. La region y el equipamiento "
            "reales requeririan una fuente autorizada que hoy no esta configurada."
            if not is_real_source
            else "Fuente real configurada."
        )
        + "</p></section>"
        "</div>"
        # modal
        '<div class="modal" id="modal" role="dialog" aria-modal="true" '
        'aria-label="Detalle del objeto"><div class="box" id="modalbody"></div></div>'
        # footer
        '<footer class="foot"><div class="inner">'
        "<span>LIKES999 GALAXY — consulta de perfiles por UID.</span>"
        '<span><a href="/portal">Portal</a> · <a href="/privacidad">Privacidad</a></span>'
        "</div></footer>"
        f'<script nonce="{nonce_attr}">{_SCRIPT}</script>'
        "</body></html>"
    )


__all__ = ["public_profile_page"]
