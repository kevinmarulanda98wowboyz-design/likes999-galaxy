import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, NATIVE_APP, type Notification } from "../../lib/api";
import { appPath } from "../../lib/navigation";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { playMessageSound } from "../../lib/messageSound";
import { isPushSubscribed, showLocalNotification, syncPushSubscription } from "../../lib/push";
import { listenNativeNotificationClicks } from "../../lib/nativeNotifications";
import { useSwipeDismiss } from "../../lib/swipeDismiss";
import { startNativePush } from "../../lib/nativePush";
import { Icon } from "../../components/foundation/Icon";
import { GriidAvatar } from "../../design-system";
import styles from "./NotificationBanners.module.css";

const MAX_BANNERS = 3;
const AUTO_DISMISS_MS = 7000;
const SOUND_KEY = "griid.notify.sound";

function soundEnabled(): boolean {
  try {
    return localStorage.getItem(SOUND_KEY) !== "off";
  } catch {
    return true;
  }
}

type Banner = {
  key: string;
  item: Notification;
};

type MessageTarget = { kind: "dm" | "space"; id: number };

function messageTarget(link: string): MessageTarget | null {
  const path = appPath(link);
  const dm = path.match(/^\/chat\/(\d+)/);
  if (dm) return { kind: "dm", id: Number(dm[1]) };
  const space = path.match(/^\/(?:grupos|clanes)\/(\d+)\/chat/);
  if (space) return { kind: "space", id: Number(space[1]) };
  return null;
}

function kindLabel(kind: string): string {
  if (kind === "mensaje") return "Mensajes";
  if (kind === "seguidor" || kind === "comentario" || kind === "reaccion" || kind === "publicacion") return "Actividad";
  if (kind === "espacio") return "Comunidad";
  if (kind === "mision" || kind === "recompensa") return "Recompensas";
  if (kind === "torneo") return "Torneos";
  if (kind === "soporte") return "Soporte";
  if (kind === "moderacion") return "Cuenta";
  return "GRIID";
}

function kindIcon(kind: string): string {
  if (kind === "seguidor") return "person_add";
  if (kind === "comentario") return "chat_bubble";
  if (kind === "reaccion") return "favorite";
  if (kind === "publicacion") return "photo_library";
  if (kind === "recompensa") return "redeem";
  if (kind === "mision") return "military_tech";
  if (kind === "espacio") return "groups";
  if (kind === "torneo") return "emoji_events";
  if (kind === "soporte") return "support_agent";
  if (kind === "moderacion") return "shield";
  return "notifications";
}

function errorMessage(reason: unknown, fallback: string): string {
  const message = reason instanceof Error ? reason.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor.";
  }
  if (/^HTTP \d{3}$/.test(message)) return "El servidor no está disponible.";
  return message || fallback;
}

function BannerCard({
  banner,
  onDismiss,
  onOpen
}: {
  banner: Banner;
  onDismiss: (key: string) => void;
  onOpen: (banner: Banner) => void;
}) {
  const { push } = useToast();
  const queryClient = useQueryClient();
  const [hovered, setHovered] = useState(false);
  const [replyOpen, setReplyOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const target = banner.item.kind === "mensaje" ? messageTarget(banner.item.link) : null;
  const actor = banner.item.actor;
  const swipe = useSwipeDismiss({ onDismiss: () => onDismiss(banner.key) });

  useEffect(() => {
    if (replyOpen) inputRef.current?.focus();
  }, [replyOpen]);

  useEffect(() => {
    if (hovered || replyOpen || swipe.dragging || swipe.dismissing) return;
    const timer = window.setTimeout(() => onDismiss(banner.key), AUTO_DISMISS_MS);
    return () => window.clearTimeout(timer);
  }, [banner.key, hovered, onDismiss, replyOpen, swipe.dismissing, swipe.dragging]);

  const send = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = draft.trim();
    if (!target || !text || sending) return;
    setSending(true);
    try {
      if (target.kind === "dm") {
        await api.sendMessage(target.id, text, undefined, undefined, undefined, banner.item.actor?.id);
        void queryClient.invalidateQueries({ queryKey: ["conversation", target.id] });
      } else {
        await api.sendSpaceMessage(target.id, text);
        void queryClient.invalidateQueries({ queryKey: ["space", target.id, "messages"] });
      }
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      setDraft("");
      setReplyOpen(false);
      onDismiss(banner.key);
    } catch (reason) {
      push(errorMessage(reason, "No se pudo enviar el mensaje."), "error");
    } finally {
      setSending(false);
    }
  };

  return (
    <article
      className={`${styles.card} ${swipe.dragging ? styles.dragging : ""}`.trim()}
      style={swipe.style}
      role="status"
      aria-live="polite"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocusCapture={() => setHovered(true)}
      onBlurCapture={() => setHovered(false)}
      {...swipe.handlers}
      onClickCapture={swipe.onClickCapture}
    >
      <button type="button" className={styles.tap} onClick={() => onOpen(banner)}>
        {actor ? (
          <GriidAvatar
            src={avatarFor(actor)}
            alt=""
            size={44}
            ring={banner.item.kind === "mensaje" ? "gold" : "muted"}
            online={actor.is_online}
            frame={actor.frame}
          />
        ) : (
          <span className={styles.kindIcon}>
            <Icon name={kindIcon(banner.item.kind)} size={21} />
          </span>
        )}
        <span className={styles.copy}>
          <span className={styles.topline}>
            <span className={styles.app}>GRIID <span className={styles.dot}>·</span> {kindLabel(banner.item.kind)}</span>
            <span className={styles.now}>ahora</span>
          </span>
          <strong className={styles.title}>{banner.item.title}</strong>
          <span className={styles.body}>{banner.item.body}</span>
        </span>
      </button>

      <button type="button" className={styles.close} onClick={() => onDismiss(banner.key)} aria-label="Cerrar notificación">
        <Icon name="close" size={18} />
      </button>

      {target ? (
        <div className={styles.footer}>
          <button
            type="button"
            className={styles.reply}
            onClick={() => setReplyOpen((current) => !current)}
            aria-expanded={replyOpen}
          >
            {replyOpen ? "Cancelar" : "Responder"}
          </button>
        </div>
      ) : null}

      {replyOpen && target ? (
        <form className={styles.replyForm} onSubmit={send}>
          <input
            ref={inputRef}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Responder…"
            aria-label={`Responder a ${banner.item.title}`}
            maxLength={2000}
            disabled={sending}
          />
          <button type="submit" disabled={!draft.trim() || sending} aria-label="Enviar respuesta">
            <Icon name={sending ? "hourglass_top" : "send"} size={18} />
          </button>
        </form>
      ) : null}
    </article>
  );
}

