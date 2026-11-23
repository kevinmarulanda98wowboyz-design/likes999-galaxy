(function () {
  "use strict";

  var page = document.body.getAttribute("data-stitch-page") || "";
  var demoName = "Kevin999";
  var user = null;

  var routes = {
    inicio: "/v2",
    comunidad: "/v2/comunidad",
    explorar: "/v2/explorar",
    perfiles: "/v2/perfiles",
    perfil: "/v2/u/1",
    "perfil-propio": "/v2/u/1",
    notificaciones: "/v2/notificaciones",
    mensajes: "/v2/chat",
    "crear-publicacion": "/v2/comunidad",
    cuenta: "/v2/cuenta",
    "ajustes-privacidad": "/v2/ajustes",
    "ajustes-notificaciones": "/v2/ajustes",
    "ajustes-apariencia": "/v2/ajustes",
    "ajustes-seguridad": "/v2/ajustes",
    soporte: "/v2/soporte",
    recompensas: "/v2/recompensas",
    planes: "/v2/planes",
    misiones: "/v2/misiones",
    torneos: "/v2/torneos",
    herramientas: "/v2/herramientas",
    servicios: "/v2/servicios",
    directorio: "/v2/directorio",
    admin: "/v2/admin",
  };

  function send(type, detail) {
    var message = { type: type, page: page };
    if (detail) {
      Object.keys(detail).forEach(function (key) {
        message[key] = detail[key];
      });
    }
    parent.postMessage(message, "*");
  }

  function go(path) {
    if (path) send("stitch:navigate", { path: path });
  }

  function setAvatar() {
    if (!user || !user.avatarUrl) return;
    document.querySelectorAll('img[alt="Perfil"], img[alt="Profile"]').forEach(function (img) {
      img.src = user.avatarUrl;
      img.removeAttribute("srcset");
    });
  }

  function replaceDemoText(root) {
    if (!user) return;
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
      node.nodeValue = node.nodeValue.replace(new RegExp(demoName, "g"), user.displayName || demoName);
    });
  }

  function applyUser(next) {
    user = next || null;
    if (!user) return;
    setAvatar();
    replaceDemoText(document.body);

    var id = user.gameUid || String(user.id || "");
    document.querySelectorAll("*").forEach(function (el) {
      if (el.children.length !== 0) return;
      var text = (el.textContent || "").trim();
      if (text === "ID: 12345678") el.textContent = "ID: " + id;
      if (text === "12345678") el.textContent = id;
      if (text === "@kevin999") el.textContent = "@" + (user.handle || "griid");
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

  function applyPost(article, post) {
    if (!article || !post) return;
    var author = post.author || {};
    var avatar = article.querySelector("img[alt]");
    if (avatar && author.avatarUrl) avatar.src = author.avatarUrl;
    setLeafText(article, ".font-headline-sm, .font-label-lg", author.displayName || author.display_name || author.handle || "GRIID");
    var body = article.querySelector("p.font-body-md");
    if (body && post.body) body.textContent = post.body;
    var time = Array.from(article.querySelectorAll("span")).find(function (el) {
      return /^Hace /.test((el.textContent || "").trim());
    });
    if (time) time.textContent = relativeTime(post.created_at);
    var likeButton = article.querySelector("button .text-error")?.closest("button") || article.querySelector(".like-btn");
    var likeCount = likeButton?.querySelector("span:last-child");
    if (likeCount) likeCount.textContent = formatCount(post.likes);
    var commentButton = Array.from(article.querySelectorAll("button")).find(function (button) {
      return button.querySelector(".material-symbols-outlined")?.textContent.trim() === "chat_bubble";
    });
    var commentCount = commentButton?.querySelector("span:last-child");
    if (commentCount) commentCount.textContent = formatCount(post.comments_count);
    var media = article.querySelector("div.relative.w-full.h-56, div.relative.w-full.rounded-lg");
    if (media) {
      var source = post.media_url || post.clip_poster_url || "";
      if (!source) {
        media.remove();
      } else {
        var image = media.querySelector("img");
        if (image) image.src = source;
      }
    }
  }

  function applyHome(payload) {
    if (!payload) return;
    var balance = payload.wallet && payload.wallet.balance;
    if (typeof balance === "number") {
      document.querySelectorAll("span").forEach(function (span) {
        if (/^[\d,.]+ FF$/.test((span.textContent || "").trim())) {
          span.textContent = balance.toLocaleString("es-CO") + " FF";
        }
      });
    }
    if (payload.feed && payload.feed.length) {
      applyPost(document.querySelector("main article"), payload.feed[0]);
    }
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
      var actor = item.actor || {};
      var avatar = node.querySelector("img[alt]");
      if (avatar && actor.avatarUrl) avatar.src = actor.avatarUrl;
      setLeafText(node, ".font-headline-sm", actor.displayName || item.title || "GRIID");
      var body = node.querySelector("p.font-body-md");
      if (body) body.textContent = item.body || item.title || "";
      var time = Array.from(node.querySelectorAll("span")).find(function (el) {
        return /^Hace /.test((el.textContent || "").trim());
      });
      if (time) time.textContent = relativeTime(item.created_at);
      var icon = node.querySelector(".absolute.-bottom-1 .material-symbols-outlined");
      if (icon) {
        var icons = { mention: "alternate_email", comment: "chat_bubble", follow: "person_add", like: "favorite", system: "notifications" };
        icon.textContent = icons[item.kind] || "notifications";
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
    var peerAvatar = peer.avatarUrl || peer.avatar || "/v2/assets/stitch/logo.png";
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
    var template = list.querySelector('[data-chat-template="conversation"]');
    if (!template) return;
    list.querySelectorAll("[data-chat-row]").forEach(function (row) { row.remove(); });
    var term = (query || "").trim().toLowerCase();
    var visible = 0;
    (Array.isArray(items) ? items : []).forEach(function (conversation) {
      var peer = conversation.other || {};
      var name = peer.displayName || peer.display_name || "Jugador";
      var last = conversation.last_message ? conversation.last_message.body || "" : "Sin mensajes";
      if (term && (name + " " + last).toLowerCase().indexOf(term) === -1) return;
      var row = template.cloneNode(true);
      row.removeAttribute("data-chat-template");
      row.removeAttribute("class");
      row.className =
        "flex items-center gap-space-sm rounded-xl bg-surface-container p-3 shadow-md active:scale-[0.99] transition-all hover:bg-surface-container-high";
      row.setAttribute("data-chat-row", "");
      row.setAttribute("data-chat-id", String(conversation.id));
      row.href = "#";
      var avatar = row.querySelector("img");
      if (avatar) avatar.src = peer.avatarUrl || peer.avatar || "/v2/assets/stitch/logo.png";
      var nameEl = row.querySelector("[data-name]");
      if (nameEl) nameEl.textContent = name;
      var lastEl = row.querySelector("[data-last]");
      if (lastEl) lastEl.textContent = last;
      var timeEl = row.querySelector("[data-time]");
      if (timeEl) timeEl.textContent = relativeTime(conversation.updated_at);
      var unread = row.querySelector("[data-unread]");
      if (unread) {
        unread.textContent = String(conversation.unread || 0);
        unread.style.display = conversation.unread ? "" : "none";
      }
      if (String(conversation.id) === String(currentId || "")) {
        row.className += " ring-1 ring-primary/40";
      }
      list.appendChild(row);
      visible += 1;
    });
    if (!visible) setInboxState(term ? "No hay conversaciones que coincidan." : "Todavía no tienes conversaciones. Busca un jugador para empezar.");
    else setInboxState("");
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
      if (avatar) avatar.src = person.avatarUrl || person.avatar || "/v2/assets/stitch/logo.png";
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
    if (event.key === "Enter" && event.target instanceof HTMLInputElement && event.target.id === "chat-input") {
      event.preventDefault();
      sendChatMessage();
    }
  });

  document.addEventListener("click", function (event) {
    var target = event.target;
    if (!(target instanceof Element)) return;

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

    var back = target.closest("button");
    if (back && back.querySelector(".material-symbols-outlined")?.textContent.trim() === "chevron_left") {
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

    if (target.closest("#btn-follow")) {
      event.preventDefault();
      send("stitch:follow", { id: user && user.id });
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
      if (path === "perfil" || path === "perfil-propio") {
        go(user && user.id ? "/v2/u/" + user.id : "/v2/u/1");
      } else {
        go(routes[path] || "/v2");
      }
      return;
    }

    var anchor = target.closest('a[href^="#"]');
    if (anchor) event.preventDefault();
  });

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

  window.addEventListener("message", function (event) {
    if (event.source !== window.parent) return;
    var data = event.data || {};
    if (data.type === "stitch:user") applyUser(data.user);
    if (data.type === "stitch:home") applyHome(data.payload);
    if (data.type === "stitch:notifications") applyNotifications(data.items, data.unread);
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
    if (data.type === "stitch:follow-state") {
      var button = document.getElementById("btn-follow");
      var text = document.getElementById("follow-text");
      if (text) text.textContent = data.following ? "Siguiendo" : "Seguir";
      if (button) button.classList.toggle("bg-primary-container", !data.following);
    }
    if (data.type === "stitch:toast") showToast(data.message || "Listo");
  });

  send("stitch:ready");
})();
