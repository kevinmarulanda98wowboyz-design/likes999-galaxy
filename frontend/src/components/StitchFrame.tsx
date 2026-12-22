import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { api, avatarFor, BACKEND_ORIGIN, coverFor, NATIVE_APP, publicUrl, type Conversation, type Space, type User } from "../lib/api";
import { useSession } from "../lib/session";
import { useBack } from "../lib/useBack";
import { useTheme } from "../lib/theme";
import { useToast } from "../lib/toast";
import { GriidAppShell, activeFromPath } from "../design-system";
import { isAllowedFrameEvent, isFrameSrcdoc, isMessageRecord } from "./stitchChannel";
import notificacionesHtml from "../stitch/notificaciones.html?raw";

const STITCH_MODULES = import.meta.glob([
  "../stitch/*.html",
  "!../stitch/notificaciones.html",
  "!../stitch/torneos.html",
  "!../stitch/torneo-detalle.html",
  "!../stitch/lobby-torneo.html"
], {
  query: "?raw",
  import: "default"
}) as Record<string, () => Promise<string>>;

// Esta pantalla es la primera parada del shell y su HTML viaja en el bundle
// inicial: no hay chunk asincrono ni peticion que pueda dejar el marco vacio.
const EAGER_STITCH: Record<string, string> = {
  notificaciones: notificacionesHtml
};

const PAGE_LOADERS: Record<string, () => Promise<string>> = Object.fromEntries(
  Object.entries(STITCH_MODULES).map(([path, loader]) => [path.split("/").pop()!.replace(/\.html$/, ""), loader])
);

const PAGE_ALIASES: Record<string, string> = {
  spaces: "grupos",
  "space-create-selector": "crear",
  "space-create-group": "crear-grupo",
  "space-create-clan": "crear-clan",
  "space-group": "grupo",
  "space-clan": "clan",
};
for (const [alias, target] of Object.entries(PAGE_ALIASES)) {
  const loader = PAGE_LOADERS[target];
  if (loader) PAGE_LOADERS[alias] = loader;
}

const ROOT_STITCH_PAGES = new Set([
  "inicio",
  "comunidad",
  "explorar",
  "perfiles",
  "grupos",
  "clanes",
  "planes",
  "servicios",
  "chat-inbox"
]);

const STITCH_TITLES: Record<string, string> = {
  "ajustes": "Ajustes",
  "api-reventa": "API Reventa",
  "billetera": "Billetera",
  "chat": "Conversación",
  "chat-inbox": "Mensajes",
  "clan": "Clan",
  "crear": "Crear",
  "crear-clan": "Crear clan",
  "crear-grupo": "Crear grupo",
  "cuenta": "Cuenta",
  "detalle-referido": "Detalle de referido",
  "directorio": "Directorio",
  "directorio-ranking": "Ranking",
  "editar-perfil": "Editar perfil",
  "explorar-comentarios": "Comentarios",
  "explorar-publicaciones": "Publicaciones",
  "explorar-videos": "Videos",
  "generador-nicks": "Generador de nicks",
  "grupo": "Grupo",
  "grupos": "Grupos",
  "herramientas": "Herramientas",
  "historial": "Historial",
  "inscripcion-escuadra": "Inscripción",
  "misiones": "Misiones",
  "notificaciones": "Notificaciones",
  "notificaciones-centro": "Centro de notificaciones",
  "pago-vip": "Pago VIP",
  "panel-lider": "Panel del líder",
  "perfil-conexiones": "Conexiones",
  "perfil-potenciador": "Potenciar cuenta",
  "perfil-publico": "Perfil",
  "perfil-referidos": "Referidos",
  "perfil-trofeos": "Trofeos",
  "perfiles": "Perfiles",
  "planes": "Planes",
  "planes-vip": "Planes VIP",
  "recompensas": "Recompensas",
  "recompensas-catalogo": "Catálogo de recompensas",
  "retiro-fondos": "Retiro de fondos",
  "seguridad": "Seguridad",
  "servicios": "Servicios",
  "servicios-marketplace": "Marketplace",
  "soporte": "Soporte",
  "soporte-arbitraje": "Arbitraje",
  "space-chat": "Chat del grupo",
  "verificador-uid": "Verificador UID"
};