export function NotificationBanners() {
  const { user, refresh } = useSession();
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [banners, setBanners] = useState<Banner[]>([]);
  const [pushReady, setPushReady] = useState(false);
  const seen = useRef<Set<string>>(new Set());
  const initialized = useRef(false);
  const path = useRef(location.pathname);
  const account = useRef<number | null>(null);

  useEffect(() => {
    const next = user?.id ?? null;
    if (account.current === next) return;
    account.current = next;
    initialized.current = false;
    seen.current = new Set();
    setBanners([]);
    queryClient.removeQueries({ queryKey: ["notifications"] });
  }, [queryClient, user?.id]);

  useEffect(() => {
    path.current = location.pathname;
    if (location.pathname.startsWith("/notificaciones")) setBanners([]);
  }, [location.pathname]);

  useEffect(() => {
    if (!user) {
      setPushReady(false);
      return;
    }
    let alive = true;
    void syncPushSubscription()
      .then(() => isPushSubscribed())
      .then((subscribed) => {
        if (alive) setPushReady(subscribed);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [user?.id]);

  useEffect(() => {
    let cleanup: (() => void) | undefined;
    let alive = true;
    void listenNativeNotificationClicks((link) => {
      navigate(appPath(link, "/notificaciones"));
    }).then((remove) => {
      if (alive) cleanup = remove;
      else remove();
    });
    return () => {
      alive = false;
      cleanup?.();
    };
  }, [navigate]);

  useEffect(() => {
    void startNativePush((link) => navigate(appPath(link, "/notificaciones")));
  }, [navigate]);

  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    const onMessage = (event: MessageEvent) => {
      const data = event.data as { type?: string; link?: string } | null;
      if (data?.type === "griid:notification-click" && data.link) {
        navigate(appPath(data.link, "/notificaciones"));
      }
    };
    navigator.serviceWorker.addEventListener("message", onMessage);
    return () => navigator.serviceWorker.removeEventListener("message", onMessage);
  }, [navigate]);

  const notificationsQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.notifications(),
    enabled: Boolean(user),
    staleTime: 10_000,
    refetchInterval: 15_000,
    refetchIntervalInBackground: true,
    retry: 1
  });

  useEffect(() => {
    const onPush = () => {
      void notificationsQuery.refetch();
      void refresh();
    };
    window.addEventListener("griid:push-received", onPush);
    return () => window.removeEventListener("griid:push-received", onPush);
  }, [notificationsQuery.refetch, refresh]);

  const dismiss = useCallback((key: string) => {
    setBanners((current) => current.filter((banner) => banner.key !== key));
  }, []);

  useEffect(() => {
    const items = notificationsQuery.data?.items;
    if (!items) return;
    if (!initialized.current) {
      initialized.current = true;
      seen.current = new Set(items.map((item) => item.id));
      return;
    }

    const fresh: Notification[] = [];
    for (const item of items) {
      if (seen.current.has(item.id)) continue;
      seen.current.add(item.id);
      if (item.read) continue;
      const created = new Date(item.created_at).getTime();
      if (Number.isFinite(created) && Date.now() - created > 10 * 60_000) continue;
      fresh.push(item);
    }
    if (!fresh.length) return;

    if (soundEnabled()) {
      playMessageSound(fresh.some((item) => item.kind === "mensaje") ? "chat" : "notification");
    }
    if (document.visibilityState !== "visible" && (!pushReady || NATIVE_APP)) {
      for (const item of fresh.slice(0, MAX_BANNERS)) {
        showLocalNotification(item, () => navigate(appPath(item.link, "/notificaciones")));
      }
    }

    const bannable = fresh.filter(
      (item) => !path.current.startsWith("/notificaciones") && appPath(item.link) !== path.current
    );
    if (bannable.length) {
      setBanners((current) =>
        [
          ...bannable.map((item) => ({ key: item.id, item })),
          ...current.filter((banner) => !bannable.some((item) => item.id === banner.key))
        ].slice(0, MAX_BANNERS)
      );
    }
    void refresh();
  }, [navigate, notificationsQuery.data, pushReady, refresh]);

  if (!user) return null;

  return (
    <div className={styles.stack} aria-live="polite" aria-label="Notificaciones nuevas">
      {banners.map((banner) => (
        <BannerCard
          key={banner.key}
          banner={banner}
          onDismiss={dismiss}
          onOpen={(current) => {
            dismiss(current.key);
            navigate(appPath(current.item.link, "/notificaciones"));
          }}
        />
      ))}
    </div>
  );
}
