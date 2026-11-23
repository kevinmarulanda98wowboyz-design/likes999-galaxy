import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, avatarFor, coverFor, type Conversation, type Space, type User } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import inicioHtml from "../stitch/inicio.html?raw";
import comunidadHtml from "../stitch/comunidad.html?raw";
import explorarHtml from "../stitch/explorar.html?raw";
import perfilesHtml from "../stitch/perfiles.html?raw";
import perfilPublicoHtml from "../stitch/perfil-publico.html?raw";
import recompensasHtml from "../stitch/recompensas.html?raw";
import billeteraHtml from "../stitch/billetera.html?raw";
import planesHtml from "../stitch/planes.html?raw";
import notificacionesHtml from "../stitch/notificaciones.html?raw";
import ajustesHtml from "../stitch/ajustes.html?raw";
import cuentaHtml from "../stitch/cuenta.html?raw";
import herramientasHtml from "../stitch/herramientas.html?raw";
import serviciosHtml from "../stitch/servicios.html?raw";
import directorioHtml from "../stitch/directorio.html?raw";
import misionesHtml from "../stitch/misiones.html?raw";
import torneosHtml from "../stitch/torneos.html?raw";
import soporteHtml from "../stitch/soporte.html?raw";
import adminHtml from "../stitch/admin.html?raw";
import chatHtml from "../stitch/chat.html?raw";
import chatInboxHtml from "../stitch/chat-inbox.html?raw";
import spacesHtml from "../stitch/grupos.html?raw";
import spaceCreateSelectorHtml from "../stitch/crear.html?raw";
import spaceCreateGroupHtml from "../stitch/crear-grupo.html?raw";
import spaceCreateClanHtml from "../stitch/crear-clan.html?raw";
import spaceGroupHtml from "../stitch/grupo.html?raw";
import spaceClanHtml from "../stitch/clan.html?raw";
import spaceChatHtml from "../stitch/space-chat.html?raw";
import responsiveHtml from "../stitch/responsive.html?raw";
import apiReventaHtml from "../stitch/api-reventa.html?raw";
import historialHtml from "../stitch/historial.html?raw";

export type StitchPage =
  | "inicio"
  | "comunidad"
  | "explorar"
  | "perfiles"
  | "perfil-publico"
  | "recompensas"
  | "billetera"
  | "planes"
  | "notificaciones"
  | "ajustes"
  | "cuenta"
  | "herramientas"
  | "servicios"
  | "directorio"
  | "misiones"
  | "torneos"
  | "soporte"
  | "admin"
  | "chat"
  | "chat-inbox"
  | "spaces"
  | "space-create-selector"
  | "space-create-group"
  | "space-create-clan"
  | "space-group"
  | "space-clan"
  | "space-chat"
  | "responsive"
  | "api-reventa"
  | "historial";

const PAGES: Record<StitchPage, string> = {
  inicio: inicioHtml,
  comunidad: comunidadHtml,
  explorar: explorarHtml,
  perfiles: perfilesHtml,
  "perfil-publico": perfilPublicoHtml,
  recompensas: recompensasHtml,
  billetera: billeteraHtml,
  planes: planesHtml,
  notificaciones: notificacionesHtml,
  ajustes: ajustesHtml,
  cuenta: cuentaHtml,
  herramientas: herramientasHtml,
  servicios: serviciosHtml,
  directorio: directorioHtml,
  misiones: misionesHtml,
  torneos: torneosHtml,
  soporte: soporteHtml,
  admin: adminHtml,
  chat: chatHtml,
  "chat-inbox": chatInboxHtml,
  spaces: spacesHtml,
  "space-create-selector": spaceCreateSelectorHtml,
  "space-create-group": spaceCreateGroupHtml,
  "space-create-clan": spaceCreateClanHtml,
  "space-group": spaceGroupHtml,
  "space-clan": spaceClanHtml,
  "space-chat": spaceChatHtml,
  responsive: responsiveHtml,
  "api-reventa": apiReventaHtml,
  historial: historialHtml,
};