export type StitchPage = string;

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
  postId?: number;
  action?: string;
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
      <div style={{ width: "min(420px, 100%)", background: "var(--griid-surface-container)", border: "var(--griid-border-subtle)", borderRadius: "var(--griid-radius)", padding: 18, color: "var(--griid-on-surface)", boxShadow: "var(--griid-shadow-md)" }}>
        <h2 style={{ margin: 0, fontSize: "var(--griid-fs-headline-sm)", fontWeight: 700 }}>{kind === "avatar" ? "Cambiar foto de perfil" : "Cambiar portada"}</h2>
        <p style={{ margin: "6px 0 14px", fontSize: "var(--griid-fs-body-sm)", color: "var(--griid-on-surface-variant)" }}>JPG, PNG, WebP o GIF. Máximo 5 MB.</p>
        <div style={{ height: kind === "avatar" ? 180 : 140, borderRadius: "var(--griid-radius-sm)", overflow: "hidden", background: "var(--griid-surface-lowest)", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <img src={preview || current} alt="" style={{ width: "100%", height: "100%", objectFit: kind === "avatar" ? "cover" : "cover" }} />
        </div>
        <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/webp,image/gif" style={{ display: "none" }} onChange={(event) => choose(event.target.files?.[0] || null)} />
        <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
          <button type="button" onClick={onClose} disabled={busy} style={{ flex: 1, padding: "10px 12px", borderRadius: "var(--griid-radius-sm)", border: "var(--griid-border-strong)", background: "transparent", color: "var(--griid-on-surface)", cursor: "pointer" }}>Cancelar</button>
          <button type="button" onClick={() => inputRef.current?.click()} disabled={busy} style={{ flex: 1, padding: "10px 12px", borderRadius: "var(--griid-radius-sm)", border: "var(--griid-border-strong)", background: "var(--griid-surface-high)", color: "var(--griid-on-surface)", cursor: "pointer" }}>Elegir otra</button>
          <button type="button" onClick={() => void confirm()} disabled={busy || !file} style={{ flex: 1, padding: "10px 12px", borderRadius: "var(--griid-radius-sm)", border: 0, background: busy ? "var(--griid-primary-container)" : "var(--griid-primary)", color: "var(--griid-on-primary)", fontWeight: 700, cursor: "pointer" }}>{busy ? "Guardando..." : "Confirmar"}</button>
        </div>
      </div>
    </div>
  );
}

