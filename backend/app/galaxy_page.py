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

from . import chrome
from .html import esc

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
        chrome.head(
            "LIKES999 GALAXY — Consulta de perfil",
            body_attrs=f' data-source="{esc(mode)}"',
            description="Consulta el perfil de un jugador de Free Fire por su UID publico.",
        )
        # ---- header (canonical chrome; only the availability badge is local) ----
        + chrome.header(
            active="consulta", public=True, right=_availability(source_key, is_real_source)
        )
        # ---- body ----
        + '<div class="wrap">'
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
        # footer (canonical chrome)
        + chrome.footer()
        + f'<script nonce="{nonce_attr}">{_SCRIPT}</script>'
        "</body></html>"
    )


__all__ = ["public_profile_page"]