type StitchMessage = {
  type?: string;
  path?: string;
  user?: User;
  following?: boolean;
  message?: string;
  key?: string;
  id?: number;
  payload?: unknown;
  items?: unknown[];
  unread?: number;
  conversation?: unknown;
  body?: string;
  q?: string;
  space?: Record<string, unknown>;
  spaceId?: number;
  userId?: number;
  role?: string;
  status?: string;
  applicationId?: number;
  kind?: string;
  api_key?: string;
  rotated?: boolean;
  name?: string;
};

function ProfileImageDialog({
  kind,
  current,
  onClose,
  onSaved,
}: {
  kind: "avatar" | "cover";
  current: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { refresh } = useSession();
  const { push } = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    inputRef.current?.click();
  }, []);

  const choose = (selected: File | null) => {
    if (!selected) return;
    if (!/^image\/(jpeg|png|webp|gif)$/.test(selected.type)) {
      push("Formato no válido. Usa JPG, PNG, WebP o GIF.", "error");
      return;
    }
    if (selected.size > 5 * 1024 * 1024) {
      push("La imagen supera 5 MB.", "error");
      return;
    }
    setFile(selected);
    setPreview(URL.createObjectURL(selected));
  };

  const confirm = async () => {
    if (!file) return;
    setBusy(true);
    try {
      const uploaded = await api.uploadImage(file);
      await api.updateAccount(kind === "avatar" ? { avatar_url: uploaded.url } : { cover_url: uploaded.url });
      await refresh();
      push(kind === "avatar" ? "Foto de perfil actualizada." : "Portada actualizada.", "success");
      onSaved();
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo guardar la imagen.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 90, background: "rgba(0,0,0,.78)", display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <div style={{ width: "min(420px, 100%)", background: "#17171b", border: "1px solid #3a3a42", borderRadius: 18, padding: 18, color: "#e5e1e4", boxShadow: "0 20px 60px rgba(0,0,0,.6)" }}>
        <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>{kind === "avatar" ? "Cambiar foto de perfil" : "Cambiar portada"}</h2>
        <p style={{ margin: "6px 0 14px", fontSize: 13, color: "#b9b3aa" }}>JPG, PNG, WebP o GIF. Máximo 5 MB.</p>
        <div style={{ height: kind === "avatar" ? 180 : 140, borderRadius: 14, overflow: "hidden", background: "#0e0e10", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <img src={preview || current} alt="" style={{ width: "100%", height: "100%", objectFit: kind === "avatar" ? "cover" : "cover" }} />
        </div>
        <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/webp,image/gif" style={{ display: "none" }} onChange={(event) => choose(event.target.files?.[0] || null)} />
        <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
          <button type="button" onClick={onClose} disabled={busy} style={{ flex: 1, padding: "10px 12px", borderRadius: 12, border: "1px solid #3a3a42", background: "transparent", color: "#e5e1e4", cursor: "pointer" }}>Cancelar</button>
          <button type="button" onClick={() => inputRef.current?.click()} disabled={busy} style={{ flex: 1, padding: "10px 12px", borderRadius: 12, border: "1px solid #3a3a42", background: "#232329", color: "#e5e1e4", cursor: "pointer" }}>Elegir otra</button>
          <button type="button" onClick={() => void confirm()} disabled={busy || !file} style={{ flex: 1, padding: "10px 12px", borderRadius: 12, border: 0, background: busy ? "#6b4b12" : "#f59e0b", color: "#1b1200", fontWeight: 700, cursor: "pointer" }}>{busy ? "Guardando..." : "Confirmar"}</button>
        </div>
      </div>
    </div>
  );
}

export function StitchFrame({ page }: { page: StitchPage }) {
  const { user, logout } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const { id } = useParams();
  const frameRef = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  const [profile, setProfile] = useState<User | null>(null);
  const [profileView, setProfileView] = useState<Awaited<ReturnType<typeof api.profile>> | null>(null);
  const [profileEdit, setProfileEdit] = useState<"avatar" | "cover" | null>(null);
  const srcDoc = useMemo(() => PAGES[page], [page]);
  const chatId = page === "chat" && id ? Number(id) : 0;
  const spaceId = (page === "space-group" || page === "space-clan" || page === "space-chat") && id ? Number(id) : 0;
  const spaceStateKind = page === "space-clan" ? "clan" : "group";
  const spaceKind = page === "space-clan" ? "clan" : page === "space-group" ? "group" : "";
  const searchTimer = useRef<number | undefined>(undefined);
  const backFallback = useMemo(() => {
    if (page === "space-chat") return spaceStateKind === "clan" ? `/clanes/${id ?? ""}` : `/grupos/${id ?? ""}`;
    if (page === "space-group") return "/grupos";
    if (page === "space-clan") return "/clanes";
    if (page === "space-create-group" || page === "space-create-clan") return "/crear";
    if (page === "space-create-selector" || page === "spaces") return "/comunidad";
    if (page === "perfil-publico") return "/perfiles";
    if (page === "perfiles") return "/comunidad";
    if (page === "ajustes" || page === "billetera" || page === "recompensas" || page === "admin" || page === "historial") return "/cuenta";
    if (page === "api-reventa") return "/ajustes";
    if (page === "soporte") return "/ajustes";
    if (page === "chat") return "/chat";
    return "/";
  }, [id, page, spaceStateKind]);

  const postChat = useCallback((data: Record<string, unknown>) => {
    frameRef.current?.contentWindow?.postMessage(data, "*");
  }, []);

  const chatPayload = useCallback((conversation: Conversation) => ({
    ...conversation,
    other: {
      ...conversation.other,
      displayName: conversation.other.display_name,
      avatarUrl: avatarFor(conversation.other),
    },
  }), []);

  const spacePayload = useCallback((space: Space) => ({
    ...space,
    owner: {
      ...space.owner,
      displayName: space.owner?.display_name,
      avatarUrl: avatarFor(space.owner as User),
    },
    members: (space.members || []).map((member) => ({
      ...member,
      user: {
        ...member.user,
        displayName: member.user.display_name,
        avatarUrl: avatarFor(member.user),
      },
    })),
    posts: (space.posts || []).map((post) => ({
      ...post,
      author: {
        ...post.author,
        displayName: post.author.display_name,
        avatarUrl: avatarFor(post.author as User),
      },
    })),
    messages: (space.messages || []).map((message) => ({
      ...message,
      sender: {
        ...message.sender,
        displayName: message.sender.display_name,
        avatarUrl: avatarFor(message.sender as User),
      },
    })),
    applications: (space.applications || []).map((application) => ({
      ...application,
      user: {
        ...application.user,
        displayName: application.user.display_name,
        avatarUrl: avatarFor(application.user),
      },
    })),
  }), []);

  const loadSpaces = useCallback(async (query = "") => {
    try {
      const data = await api.spaces({ q: query });
      postChat({ type: "stitch:spaces", items: data.items.map(spacePayload) });
    } catch (reason) {
      postChat({
        type: "stitch:spaces-error",
        message: reason instanceof Error ? reason.message : "No se pudieron cargar los grupos.",
      });
    }
  }, [postChat, spacePayload]);

  const loadSpace = useCallback(async () => {
    if (!spaceId) return;
    try {
      const data = await api.space(spaceId);
      postChat({ type: "stitch:space", space: spacePayload(data.space) });
    } catch (reason) {
      postChat({
        type: "stitch:space-error",
        message: reason instanceof Error ? reason.message : "No se pudo cargar el espacio.",
      });
    }
  }, [postChat, spaceId, spacePayload]);

  const loadSpaceChat = useCallback(async () => {
    if (!spaceId) return;
    try {
      const data = await api.spaceMessages(spaceId);
      postChat({
        type: "stitch:space-chat",
        space: spacePayload(data.space),
        items: data.items.map((message) => ({
          ...message,
          sender: {
            ...message.sender,
            displayName: message.sender.display_name,
            avatarUrl: avatarFor(message.sender as User),
          },
        })),
      });
      await api.readSpace(spaceId).catch(() => undefined);
    } catch (reason) {
      postChat({
        type: "stitch:space-chat-error",
        message: reason instanceof Error ? reason.message : "No se pudo cargar el chat del espacio.",
      });
    }
  }, [postChat, spaceId, spacePayload]);

  const loadChat = useCallback(async (showLoading = false) => {
    if (!chatId) return;
    if (showLoading) postChat({ type: "stitch:chat-loading" });
    try {
      const data = await api.messages(chatId);
      postChat({
        type: "stitch:chat",
        conversation: chatPayload(data.conversation),
        items: data.items,
      });
      await api.readConversation(chatId).catch(() => undefined);
    } catch (reason) {
      postChat({
        type: "stitch:chat-error",
        message: reason instanceof Error ? reason.message : "No se pudo cargar la conversación.",
      });
    }
  }, [chatId, chatPayload, postChat]);

  const loadReseller = useCallback(async () => {
    try {
      const data = await api.reseller();
      postChat({
        type: "stitch:reseller",
        payload: Object.assign({}, data, { api_base: `${window.location.origin}/api` }),
      });
    } catch (reason) {
      postChat({
        type: "stitch:reseller-error",
        message: reason instanceof Error ? reason.message : "No se pudo cargar API Reventa.",
      });
    }
  }, [postChat]);

  const loadHistory = useCallback(async () => {
    try {
      const data = await api.history();
      postChat({ type: "stitch:history", payload: data });
    } catch (reason) {
      postChat({
        type: "stitch:history-error",
        message: reason instanceof Error ? reason.message : "No se pudo cargar el historial.",
      });
    }
  }, [postChat]);

  useEffect(() => {
    if (page !== "perfil-publico" || !id) {
      setProfile(null);
      return;
    }
    let active = true;
    api.profile(Number(id))
      .then((data) => {
        if (!active) return;
        setProfile(data.profile);
        setProfileView(data);
      })
      .catch(() => {
        if (!active) return;
        setProfile(null);
        setProfileView(null);
      });
    return () => {
      active = false;
    };
  }, [page, id]);

  useEffect(() => {
    const onMessage = (event: MessageEvent<StitchMessage>) => {
      if (event.source !== frameRef.current?.contentWindow) return;
      const data = event.data || {};
      if (data.type === "stitch:ready") {
        setReady(true);
        return;
      }
      if (data.type === "stitch:navigate" && data.path) {
        navigate(data.path.replace(/^\/v2/, "") || "/");
        return;
      }
      if (data.type === "stitch:back") {
        const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0;
        if (idx > 0) navigate(-1);
        else navigate(backFallback);
        return;
      }
      if (data.type === "stitch:profile-edit" && (data.kind === "avatar" || data.kind === "cover")) {
        setProfileEdit(data.kind);
        return;
      }
      if (data.type === "stitch:toast") {
        push(data.message || "Listo", "success");
        return;
      }
      if (data.type === "stitch:logout") {
        void logout().then(() => navigate("/entrar"));
        return;
      }
      if (data.type === "stitch:mission-claim" && data.key) {
        void api
          .claim(data.key)
          .then(async (result) => {
            push(`Misión cobrada: ganaste ${result.credits} FF.`);
            const next = await api.missions();
            frameRef.current?.contentWindow?.postMessage(
              { type: "stitch:missions", snapshot: next.snapshot, balance: next.balance },
              "*"
            );
          })
          .catch((reason) => {
            push(reason instanceof Error ? reason.message : "No se pudo cobrar la misión.");
          });
        return;
      }
      if (data.type === "stitch:story-view" && data.id) {
        void api.viewStory(Number(data.id)).catch(() => undefined);
        return;
      }
      if (data.type === "stitch:notifications-seen") {
        void api.seen().catch(() => undefined);
        return;
      }
      if (data.type === "stitch:follow" && data.id) {
        const following = Boolean(profile);
        const action = following ? api.unfollow(data.id) : api.follow(data.id);
        void action
          .then(() => {
            frameRef.current?.contentWindow?.postMessage(
              { type: "stitch:follow-state", following: !following },
              "*"
            );
          })
          .catch(() => undefined);
        return;
      }
      if (data.type === "stitch:claim" && data.key) {
        void api.claim(data.key)
          .then((result) => {
            frameRef.current?.contentWindow?.postMessage(
              { type: "stitch:claim-ok", credits: result.credits, balance: result.balance },
              "*"
            );
          })
          .catch(() => {
            frameRef.current?.contentWindow?.postMessage(
              { type: "stitch:toast", message: "Esta mision aun no esta disponible" },
              "*"
            );
          });
        return;
      }
      if (data.type === "stitch:reseller-key-create" && data.name) {
        void api.createResellerKey(data.name)
          .then(async (result) => {
            postChat({
              type: "stitch:reseller-key-created",
              api_key: result.api_key,
              rotated: result.rotated,
            });
            await loadReseller();
          })
          .catch((reason) => postChat({
            type: "stitch:reseller-error",
            message: reason instanceof Error ? reason.message : "No se pudo emitir la clave.",
          }));
        return;
      }
      if (data.type === "stitch:reseller-key-revoke" && data.id) {
        void api.revokeResellerKey(Number(data.id))
          .then(async () => {
            push("Licencia revocada", "success");
            await loadReseller();
          })
          .catch((reason) => postChat({
            type: "stitch:reseller-error",
            message: reason instanceof Error ? reason.message : "No se pudo revocar la licencia.",
          }));
        return;
      }
      if (data.type === "stitch:space-create" && data.space) {
        void api.createSpace(data.space)
          .then((result) => navigate(`/${result.space.kind === "clan" ? "clanes" : "grupos"}/${result.space.id}`))
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo crear el espacio.", "error"));
        return;
      }
      if (data.type === "stitch:space-join" && (data.spaceId || spaceId)) {
        const targetSpaceId = Number(data.spaceId || spaceId);
        void api.joinSpace(targetSpaceId)
          .then((result) => {
            postChat({ type: "stitch:space", space: spacePayload(result.space) });
            if (targetSpaceId !== spaceId) navigate(`/${result.space.kind === "clan" ? "clanes" : "grupos"}/${result.space.id}`);
            push(result.status === "pending" ? "Solicitud enviada" : "Ya eres miembro", "success");
          })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo unir.", "error"));
        return;
      }
      if (data.type === "stitch:space-leave" && spaceId) {
        void api.leaveSpace(spaceId)
          .then((result) => {
            postChat({ type: "stitch:space", space: spacePayload(result.space) });
            push("Saliste del espacio", "success");
          })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo salir.", "error"));
        return;
      }
      if (data.type === "stitch:space-post" && spaceId && data.body) {
        const body = String(data.body).trim();
        if (!body) return;
        void api.createSpacePost(spaceId, body)
          .then(async () => {
            postChat({ type: "stitch:space-post-ok" });
            await loadSpace();
          })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo publicar.", "error"));
        return;
      }
      if (data.type === "stitch:space-delete" && spaceId) {
        void api.deleteSpace(spaceId)
          .then(() => {
            push("Espacio eliminado.", "success");
            navigate(spaceStateKind === "clan" ? "/clanes" : "/grupos");
          })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo eliminar el espacio.", "error"));
        return;
      }
      if (data.type === "stitch:space-message" && spaceId && data.body) {
        const body = String(data.body).trim();
        if (!body) return;
        void api.sendSpaceMessage(spaceId, body)
          .then(async () => {
            postChat({ type: "stitch:space-message-ok" });
            await loadSpaceChat();
          })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo enviar el mensaje.", "error"));
        return;
      }
      if (data.type === "stitch:space-application" && spaceId && data.applicationId && data.status) {
        const status = data.status === "accepted" ? "accepted" : "rejected";
        void api.resolveSpaceApplication(spaceId, data.applicationId, status, String(data.role || ""))
          .then((result) => {
            postChat({ type: "stitch:space", space: spacePayload(result.space) });
            push(status === "accepted" ? "Solicitud aprobada" : "Solicitud rechazada", "success");
          })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo resolver.", "error"));
        return;
      }
      if (data.type === "stitch:space-invite" && spaceId && data.userId) {
        void api.inviteToSpace(spaceId, data.userId)
          .then(() => {
            postChat({ type: "stitch:space-invited" });
            push("Invitación enviada", "success");
          })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo invitar.", "error"));
        return;
      }
      if (data.type === "stitch:space-role" && spaceId && data.userId && data.role) {
        void api.setSpaceRole(spaceId, data.userId, data.role)
          .then(async () => { await loadSpace(); push("Rol actualizado", "success"); })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo cambiar el rol.", "error"));
        return;
      }
      if (data.type === "stitch:space-kick" && spaceId && data.userId) {
        void api.kickSpaceMember(spaceId, data.userId)
          .then(async () => { await loadSpace(); push("Miembro expulsado", "success"); })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo expulsar.", "error"));
        return;
      }
      if (data.type === "stitch:space-update" && spaceId && data.space) {
        void api.updateSpace(spaceId, data.space)
          .then((result) => {
            postChat({ type: "stitch:space", space: spacePayload(result.space) });
            push("Espacio actualizado", "success");
          })
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo actualizar.", "error"));
        return;
      }
      if (data.type === "stitch:space-user-search") {
        const query = String(data.q || "").trim();
        if (query.length < 2) {
          postChat({ type: "stitch:space-user-results", items: [] });
          return;
        }
        void api.userSearch(query)
          .then((result) => postChat({
            type: "stitch:space-user-results",
            items: result.items.map((person) => ({ ...person, avatarUrl: avatarFor(person) })),
          }))
          .catch(() => postChat({ type: "stitch:space-user-results", items: [] }));
        return;
      }
      if (data.type === "stitch:space-retry") {
        void loadSpace();
        return;
      }
      if (data.type === "stitch:space-chat-retry") {
        void loadSpaceChat();
        return;
      }
      if (data.type === "stitch:chat-retry") {
        void loadChat(true);
        return;
      }
      if (data.type === "stitch:chat-send" && chatId && data.body) {
        const body = String(data.body).trim();
        if (!body) return;
        void api.sendMessage(chatId, body)
          .then(async () => {
            postChat({ type: "stitch:chat-sent" });
            await loadChat(false);
          })
          .catch((reason) => {
            postChat({
              type: "stitch:chat-send-error",
              body,
              message: reason instanceof Error ? reason.message : "No se pudo enviar el mensaje.",
            });
          });
        return;
      }
      if (data.type === "stitch:chat-start" && data.id) {
        void api.startConversation(Number(data.id))
          .then((result) => navigate(`/chat/${result.conversation.id}`))
          .catch((reason) => push(reason instanceof Error ? reason.message : "No se pudo abrir el chat.", "error"));
        return;
      }
      if (data.type === "stitch:chat-search") {
        window.clearTimeout(searchTimer.current);
        const query = String(data.q || "").trim();
        if (query.length < 2) {
          postChat({ type: "stitch:chat-people", items: [] });
          return;
        }
        searchTimer.current = window.setTimeout(() => {
          void api.userSearch(query)
            .then((result) => {
              postChat({
                type: "stitch:chat-people",
                items: result.items.map((person) => ({ ...person, avatarUrl: avatarFor(person) })),
              });
            })
            .catch(() => postChat({ type: "stitch:chat-people", items: [] }));
        }, 250);
        return;
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [avatarFor, backFallback, chatId, loadChat, loadReseller, loadSpace, loadSpaceChat, logout, navigate, postChat, profile, push, spaceId, spacePayload]);

  useEffect(() => {
    if (!ready) return;
    let active = true;
    const frame = frameRef.current?.contentWindow;
    const postPayload = (post: Awaited<ReturnType<typeof api.home>>["feed"][number]) => ({
      ...post,
      author: { ...post.author, displayName: post.author.display_name, avatarUrl: avatarFor(post.author) },
    });
    if (page === "inicio" || page === "comunidad") {
      const request = page === "inicio" ? api.home() : api.feed(12).then((data) => ({ feed: data.items, wallet: null }));
      void request
        .then((data) => {
          if (!active) return;
          frame?.postMessage(
            {
              type: "stitch:home",
              payload: {
                wallet: "wallet" in data ? data.wallet : null,
                feed: data.feed.map(postPayload),
                stories: ("stories" in data ? data.stories : []).map((story) => ({
                  ...story,
                  author: {
                    ...story.author,
                    displayName: story.author.display_name,
                    avatarUrl: avatarFor(story.author),
                  },
                })),
              },
            },
            "*"
          );
        })
        .catch(() => undefined);
    }
    if (page === "billetera" || page === "recompensas" || page === "cuenta") {
      void api.wallet()
        .then((data) => {
          if (!active) return;
          frame?.postMessage({ type: "stitch:wallet", wallet: data }, "*");
        })
        .catch(() => undefined);
    }
    if (page === "cuenta" && user) {
      void api.profile(user.id)
        .then((data) => {
          if (!active) return;
          frame?.postMessage(
            {
              type: "stitch:account",
              profile: {
                ...data.profile,
                displayName: data.profile.display_name,
                avatarUrl: avatarFor(data.profile),
              },
              stats: data.stats,
            },
            "*"
          );
        })
        .catch(() => undefined);
    }
    if (page === "notificaciones") {
      void api.notifications()
        .then((data) => {
          if (!active) return;
          frame?.postMessage(
            {
              type: "stitch:notifications",
              unread: data.unread,
              items: data.items.map((item) => ({
                ...item,
                actor: item.actor ? { ...item.actor, avatarUrl: avatarFor(item.actor) } : undefined,
              })),
            },
            "*"
          );
        })
        .catch(() => undefined);
    }
    return () => {
      active = false;
    };
  }, [ready, page, user]);

  useEffect(() => {
    if (!ready) return;
    if (page === "api-reventa") void loadReseller();
    if (page === "historial") void loadHistory();
  }, [ready, page, loadReseller, loadHistory]);

  useEffect(() => {
    if (!ready) return;
    if (page === "spaces") void loadSpaces();
    if (page === "space-group" || page === "space-clan") void loadSpace();
    if (page === "space-chat") void loadSpaceChat();
  }, [ready, page, loadSpaces, loadSpace, loadSpaceChat]);

  useEffect(() => {
    if (!ready || page !== "misiones") return;
    let active = true;
    api.missions()
      .then((data) => {
        if (!active) return;
        frameRef.current?.contentWindow?.postMessage(
          { type: "stitch:missions", snapshot: data.snapshot, balance: data.balance },
          "*"
        );
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [ready, page]);

  useEffect(() => {
    if (!ready || page !== "space-chat" || !spaceId) return;
    const timer = window.setInterval(() => { void loadSpaceChat(); }, 5000);
    return () => window.clearInterval(timer);
  }, [ready, page, spaceId, loadSpaceChat]);

  useEffect(() => {
    if (!ready || !chatId) return;
    void loadChat(true);
    const timer = window.setInterval(() => { void loadChat(false); }, 5000);
    return () => window.clearInterval(timer);
  }, [chatId, loadChat, ready]);

  useEffect(() => {
    if (!ready || (page !== "chat" && page !== "chat-inbox")) return;
    let active = true;
    const load = () => {
      void api.conversations()
        .then((data) => {
          if (!active) return;
          postChat({
            type: "stitch:chat-conversations",
            currentId: chatId,
            items: data.items.map((conversation) => chatPayload(conversation)),
          });
        })
        .catch(() => {
          if (active) postChat({ type: "stitch:chat-inbox-error" });
        });
    };
    load();
    const timer = window.setInterval(load, 10000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [chatId, chatPayload, page, postChat, ready]);

  useEffect(() => {
    if (!ready) return;
    const shown = page === "perfil-publico" ? profile : user;
    const payload = shown ? {
      id: shown.id,
      displayName: shown.display_name,
      handle: shown.handle,
      gameUid: shown.game_uid,
      avatarUrl: avatarFor(shown),
      coverUrl: coverFor(shown),
      squad: shown.squad,
      country: shown.country,
      credits: shown.credits_balance || 0,
      followers: shown.followers_count || 0,
      following: shown.following_count || 0,
    } : null;
    frameRef.current?.contentWindow?.postMessage({ type: "stitch:user", user: payload }, "*");
    if (page === "perfil-publico" && profileView) {
      frameRef.current?.contentWindow?.postMessage(
        {
          type: "stitch:profile",
          profile: {
            ...profileView.profile,
            displayName: profileView.profile.display_name,
            avatarUrl: avatarFor(profileView.profile),
            coverUrl: coverFor(profileView.profile),
          },
          stats: profileView.stats,
          posts: profileView.posts,
          is_following: profileView.is_following,
          is_owner: profileView.is_owner,
          restricted: profileView.restricted,
        },
        "*"
      );
    }
  }, [ready, user, profile, profileView, page]);

  return (
    <div className="stitch-shell">
      <iframe
        ref={frameRef}
        className="stitch-frame"
        title={`GRIID 2.0 ${page}`}
        srcDoc={srcDoc}
      />
      {profileEdit ? (
        <ProfileImageDialog
          kind={profileEdit}
          current={profileEdit === "avatar" ? avatarFor(user) : coverFor(user)}
          onClose={() => setProfileEdit(null)}
          onSaved={() => setProfileEdit(null)}
        />
      ) : null}
    </div>
  );
}
