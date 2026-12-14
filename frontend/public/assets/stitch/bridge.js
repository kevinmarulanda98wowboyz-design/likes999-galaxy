(function () {
  "use strict";

  var page = document.body.getAttribute("data-stitch-page") || "";
  var demoName = "Kevin999";
  var user = null;
  var currentProfileId = null;
  var parentPort = null;
  var pendingMessages = [];

  var routes = {
    inicio: "/v2",
    comunidad: "/v2/comunidad",
    explorar: "/v2/explorar",
    perfiles: "/v2/perfiles",
    perfil: "/v2/cuenta",
    "perfil-propio": "/v2/cuenta",
    vip: "/v2/planes/vip",
    notificaciones: "/v2/notificaciones",
    mensajes: "/v2/chat",
    "crear-publicacion": "/v2/crear",
    grupos: "/v2/grupos",
    clanes: "/v2/clanes",
    crear: "/v2/crear",
    "crear-grupo": "/v2/grupos/crear",
    "crear-clan": "/v2/clanes/crear",
    cuenta: "/v2/cuenta",
    ajustes: "/v2/ajustes",
    "ajustes-privacidad": "/v2/ajustes",
    "ajustes-notificaciones": "/v2/ajustes",
    "ajustes-apariencia": "/v2/ajustes",
    "ajustes-seguridad": "/v2/ajustes",
    soporte: "/v2/soporte",
    recompensas: "/v2/recompensas",
    planes: "/v2/planes/vip",
    misiones: "/v2/misiones",
    torneos: "/v2/torneos",
    herramientas: "/v2/herramientas",
    servicios: "/v2/servicios",
    directorio: "/v2/directorio",
    admin: "/v2/admin",
    billetera: "/v2/billetera",
    historial: "/v2/historial",
    "10.-cuenta---griid-2.0": "/v2/cuenta",
    "centro-de-notificaciones---griid-2.0": "/v2/notificaciones",
    "api-reseller": "/v2/api-reventa",
    apps: "/v2/admin/apps",
    "auditoria-y-logs": "/v2/admin",
    "billetera-gamer-y-retiros": "/v2/wallet",
    "catalogo-de-aplicaciones": "/v2/admin/apps",
    "clanes-y-grupos": "/v2/grupos",
    "configuracion-global": "/v2/admin",
    "contenido-oficial": "/v2/novedades",
    dashboard: "/v2/admin/dashboard",
    "dashboard-general": "/v2/admin/dashboard",
    "herramientas-ff": "/v2/herramientas",
    "metricas-en-vivo": "/v2/admin/dashboard",
    moderacion: "/v2/admin/moderacion",
    "moderacion-y-reportes": "/v2/admin/moderacion",
    "planes-vip": "/v2/planes/vip",
    "recompensas-y-misiones": "/v2/recompensas",
    "roles-y-permisos": "/v2/admin",
    "soporte-y-tickets": "/v2/soporte/arbitraje",
    "torneos-y-scrims": "/v2/torneos",
    usuarios: "/v2/admin/usuarios",
    "usuarios-y-uids": "/v2/admin/usuarios",
    "perfil-potenciador": "/v2/perfil/potenciador",
    novedades: "/v2/novedades",
    "notificaciones-centro": "/v2/notificaciones",
    "recompensas-catalogo": "/v2/recompensas/catalogo",
    "planes-vip": "/v2/planes/vip",
    "checkout-elite": "/v2/planes/elite/checkout",
    "pago-vip": "/v2/planes/elite/confirmacion",
    "crear-contenido": "/v2/crear",
    "publicacion-exitosa": "/v2/comunidad",
    "explorar-buscar": "/v2/explorar/buscar",
    "explorar-publicaciones": "/v2/explorar/publicaciones",
    "explorar-videos": "/v2/explorar/videos",
    "explorar-comentarios": "/v2/explorar/videos",
    "verificador-uid": "/v2/herramientas/uid",
    "generador-nicks": "/v2/herramientas/nick",
    "torneo-detalle": "/v2/torneos/copa-booyah",
    "inscripcion-escuadra": "/v2/torneos/copa-booyah/inscripcion",
    "lobby-torneo": "/v2/torneos/copa-booyah/lobby",
    "directorio-ranking": "/v2/directorio/ranking",
    "editar-perfil": "/v2/cuenta/editar",
    "detalle-referido": "/v2/perfil/referidos",
    "perfil-referidos": "/v2/perfil/referidos",
    "perfil-conexiones": "/v2/u/1/conexiones",
    "perfil-trofeos": "/v2/u/1/trofeos",
    "retiro-fondos": "/v2/wallet/retiro",
    seguridad: "/v2/seguridad",
    "servicios-marketplace": "/v2/servicios/marketplace",
    "soporte-arbitraje": "/v2/soporte/arbitraje",
    "admin-dashboard": "/v2/admin/dashboard",
    "admin-apps": "/v2/admin/apps",
    "admin-usuarios": "/v2/admin/usuarios",
    "admin-moderacion": "/v2/admin/moderacion",
    "panel-lider": "/v2/clanes/1/panel",
    "api-reventa": "/v2/api-reventa",
    entrar: "/v2/entrar",
    registro: "/v2/entrar?mode=register",
  };

  function parentTargetOrigin() {
    try {
      var origin = window.parent.location.origin;
      if (origin && origin !== "null") return origin;
    } catch (error) {}
    return null;
  }

  function flushPending() {
    while (parentPort && pendingMessages.length) {
      parentPort.postMessage(pendingMessages.shift());
    }
  }

  function send(type, detail) {
    var message = { type: type, page: page };
    if (detail) {
      Object.keys(detail).forEach(function (key) {
        message[key] = detail[key];
      });
    }
    if (!parentPort) {
      pendingMessages.push(message);
      return;
    }
    try {
      parentPort.postMessage(message);
    } catch (error) {
      parentPort = null;
      pendingMessages.push(message);
    }
  }

  function go(path) {
    if (path) send("stitch:navigate", { path: path });
  }

  var BACK_ICONS = ["chevron_left", "arrow_back", "arrow_back_ios", "arrow_back_ios_new"];

  function isBackControl(el) {
    if (!el || el.hasAttribute("data-no-back")) return false;
    if (el.hasAttribute("data-back")) return true;
    var icon = el.querySelector(".material-symbols-outlined");
    return !!icon && BACK_ICONS.indexOf(icon.textContent.trim()) !== -1;
  }

  function normalizeBackControls() {
    document.querySelectorAll("button, a").forEach(function (el) {
      if (!isBackControl(el) || el.hasAttribute("data-no-normalize")) return;
      el.setAttribute("data-back", "1");
      el.setAttribute("aria-label", el.getAttribute("aria-label") || "Volver");
      ["w-8", "h-8", "w-9", "h-9", "rounded-lg", "rounded-xl", "bg-surface-container-low", "bg-surface-container-high", "-ml-1", "-ml-2", "py-1", "gap-1", "gap-space-xs"].forEach(function (cls) {
        el.classList.remove(cls);
      });
      ["w-10", "h-10", "rounded-full", "bg-surface-container", "text-on-surface", "flex", "items-center", "justify-center", "shrink-0"].forEach(function (cls) {
        el.classList.add(cls);
      });
      if (el.tagName === "BUTTON") el.setAttribute("type", "button");
      var icon = el.querySelector(".material-symbols-outlined");
      if (icon) {
        ["text-[19px]", "text-[22px]", "text-[24px]", "text-primary", "text-on-surface-variant"].forEach(function (cls) {
          icon.classList.remove(cls);
        });
        icon.classList.add("text-[20px]");
      }
    });
  }

  function setAvatar() {
    if (!user || !user.avatarUrl) return;
    document.querySelectorAll('img[alt="Perfil"], img[alt="Profile"]').forEach(function (img) {
      img.src = user.avatarUrl;
      img.removeAttribute("srcset");
    });
  }

  function replaceDemoText(root, replacement) {
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (node) {
        var tag = node.parentElement && node.parentElement.tagName;
        if (tag === "SCRIPT" || tag === "STYLE") return NodeFilter.FILTER_REJECT;
        return node.nodeValue && node.nodeValue.indexOf(demoName) !== -1
          ? NodeFilter.FILTER_ACCEPT
          : NodeFilter.FILTER_REJECT;
      },
    });
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(function (node) {
      node.nodeValue = node.nodeValue.replace(new RegExp(demoName, "g"), replacement);
    });
  }

  function removeGuestBanner() {
    var banner = document.getElementById("stitch-guest-banner");
    if (banner) banner.remove();
  }

  function ensureGuestBanner() {
    if (document.getElementById("stitch-guest-banner")) return;
    var main = document.querySelector("main");
    if (!main) return;
    var banner = document.createElement("section");
    banner.id = "stitch-guest-banner";
    banner.className = "px-margin pt-3";
    banner.innerHTML =
      '<div class="rounded-xl bg-surface-container border border-primary/25 p-3 flex flex-col sm:flex-row sm:items-center gap-3 shadow-md">' +
      '<div class="flex-1 min-w-0"><p class="font-label-md text-label-md font-bold text-on-surface">Estás explorando como invitado</p>' +
      '<p class="font-body-sm text-body-sm text-on-surface-variant">Entra o crea tu cuenta para publicar, comentar, dar likes y usar el chat.</p></div>' +
      '<div class="flex gap-2 shrink-0"><a href="/v2/entrar" class="px-3 py-2 rounded-lg bg-primary text-on-primary font-label-sm text-label-sm font-bold">Iniciar sesión</a>' +
      '<a href="/v2/entrar?mode=register" class="px-3 py-2 rounded-lg bg-surface-container-high text-on-surface font-label-sm text-label-sm font-bold">Crear cuenta</a></div></div>';
    main.insertBefore(banner, main.firstChild);
  }

  function applyUser(next) {
    user = next || null;
    if (user) {
      document.querySelectorAll('[data-path="notificaciones"], [data-path="mensajes"]').forEach(function (node) { node.style.display = ""; });
      var profileLink = document.querySelector('[data-path="entrar"], [data-path="perfil-propio"]');
      if (profileLink) {
        profileLink.setAttribute("data-path", "perfil-propio");
        profileLink.className = "w-11 h-11 flex items-center justify-center rounded-full hover:ring-2 hover:ring-primary transition-all p-0.5";
        profileLink.innerHTML = '<img alt="Profile" class="w-8 h-8 rounded-full object-cover ring-1 ring-primary-container/40" src="' + (user.avatarUrl || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg") + '"/>';
      }
      setAvatar();
      removeGuestBanner();
    } else {
      ensureGuestBanner();
      document.querySelectorAll('[data-path="notificaciones"], [data-path="mensajes"]').forEach(function (node) { node.style.display = "none"; });
      var profileLink = document.querySelector('[data-path="perfil-propio"], [data-path="entrar"]');
      if (profileLink) {
        profileLink.setAttribute("data-path", "entrar");
        profileLink.className = "px-3 h-9 rounded-lg bg-primary text-on-primary font-label-sm text-label-sm font-bold flex items-center";
        profileLink.innerHTML = "Entrar";
      }
      document.querySelectorAll("span").forEach(function (span) {
        if ((span.textContent || "").trim() === "Tu historia") {
          var storyButton = span.closest("button");
          if (storyButton) storyButton.style.display = "none";
        }
      });
    }
    replaceDemoText(document.body, user ? (user.displayName || demoName) : "Invitado");

    var id = user ? (user.gameUid || String(user.id || "")) : "";
    document.querySelectorAll("*").forEach(function (el) {
      if (el.children.length !== 0) return;
      var text = (el.textContent || "").trim();
      if (text === "ID: 12345678") el.textContent = user ? "ID: " + id : "ID: —";
      if (text === "12345678") el.textContent = user ? id : "—";
      if (text === "@kevin999") el.textContent = user ? "@" + (user.handle || "griid") : "@invitado";
    });
    document.querySelectorAll("[data-wallet-balance]").forEach(function (span) {
      span.textContent = user ? (Number(user.credits || 0)).toLocaleString("es-CO") + " GRIID" : "— GRIID";
    });
    document.querySelectorAll("span").forEach(function (span) {
      if (span.hasAttribute("data-wallet-balance")) return;
      if (!/^[\d,.]+ (GRIID|GRIID PTS|PTS)$/.test((span.textContent || "").trim())) return;
      span.textContent = user
        ? (Number(user.credits || 0)).toLocaleString("es-CO") + " GRIID"
        : "— GRIID";
    });
    document.querySelectorAll("[data-wallet-usd]").forEach(function (node) {
      node.textContent = "Créditos GRIID";
    });
  }

  function activateTab(button) {
    var group = button.parentElement;
    if (!group) return;
    group.querySelectorAll("button").forEach(function (other) {
      other.className = other.className
        .replace(/\bbg-primary-container\b/g, "bg-surface-container")
        .replace(/\btext-on-primary\b/g, "text-on-surface-variant")
        .replace(/\bshadow-\[0_0_14px_rgba\(245,158,11,0\.4\)\]\b/g, "")
        .replace(/\bwhitespace-nowrap\b/g, "");
    });
    button.className = button.className
      .replace(/\bbg-surface-container\b/g, "bg-primary-container")
      .replace(/\btext-on-surface-variant\b/g, "text-on-primary")
      .replace(/\bhover:text-on-surface\b/g, "")
      .replace(/\btransition-colors\b/g, "")
      .trim() + " shadow-[0_0_14px_rgba(245,158,11,0.4)]";
  }

  function toggleLogoutDialog(show) {
    var dialog = document.getElementById("logout-dialog");
    if (!dialog) return;
    dialog.classList.toggle("hidden", !show);
  }

  function markAllRead() {
    document.querySelectorAll("#notificationsList .bg-error").forEach(function (dot) {
      dot.style.transition = "all 0.3s ease";
      dot.style.transform = "scale(0)";
      setTimeout(function () { dot.remove(); }, 300);
    });
    var button = document.getElementById("markAllReadBtn");
    if (button) {
      button.innerHTML =
        '<span class="material-symbols-outlined text-[18px] text-primary">check</span>' +
        '<span class="font-label-sm text-label-sm uppercase tracking-wider text-primary hidden sm:inline">Listo</span>';
    }
    send("stitch:notifications-seen");
  }

  function filterList(input, selector) {
    var query = input.value.trim().toLowerCase();
    document.querySelectorAll(selector).forEach(function (item) {
      item.style.display = !query || (item.textContent || "").toLowerCase().indexOf(query) !== -1 ? "" : "none";
    });
  }

  function showToast(message) {
    var old = document.querySelector(".stitch-bridge-toast");
    if (old) old.remove();
    var toast = document.createElement("div");
    toast.className =
      "stitch-bridge-toast fixed top-20 left-1/2 -translate-x-1/2 px-4 py-2 rounded-lg bg-surface-container-highest text-primary font-headline-sm text-headline-sm shadow-xl z-[60] flex items-center gap-2";
    toast.innerHTML = '<span class="material-symbols-outlined text-[18px]">check_circle</span>' + message;
    document.body.appendChild(toast);
    setTimeout(function () { toast.remove(); }, 2500);
  }

  function formatCount(value) {
    var number = Number(value) || 0;
    if (number >= 1000000) return (number / 1000000).toFixed(1).replace(".0", "") + "M";
    if (number >= 1000) return (number / 1000).toFixed(1).replace(".0", "") + "K";
    return String(number);
  }

  function relativeTime(value) {
    if (!value) return "Ahora";
    var seconds = Math.max(0, (Date.now() - new Date(value).getTime()) / 1000);
    if (seconds < 60) return "Ahora";
    if (seconds < 3600) return "Hace " + Math.floor(seconds / 60) + " min";
    if (seconds < 86400) return "Hace " + Math.floor(seconds / 3600) + " h";
    return "Hace " + Math.floor(seconds / 86400) + " d";
  }

  function setLeafText(root, selector, value) {
    var el = root.querySelector(selector);
    if (el && value !== undefined && value !== null) el.textContent = value;
  }

  function appendVerified(el, verified) {
    if (!el) return;
    var previous = el.querySelector(".griid-verified-mark");
    if (previous) previous.remove();
    if (!verified) return;
    var mark = document.createElement("span");
    mark.className = "material-symbols-outlined griid-verified-mark";
    mark.textContent = "verified";
    mark.setAttribute("aria-label", "Cuenta verificada");
    mark.setAttribute("title", "Cuenta verificada");
    mark.style.cssText = "font-size:14px;line-height:1;color:#2d8cff;margin-left:3px;vertical-align:-2px;font-variation-settings:'FILL' 1;";
    el.appendChild(mark);
  }

  function iconButton(article, icon) {
    return Array.from(article.querySelectorAll("button")).find(function (button) {
      return button.querySelector(".material-symbols-outlined")?.textContent.trim() === icon;
    });
  }

  function setButtonCount(article, icon, value) {
    var button = iconButton(article, icon);
    if (!button) return;
    var glyph = button.querySelector(".material-symbols-outlined");
    button.textContent = "";
    if (glyph) button.appendChild(glyph);
    button.appendChild(document.createTextNode(formatCount(value)));
  }

  function applyPost(article, post) {
    if (!article || !post) return;
    article.setAttribute("data-post-id", String(post.id));
    var author = post.author || {};
    var avatar = article.querySelector("img[alt]");
    if (avatar && author.avatarUrl) avatar.src = author.avatarUrl;
    setLeafText(article, ".font-headline-sm, .font-label-lg", author.displayName || author.display_name || author.handle || "GRIID");
    var body = article.querySelector("p.font-body-md");
    if (body && post.body) body.textContent = post.body;
    var time = Array.from(article.querySelectorAll("span")).find(function (el) {
      return /^(Hace |Ahora$)/.test((el.textContent || "").trim());
    });
    if (time) time.textContent = relativeTime(post.created_at);
    Array.from(article.querySelectorAll("span")).forEach(function (el) {
      if (/^Rango /.test((el.textContent || "").trim())) el.remove();
    });
    var verified = Array.from(article.querySelectorAll(".material-symbols-outlined")).find(function (el) {
      return (el.textContent || "").trim() === "verified";
    });
    if (verified) verified.style.display = post.is_official ? "" : "none";
    setButtonCount(article, "favorite", post.likes);
    setButtonCount(article, "chat_bubble", post.comments_count);
    var media = article.querySelector("div.relative.w-full.h-56, div.relative.w-full.rounded-lg");
    if (media) {
      var source = post.media_url || post.clip_poster_url || "";
      if (!source) {
        media.remove();
      } else {
        var image = media.querySelector("img");
        if (image) image.src = source;
        Array.from(media.querySelectorAll("button")).forEach(function (node) {
          if ((node.textContent || "").indexOf("play_arrow") !== -1) node.remove();
        });
        Array.from(media.querySelectorAll("div")).forEach(function (node) {
          var text = (node.textContent || "").trim();
          if (/^\d+:\d+$/.test(text) || text === "play_arrow" || text.indexOf("videocam") === 0) node.remove();
        });
      }
    }
  }

  function renderFeed(items) {
    var container = document.querySelector("main article")?.parentElement;
    if (!container) return;
    var template = container.querySelector("article");
    if (!template) return;
    var feed = Array.isArray(items) ? items : [];
    container.innerHTML = "";
    if (!feed.length) {
      container.innerHTML = '<div class="rounded-xl bg-surface-container p-6 text-center text-on-surface-variant font-body-md text-body-md">Aún no hay publicaciones. La actividad oficial aparecerá aquí.</div>';
      return;
    }
    feed.forEach(function (post) {
      var card = template.cloneNode(true);
      applyPost(card, post);
      container.appendChild(card);
    });
  }

  var lastStories = [];

  function storyAvatar(story) {
    var author = story.author || {};
    return author.avatarUrl || author.avatar || "/v2/assets/stitch/avatar-1.png";
  }

  function storyName(story) {
    var author = story.author || {};
    var name = author.displayName || author.display_name || author.username || "GRIID";
    return name === "GRIID Oficial" ? "GRIID" : name;
  }

  function openStory(story) {
    if (!story) return;
    var old = document.getElementById("story-viewer");
    if (old) old.remove();
    var overlay = document.createElement("div");
    overlay.id = "story-viewer";
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.style.cssText = "position:fixed;inset:0;z-index:120;background:rgba(5,5,8,.96);display:flex;align-items:center;justify-content:center;padding:16px;";
    var media = story.media_url
      ? '<img alt="" src="' + escapeHtml(story.media_url) + '" style="width:100%;height:100%;object-fit:contain;border-radius:16px;background:#000"/>'
      : '<div style="width:100%;height:100%;border-radius:16px;background:linear-gradient(160deg,#3a2a08,#15151a);display:flex;align-items:center;justify-content:center;padding:24px;text-align:center;color:#ffd27a;font-size:20px;font-weight:700">' + escapeHtml(story.body || "") + "</div>";
    overlay.innerHTML = '<div style="width:min(430px,100%);height:min(760px,90dvh);display:flex;flex-direction:column;gap:10px">' +
      '<div style="display:flex;align-items:center;gap:10px;color:#fff"><img alt="" src="' + escapeHtml(storyAvatar(story)) + '" style="width:40px;height:40px;border-radius:9999px;object-fit:cover;border:2px solid #f59e0b"/>' +
      '<div style="min-width:0;flex:1"><p style="margin:0;font-weight:700;font-size:14px">' + escapeHtml(storyName(story)) + '</p><p style="margin:0;font-size:11px;color:#b9b3aa">' + escapeHtml(story.created_at ? new Date(story.created_at).toLocaleString("es-CO", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "") + '</p></div>' +
      '<button type="button" data-story-close="1" aria-label="Cerrar" style="width:36px;height:36px;border-radius:9999px;border:0;background:rgba(255,255,255,.12);color:#fff;font-size:20px;cursor:pointer">×</button></div>' +
      '<div style="flex:1;min-height:0;position:relative">' + media + '</div>' +
      '<p style="margin:0;color:#e5e2e1;font-size:13px;line-height:1.45">' + escapeHtml(story.body || "") + '</p></div>';
    overlay.addEventListener("click", function (event) {
      if (event.target === overlay || event.target.closest("[data-story-close]")) overlay.remove();
    });
    document.body.appendChild(overlay);
    story.viewed = true;
    send("stitch:story-view", { id: story.id });
    renderStories(lastStories);
  }

  function renderStories(stories) {
    var track = document.getElementById("stories-track");
    if (!track) return;
    lastStories = Array.isArray(stories) ? stories : [];
    var add = track.querySelector("[data-story-add]");
    track.innerHTML = "";
    if (add) track.appendChild(add);
    if (!lastStories.length) {
      var empty = document.createElement("div");
      empty.className = "flex flex-col justify-center shrink-0 w-56 h-16 rounded-xl border border-outline-variant/40 bg-surface-container px-3";
      empty.innerHTML = '<span class="font-label-sm text-label-sm text-primary font-bold">Sé el primero en publicar</span><span class="font-body-sm text-body-sm text-on-surface-variant line-clamp-1">Comparte una jugada real con la comunidad.</span>';
      track.appendChild(empty);
      return;
    }
    lastStories.forEach(function (story) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "flex flex-col items-center shrink-0 w-16 group focus:outline-none";
      button.setAttribute("data-story-id", String(story.id));
      var ring = story.viewed
        ? "bg-surface-container-highest shadow-md"
        : "bg-gradient-to-tr from-primary via-primary-container to-secondary shadow-[0_0_12px_rgba(245,158,11,0.45)]";
      button.innerHTML = '<div class="relative w-16 h-16 rounded-full p-[2.5px] ' + ring + ' active:scale-95 transition-transform">' +
        '<div class="w-full h-full rounded-full overflow-hidden bg-surface-container p-0.5"><img class="w-full h-full object-cover rounded-full" alt="" src="' + escapeHtml(storyAvatar(story)) + '"/></div>' +
        (story.viewed ? "" : '<span class="absolute -top-1 -right-1 flex h-4 w-4 items-center justify-center rounded-full bg-primary-container text-on-primary-container"><span class="material-symbols-outlined text-[10px]">local_fire_department</span></span>') +
        "</div>" +
        '<span class="font-label-sm text-label-sm text-on-surface group-hover:text-primary mt-1.5 truncate w-full text-center' + (story.viewed ? "" : " font-semibold") + '">' + escapeHtml(storyName(story)) + "</span>";
      track.appendChild(button);
    });
  }

  function applyProfile(data) {
    if (!data) return;
    var profile = data.profile || {};
    var stats = data.stats || {};
    currentProfileId = Number(profile.id || profile.user_id || data.user_id || 0) || currentProfileId;
    var name = profile.displayName || profile.display_name || profile.username || "Jugador";
    document.querySelectorAll("[data-profile-name], [data-profile-top-name]").forEach(function (node) { node.textContent = name; });
    document.querySelectorAll("[data-profile-handle]").forEach(function (node) { node.textContent = "@" + (profile.handle || "griid"); });
    document.querySelectorAll("[data-profile-bio]").forEach(function (node) { node.textContent = profile.bio || "Jugador de Free Fire en GRIID."; });
    document.querySelectorAll("[data-profile-avatar]").forEach(function (node) { if (profile.avatarUrl) node.src = profile.avatarUrl; });
    document.querySelectorAll("[data-profile-cover]").forEach(function (node) { if (profile.coverUrl) node.style.backgroundImage = "url('" + profile.coverUrl + "')"; });
    document.querySelectorAll("[data-profile-region]").forEach(function (node) { node.textContent = "Región: " + (profile.country || "LATAM"); });
    document.querySelectorAll("[data-profile-top-rank]").forEach(function (node) { node.textContent = profile.rank || "MIEMBRO GRIID"; });
    var clanWrap = document.querySelector("[data-profile-clan-wrap]");
    toggle(clanWrap, Boolean(profile.squad));
    document.querySelectorAll("[data-profile-clan]").forEach(function (node) { if (profile.squad) node.textContent = profile.squad; });
    function toggle(node, show) { if (node) node.style.display = show ? "" : "none"; }
    var kdWrap = document.querySelector("[data-profile-kd-wrap]");
    toggle(kdWrap, profile.kd != null && profile.kd !== "");
    document.querySelectorAll("[data-profile-kd]").forEach(function (node) { if (profile.kd != null) node.textContent = "K/D: " + profile.kd; });
    var rankWrap = document.querySelector("[data-profile-rank-wrap]");
    toggle(rankWrap, Boolean(profile.rank));
    document.querySelectorAll("[data-profile-rank]").forEach(function (node) { if (profile.rank) node.textContent = profile.rank; });
    var level = document.querySelector("[data-profile-level]");
    toggle(level, Boolean(profile.level));
    if (level && profile.level) level.textContent = "LVL " + profile.level;
    document.querySelectorAll("[data-profile-verified]").forEach(function (node) { toggle(node, Boolean(profile.is_verified)); });
    document.querySelectorAll("[data-profile-stat]").forEach(function (node) {
      var value = Number(stats[node.getAttribute("data-profile-stat")] || 0);
      node.textContent = value >= 1000 ? (value / 1000).toFixed(value >= 10000 ? 0 : 1).replace(".0", "") + "K" : String(value);
    });
    var follow = document.getElementById("follow-text");
    if (follow) follow.textContent = data.is_owner ? "Tu perfil" : data.is_following ? "Siguiendo" : "Seguir";
    var followButton = document.getElementById("btn-follow");
    if (followButton) followButton.disabled = Boolean(data.is_owner);
    var grid = document.getElementById("profile-posts-grid");
    if (!grid) return;
    var posts = Array.isArray(data.posts) ? data.posts : [];
    if (!posts.length) {
      grid.innerHTML = '<div class="col-span-3 rounded-xl bg-surface-container p-6 text-center text-on-surface-variant font-body-md text-body-md">' + (data.restricted ? "Este perfil es privado. Sigue a la cuenta para ver sus publicaciones." : "Todavía no hay publicaciones en este perfil.") + "</div>";
      return;
    }
    grid.innerHTML = posts.map(function (post) {
      var media = post.media_url || post.clip_poster_url || "";
      var tile = media
        ? '<img class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300" alt="" src="' + escapeHtml(media) + '"/>'
        : '<div class="w-full h-full flex items-center justify-center p-3 text-center text-on-surface-variant font-body-sm text-body-sm bg-surface-container-high">' + escapeHtml((post.body || "").slice(0, 90)) + "</div>";
      return '<a class="relative aspect-square rounded-lg overflow-hidden bg-surface-container-low group cursor-pointer shadow-sm" href="/v2/p/' + post.id + '">' + tile +
        '<div class="absolute inset-0 bg-gradient-to-t from-surface-container-lowest/80 via-transparent to-transparent"></div>' +
        '<div class="absolute bottom-1.5 left-1.5 flex items-center gap-1 text-on-surface font-label-sm text-label-sm drop-shadow-md"><span class="material-symbols-outlined text-[13px] text-error">favorite</span><span>' + Number(post.likes || 0) + "</span></div></a>";
    }).join("");
  }

  function applyAccount(data) {
    if (!data) return;
    var stats = data.stats || {};
    document.querySelectorAll("[data-account-stat]").forEach(function (node) {
      var key = node.getAttribute("data-account-stat");
      var value = Number(stats[key] || 0);
      node.textContent = value >= 1000 ? (value / 1000).toFixed(value >= 10000 ? 0 : 1).replace(".0", "") + "K" : String(value);
    });
  }

  function missionIcon(name) {
    var map = {
      home: "flag",
      heart: "favorite",
      play: "sports_esports",
      copy: "share",
      help: "flag",
      star: "military_tech",
      crown: "military_tech",
      users: "groups",
    };
    return map[name] || "flag";
  }

  function resetLabel(seconds) {
    var total = Math.max(0, Number(seconds || 0));
    var hours = Math.floor(total / 3600);
    var minutes = Math.floor((total % 3600) / 60);
    return hours ? "Reinicia en " + hours + "h " + minutes + "m" : "Reinicia en " + minutes + "m";
  }

  function applyMissions(data) {
    if (!data) return;
    var snapshot = data.snapshot || {};
    var order = snapshot.order || [];
    var list = document.getElementById("missions-list");
    if (!list) return;
    if (typeof data.balance === "number") applyWallet({ balance: data.balance });
    var html = "";
    order.forEach(function (key) {
      var category = (snapshot.categories || {})[key];
      if (!category || !category.items || !category.items.length) return;
      html += '<div class="flex items-center justify-between pt-space-xs"><span class="font-label-md text-label-md text-on-surface-variant uppercase">' + escapeHtml(category.label) + '</span>' +
        '<span class="font-label-sm text-label-sm text-tertiary">' + escapeHtml(resetLabel(category.reset_seconds)) + " · " + Number(category.done || 0) + "/" + Number(category.total || 0) + "</span></div>";
      html += '<div class="flex flex-col gap-space-sm">';
      category.items.forEach(function (mission) {
        var complete = Boolean(mission.complete);
        var claimed = Boolean(mission.claimed);
        var action = claimed
          ? '<span class="shrink-0 px-3 py-2 rounded-lg bg-surface-container-highest text-on-surface-variant font-label-md text-label-md">Cobrado</span>'
          : complete
            ? '<button class="shrink-0 flex items-center gap-1 bg-gradient-to-r from-primary-container to-primary text-on-primary px-3 py-2 rounded-lg shadow-md active:scale-95 transition-all" data-mission-claim="' + escapeHtml(mission.key) + '" type="button"><span class="material-symbols-outlined text-[16px]">monetization_on</span><span class="font-label-md text-label-md">+' + Number(mission.credits || 0) + "</span></button>"
            : '<div class="shrink-0 flex items-center gap-1 bg-primary-container/20 px-2.5 py-1.5 rounded-lg"><span class="material-symbols-outlined text-[16px] text-primary">monetization_on</span><span class="font-label-md text-label-md text-primary">+' + Number(mission.credits || 0) + "</span></div>";
        html += '<div class="flex items-center justify-between gap-space-sm bg-surface-container rounded-xl p-space-md shadow-md">' +
          '<div class="flex items-center gap-space-sm min-w-0 flex-1"><div class="w-12 h-12 shrink-0 rounded-xl bg-surface-container-high flex items-center justify-center text-primary"><span class="material-symbols-outlined" style="font-family:&quot;Material Symbols Outlined&quot;;font-feature-settings:&quot;liga&quot;;font-size:24px;line-height:1">' + missionIcon(mission.icon) + "</span></div>" +
          '<div class="flex flex-col min-w-0 flex-1 gap-1.5"><span class="font-headline-sm text-headline-sm text-on-surface truncate">' + escapeHtml(mission.label) + "</span>" +
          '<div class="flex items-center gap-space-sm"><div class="flex-1 h-1.5 bg-surface-container-highest rounded-full overflow-hidden"><div class="h-full bg-primary rounded-full" style="width:' + Math.min(100, Number(mission.pct || 0)) + '%"></div></div>' +
          '<span class="font-label-sm text-label-sm text-on-surface-variant shrink-0">' + Number(mission.progress || 0) + "/" + Number(mission.goal || 0) + "</span></div></div></div>" + action + "</div>";
      });
      html += "</div>";
    });
    list.innerHTML = html || '<div class="rounded-xl bg-surface-container p-6 text-center text-on-surface-variant font-body-md text-body-md">No hay misiones disponibles para tu cuenta ahora mismo.</div>';
  }
  function applyRewards(data) {
    if (!data) return;
    if (typeof data.balance === "number") applyWallet({ balance: data.balance });
    var list = document.getElementById("rewards-list");
    var status = document.getElementById("rewards-status");
    var redemptions = document.getElementById("redemptions-list");
    var items = Array.isArray(data.items) ? data.items : [];
    if (status) status.textContent = items.length ? items.length + " disponibles" : "Sin recompensas activas";
    if (list) {
      if (!items.length) {
        list.innerHTML = '<div class="rounded-xl bg-surface-container p-5 text-center font-body-sm text-body-sm text-on-surface-variant">El catálogo no tiene recompensas activas ahora mismo.</div>';
      } else {
        var balance = Number(data.balance || 0);
        list.innerHTML = items.map(function (item) {
          var stock = Number(item.stock);
          var soldOut = stock === 0;
          var canBuy = Boolean(item.active) && !soldOut && balance >= Number(item.cost_credits || 0);
          var stockText = stock < 0 ? "Disponible" : stock === 0 ? "Agotado" : stock + " disponibles";
          var button = canBuy
            ? '<button data-reward-redeem="' + Number(item.id) + '" type="button" class="px-3.5 py-1.5 rounded-full bg-primary text-on-primary font-label-md text-label-md font-bold active:scale-95 transition-all shrink-0">Canjear</button>'
            : '<span class="px-3.5 py-1.5 rounded-full bg-surface-container-high text-on-surface-variant font-label-md text-label-md font-bold shrink-0">' + (soldOut ? "Agotado" : "Saldo insuficiente") + '</span>';
          return '<div class="flex items-center justify-between gap-3 p-3.5 rounded-xl bg-surface-container shadow-md">' +
            '<div class="min-w-0"><p class="font-headline-sm text-[14px] text-on-surface font-semibold truncate">' + escapeHtml(item.name || "Recompensa") + '</p>' +
            '<p class="font-body-sm text-body-sm text-on-surface-variant line-clamp-2">' + escapeHtml(item.description || "Recompensa GRIID") + '</p>' +
            '<p class="font-label-sm text-label-sm text-primary mt-1">' + Number(item.cost_credits || 0).toLocaleString("es-CO") + ' GRIID · ' + escapeHtml(stockText) + '</p></div>' + button + '</div>';
        }).join("");
      }
    }
    if (redemptions) {
      var rows = Array.isArray(data.redemptions) ? data.redemptions : [];
      redemptions.innerHTML = rows.length
        ? rows.map(function (row) {
            var date = row.created_at ? new Date(row.created_at).toLocaleDateString("es-CO", { day: "2-digit", month: "short", year: "numeric" }) : "";
            return '<div class="flex items-center justify-between gap-3 p-3 rounded-xl bg-surface-container-low"><span class="font-body-sm text-body-sm text-on-surface">Canje #' + Number(row.item_id) + '</span><span class="font-label-sm text-label-sm text-on-surface-variant">' + escapeHtml(date) + '</span><span class="font-label-sm text-label-sm text-primary">-' + Number(row.cost_credits || 0).toLocaleString("es-CO") + ' GRIID</span></div>';
          }).join("")
        : '<div class="rounded-xl bg-surface-container p-4 text-center font-body-sm text-body-sm text-on-surface-variant">Aún no has canjeado recompensas.</div>';
    }
  }



  var WALLET_REASON_LABELS = {
    welcome_bonus: "Bono de bienvenida",
    ad_reward: "Anuncio recompensado",
    mission_reward: "Misión completada",
    reward_redemption: "Canje de recompensa",
    free_send: "Solicitud de likes",
    free_send_reversal: "Reembolso de solicitud",
    referral_bonus: "Bono por referido",
    referral_commission: "Comisión por referido"
  };

  function walletReason(reason) {
    var key = String(reason || "").trim();
    if (!key) return "Movimiento GRIID";
    return WALLET_REASON_LABELS[key] || key.replace(/_/g, " ");
  }

  function applyWallet(wallet) {
    if (!wallet) return;
    var balance = Number(wallet.balance || 0);
    document.querySelectorAll("[data-wallet-balance]").forEach(function (span) {
      span.textContent = balance.toLocaleString("es-CO") + " GRIID";
    });
    document.querySelectorAll("[data-wallet-usd]").forEach(function (node) {
      node.textContent = "Créditos GRIID";
    });
    document.querySelectorAll("[data-wallet-earned]").forEach(function (node) {
      node.textContent = Number(wallet.earned_total || 0).toLocaleString("es-CO");
    });
    document.querySelectorAll("[data-wallet-count]").forEach(function (node) {
      node.textContent = Number(wallet.ledger_count || 0).toLocaleString("es-CO");
    });
    var ledger = document.getElementById("wallet-ledger");
    if (!ledger) return;
    var rows = wallet.ledger || [];
    if (!rows.length) {
      ledger.innerHTML = '<p class="p-4 rounded-xl bg-surface-container text-center font-body-sm text-body-sm text-on-surface-variant">Todavía no tienes movimientos. Gana monedas con misiones y actividad real.</p>';
      return;
    }
    ledger.innerHTML = rows.map(function (row) {
      var amount = Number(row.amount || 0);
      var date = row.created_at ? new Date(row.created_at).toLocaleDateString("es-CO", { day: "2-digit", month: "short", year: "numeric" }) : "";
      return '<article class="flex items-center justify-between gap-3 p-3.5 rounded-xl bg-surface-container shadow-sm">' +
        '<div class="min-w-0"><p class="font-label-md text-label-md font-bold text-on-surface truncate">' + escapeHtml(walletReason(row.reason)) + '</p>' +
        '<p class="font-body-sm text-body-sm text-on-surface-variant">' + escapeHtml(date) + '</p></div>' +
        '<span class="font-label-md text-label-md font-bold ' + (amount >= 0 ? "text-tertiary" : "text-error") + '">' + (amount > 0 ? "+" : "") + amount.toLocaleString("es-CO") + ' GRIID</span></article>';
    }).join("");
  }

  function applyHome(payload) {
    if (!payload) return;
    if (payload.stories) renderStories(payload.stories);
    var balance = payload.wallet && payload.wallet.balance;
    if (typeof balance === "number") {
      document.querySelectorAll("span").forEach(function (span) {
        if (/^[\d,.]+ GRIID$/.test((span.textContent || "").trim())) {
          span.textContent = balance.toLocaleString("es-CO") + " GRIID";
        }
      });
    }
    if (payload.feed) renderFeed(payload.feed);
  }

  function applyNotifications(items, unread) {
    var list = document.getElementById("notificationsList");
    if (!list) return;
    var count = Array.isArray(items) ? items.length : 0;
    document.querySelectorAll("span").forEach(function (span) {
      if (/^\d+ Nuevas$/.test((span.textContent || "").trim())) {
        span.textContent = String(unread || 0) + " Nuevas";
      }
    });
    document.querySelectorAll("button").forEach(function (button) {
      var label = Array.from(button.querySelectorAll("span")).find(function (span) {
        return (span.textContent || "").trim() === "Todas";
      });
      var badge = label?.parentElement?.querySelector("span:last-child");
      if (label && badge && badge !== label) badge.textContent = String(count);
    });
    if (!count) {
      list.innerHTML =
        '<div class="rounded-xl bg-surface-container-low p-6 text-center text-on-surface-variant font-body-md text-body-md">No tienes notificaciones por ahora.</div>';
      return;
    }
    var template = list.querySelector(".notification-item");
    if (!template) return;
    list.innerHTML = "";
    items.slice(0, 12).forEach(function (item) {
      var node = template.cloneNode(true);
      node.hidden = false;
      node.removeAttribute("hidden");
      var actor = item.actor || {};
      var avatar = node.querySelector("img[alt]");
      if (avatar && actor.avatarUrl) avatar.src = actor.avatarUrl;
      setLeafText(node, ".font-headline-sm", actor.displayName || item.title || "GRIID");
      appendVerified(node.querySelector(".font-headline-sm"), actor.is_verified);
      var body = node.querySelector("p.font-body-md");
      if (body) body.textContent = item.body || item.title || "";
      var time = Array.from(node.querySelectorAll("span")).find(function (el) {
        return /^Hace /.test((el.textContent || "").trim());
      });
      if (time) time.textContent = relativeTime(item.created_at);
      var icon = node.querySelector(".absolute.-bottom-1 .material-symbols-outlined");
      if (icon) {
        var icons = {
          mention: "alternate_email",
          comentario: "chat_bubble",
          comment: "chat_bubble",
          seguidor: "person_add",
          follow: "person_add",
          reaccion: "favorite",
          like: "favorite",
          mensaje: "chat_bubble",
          message: "chat_bubble",
          bienvenida: "celebration",
          welcome: "celebration",
          sistema: "notifications",
          system: "notifications"
        };
        icon.textContent = icons[item.kind] || "notifications";
      }
      var category = node.querySelector("[data-notification-kind]");
      if (category) {
        var labels = {
          mention: "Mención",
          comentario: "Comentario",
          comment: "Comentario",
          seguidor: "Seguidor",
          follow: "Seguidor",
          reaccion: "Reacción",
          like: "Reacción",
          mensaje: "Mensaje",
          message: "Mensaje",
          bienvenida: "Bienvenida",
          welcome: "Bienvenida",
          sistema: "Sistema",
          system: "Sistema"
        };
        category.textContent = labels[item.kind] || "Sistema";
      }
      if (item.read) {
        node.querySelectorAll(".bg-error").forEach(function (dot) { dot.remove(); });
      }
      list.appendChild(node);
    });
  }

  var chatPeer = null;
  var chatIncomingTemplate = null;
  var chatOutgoingTemplate = null;
  var chatTimelineTemplate = null;

  function clockTime(value) {
    if (!value) return "";
    var date = new Date(value);
    if (isNaN(date.getTime())) return "";
    return date.toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" });
  }

  function chatDate(value) {
    if (!value) return "CONVERSACIÓN PRIVADA";
    var date = new Date(value);
    if (isNaN(date.getTime())) return "CONVERSACIÓN PRIVADA";
    var today = new Date();
    if (date.toDateString() === today.toDateString()) return "HOY · CONVERSACIÓN PRIVADA";
    return date.toLocaleDateString("es-CO", { day: "2-digit", month: "short", year: "numeric" }).toUpperCase();
  }

  function captureChatTemplates() {
    if (chatIncomingTemplate) return;
    var thread = document.getElementById("chat-thread");
    if (!thread) return;
    chatIncomingTemplate = thread.querySelector('[data-chat-template="incoming"]')?.cloneNode(true) || null;
    chatOutgoingTemplate = thread.querySelector('[data-chat-template="outgoing"]')?.cloneNode(true) || null;
    chatTimelineTemplate = document.getElementById("chat-timeline")?.cloneNode(true) || null;
  }

  function setChatState(text, retry) {
    var thread = document.getElementById("chat-thread");
    if (!thread) return;
    captureChatTemplates();
    thread.innerHTML = "";
    var box = document.createElement("div");
    box.className =
      "rounded-xl bg-surface-container-low p-6 text-center text-on-surface-variant font-body-md text-body-md flex flex-col items-center gap-2";
    box.textContent = text;
    if (retry) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "px-3 py-2 rounded-lg bg-primary-container text-on-primary-container font-label-md text-label-md font-bold";
      button.textContent = "Reintentar";
      button.addEventListener("click", function () { send("stitch:chat-retry"); });
      box.appendChild(button);
    }
    thread.appendChild(box);
  }

  function applyChatPeer(conversation) {
    var peer = conversation && conversation.other ? conversation.other : null;
    chatPeer = peer;
    if (!peer) return;
    var name = document.getElementById("chat-peer-name");
    if (name) name.textContent = peer.displayName || peer.display_name || "Jugador";
    var uid = document.getElementById("chat-peer-uid");
    if (uid) uid.textContent = peer.game_uid ? "UID: " + peer.game_uid : "ID: " + (peer.id || "");
    var avatar = document.getElementById("chat-peer-avatar");
    if (avatar && peer.avatarUrl) avatar.src = peer.avatarUrl;
    var status = document.getElementById("chat-peer-status");
    if (status) status.textContent = "Conversación privada";
    var verified = document.querySelector("#chat-peer-name ~ .material-symbols-outlined");
    if (verified) verified.style.display = peer.is_verified ? "" : "none";
    var quick = document.getElementById("chat-quick-active");
    if (quick && quick.lastChild) quick.lastChild.nodeValue = " " + (peer.displayName || peer.display_name || "Jugador") + " ";
    document.querySelectorAll("[data-quick-static]").forEach(function (pill) { pill.style.display = "none"; });
  }

  function applyChatMessages(data) {
    var thread = document.getElementById("chat-thread");
    if (!thread) return;
    captureChatTemplates();
    var incoming = chatIncomingTemplate;
    var outgoing = chatOutgoingTemplate;
    var timeline = chatTimelineTemplate;
    if (!incoming || !outgoing) return;
    var messages = Array.isArray(data.items) ? data.items : [];
    var peer = (data.conversation && data.conversation.other) || chatPeer || {};
    var peerName = peer.displayName || peer.display_name || "Jugador";
    var peerAvatar = peer.avatarUrl || peer.avatar || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg";
    var input = document.getElementById("chat-input");
    if (input) input.placeholder = "Escribe un mensaje táctico...";
    applyChatPeer(data.conversation);
    thread.innerHTML = "";
    if (timeline) {
      var badge = timeline.cloneNode(true);
      badge.id = "chat-timeline";
      var badgeText = badge.lastChild;
      if (badgeText) badgeText.nodeValue = " " + chatDate(messages.length ? messages[messages.length - 1].created_at : "") + " ";
      thread.appendChild(badge);
    }
    if (!messages.length) {
      var empty = document.createElement("div");
      empty.className =
        "rounded-xl bg-surface-container-low p-6 text-center text-on-surface-variant font-body-md text-body-md";
      empty.textContent = "Todavía no hay mensajes. Rompe el hielo.";
      thread.appendChild(empty);
      return;
    }
    messages.forEach(function (message) {
      var node = (message.mine ? outgoing : incoming).cloneNode(true);
      node.removeAttribute("data-chat-template");
      node.setAttribute("data-message-id", String(message.id || ""));
      var body = node.querySelector("p.font-body-md");
      if (body) body.textContent = message.body || "";
      var time = Array.from(node.querySelectorAll("span")).find(function (span) {
        return /^\d{1,2}:\d{2}/.test((span.textContent || "").trim());
      });
      if (time) time.textContent = clockTime(message.created_at);
      if (message.mine) {
        var check = node.querySelector(".material-symbols-outlined");
        if (check) {
          check.textContent = message.read ? "done_all" : "done";
          check.title = message.read ? "Leído" : "Enviado";
          check.className = "material-symbols-outlined " + (message.read ? "text-tertiary" : "text-on-surface-variant") + " text-[16px]";
        }
      } else {
        var avatar = node.querySelector("img");
        if (avatar) avatar.src = peerAvatar;
        var author = node.querySelector(".font-label-sm.text-primary");
        if (author) author.textContent = peerName;
      }
      thread.appendChild(node);
    });
  }

  function setInboxState(text) {
    var state = document.getElementById("chat-inbox-state");
    if (!state) return;
    state.innerHTML = text
      ? '<div class="rounded-xl bg-surface-container-low p-6 text-center text-on-surface-variant font-body-md text-body-md">' + text + "</div>"
      : "";
  }

  function applyChatConversations(items, currentId, query) {
    var list = document.getElementById("chat-conversations");
    if (!list) return;
    list.querySelectorAll("[data-chat-sample], [data-chat-row], [data-chat-empty]").forEach(function (row) { row.remove(); });
    var term = (query || "").trim().toLowerCase();
    var visible = 0;
    (Array.isArray(items) ? items : []).forEach(function (conversation) {
      var peer = conversation.other || {};
      var name = peer.displayName || peer.display_name || "Jugador";
      var last = conversation.last_message ? conversation.last_message.body || "" : "Sin mensajes";
      if (term && (name + " " + last).toLowerCase().indexOf(term) === -1) return;
      var row = document.createElement("a");
      row.href = "#";
      row.className = "flex items-center gap-3 rounded-xl bg-surface-container p-3 shadow-md active:scale-[0.99] transition-all hover:bg-surface-container-high";
      row.setAttribute("data-chat-row", "");
      row.setAttribute("data-chat-id", String(conversation.id));
      var avatar = document.createElement("img");
      avatar.className = "w-11 h-11 rounded-full object-cover";
      avatar.src = peer.avatarUrl || peer.avatar || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg";
      avatar.alt = name;
      var body = document.createElement("div");
      body.className = "flex-1 min-w-0";
      var top = document.createElement("div");
      top.className = "flex items-center justify-between gap-2";
      var nameEl = document.createElement("span");
      nameEl.className = "font-label-md text-label-md text-on-surface font-bold truncate";
      nameEl.textContent = name;
      var timeEl = document.createElement("span");
      timeEl.className = "font-label-sm text-label-sm text-on-surface-variant shrink-0";
      timeEl.textContent = relativeTime(conversation.updated_at);
      top.appendChild(nameEl); top.appendChild(timeEl);
      var bottom = document.createElement("div");
      bottom.className = "flex items-center justify-between gap-2 mt-0.5";
      var lastEl = document.createElement("span");
      lastEl.className = "font-body-sm text-body-sm text-on-surface-variant truncate";
      lastEl.textContent = last;
      bottom.appendChild(lastEl);
      if (conversation.unread) {
        var unread = document.createElement("span");
        unread.className = "min-w-5 h-5 px-1.5 rounded-full bg-primary text-on-primary text-[10px] font-bold flex items-center justify-center";
        unread.textContent = String(conversation.unread);
        bottom.appendChild(unread);
      }
      body.appendChild(top); body.appendChild(bottom);
      row.appendChild(avatar); row.appendChild(body);
      if (String(conversation.id) === String(currentId || "")) row.classList.add("ring-1", "ring-primary/40");
      list.appendChild(row);
      visible += 1;
    });
    if (!visible) {
      var empty = document.createElement("div");
      empty.className = "p-6 text-center font-body-sm text-body-sm text-on-surface-variant";
      empty.setAttribute("data-chat-empty", "");
      empty.textContent = term ? "No hay conversaciones que coincidan." : "Todavía no tienes conversaciones. Busca un jugador para empezar.";
      list.appendChild(empty);
    }
    var totalUnread = (Array.isArray(items) ? items : []).reduce(function (sum, item) { return sum + (Number(item.unread) || 0); }, 0);
    var unreadCount = document.getElementById("chat-unread-count");
    if (unreadCount) unreadCount.textContent = totalUnread + " no leídos";
    var unreadFilter = document.getElementById("chat-unread-filter");
    if (unreadFilter) unreadFilter.textContent = "No leídos (" + totalUnread + ")";
  }

  function applyChatPeople(items) {
    var section = document.getElementById("chat-people-section");
    var list = document.getElementById("chat-people");
    if (!section || !list) return;
    var template = document.querySelector('[data-chat-template="person"]');
    if (!template) return;
    list.querySelectorAll("[data-person-id]").forEach(function (row) { row.remove(); });
    var rows = Array.isArray(items) ? items : [];
    var count = document.getElementById("chat-people-count");
    if (count) count.textContent = String(rows.length);
    section.classList.toggle("hidden", rows.length === 0);
    rows.forEach(function (person) {
      var row = template.cloneNode(true);
      row.removeAttribute("data-chat-template");
      row.removeAttribute("class");
      row.className =
        "flex items-center gap-space-sm rounded-xl bg-surface-container p-2.5 text-left active:scale-[0.99] transition-all hover:bg-surface-container-high";
      row.setAttribute("data-person-id", String(person.id));
      var avatar = row.querySelector("img");
      if (avatar) avatar.src = person.avatarUrl || person.avatar || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg";
      var name = row.querySelector("[data-name]");
      if (name) name.textContent = person.display_name || person.handle || "Jugador";
      var handle = row.querySelector("[data-handle]");
      if (handle) handle.textContent = "@" + (person.handle || person.id);
      list.appendChild(row);
    });
  }

  function insertChatText(text) {
    var input = document.getElementById("chat-input");
    if (!input) return;
    input.value = text;
    input.focus();
  }

  function sendChatMessage() {
    var input = document.getElementById("chat-input");
    if (!input) return;
    var body = input.value.trim();
    if (!body) return;
    input.value = "";
    input.placeholder = "Enviando...";
    send("stitch:chat-send", { body: body });
  }

  document.addEventListener("keydown", function (event) {
    if (page !== "chat") return;
    if (event.key === "Enter" && event.target instanceof HTMLInputElement && event.target.id === "chat-input") {
      event.preventDefault();
      sendChatMessage();
    }
  });

  var spaceState = { items: [], space: null, filter: "all", q: "" };

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function spaceUrl(space) {
    if (!space) return "/v2/grupos";
    return "/v2/" + (space.kind === "clan" ? "clanes" : "grupos") + "/" + space.id;
  }

  function spaceChatUrl(space) {
    return spaceUrl(space) + "/chat";
  }

  function spaceJoinLabel(space) {
    if (!space) return "Ver";
    if (space.membership_status === "active") return "Abrir chat";
    if (space.membership_status === "pending") return "Solicitud enviada";
    if (space.membership_status === "invited") return "Aceptar invitación";
    if (space.join_mode === "request") return "Solicitar acceso";
    if (space.join_mode === "invite") return "Solo invitación";
    return "Unirse";
  }

  function spaceVisibilityLabel(space) {
    if (!space) return "";
    return (space.visibility === "private" ? "Privado" : "Público") + " • " +
      (space.join_mode === "open" ? "Acceso libre" : space.join_mode === "request" ? "Con solicitud" : "Solo invitación");
  }

  function fillSpaceFields(scope, space) {
    if (!scope || !space) return;
    scope.querySelectorAll("[data-space-text]").forEach(function (el) {
      var field = el.getAttribute("data-space-text");
      var value = "";
      if (field === "members") value = space.member_count + "/" + space.member_limit;
      else if (field === "posts") value = String(space.post_count || 0);
      else if (field === "online") value = String(space.online_count || 0);
      else if (field === "online_label") value = (space.online_count || 0) + " en combate activo";
      else if (field === "visibility") value = spaceVisibilityLabel(space);
      else if (field === "role") value = space.my_role_label || "Visitante";
      else if (field === "kind") value = space.kind_label || "";
      else if (field === "join") value = spaceJoinLabel(space);
      else if (field === "owner") value = (space.owner && (space.owner.displayName || space.owner.display_name)) || "GRIID";
      else if (field === "kd") value = space.min_kd ? "K/D min " + space.min_kd : "Sin K/D mínimo";
      else value = space[field] == null ? "" : String(space[field]);
      el.textContent = value;
    });
    scope.querySelectorAll("[data-space-src]").forEach(function (img) {
      var field = img.getAttribute("data-space-src");
      if (space[field]) {
        img.src = space[field];
        img.removeAttribute("srcset");
      }
    });
    scope.querySelectorAll("[data-space-bg]").forEach(function (el) {
      var field = el.getAttribute("data-space-bg");
      if (space[field]) el.style.backgroundImage = "url('" + space[field] + "')";
    });
  }

  function renderSpaces() {
    var list = document.getElementById("squadsContainer");
    if (!list) return;
    list.classList.remove("hidden");
    var query = (spaceState.q || "").toLowerCase();
    var filtered = (spaceState.items || []).filter(function (space) {
      var haystack = [space.name, space.tag, space.description, space.category, space.region].join(" ").toLowerCase();
      if (query && haystack.indexOf(query) === -1) return false;
      if (spaceState.filter === "all") return true;
      if (spaceState.filter === "competitive" || spaceState.filter === "pro") return space.kind === "clan";
      if (spaceState.filter === "4v4") return (space.category || "").toLowerCase().indexOf("4v4") !== -1 || (space.description || "").toLowerCase().indexOf("4v4") !== -1;
      if (spaceState.filter === "casual") return (space.category || "").toLowerCase().indexOf("casual") !== -1;
      if (spaceState.filter === "creators") return (space.category || "").toLowerCase().indexOf("creador") !== -1;
      return true;
    });
    var counter = document.getElementById("spacesActiveCount");
    if (counter) counter.textContent = filtered.length + " Activos";
    var hero = document.getElementById("spacesHero");
    var featured = filtered.filter(function (space) { return space.kind === "clan"; })[0] || filtered[0];
    if (hero) {
      if (!featured) {
        hero.classList.add("hidden");
      } else {
        hero.classList.remove("hidden");
        fillSpaceFields(hero, featured);
        hero.querySelectorAll("[data-space-open]").forEach(function (button) {
          button.setAttribute("data-space-open", String(featured.id));
          button.setAttribute("data-space-kind", featured.kind);
        });
        hero.querySelectorAll("[data-space-join]").forEach(function (button) {
          button.setAttribute("data-space-join", String(featured.id));
          button.setAttribute("data-space-kind", featured.kind);
          button.textContent = spaceJoinLabel(featured);
        });
      }
    }
    if (!filtered.length) {
      list.innerHTML =
        '<div class="p-space-lg rounded-2xl bg-surface-container text-center flex flex-col items-center gap-2">' +
        '<span class="material-symbols-outlined text-[34px] text-primary">groups</span>' +
        '<p class="font-headline-sm text-headline-sm text-on-surface">Todavía no hay grupos ni clanes</p>' +
        '<p class="font-body-sm text-body-sm text-on-surface-variant">Crea el primero y empieza la comunidad.</p>' +
        '<button class="mt-2 px-4 py-2 rounded-xl bg-primary-container text-on-primary font-label-md text-label-md" data-path="crear">Crear espacio</button>' +
        "</div>";
      return;
    }
    list.innerHTML = filtered.map(function (space) {
      var isMember = space.membership_status === "active";
      var action = isMember
        ? '<button class="h-9 px-4 rounded-xl bg-gradient-to-r from-primary-container to-primary text-on-primary font-label-md text-label-md" data-space-chat="' + space.id + '" data-space-kind="' + space.kind + '">Abrir chat</button>'
        : '<button class="h-9 px-4 rounded-xl bg-surface-container-highest text-on-surface font-label-md text-label-md" data-space-join="' + space.id + '" data-space-kind="' + space.kind + '">' + escapeHtml(spaceJoinLabel(space)) + "</button>";
      return (
        '<article class="squad-item p-3.5 rounded-2xl bg-surface-container hover:bg-surface-container-high transition-colors flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-sm" data-category="' + escapeHtml(space.category) + ' ' + space.kind + '">' +
        '<div class="flex items-center gap-3 min-w-0">' +
        '<img alt="' + escapeHtml(space.name) + '" class="w-12 h-12 rounded-xl object-cover bg-surface-container-high shrink-0" src="' + escapeHtml(space.emblem) + '"/>' +
        '<div class="min-w-0">' +
        '<div class="flex items-center gap-1.5 flex-wrap"><h3 class="font-headline-sm text-headline-sm font-bold text-on-surface truncate">' + escapeHtml(space.name) + "</h3>" +
        (space.tag ? '<span class="px-1.5 py-0.5 rounded bg-surface-container-highest text-primary font-label-sm text-label-sm">[' + escapeHtml(space.tag) + "]</span>" : "") +
        "</div>" +
        '<p class="font-body-sm text-body-sm text-on-surface-variant line-clamp-1 mt-0.5">' + escapeHtml(space.description || "Sin descripción todavía.") + "</p>" +
        '<div class="flex items-center gap-2 mt-1 flex-wrap text-on-surface-variant font-label-sm text-label-sm">' +
        '<span class="flex items-center gap-1"><span class="material-symbols-outlined text-[14px] text-primary">groups</span>' + space.member_count + "/" + space.member_limit + "</span>" +
        (space.region ? '<span class="flex items-center gap-1"><span class="material-symbols-outlined text-[14px] text-tertiary">public</span>' + escapeHtml(space.region) + "</span>" : "") +
        (space.min_kd ? '<span class="flex items-center gap-1"><span class="material-symbols-outlined text-[14px] text-primary">military_tech</span>K/D ' + escapeHtml(space.min_kd) + "</span>" : "") +
        "</div></div></div>" +
        '<div class="flex items-center gap-2 shrink-0">' +
        '<button class="h-9 px-4 rounded-xl bg-surface-container-highest text-on-surface font-label-md text-label-md" data-space-open="' + space.id + '" data-space-kind="' + space.kind + '">Ver</button>' +
        action +
        "</div></article>"
      );
    }).join("");
  }

  function applySpaces(items) {
    spaceState.items = items || [];
    renderSpaces();
  }

  function renderSpacePosts(space) {
    var wrap = document.getElementById("spacePosts") || document.getElementById("groupPanelPosts");
    if (!wrap) return;
    var posts = space.posts || [];
    if (!posts.length) {
      wrap.innerHTML = '<div class="p-space-md rounded-2xl bg-surface-container text-center"><p class="font-body-md text-body-md text-on-surface-variant">Todavía no hay publicaciones. Comparte la primera.</p></div>';
      return;
    }
    wrap.innerHTML = posts.map(function (post) {
      var author = post.author || {};
      return (
        '<article class="p-space-md rounded-2xl bg-surface-container flex flex-col gap-space-sm shadow-md">' +
        '<div class="flex items-center gap-space-sm">' +
        '<img alt="' + escapeHtml(author.displayName || "Miembro") + '" class="w-10 h-10 rounded-full object-cover" src="' + escapeHtml(author.avatarUrl || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg") + '"/>' +
        '<div class="min-w-0"><p class="font-label-md text-label-md text-on-surface font-bold truncate">' + escapeHtml(author.displayName || "Miembro") + "</p>" +
        '<p class="font-label-sm text-label-sm text-on-surface-variant">' + escapeHtml(relativeTime(post.created_at)) + "</p></div></div>" +
        '<p class="font-body-md text-body-md text-on-surface whitespace-pre-line">' + escapeHtml(post.body) + "</p>" +
        "</article>"
      );
    }).join("");
  }

  function renderSpaceMembers(space) {
    var wrap = document.getElementById("spaceMembers") || document.getElementById("groupPanelMembers");
    if (!wrap) return;
    var members = space.members || [];
    if (!members.length) {
      wrap.innerHTML = '<p class="font-body-sm text-body-sm text-on-surface-variant">Sin miembros todavía.</p>';
      return;
    }
    wrap.innerHTML = members.map(function (member) {
      var user = member.user || {};
      var canChange = space.can_admin && Number(user.id) !== Number(space.owner_id);
      var roleControl = canChange
        ? '<select data-role-select="' + user.id + '" class="bg-surface-container-lowest text-on-surface text-label-sm rounded-lg px-2 py-1">' +
          ["member", "moderator", "officer", "recruit"].filter(function (role) {
            return space.kind === "clan" ? ["officer", "member", "recruit"].indexOf(role) !== -1 : ["moderator", "member"].indexOf(role) !== -1;
          }).map(function (role) {
            return '<option value="' + role + '"' + (role === member.role ? " selected" : "") + ">" + role + "</option>";
          }).join("") + "</select>"
        : '<span class="px-2 py-0.5 rounded bg-surface-container-high text-primary font-label-sm text-label-sm">' + escapeHtml(member.role_label || member.role) + "</span>";
      var kick = space.can_manage && Number(user.id) !== Number(space.owner_id)
        ? '<button class="text-error font-label-sm text-label-sm" data-space-kick="' + user.id + '">Expulsar</button>'
        : "";
      return (
        '<div class="p-3 rounded-xl bg-surface-container flex items-center justify-between gap-2">' +
        '<div class="flex items-center gap-2 min-w-0">' +
        '<img class="w-9 h-9 rounded-full object-cover" alt="' + escapeHtml(user.displayName || "Miembro") + '" src="' + escapeHtml(user.avatarUrl || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg") + '"/>' +
        '<div class="min-w-0"><p class="font-label-md text-label-md text-on-surface font-bold truncate">' + escapeHtml(user.displayName || "Miembro") + "</p>" +
        '<p class="font-label-sm text-label-sm text-on-surface-variant truncate">@' + escapeHtml(user.handle || "griid") + "</p></div></div>" +
        '<div class="flex items-center gap-2 shrink-0">' + roleControl + kick + "</div></div>"
      );
    }).join("");
  }

  function renderSpaceApplications(space) {
    var wrap = document.getElementById("spaceApplications") || document.getElementById("groupPanelRequests");
    if (!wrap) return;
    var applications = space.applications || [];
    if (!applications.length) {
      wrap.innerHTML = '<p class="font-body-sm text-body-sm text-on-surface-variant">No hay solicitudes pendientes.</p>';
      return;
    }
    wrap.innerHTML = applications.map(function (application) {
      var user = application.user || {};
      return (
        '<div class="p-3 rounded-xl bg-surface-container flex items-center justify-between gap-2">' +
        '<div class="flex items-center gap-2 min-w-0">' +
        '<img class="w-9 h-9 rounded-full object-cover" alt="' + escapeHtml(user.displayName || "Jugador") + '" src="' + escapeHtml(user.avatarUrl || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg") + '"/>' +
        '<div class="min-w-0"><p class="font-label-md text-label-md text-on-surface font-bold truncate">' + escapeHtml(user.displayName || "Jugador") + "</p>" +
        '<p class="font-label-sm text-label-sm text-on-surface-variant">' + escapeHtml(application.direction === "invite" ? "Invitación enviada" : "Solicitud de ingreso") + "</p></div></div>" +
        '<div class="flex gap-1.5 shrink-0"><button class="px-2.5 py-1 rounded-lg bg-surface-container-high text-on-surface font-label-sm text-label-sm" data-space-application="' + application.id + '" data-space-application-status="rejected">Rechazar</button>' +
        '<button class="px-2.5 py-1 rounded-lg bg-primary text-on-primary font-label-sm text-label-sm" data-space-application="' + application.id + '" data-space-application-status="accepted">Aceptar</button></div></div>'
      );
    }).join("");
  }

  function renderSpaceChatPreview(space) {
    var wrap = document.getElementById("spaceChatPreview");
    if (!wrap) return;
    var messages = (space.messages || []).slice(-3);
    if (!messages.length) {
      wrap.innerHTML = '<p class="font-body-sm text-body-sm text-on-surface-variant px-margin">Todavía no hay mensajes. Abre el chat para romper el hielo.</p>';
      return;
    }
    wrap.innerHTML = messages.map(function (message) {
      var sender = message.sender || {};
      return (
        '<div class="flex items-start gap-2">' +
        '<img class="w-8 h-8 rounded-full object-cover" alt="' + escapeHtml(sender.displayName || "Miembro") + '" src="' + escapeHtml(sender.avatarUrl || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg") + '"/>' +
        '<div class="min-w-0"><p class="font-label-sm text-label-sm text-primary font-bold">' + escapeHtml(sender.displayName || "Miembro") + "</p>" +
        '<p class="font-body-sm text-body-sm text-on-surface">' + escapeHtml(message.body) + "</p></div></div>"
      );
    }).join("") + '<button type="button" class="mx-4 mt-2 py-2 rounded-xl bg-primary-container text-on-primary font-label-md text-label-md" data-space-chat="' + space.id + '" data-space-kind="' + space.kind + '">Abrir chat completo</button>';
  }

  function applySpace(space) {
    if (!space) return;
    spaceState.space = space;
    fillSpaceFields(document, space);
    var joinButton = document.getElementById("spaceJoinBtn") || document.getElementById("joinBtn");
    if (joinButton) {
      joinButton.textContent = spaceJoinLabel(space);
      joinButton.setAttribute("data-space-join", String(space.id));
      joinButton.setAttribute("data-space-kind", space.kind);
      if (space.membership_status === "active") {
        joinButton.removeAttribute("data-space-join");
        joinButton.setAttribute("data-space-chat", String(space.id));
        joinButton.setAttribute("data-space-kind", space.kind);
      }
    }
    document.querySelectorAll("[data-space-chat]").forEach(function (button) {
      button.setAttribute("data-space-chat", String(space.id));
      button.setAttribute("data-space-kind", space.kind);
    });
    var admin = document.getElementById("btn-admin-modal");
    if (admin) admin.classList.toggle("hidden", !space.can_manage);
    var invite = document.getElementById("btn-invite");
    if (invite) invite.classList.toggle("hidden", !space.can_manage);
    var requestsTab = document.getElementById("btn-tab-requests");
    if (requestsTab) requestsTab.classList.toggle("hidden", !space.can_manage);
    var fab = document.getElementById("createPostFab");
    if (fab) fab.classList.toggle("hidden", !space.is_member);
    document.querySelectorAll('[data-group-tab="members"]').forEach(function (button) {
      button.textContent = "Miembros (" + space.member_count + ")";
    });
    var membersTab = document.getElementById("groupTabMembers");
    if (membersTab) membersTab.textContent = "Miembros (" + space.member_count + ")";
    var clanMembersCount = document.getElementById("clanMembersCount");
    if (clanMembersCount) clanMembersCount.textContent = "Miembros (" + space.member_count + ")";
    var clanRequestsCount = document.getElementById("clanRequestsCount");
    if (clanRequestsCount) clanRequestsCount.textContent = String((space.applications || []).length);
    var clanChatInput = document.getElementById("chat-input");
    if (clanChatInput) clanChatInput.placeholder = "Escribe al clan " + space.name + "...";
    var fullChatInput = document.getElementById("chat-input-field");
    if (fullChatInput) fullChatInput.placeholder = "Escribe en " + space.name + "...";
    var rules = document.getElementById("spaceRules") || document.getElementById("groupPanelRules");
    if (rules) rules.textContent = (space.rules || "Sin reglas publicadas todavía.").replace(/check\s*\|/gi, "•");
    document.querySelectorAll("[data-space-sample]").forEach(function (node) { node.remove(); });
    renderSpacePosts(space);
    renderSpaceMembers(space);
    renderSpaceApplications(space);
    renderSpaceChatPreview(space);
  }

  function applySpaceChat(data) {
    if (!data) return;
    if (data.space) applySpace(data.space);
    var stream = document.getElementById("space-chat-stream") || document.getElementById("chat-stream") || document.getElementById("spaceChatPreview");
    if (!stream) return;
    var items = data.items || [];
    if (!items.length) {
      stream.innerHTML = '<div class="p-space-md rounded-2xl bg-surface-container text-center"><p class="font-body-md text-body-md text-on-surface-variant">Todavía no hay mensajes. Escribe el primero.</p></div>';
      return;
    }
    stream.innerHTML = items.map(function (message) {
      var sender = message.sender || {};
      var mine = Boolean(message.mine);
      return (
        '<div class="flex ' + (mine ? "justify-end" : "justify-start") + '">' +
        '<div class="max-w-[88%] ' + (mine ? "items-end" : "items-start") + ' flex flex-col gap-1">' +
        '<div class="flex items-center gap-1.5 ' + (mine ? "justify-end" : "") + '">' +
        (!mine ? '<img class="w-7 h-7 rounded-full object-cover" alt="' + escapeHtml(sender.displayName || "Miembro") + '" src="' + escapeHtml(sender.avatarUrl || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg") + '"/>' : "") +
        '<span class="font-label-sm text-label-sm ' + (mine ? "text-primary" : "text-on-surface") + ' font-bold">' + escapeHtml(mine ? "Tú" : sender.displayName || "Miembro") + "</span>" +
        '<span class="font-body-sm text-[10px] text-on-surface-variant">' + escapeHtml(relativeTime(message.created_at)) + "</span></div>" +
        '<div class="p-space-sm rounded-2xl ' + (mine ? "bg-primary-container text-on-primary rounded-tr-sm" : "bg-surface-container text-on-surface rounded-tl-sm") + '">' +
        '<p class="font-body-md text-body-md whitespace-pre-line">' + escapeHtml(message.body) + "</p></div></div></div>"
      );
    }).join("");
    stream.scrollTop = stream.scrollHeight;
  }

  function ensurePostModal() {
    if (document.getElementById("spacePostModal")) return;
    var modal = document.createElement("div");
    modal.id = "spacePostModal";
    modal.className = "hidden fixed inset-0 z-[70] bg-black/80 backdrop-blur-md items-center justify-center p-4";
    modal.innerHTML =
      '<form id="spacePostForm" class="w-full max-w-lg rounded-2xl bg-surface-container p-space-md flex flex-col gap-space-sm">' +
      '<div class="flex items-center justify-between"><h2 class="font-headline-sm text-headline-sm font-bold">Nueva publicación</h2>' +
      '<button type="button" data-space-close-modal="spacePostModal" class="w-8 h-8 rounded-full bg-surface-container-high text-on-surface">×</button></div>' +
      '<textarea id="spacePostBody" maxlength="2000" rows="4" class="w-full rounded-xl bg-surface-container-lowest p-3 text-on-surface outline-none" placeholder="Comparte algo con el espacio..."></textarea>' +
      '<button type="submit" class="py-3 rounded-xl bg-primary text-on-primary font-label-lg text-label-lg font-bold">Publicar</button></form>';
    document.body.appendChild(modal);
  }

  function ensureInviteModal() {
    if (document.getElementById("spaceInviteModal")) return;
    var modal = document.createElement("div");
    modal.id = "spaceInviteModal";
    modal.className = "hidden fixed inset-0 z-[70] bg-black/80 backdrop-blur-md items-center justify-center p-4";
    modal.innerHTML =
      '<div class="w-full max-w-lg rounded-2xl bg-surface-container p-space-md flex flex-col gap-space-sm">' +
      '<div class="flex items-center justify-between"><h2 class="font-headline-sm text-headline-sm font-bold">Invitar jugador</h2>' +
      '<button type="button" data-space-close-modal="spaceInviteModal" class="w-8 h-8 rounded-full bg-surface-container-high text-on-surface">×</button></div>' +
      '<input id="spaceInviteSearch" class="w-full rounded-xl bg-surface-container-lowest p-3 text-on-surface outline-none" placeholder="Buscar por nombre o @usuario" />' +
      '<div id="spaceInviteResults" class="flex flex-col gap-2 max-h-64 overflow-y-auto"></div></div>';
    document.body.appendChild(modal);
  }

  function ensureSettingsModal() {
    if (document.getElementById("spaceSettingsModal")) return;
    var modal = document.createElement("div");
    modal.id = "spaceSettingsModal";
    modal.className = "hidden fixed inset-0 z-[70] bg-black/80 backdrop-blur-md items-center justify-center p-4";
    modal.innerHTML =
      '<form id="spaceSettingsForm" class="w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-2xl bg-surface-container p-space-md flex flex-col gap-space-sm">' +
      '<div class="flex items-center justify-between"><h2 class="font-headline-sm text-headline-sm font-bold">Configurar espacio</h2>' +
      '<button type="button" data-space-close-modal="spaceSettingsModal" class="w-8 h-8 rounded-full bg-surface-container-high text-on-surface">×</button></div>' +
      '<label class="font-label-sm text-label-sm text-on-surface-variant">Nombre</label><input name="name" maxlength="80" class="rounded-xl bg-surface-container-lowest p-3 text-on-surface outline-none" />' +
      '<label class="font-label-sm text-label-sm text-on-surface-variant">Descripción</label><textarea name="description" maxlength="600" rows="3" class="rounded-xl bg-surface-container-lowest p-3 text-on-surface outline-none"></textarea>' +
      '<div class="grid grid-cols-2 gap-2"><div><label class="font-label-sm text-label-sm text-on-surface-variant">Privacidad</label><select name="visibility" class="w-full rounded-xl bg-surface-container-lowest p-3 text-on-surface"><option value="public">Público</option><option value="private">Privado</option></select></div>' +
      '<div><label class="font-label-sm text-label-sm text-on-surface-variant">Ingreso</label><select name="join_mode" class="w-full rounded-xl bg-surface-container-lowest p-3 text-on-surface"><option value="open">Libre</option><option value="request">Solicitud</option><option value="invite">Invitación</option></select></div></div>' +
      '<label class="font-label-sm text-label-sm text-on-surface-variant">Reglas</label><textarea name="rules" rows="4" class="rounded-xl bg-surface-container-lowest p-3 text-on-surface outline-none"></textarea>' +
      '<button type="submit" class="py-3 rounded-xl bg-primary text-on-primary font-label-lg text-label-lg font-bold">Guardar cambios</button>' +
      '<button type="button" data-space-delete class="py-2.5 rounded-xl bg-error-container/40 text-error font-label-md text-label-md font-bold">Eliminar espacio</button></form>';
    document.body.appendChild(modal);
  }

  function openModal(id) {
    var modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.remove("hidden");
    modal.classList.add("flex");
    modal.style.position = "fixed";
    modal.style.inset = "0";
    modal.style.zIndex = "9999";
    modal.style.display = "flex";
    modal.style.alignItems = "center";
    modal.style.justifyContent = "center";
    modal.style.padding = "16px";
    modal.style.background = "rgba(0,0,0,0.82)";
    var card = modal.firstElementChild;
    if (card) {
      card.style.position = "relative";
      card.style.zIndex = "1";
      card.style.background = "#1f1f24";
      card.style.border = "1px solid rgba(255,255,255,0.12)";
      card.style.borderRadius = "16px";
      card.style.boxShadow = "0 24px 60px rgba(0,0,0,0.65)";
    }
  }

  function closeModal(id) {
    var modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.add("hidden");
    modal.style.display = "none";
    modal.classList.remove("flex");
  }

  function openSettings() {
    ensureSettingsModal();
    var space = spaceState.space;
    if (!space) return;
    var form = document.getElementById("spaceSettingsForm");
    if (!form) return;
    form.elements.name.value = space.name || "";
    form.elements.description.value = space.description || "";
    form.elements.visibility.value = space.visibility || "public";
    form.elements.join_mode.value = space.join_mode || "open";
    form.elements.rules.value = space.rules || "";
    openModal("spaceSettingsModal");
  }

  function openInvite() {
    ensureInviteModal();
    var results = document.getElementById("spaceInviteResults");
    if (results) results.innerHTML = "";
    openModal("spaceInviteModal");
  }

  function applySpaceVisibility(value) {
    var hiddenVisibility = document.getElementById("privacyInput");
    if (hiddenVisibility) hiddenVisibility.value = value;
    var pub = document.getElementById("cardPublic");
    var priv = document.getElementById("cardPrivate");
    if (pub && priv) {
      pub.className = "cursor-pointer rounded-xl p-3 transition-all flex flex-col justify-between " + (value === "public" ? "bg-surface-container-high shadow-md" : "bg-surface-container opacity-80");
      priv.className = "cursor-pointer rounded-xl p-3 transition-all flex flex-col justify-between " + (value === "private" ? "bg-surface-container-high shadow-md" : "bg-surface-container opacity-80");
      var checkPub = document.getElementById("checkPublic");
      var checkPriv = document.getElementById("checkPrivate");
      if (checkPub) checkPub.innerHTML = value === "public" ? '<span class="material-symbols-outlined text-on-primary text-[12px] font-bold">check</span>' : "";
      if (checkPriv) checkPriv.innerHTML = value === "private" ? '<span class="material-symbols-outlined text-on-primary text-[12px] font-bold">check</span>' : "";
    }
  }

  function createSpaceFromForm(kind) {
    var payload = { kind: kind };
    document.querySelectorAll("[data-field]").forEach(function (field) {
      var name = field.getAttribute("data-field");
      if (field.type === "radio" && !field.checked) return;
      if (field.type === "hidden" || field.tagName === "INPUT" || field.tagName === "TEXTAREA") {
        payload[name] = field.value;
      }
    });
    var visibility = document.querySelector("[data-field='visibility']");
    if (visibility) payload.visibility = visibility.value;
    var admission = document.querySelector('input[name="admission_mode"]:checked, input[name="admission"]:checked');
    if (admission) {
      var joinModes = { free: "open", captains: "open", pvp: "request", questions: "request", private: "invite", invite: "invite" };
      payload.join_mode = joinModes[admission.value] || "request";
      if (admission.value === "private" || admission.value === "invite") payload.visibility = "private";
    }
    var category = document.querySelector("[data-field='category']");
    if (category) payload.category = category.value;
    var region = document.querySelector(".region-btn.bg-surface-container");
    if (region) {
      var regionLabel = region.querySelector(".font-headline-sm");
      payload.region = regionLabel ? regionLabel.textContent.trim() : (region.getAttribute("data-val") || region.textContent.trim());
    }
    var kd = document.querySelector(".kd-btn.bg-surface-container");
    if (kd) payload.min_kd = parseFloat((kd.getAttribute("data-kd") || "0").replace("+", "")) || 0;
    var spec = document.querySelector(".spec-chip.bg-primary-container");
    if (spec) {
      var specClone = spec.cloneNode(true);
      specClone.querySelectorAll(".material-symbols-outlined").forEach(function (icon) { icon.remove(); });
      payload.category = payload.category || specClone.textContent.replace(/\s+/g, " ").trim();
    }
    var rules = [];
    document.querySelectorAll(".rule-chip.active, .rule-chip.bg-surface-container-high").forEach(function (chip) {
      var clone = chip.cloneNode(true);
      clone.querySelectorAll(".material-symbols-outlined").forEach(function (icon) { icon.remove(); });
      var text = clone.textContent.replace(/\s+/g, " ").trim();
      if (text) rules.push(text);
    });
    var custom = document.getElementById("customRuleInput");
    if (custom && custom.value.trim()) rules.push(custom.value.trim());
    if (rules.length) payload.rules = rules.join("\n");
    if (payload.tag) payload.tag = String(payload.tag).replace(/[^A-Za-z0-9]/g, "").toUpperCase();
    if (!payload.name || !String(payload.name).trim()) {
      showToast("Escribe un nombre para el espacio");
      return;
    }
    send("stitch:space-create", { space: payload });
  }

  function handleSpaceClick(event) {
    var target = event.target;
    var edit = target.closest("[data-profile-edit]");
    if (edit) {
      event.preventDefault();
      send("stitch:profile-edit", { kind: edit.getAttribute("data-profile-edit") });
      return;
    }
    if (target.closest("[data-space-delete]")) {
      event.preventDefault();
      if (window.confirm("¿Eliminar este espacio y todo su contenido? Esta acción no se puede deshacer.")) {
        send("stitch:space-delete");
      }
      return;
    }
    var close = target.closest("[data-space-close-modal]");
    if (close) {
      event.preventDefault();
      closeModal(close.getAttribute("data-space-close-modal"));
      return;
    }
    if (target.closest("[data-space-back]")) {
      event.preventDefault();
      go(spaceState.space ? spaceUrl(spaceState.space) : "/v2/grupos");
      return;
    }
    if (target.closest("[data-space-share]") || target.closest("[data-space-copy]")) {
      event.preventDefault();
      var sharePath = spaceState.space ? spaceUrl(spaceState.space) : window.location.pathname;
      var shareUrl = window.location.origin + sharePath;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(shareUrl).then(function () { showToast("Enlace copiado"); }).catch(function () { showToast(shareUrl); });
      } else {
        showToast(shareUrl);
      }
      return;
    }
    if (target.closest("[data-space-copy-id]")) {
      event.preventDefault();
      if (spaceState.space && navigator.clipboard) navigator.clipboard.writeText(String(spaceState.space.id));
      showToast("ID copiado");
      return;
    }
    if (target.closest("[data-space-menu]")) {
      event.preventDefault();
      var menu = document.getElementById(target.closest("[data-space-menu]").getAttribute("data-space-menu"));
      if (menu) menu.classList.toggle("hidden");
      return;
    }
    if (target.closest("[data-space-options]")) {
      event.preventDefault();
      if (spaceState.space && spaceState.space.can_manage) openSettings();
      else showToast("Las opciones de administración son para el staff del espacio");
      return;
    }
    var category = target.closest(".category-chip");
    if (category) {
      event.preventDefault();
      document.querySelectorAll(".category-chip").forEach(function (chip) {
        chip.className = "category-chip flex-shrink-0 px-4 py-2 rounded-full font-label-md text-label-md transition-all duration-200 bg-surface-container text-on-surface-variant";
      });
      category.className = "category-chip flex-shrink-0 px-4 py-2 rounded-full font-label-md text-label-md transition-all duration-200 bg-tertiary-container text-on-tertiary-container shadow-[0_0_12px_rgba(41,193,223,0.3)]";
      var hiddenCategory = document.getElementById("selectedCategoryInput");
      if (hiddenCategory) hiddenCategory.value = category.textContent.replace(/[^\wÁÉÍÓÚáéíóúñÑ& ]/g, "").trim();
      return;
    }
    var rule = target.closest(".rule-chip");
    if (rule) {
      event.preventDefault();
      var on = !rule.classList.contains("active");
      rule.classList.toggle("active", on);
      rule.classList.toggle("bg-surface-container-high", on);
      rule.classList.toggle("bg-surface-container", !on);
      rule.classList.toggle("text-on-surface", on);
      rule.classList.toggle("text-outline", !on);
      var icon = rule.querySelector(".material-symbols-outlined");
      if (icon) icon.textContent = on ? "check" : "add";
      return;
    }
    var visibility = target.closest("[data-space-visibility]");
    if (visibility) {
      event.preventDefault();
      applySpaceVisibility(visibility.getAttribute("data-space-visibility"));
      return;
    }
    var admissionCard = target.closest(".admission-card");
    if (admissionCard) {
      event.preventDefault();
      var admissionRadio = admissionCard.querySelector('input[type="radio"]');
      if (admissionRadio) admissionRadio.checked = true;
      if (admissionRadio && admissionRadio.value === "invite") applySpaceVisibility("private");
      document.querySelectorAll(".admission-card").forEach(function (card) {
        var on = card === admissionCard;
        card.classList.toggle("bg-surface-container", on);
        card.classList.toggle("bg-surface-container-lowest", !on);
        card.classList.toggle("opacity-70", !on);
      });
      return;
    }
    var region = target.closest(".region-btn");
    if (region) {
      event.preventDefault();
      document.querySelectorAll(".region-btn").forEach(function (button) {
        button.classList.remove("bg-surface-container");
        button.classList.add("bg-surface-container-lowest", "opacity-70");
      });
      region.classList.remove("bg-surface-container-lowest", "opacity-70");
      region.classList.add("bg-surface-container");
      return;
    }
    var kd = target.closest(".kd-btn");
    if (kd) {
      event.preventDefault();
      document.querySelectorAll(".kd-btn").forEach(function (button) {
        button.className = "kd-btn py-2 rounded-lg bg-surface-container-lowest text-on-surface-variant font-label-md text-label-md";
      });
      kd.className = "kd-btn py-2 rounded-lg bg-surface-container text-primary font-headline-sm text-headline-sm shadow-sm";
      return;
    }
    var spec = target.closest(".spec-chip");
    if (spec) {
      event.preventDefault();
      document.querySelectorAll(".spec-chip").forEach(function (button) {
        button.className = "spec-chip px-3.5 py-2 rounded-lg bg-surface-container-lowest text-on-surface-variant hover:text-on-surface font-label-md text-label-md shrink-0 flex items-center gap-1.5 shadow-sm";
      });
      spec.className = "spec-chip px-3.5 py-2 rounded-lg bg-primary-container text-on-primary font-label-md text-label-md shrink-0 flex items-center gap-1.5 shadow-sm";
      return;
    }
    var create = target.closest("[data-space-create]");
    if (create) {
      event.preventDefault();
      createSpaceFromForm(create.getAttribute("data-space-create"));
      return;
    }
    var open = target.closest("[data-space-open]");
    if (open) {
      event.preventDefault();
      var kind = open.getAttribute("data-space-kind") || "group";
      go("/v2/" + (kind === "clan" ? "clanes" : "grupos") + "/" + open.getAttribute("data-space-open"));
      return;
    }
    var join = target.closest("[data-space-join]");
    if (join) {
      event.preventDefault();
      send("stitch:space-join", { spaceId: Number(join.getAttribute("data-space-join")) });
      return;
    }
    var chat = target.closest("[data-space-chat]");
    if (chat) {
      event.preventDefault();
      var chatKind = chat.getAttribute("data-space-kind") || "group";
      go("/v2/" + (chatKind === "clan" ? "clanes" : "grupos") + "/" + chat.getAttribute("data-space-chat") + "/chat");
      return;
    }
    if (target.closest("[data-space-reset]")) {
      event.preventDefault();
      spaceState.filter = "all";
      spaceState.q = "";
      var search = document.getElementById("clanSearchInput");
      if (search) search.value = "";
      document.querySelectorAll(".chip-filter").forEach(function (chip) {
        chip.classList.toggle("active", chip.getAttribute("data-filter") === "all");
      });
      renderSpaces();
      return;
    }
    var filter = target.closest(".chip-filter");
    if (filter) {
      event.preventDefault();
      spaceState.filter = filter.getAttribute("data-filter") || "all";
      document.querySelectorAll(".chip-filter").forEach(function (chip) { chip.classList.remove("active"); });
      filter.classList.add("active");
      renderSpaces();
      return;
    }
    if (target.closest("#createPostFab")) {
      event.preventDefault();
      ensurePostModal();
      openModal("spacePostModal");
      return;
    }
    if (target.closest("#btn-admin-modal")) {
      event.preventDefault();
      openSettings();
      return;
    }
    if (target.closest("#btn-invite") || target.closest("#btn-copy-invite")) {
      event.preventDefault();
      openInvite();
      return;
    }
    var inviteUser = target.closest("[data-space-invite-user]");
    if (inviteUser) {
      event.preventDefault();
      send("stitch:space-invite", { userId: Number(inviteUser.getAttribute("data-space-invite-user")) });
      return;
    }
    if (target.closest("#send-message-btn") || target.closest("#send-btn")) {
      event.preventDefault();
      var sendInput = document.getElementById("chat-input-field") || document.getElementById("chat-input");
      if (sendInput && sendInput.value.trim()) {
        send("stitch:space-message", { body: sendInput.value.trim() });
        sendInput.value = "";
      }
      return;
    }
    var application = target.closest("[data-space-application]");
    if (application) {
      event.preventDefault();
      send("stitch:space-application", {
        applicationId: Number(application.getAttribute("data-space-application")),
        status: application.getAttribute("data-space-application-status"),
      });
      return;
    }
    var kick = target.closest("[data-space-kick]");
    if (kick) {
      event.preventDefault();
      send("stitch:space-kick", { userId: Number(kick.getAttribute("data-space-kick")) });
      return;
    }
    var tab = target.closest("[data-group-tab]");
    if (tab) {
      event.preventDefault();
      var name = tab.getAttribute("data-group-tab");
      ["posts", "members", "rules"].forEach(function (panel) {
        var el = document.getElementById("groupPanel" + panel.charAt(0).toUpperCase() + panel.slice(1));
        if (el) el.classList.toggle("hidden", panel !== name);
      });
      document.querySelectorAll("[data-group-tab]").forEach(function (button) {
        button.classList.toggle("bg-surface-container", button === tab);
        button.classList.toggle("text-primary", button === tab);
        button.classList.toggle("text-on-surface-variant", button !== tab);
      });
      var fab = document.getElementById("createPostFab");
      if (fab) fab.classList.toggle("hidden", name !== "posts" || !spaceState.space || !spaceState.space.is_member);
      return;
    }
    var clanTab = target.closest("[data-clan-tab]");
    if (clanTab) {
      event.preventDefault();
      var clanName = clanTab.getAttribute("data-clan-tab");
      ["chat", "members", "requests", "rules"].forEach(function (panel) {
        var el = document.getElementById("tab-" + panel);
        if (el) el.classList.toggle("hidden", panel !== clanName);
      });
      document.querySelectorAll("[data-clan-tab]").forEach(function (button) {
        var active = button === clanTab;
        button.classList.toggle("bg-primary", active);
        button.classList.toggle("text-on-primary", active);
        button.classList.toggle("bg-surface-container", !active);
        button.classList.toggle("text-on-surface-variant", !active);
      });
      return;
    }
  }

  function handleSpaceInput(event) {
    var input = event.target;
    if (input.id === "clanSearchInput") {
      spaceState.q = input.value || "";
      renderSpaces();
    }
    if (input.id === "spaceInviteSearch") {
      send("stitch:space-user-search", { q: input.value || "" });
    }
  }

  function handleSpaceChange(event) {
    var select = event.target.closest("[data-role-select]");
    if (select) {
      send("stitch:space-role", { userId: Number(select.getAttribute("data-role-select")), role: select.value });
    }
  }

  function handleSpaceSubmit(event) {
    var form = event.target;
    if (form.id === "spacePostForm") {
      event.preventDefault();
      var body = document.getElementById("spacePostBody");
      if (body && body.value.trim()) send("stitch:space-post", { body: body.value.trim() });
      return;
    }
    if (form.id === "spaceSettingsForm") {
      event.preventDefault();
      var data = {};
      ["name", "description", "visibility", "join_mode", "rules"].forEach(function (field) {
        if (form.elements[field]) data[field] = form.elements[field].value;
      });
      send("stitch:space-update", { space: data });
      return;
    }
    if (form.id === "create-clan-form") {
      event.preventDefault();
      createSpaceFromForm("clan");
    }
  }

  function handleSpaceMessage(event) {
    if (page !== "space-chat" && page !== "space-clan" && page !== "space-group") return;
    var input = document.getElementById("chat-input-field") || document.getElementById("chat-input");
    if (event.key === "Enter" && !event.shiftKey && input === event.target) {
      event.preventDefault();
      if (input.value.trim()) {
        send("stitch:space-message", { body: input.value.trim() });
        input.value = "";
      }
    }
  }

  document.addEventListener("click", function (event) {
    var target = event.target;
    if (!(target instanceof Element)) return;

    var missionClaim = target.closest("[data-mission-claim]");
    if (missionClaim) {
      event.preventDefault();
      send("stitch:mission-claim", { key: missionClaim.getAttribute("data-mission-claim") });
      return;
    }
    var rewardRedeem = target.closest("[data-reward-redeem]");
    if (rewardRedeem) {
      event.preventDefault();
      send("stitch:reward-redeem", { id: Number(rewardRedeem.getAttribute("data-reward-redeem")) });
      return;
    }

    var storyButton = target.closest("[data-story-id]");
    if (storyButton) {
      event.preventDefault();
      var storyId = Number(storyButton.getAttribute("data-story-id"));
      openStory(lastStories.find(function (item) { return Number(item.id) === storyId; }));
      return;
    }
    if (target.closest("#send-msg-btn")) {
      event.preventDefault();
      sendChatMessage();
      return;
    }
    if (target.closest("#chat-attach-btn")) {
      event.preventDefault();
      showToast("Adjuntos: pendiente de habilitar el almacenamiento de chat");
      return;
    }
    if (target.closest("#chat-mic-btn")) {
      event.preventDefault();
      showToast("Notas de voz: pendiente de proveedor de audio");
      return;
    }
    if (target.closest("#emoji-trigger")) {
      event.preventDefault();
      insertChatText("🔥 ");
      return;
    }
    if (target.closest("#shortcut-code-btn")) {
      event.preventDefault();
      insertChatText("Código de sala: ");
      return;
    }
    if (target.closest("#chip-sala")) {
      event.preventDefault();
      insertChatText("Clave de Sala FF: 49821 // Pass: 7788");
      return;
    }
    if (target.closest("#chip-ready")) {
      event.preventDefault();
      insertChatText("¡Listo bro, ya estoy conectado en la sala de espera!");
      return;
    }
    if (target.closest("#chip-discord")) {
      event.preventDefault();
      insertChatText("Entren al canal de voz táctico de escuadra 🎧");
      return;
    }
    if (target.closest("#quick-challenge-btn") || target.closest("#chat-challenge-menu")) {
      event.preventDefault();
      insertChatText("⚔️ ¡Te reto formalmente a un 1v1 a headshots en Duelo de Escuadras!");
      return;
    }
    if (target.closest("#menu-toggle-btn")) {
      event.preventDefault();
      var menu = document.getElementById("chat-context-menu");
      if (menu) menu.classList.toggle("hidden");
      return;
    }
    if (target.closest("#chat-view-profile")) {
      event.preventDefault();
      if (chatPeer && chatPeer.id) go("/v2/u/" + chatPeer.id);
      return;
    }
    if (target.closest("#chat-mute")) {
      event.preventDefault();
      showToast("Conversación silenciada");
      return;
    }
    var chatRow = target.closest("[data-chat-id]");
    if (chatRow) {
      event.preventDefault();
      go("/v2/chat/" + chatRow.getAttribute("data-chat-id"));
      return;
    }
    var person = target.closest("[data-person-id]");
    if (person) {
      event.preventDefault();
      send("stitch:chat-start", { id: Number(person.getAttribute("data-person-id")) });
      return;
    }
    if (target.closest("#chat-search-clear")) {
      event.preventDefault();
      var search = document.getElementById("chat-search");
      if (search) {
        search.value = "";
        search.dispatchEvent(new Event("input", { bubbles: true }));
        search.focus();
      }
      return;
    }
    if (target.closest("#new-chat-btn")) {
      event.preventDefault();
      var newSearch = document.getElementById("chat-search");
      if (newSearch) newSearch.focus();
      return;
    }

    if (target.closest("#btn-logout")) {
      event.preventDefault();
      toggleLogoutDialog(true);
      return;
    }
    if (target.closest("#btn-cancel-logout")) {
      event.preventDefault();
      toggleLogoutDialog(false);
      return;
    }
    if (target.closest("#btn-confirm-logout")) {
      event.preventDefault();
      toggleLogoutDialog(false);
      send("stitch:logout");
      return;
    }
    if (target.closest("#logout-dialog") && !target.closest("#logout-dialog > div")) {
      toggleLogoutDialog(false);
      return;
    }

    var back = target.closest("button, a");
    if (isBackControl(back)) {
      event.preventDefault();
      send("stitch:back");
      return;
    }

    var pill = target.closest(".filter-pill");
    if (pill) {
      event.preventDefault();
      document.querySelectorAll(".filter-pill").forEach(function (other) {
        other.className = "filter-pill shrink-0 px-4 py-2 rounded-full font-label-md text-label-md bg-surface-container hover:bg-surface-container-high text-on-surface-variant font-medium transition-all active:scale-95";
      });
      pill.className = "filter-pill shrink-0 px-4 py-2 rounded-full font-label-md text-label-md bg-gradient-to-r from-primary-container to-primary text-on-primary-container font-bold shadow-[0_0_14px_rgba(245,158,11,0.35)] transition-all active:scale-95";
      return;
    }

    var tabBtn = target.closest(".tab-btn");
    if (tabBtn) {
      event.preventDefault();
      var siblings = Array.from(tabBtn.parentElement?.querySelectorAll(".tab-btn") || []);
      if (tabBtn.hasAttribute("data-tab")) {
        siblings.forEach(function (other) {
          other.className = "tab-btn flex-1 flex flex-col items-center py-space-sm rounded-lg text-on-surface-variant hover:text-on-surface transition-all";
          other.setAttribute("aria-selected", "false");
        });
        tabBtn.className = "tab-btn flex-1 flex flex-col items-center py-space-sm rounded-lg bg-surface-container text-primary transition-all";
        tabBtn.setAttribute("aria-selected", "true");
      } else {
        siblings.forEach(function (other) {
          other.className = "tab-btn flex-1 py-2 px-3 rounded-lg font-label-md text-label-md bg-transparent text-on-surface-variant hover:text-on-surface hover:bg-surface-container/50 transition-all flex items-center justify-center gap-1.5";
        });
        tabBtn.className = "tab-btn flex-1 py-2 px-3 rounded-lg font-label-md text-label-md bg-gradient-to-r from-primary-container via-primary-fixed-dim to-primary text-on-primary-container shadow-[0_2px_12px_rgba(245,158,11,0.35)] transition-all flex items-center justify-center gap-1.5";
      }
      return;
    }

    var tabTrigger = target.closest(".tab-trigger");
    if (tabTrigger) {
      event.preventDefault();
      var panelId = tabTrigger.getAttribute("data-tab");
      document.querySelectorAll(".tab-trigger").forEach(function (other) {
        other.className = "tab-trigger flex-1 py-2.5 flex items-center justify-center gap-1.5 rounded-lg text-on-surface-variant hover:text-on-surface transition-all font-label-md text-label-md";
      });
      tabTrigger.className = "tab-trigger flex-1 py-2.5 flex items-center justify-center gap-1.5 rounded-lg bg-surface-container-high text-primary shadow-sm transition-all font-label-md text-label-md";
      document.querySelectorAll(".tab-panel").forEach(function (panel) {
        panel.classList.toggle("hidden", panel.id !== "panel-" + panelId);
      });
      return;
    }

    var plan = target.closest(".plan-card");
    if (plan) {
      event.preventDefault();
      document.querySelectorAll(".plan-card").forEach(function (other) {
        other.classList.remove("selected-plan", "bg-surface-container-high", "shadow-[0_0_20px_rgba(245,158,11,0.22)]");
        other.classList.add("bg-surface-container-low");
      });
      plan.classList.remove("bg-surface-container-low");
      plan.classList.add("selected-plan", "bg-surface-container-high", "shadow-[0_0_20px_rgba(245,158,11,0.22)]");
      return;
    }

    var tool = target.closest(".tool-card");
    if (tool) {
      event.preventDefault();
      var toolMessages = {
        uid: "Abriendo Consultas UID...",
        nick: "Abriendo Generador de Nick...",
        fps: "Iniciando Optimizador de FPS...",
        cache: "Analizando caché del dispositivo...",
      };
      setLocalToast(toolMessages[tool.getAttribute("data-tool")] || "Herramienta lista");
      return;
    }

    var service = target.closest(".service-card");
    if (service) {
      event.preventDefault();
      setLocalToast("Abriendo " + (service.getAttribute("data-service") || "servicio") + "...");
      return;
    }

    if (target.closest("#toggle-search-btn")) {
      event.preventDefault();
      var searchBar = document.getElementById("directory-search-bar");
      if (searchBar) searchBar.classList.toggle("hidden");
      return;
    }

    if (target.closest("#clear-search-btn")) {
      event.preventDefault();
      var searchInput = document.getElementById("directory-search-input");
      if (searchInput) {
        searchInput.value = "";
        filterList(searchInput, "#directory-list > *");
      }
      return;
    }

    var tab = target.closest("#tab-todo, #tab-amigos, #tab-siguiendo, #tab-clanes");
    if (tab) {
      activateTab(tab);
      return;
    }

    if (target.closest("#markAllReadBtn")) {
      event.preventDefault();
      markAllRead();
      return;
    }

    if (target.closest("#claim-btn")) {
      event.preventDefault();
      send("stitch:claim", { key: "d_explorador" });
      return;
    }

    var post = target.closest("[data-post-id]");
    if (post) {
      var actionButton = target.closest("button");
      var glyph = actionButton && actionButton.querySelector(".material-symbols-outlined");
      var icon = glyph ? (glyph.textContent || "").trim() : "";
      var action = icon === "favorite" ? "like" : icon === "chat_bubble" ? "comments" : icon === "bookmark" ? "save" : icon === "share" ? "share" : "";
      if (action) {
        event.preventDefault();
        var postId = Number(post.getAttribute("data-post-id"));
        if (action === "comments") {
          go("/v2/p/" + postId);
        } else {
          send("stitch:post-action", { postId: postId, action: action });
        }
        return;
      }
    }

    if (target.closest("#btn-follow")) {
      event.preventDefault();
      send("stitch:follow", { id: currentProfileId || (user && user.id) });
      return;
    }

    if (target.closest("#compare-btn")) {
      event.preventDefault();
      showToast("Comparador de planes listo");
      return;
    }

    var pathElement = target.closest("[data-path]");
    if (pathElement) {
      event.preventDefault();
      var path = pathElement.getAttribute("data-path");
      var privatePaths = ["crear-publicacion", "mensajes", "notificaciones", "perfil", "perfil-propio", "cuenta", "historial", "api-reventa", "api-reseller", "ajustes-privacidad", "ajustes-notificaciones", "ajustes-apariencia", "ajustes-seguridad", "admin", "admin-dashboard", "admin-apps", "admin-usuarios", "admin-moderacion", "dashboard", "dashboard-general", "catalogo-de-aplicaciones", "usuarios", "usuarios-y-uids", "moderacion", "moderacion-y-reportes", "roles-y-permisos", "auditoria-y-logs", "configuracion-global", "billetera-gamer-y-retiros", "retiro-fondos", "seguridad", "editar-perfil", "perfil-potenciador"];
      if (path === "billetera" && !user) {
        go("/v2/entrar");
      } else if (!user && privatePaths.indexOf(path) !== -1) {
        go("/v2/entrar");
      } else if (path === "perfil" || path === "perfil-propio") {
        go("/v2/u/" + user.id);
      } else {
        go(routes[path] || "/v2");
      }
      return;
    }

    var anchor = target.closest('a[href^="#"]');
    if (anchor) event.preventDefault();
  });


  document.addEventListener("click", handleSpaceClick);
  document.addEventListener("input", handleSpaceInput);
  document.addEventListener("change", handleSpaceChange);
  document.addEventListener("submit", handleSpaceSubmit);
  document.addEventListener("keydown", handleSpaceMessage);

  document.addEventListener("input", function (event) {
    var input = event.target;
    if (!(input instanceof HTMLInputElement)) return;
    if (input.id === "directory-search-input") filterList(input, "#directory-list > *");
    if (input.id === "griid-search-input") filterList(input, "main article, main [data-searchable]");
    if (input.id === "chat-search") {
      var clear = document.getElementById("chat-search-clear");
      if (clear) clear.classList.toggle("hidden", !input.value.trim());
      var term = input.value.trim();
      document.querySelectorAll("[data-chat-row]").forEach(function (row) {
        row.style.display = !term || (row.textContent || "").toLowerCase().indexOf(term.toLowerCase()) !== -1 ? "" : "none";
      });
      send("stitch:chat-search", { q: term });
    }
  });

  document.addEventListener("submit", function (event) {
    event.preventDefault();
    send("stitch:submit", { page: page });
  });

  function handleParentMessage(data) {
    data = data || {};
    if (data.type === "stitch:user") applyUser(data.user);
    if (data.type === "stitch:home") applyHome(data.payload);
    if (data.type === "stitch:wallet") applyWallet(data.wallet);
    if (data.type === "stitch:account") applyAccount(data);
    if (data.type === "stitch:profile") applyProfile(data);
    if (data.type === "stitch:missions") applyMissions(data);
    if (data.type === "stitch:rewards") applyRewards(data);
    if (data.type === "stitch:reward-ok") {
      showToast("Recompensa canjeada");
      var status = document.getElementById("rewards-status");
      if (status) status.textContent = "Saldo actualizado";
    }
    if (data.type === "stitch:reward-error") {
      var rewardStatus = document.getElementById("rewards-status");
      if (rewardStatus) rewardStatus.textContent = data.message || "No se pudo canjear.";
      showToast(data.message || "No se pudo canjear la recompensa");
    }

    if (data.type === "stitch:stories") renderStories(data.items);
    if (data.type === "stitch:notifications") applyNotifications(data.items, data.unread);
    if (data.type === "stitch:notifications-error") {
      var notificationsList = document.getElementById("notificationsList");
      if (notificationsList) {
        notificationsList.innerHTML =
          '<div class="rounded-xl bg-surface-container-low p-6 text-center text-on-surface-variant font-body-md text-body-md">No se pudieron cargar las notificaciones.</div>';
      }
    }
    if (data.type === "stitch:chat-loading") setChatState("Cargando mensajes...");
    if (data.type === "stitch:chat-error") setChatState(data.message || "No se pudo cargar la conversación.", true);
    if (data.type === "stitch:chat") applyChatMessages(data);
    if (data.type === "stitch:chat-conversations") {
      applyChatConversations(data.items, data.currentId, document.getElementById("chat-search")?.value || "");
    }
    if (data.type === "stitch:chat-people") applyChatPeople(data.items);
    if (data.type === "stitch:chat-inbox-error") setInboxState("No se pudieron cargar tus conversaciones. Intenta de nuevo.");
    if (data.type === "stitch:chat-sent") {
      var chatInput = document.getElementById("chat-input");
      if (chatInput) chatInput.placeholder = "Escribe un mensaje táctico...";
    }
    if (data.type === "stitch:chat-send-error") {
      var failedInput = document.getElementById("chat-input");
      if (failedInput) {
        failedInput.value = data.body || "";
        failedInput.placeholder = "Escribe un mensaje táctico...";
      }
      showToast(data.message || "No se pudo enviar el mensaje");
    }
    if (data.type === "stitch:claim-ok") {
      var points = document.getElementById("total-points");
      if (points) {
        var current = Number((points.textContent || "0").replace(/[^\d]/g, "")) || 0;
        points.textContent = (current + (Number(data.credits) || 0)).toLocaleString("es-CO");
      }
      var claim = document.getElementById("claim-btn");
      if (claim) {
        claim.className = "shrink-0 flex items-center gap-1 bg-surface-container-highest text-on-surface-variant px-3 py-2 rounded-lg";
        claim.textContent = "Cobrado";
      }
      showToast("Recompensa reclamada");
    }
    if (data.type === "stitch:post-state") {
      var updated = document.querySelector('[data-post-id="' + Number(data.postId) + '"]');
      var state = data.state || {};
      if (updated && data.action === "like") {
        setButtonCount(updated, "favorite", state.likes);
        var heart = iconButton(updated, "favorite");
        var heartGlyph = heart && heart.querySelector(".material-symbols-outlined");
        if (heartGlyph) heartGlyph.classList.toggle("text-error", Boolean(state.liked));
      }
      if (updated && data.action === "save") {
        var saveButton = iconButton(updated, "bookmark");
        var saveGlyph = saveButton && saveButton.querySelector(".material-symbols-outlined");
        if (saveGlyph) saveGlyph.classList.toggle("text-primary", Boolean(state.saved));
      }
      return;
    }
    if (data.type === "stitch:follow-state") {
      var button = document.getElementById("btn-follow");
      var text = document.getElementById("follow-text");
      if (text) text.textContent = data.following ? "Siguiendo" : "Seguir";
      if (button) button.classList.toggle("bg-primary-container", !data.following);
    }
    if (data.type === "stitch:spaces") applySpaces(data.items);
    if (data.type === "stitch:space") applySpace(data.space);
    if (data.type === "stitch:space-chat") applySpaceChat(data);
    if (data.type === "stitch:spaces-error" || data.type === "stitch:space-error" || data.type === "stitch:space-chat-error") {
      showToast(data.message || "No se pudo cargar el espacio");
      if (data.type === "stitch:spaces-error") { spaceState.items = []; renderSpaces(); }
      if (data.type !== "stitch:spaces-error") {
        document.querySelectorAll("[data-space-sample]").forEach(function (node) { node.remove(); });
        var spaceMain = document.querySelector("main");
        if (spaceMain) {
          spaceMain.innerHTML = '<div class="p-6 m-4 rounded-2xl bg-surface-container text-center flex flex-col gap-3"><span class="material-symbols-outlined text-[40px] text-on-surface-variant">search_off</span><h2 class="font-headline-sm text-headline-sm font-bold">Espacio no encontrado</h2><p class="font-body-md text-body-md text-on-surface-variant">Este grupo o clan no existe o ya no está disponible.</p><a class="py-3 rounded-xl bg-primary text-on-primary font-label-md text-label-md font-bold" href="/v2/grupos">Volver a grupos</a></div>';
        }
      }
    }
    if (data.type === "stitch:space-user-results") {
      var results = document.getElementById("spaceInviteResults");
      if (results) {
        var people = data.items || [];
        results.innerHTML = people.length ? people.map(function (person) {
          return '<button type="button" class="p-2 rounded-xl bg-surface-container-low flex items-center gap-2 text-left" data-space-invite-user="' + person.id + '">' +
            '<img class="w-8 h-8 rounded-full object-cover" src="' + (person.avatarUrl || "/v2/assets/stitch/original/0ad60c3c7a48c1298434.jpg") + '" alt="" />' +
            '<span class="font-label-md text-label-md">' + (person.display_name || person.handle || "Jugador") + "</span></button>";
        }).join("") : '<p class="font-body-sm text-body-sm text-on-surface-variant">Sin resultados.</p>';
      }
    }
    if (data.type === "stitch:space-post-ok") {
      closeModal("spacePostModal");
      var postBody = document.getElementById("spacePostBody");
      if (postBody) postBody.value = "";
      showToast("Publicación creada");
    }
    if (data.type === "stitch:space-message-ok") {
      var chatField = document.getElementById("chat-input-field") || document.getElementById("chat-input");
      if (chatField) chatField.value = "";
    }
    if (data.type === "stitch:space-invited") {
      closeModal("spaceInviteModal");
      showToast("Invitación enviada");
    }
    if (data.type === "stitch:toast") showToast(data.message || "Listo");
  }

  function setupParentPort() {
    var targetOrigin = parentTargetOrigin();
    if (!targetOrigin) return;
    if (typeof MessageChannel === "undefined") {
      try {
        window.parent.postMessage(
          { type: "stitch:channel-error", message: "Este navegador no admite el canal seguro." },
          targetOrigin
        );
      } catch (ignored) {}
      return;
    }
    try {
      var channel = new MessageChannel();
      parentPort = channel.port1;
      parentPort.onmessage = function (event) {
        handleParentMessage(event.data);
      };
      window.parent.postMessage({ type: "stitch:channel" }, targetOrigin, [channel.port2]);
      flushPending();
    } catch (error) {
      parentPort = null;
      try {
        window.parent.postMessage(
          { type: "stitch:channel-error", message: "No se pudo iniciar el canal seguro." },
          targetOrigin
        );
      } catch (ignored) {}
    }
  }

  setupParentPort();
  window.addEventListener("beforeunload", function () {
    if (parentPort) {
      parentPort.close();
      parentPort = null;
    }
  });

  normalizeBackControls();
  // Defer so page-specific listeners in scripts that follow this one are
  // registered before the parent answers the ready handshake.
  setTimeout(function () {
    send("stitch:ready");
  }, 0);
  setTimeout(function () {
    if (!user) applyUser(null);
  }, 120);
})();