export function StitchFrame({ page }: { page: StitchPage }) {
  const { user, logout } = useSession();
  const { theme } = useTheme();
  const { push } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const { id } = useParams();
  const frameRef = useRef<HTMLIFrameElement>(null);
  const framePortRef = useRef<MessagePort | null>(null);
  const [ready, setReady] = useState(false);
  const [rawDoc, setRawDoc] = useState(() => EAGER_STITCH[page] ?? "");
  const [docPage, setDocPage] = useState(page);
  const [frameReady, setFrameReady] = useState(false);
  const [profile, setProfile] = useState<User | null>(null);
  const [profileView, setProfileView] = useState<Awaited<ReturnType<typeof api.profile>> | null>(null);
  const [profileEdit, setProfileEdit] = useState<"avatar" | "cover" | null>(null);
  useEffect(() => {
    setDocPage(page);
    setReady(false);
    setFrameReady(false);
    const eager = EAGER_STITCH[page];
    if (eager) {
      setRawDoc(eager);
      return;
    }
    setRawDoc("");
    const loader = PAGE_LOADERS[page];
    if (!loader) return;
    let active = true;
    void loader()
      .then((html) => {
        if (active) setRawDoc(html);
      })
      .catch(() => {
        if (active) setRawDoc("");
      });
    return () => {
      active = false;
      framePortRef.current?.close();
      framePortRef.current = null;
    };
  }, [page]);

  useEffect(() => {
    setFrameReady(false);
  }, [rawDoc, theme]);

  const themedDoc = useMemo(() => {
    const edgeCss = `
      <style id="griid-edge">
        :root { --griid-surface: #131315; --griid-on-surface: #e5e1e4; --griid-divider: rgba(255, 255, 255, 0.09); }
        html.light { --griid-surface: #f0f2f5; --griid-on-surface: #1c1e21; --griid-divider: #e4e6eb; }
        html, body { width: 100% !important; min-height: 100dvh !important; background: var(--griid-surface) !important; color: var(--griid-on-surface) !important; }
        body { overscroll-behavior: contain; }
        main { width: 100% !important; max-width: none !important; margin: 0 !important; }
        /* Una sola barra contextual: la del shell. */
        main > div > div:first-child:has([data-back]),
        main > div > header:first-child,
        main > header:first-child { display: none !important; }
        body > nav, main > nav, main nav[class*="fixed"], [class*="bottom-nav"] { display: none !important; }
        /* Las tarjetas con padding se convierten en filas continuas. */
        [class*="rounded-xl"][class*="bg-surface-container"][class*="p-"],
        [class*="rounded-lg"][class*="bg-surface-container"][class*="p-"],
        [class*="rounded-2xl"][class*="bg-surface-container"][class*="p-"],
        [class*="rounded-xl"][class*="bg-surface-low"][class*="p-"],
        [class*="rounded-lg"][class*="bg-surface-low"][class*="p-"],
        [class*="rounded-xl"][class*="bg-gradient-to"][class~="p-4"],
        [class*="rounded-xl"][class*="bg-gradient-to"][class~="p-5"],
        [class*="rounded-xl"][class*="bg-gradient-to"][class~="p-6"],
        [class*="rounded-2xl"][class*="bg-gradient-to"][class~="p-4"],
        [class*="rounded-2xl"][class*="bg-gradient-to"][class~="p-5"],
        [class*="rounded-2xl"][class*="bg-gradient-to"][class~="p-6"],
        [class*="rounded-3xl"][class*="bg-gradient-to"][class~="p-4"],
        [class*="rounded-3xl"][class*="bg-gradient-to"][class~="p-5"],
        [class*="rounded-3xl"][class*="bg-gradient-to"][class~="p-6"] {
          background: transparent !important;
          border-radius: 0 !important;
          box-shadow: none !important;
          border-bottom: 1px solid var(--griid-divider) !important;
        }
        [class*="rounded-xl"][class*="bg-surface-container"]:not([class*="p-"]),
        [class*="rounded-lg"][class*="bg-surface-container"]:not([class*="p-"]),
        [class*="rounded-2xl"][class*="bg-surface-container"]:not([class*="p-"]) {
          border-radius: 0 !important;
          box-shadow: none !important;
        }
        [class*="shadow-md"], [class*="shadow-lg"], [class*="shadow-xl"] { box-shadow: none !important; }
        div[class*="flex-col"][class*="gap-space-md"]:has(> [class*="rounded-xl"][class*="bg-surface-container"]),
        div[class*="flex-col"][class*="gap-space-sm"]:has(> [class*="rounded-xl"][class*="bg-surface-container"]) { gap: 0 !important; }
        [class*="px-margin"] { padding-left: 16px !important; padding-right: 16px !important; }
        [class*="rounded-full"] img, img[class*="rounded-full"], video[class*="rounded"] { border-radius: inherit !important; }
        :focus-visible { outline: 3px solid #e8b04b; outline-offset: 2px; }
        @media (prefers-reduced-motion: reduce) {
          *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
        }
      </style>
    `;
    const lightCss = theme === "light" ? `
      <style id="griid-light-theme">
        html.light, html.light body { background-color: #f0f2f5 !important; color: #1c1e21 !important; }
        html.light .bg-surface { background-color: #f0f2f5 !important; }
        html.light [class*="bg-surface-container"], html.light [class*="bg-surface-low"], html.light [class*="bg-surface-high"] { background-color: #ffffff !important; }
        html.light [class*="text-on-surface-variant"] { color: #65676b !important; opacity: 1 !important; }
        html.light [class*="text-on-surface"] { color: #1c1e21 !important; opacity: 1 !important; }
        html.light [class*="text-primary"] { color: #b45309 !important; opacity: 1 !important; }
        html.light [class*="text-secondary"] { color: #6d28d9 !important; opacity: 1 !important; }
        html.light [class*="text-tertiary"] { color: #0e7490 !important; opacity: 1 !important; }
        html.light [class*="text-error"] { color: #b91c1c !important; opacity: 1 !important; }
        html.light [class*="border-outline"], html.light [class*="border-surface"] { border-color: #e4e6eb !important; }
        html.light .shadow-md, html.light .shadow-sm, html.light .shadow-lg { box-shadow: 0 1px 2px rgba(0, 0, 0, 0.1) !important; }
        html.light [class*="rounded-xl"][class*="bg-surface-container"][class*="p-"] { background: transparent !important; }
      </style>
    ` : "";
    const current = EAGER_STITCH[page] || (docPage === page ? rawDoc : "");
    const base = import.meta.env.BASE_URL;
    return current
      .replace('<base href="/v2/"/>', `<base href="${base}"/>`)
      .replace(/\/v2\/assets\//g, `${base}assets/`)
      .replace(/href="\/v2\//g, `href="${base}`)
      .replace(/src="\/v2\//g, `src="${base}`)
      .replace('<html class="dark"', `<html class="${theme}"`)
      .replace("</head>", `${edgeCss}${lightCss}</head>`);
  }, [docPage, rawDoc, page, theme]);
  const wide = useMemo(
    () => /content="web_dashboard"/i.test(EAGER_STITCH[page] || (docPage === page ? rawDoc : "")),
    [docPage, page, rawDoc]
  );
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
    if (page === "api-reventa") return "/servicios?tab=reapi";
    if (page === "soporte") return "/ajustes";
    if (page === "planes" || page === "planes-vip") return "/planes/vip";
    if (page === "notificaciones-centro") return "/notificaciones";
    if (page === "login-tactico") return "/entrar";
    if (page === "chat") return "/chat";
    return "/";
  }, [id, page, spaceStateKind]);
  const goBack = useBack(backFallback);

  const postChat = useCallback((data: Record<string, unknown>) => {
    const port = framePortRef.current;
    if (!port || !isFrameSrcdoc(frameRef.current)) return;
    try {
      port.postMessage(data);
    } catch {
      framePortRef.current?.close();
      framePortRef.current = null;
    }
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
        payload: Object.assign({}, data, { api_base: `${NATIVE_APP ? BACKEND_ORIGIN : window.location.origin}/api` }),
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

  const handleFrameMessage = useCallback((data: StitchMessage) => {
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
            push(`Misión cobrada: ganaste ${result.credits} GRIID.`);
            const [next, wallet] = await Promise.all([api.missions(), api.wallet()]);
            postChat({ type: "stitch:missions", snapshot: next.snapshot, balance: next.balance });
            postChat({ type: "stitch:wallet", wallet });
          })
          .catch((reason) => {
            push(reason instanceof Error ? reason.message : "No se pudo cobrar la misión.");
          });
        return;
      }
      if (data.type === "stitch:reward-redeem" && data.id) {
        const key =
          globalThis.crypto?.randomUUID?.() ??
          `wallet-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
        void api
          .redeem(Number(data.id), key)
          .then(async (result) => {
            push(result.already_processed ? "Ese canje ya estaba procesado." : "Recompensa canjeada.");
            const [wallet, rewards] = await Promise.all([api.wallet(), api.rewards()]);
            postChat({ type: "stitch:wallet", wallet });
            postChat({ type: "stitch:rewards", items: rewards.items, redemptions: rewards.redemptions, balance: rewards.balance });
            postChat({ type: "stitch:reward-ok", balance: result.balance });
          })
          .catch((reason) => {
            postChat({
                type: "stitch:reward-error",
                message: reason instanceof Error ? reason.message : "No se pudo canjear la recompensa.",
              });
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
      if (data.type === "stitch:post-action" && data.postId && data.action) {
        const postId = Number(data.postId);
        const action = String(data.action);
        const request =
          action === "like"
            ? api.react(postId, "like")
            : action === "save"
              ? api.savePost(postId)
              : action === "share"
                ? api.sharePost(postId)
                : null;
        if (!request) return;
        void request
          .then(async (result) => {
            if (action !== "share") {
              postChat({
                type: "stitch:post-state",
                postId,
                action,
                state: (result as { state?: unknown }).state,
              });
            }
            if (action === "share") {
              const url = publicUrl(`/p/${postId}`);
              if (navigator.share) {
                await navigator.share({ title: "GRIID", text: "Publicación GRIID", url }).catch(() => undefined);
              } else if (navigator.clipboard) {
                await navigator.clipboard.writeText(url).catch(() => undefined);
              }
            }
            postChat({
              type: "stitch:toast",
              message:
                action === "like"
                  ? "Reacción registrada"
                  : action === "save"
                    ? "Publicación guardada"
                    : "Enlace de la publicación listo",
            });
          })
          .catch((reason) => {
            postChat({
              type: "stitch:toast",
              message: reason instanceof Error ? reason.message : "No se pudo completar la acción",
            });
          });
        return;
      }
      if (data.type === "stitch:follow" && data.id) {
        const following = Boolean(profileView?.is_following);
        const action = following ? api.unfollow(data.id) : api.follow(data.id);
        void action
          .then(() => {
            setProfileView((current) => current ? {
              ...current,
              is_following: !following,
              stats: {
                ...current.stats,
                followers: Math.max(0, Number(current.stats.followers || 0) + (following ? -1 : 1)),
              },
            } : current);
            postChat({ type: "stitch:follow-state", following: !following });
            void api.profile(Number(data.id)).then(setProfileView).catch(() => undefined);
          })
          .catch(() => undefined);
        return;
      }
      if (data.type === "stitch:claim" && data.key) {
        void api.claim(data.key)
          .then((result) => {
            postChat({ type: "stitch:claim-ok", credits: result.credits, balance: result.balance });
          })
          .catch(() => {
            postChat({ type: "stitch:toast", message: "Esta mision aun no esta disponible" });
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
        void api.messages(chatId)
          .then((data) => api.sendMessage(chatId, body, undefined, undefined, undefined, data.conversation.other.id))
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
  }, [avatarFor, backFallback, chatId, loadChat, loadReseller, loadSpace, loadSpaceChat, logout, navigate, postChat, profile, profileView, push, spaceId, spacePayload]);

  useEffect(() => {
    const onMessage = (event: MessageEvent<StitchMessage>) => {
      if (!isAllowedFrameEvent(event, frameRef.current)) return;
      if (!isMessageRecord(event.data)) return;
      const data = event.data;
      if (data.type === "stitch:channel") {
        const port = event.ports?.[0];
        if (!port) return;
        framePortRef.current?.close();
        framePortRef.current = port;
        port.onmessage = (portEvent) => {
          if (!isFrameSrcdoc(frameRef.current)) {
            framePortRef.current?.close();
            framePortRef.current = null;
            return;
          }
          if (isMessageRecord(portEvent.data)) handleFrameMessage(portEvent.data as StitchMessage);
        };
        return;
      }
      if (data.type === "stitch:channel-error") {
        push("No se pudo iniciar la sección. Recarga la página.", "error");
        return;
      }
      handleFrameMessage(data as StitchMessage);
    };
    window.addEventListener("message", onMessage);
    return () => {
      window.removeEventListener("message", onMessage);
      framePortRef.current?.close();
      framePortRef.current = null;
    };
  }, [handleFrameMessage, push]);

  useEffect(() => {
    if (!ready) return;
    let active = true;
    const postPayload = (post: Awaited<ReturnType<typeof api.home>>["feed"][number]) => ({
      ...post,
      author: { ...post.author, displayName: post.author.display_name, avatarUrl: avatarFor(post.author) },
    });
    if (page === "inicio" || page === "comunidad") {
      const request = page === "inicio" ? api.home() : api.feed(12).then((data) => ({ feed: data.items, wallet: null }));
      void request
        .then((data) => {
          if (!active) return;
          postChat({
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
            });
        })
        .catch(() => undefined);
    }
    if (page === "billetera" || page === "recompensas" || page === "cuenta") {
      void api.wallet()
        .then((data) => {
          if (!active) return;
          postChat({ type: "stitch:wallet", wallet: data });
        })
        .catch(() => undefined);
    }
    if (page === "cuenta" && user) {
      void api.profile(user.id)
        .then((data) => {
          if (!active) return;
          postChat({
              type: "stitch:account",
              profile: {
                ...data.profile,
                displayName: data.profile.display_name,
                avatarUrl: avatarFor(data.profile),
              },
              stats: data.stats,
            });
        })
        .catch(() => undefined);
    }
    if (page === "notificaciones") {
      void api.notifications()
        .then((data) => {
          if (!active) return;
          postChat({
              type: "stitch:notifications",
              unread: data.unread,
              items: data.items.map((item) => ({
                ...item,
                actor: item.actor ? { ...item.actor, avatarUrl: avatarFor(item.actor) } : undefined,
              })),
            });
        })
        .catch((reason) => {
          if (!active) return;
          postChat({
              type: "stitch:notifications-error",
              message: reason instanceof Error ? reason.message : "No se pudieron cargar las notificaciones.",
            });
        });
    }
    return () => {
      active = false;
    };
  }, [ready, page, user, postChat]);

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
    if (!ready || page !== "recompensas") return;
    let active = true;
    api
      .rewards()
      .then((data) => {
        if (!active) return;
        postChat({ type: "stitch:rewards", items: data.items, redemptions: data.redemptions, balance: data.balance });
      })
      .catch((reason) => {
        if (!active) return;
        postChat({
            type: "stitch:reward-error",
            message: reason instanceof Error ? reason.message : "No se pudieron cargar las recompensas.",
          });
      });
    return () => {
      active = false;
    };
  }, [ready, page, postChat]);

  useEffect(() => {
    if (!ready || page !== "misiones") return;
    let active = true;
    api.missions()
      .then((data) => {
        if (!active) return;
        postChat({ type: "stitch:missions", snapshot: data.snapshot, balance: data.balance });
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [ready, page, postChat]);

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
    postChat({ type: "stitch:user", user: payload });
    if (page === "perfil-publico" && profileView) {
      postChat({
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
        });
    }
  }, [ready, user, profile, profileView, page, postChat]);

  const showFrame = Boolean(EAGER_STITCH[page] || (docPage === page && rawDoc));
  const frame = (
    <div className={`stitch-shell${wide ? " is-wide" : ""}`} aria-busy={!showFrame || !frameReady}>
      {showFrame ? (
        <iframe
          ref={frameRef}
          className="stitch-frame"
          title={`GRIID 2.0 ${page}`}
          srcDoc={themedDoc}
          style={{ visibility: frameReady ? "visible" : "hidden" }}
          onLoad={() => setFrameReady(true)}
        />
      ) : null}
      {!showFrame || !frameReady ? (
        <div className="stitch-loading" role="status">
          Cargando sección…
        </div>
      ) : null}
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

  if (wide) return frame;

  const isRootPage = ROOT_STITCH_PAGES.has(page);
  const pageTitle = STITCH_TITLES[page] ?? "GRIID";

  return (
    <GriidAppShell
      active={activeFromPath(location.pathname)}
      headerVariant={isRootPage ? "hub" : "stack"}
      title={isRootPage ? undefined : pageTitle}
      onBack={isRootPage ? undefined : goBack}
      bare
    >
      {frame}
    </GriidAppShell>
  );
}
