import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, relative, type Notification } from "../../lib/api";
import { appPath } from "../../lib/navigation";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import { EmptyState, ErrorState, Skeleton } from "../../components/feedback/Feedback";
import { GriidAppShell, GriidAvatar, GriidButton, GriidCard } from "../../design-system";
import { useBack } from "../../lib/useBack";
import styles from "./Notifications.module.css";

type Filter = "all" | "messages" | "activity" | "system";

const FILTERS: Array<{ id: Filter; label: string }> = [
  { id: "all", label: "Todas" },
  { id: "messages", label: "Mensajes" },
  { id: "activity", label: "Actividad" },
  { id: "system", label: "Sistema" }
];

function filterFor(kind: string): Exclude<Filter, "all"> {
  if (kind === "mensaje") return "messages";
  if (kind === "seguidor" || kind === "comentario" || kind === "reaccion" || kind === "publicacion" || kind === "espacio") {
    return "activity";
  }
  return "system";
}

function kindLabel(kind: string): string {
  if (kind === "mensaje") return "Mensaje";
  if (kind === "seguidor") return "Nuevo seguidor";
  if (kind === "comentario") return "Comentario";
  if (kind === "reaccion") return "Reacción";
  if (kind === "publicacion") return "Publicación";
  if (kind === "espacio") return "Comunidad";
  if (kind === "recompensa") return "Recompensa";
  if (kind === "mision") return "Misión";
  if (kind === "torneo") return "Torneo";
  if (kind === "soporte") return "Soporte";
  if (kind === "moderacion") return "Cuenta";
  if (kind === "cuenta") return "Cuenta";
  return "Aviso";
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
  if (kind === "cuenta") return "key";
  return "notifications";
}

function dayBucket(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Anterior";
  const today = new Date();
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  const day = new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  const diff = Math.round((start - day) / 86_400_000);
  if (diff <= 0) return "Hoy";
  if (diff === 1) return "Ayer";
  if (diff < 7) return "Esta semana";
  return "Anterior";
}

function NotificationRow({ item, onOpen }: { item: Notification; onOpen: () => void }) {
  const content = (
    <>
      {item.actor ? (
        <GriidAvatar
          src={avatarFor(item.actor)}
          alt={item.actor.display_name ? `Avatar de ${item.actor.display_name}` : "GRIID"}
          size={46}
          ring={item.read ? "muted" : "gold"}
          online={item.actor.is_online}
          profileId={item.actor.id ?? null}
          frame={item.actor.frame}
        />
      ) : (
        <span className={styles.kindIcon}>
          <Icon name={kindIcon(item.kind)} size={21} />
        </span>
      )}
      <span className={styles.copy}>
        <span className={styles.rowTop}>
          <strong>{item.title}</strong>
          <time dateTime={item.created_at}>{relative(item.created_at)}</time>
        </span>
        <span className={styles.preview}>{item.body}</span>
        <span className={styles.meta}>{kindLabel(item.kind)}</span>
      </span>
      {!item.read ? <span className={styles.unreadDot} aria-label="Sin leer" /> : <Icon name="chevron_right" size={18} className={styles.arrow} />}
    </>
  );
  const className = `${styles.row} ${item.read ? "" : styles.unread}`.trim();

  if (item.link) {
    return (
      <Link to={appPath(item.link)} className={className} onClick={onOpen}>
        {content}
      </Link>
    );
  }
  return <div className={className}>{content}</div>;
}

export function NotificationsPage() {
  const back = useBack("/");
  const { user, refresh } = useSession();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<Filter>("all");
  const query = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.notifications(),
    enabled: Boolean(user),
    staleTime: 20_000,
    retry: 1
  });

  const items = query.data?.items ?? [];
  const counts = useMemo(() => {
    const result: Record<Filter, number> = { all: items.length, messages: 0, activity: 0, system: 0 };
    for (const item of items) result[filterFor(item.kind)] += 1;
    return result;
  }, [items]);

  const filtered = useMemo(
    () => (filter === "all" ? items : items.filter((item) => filterFor(item.kind) === filter)),
    [filter, items]
  );

  const groups = useMemo(() => {
    const map = new Map<string, Notification[]>();
    for (const item of filtered) {
      const bucket = dayBucket(item.created_at);
      map.set(bucket, [...(map.get(bucket) ?? []), item]);
    }
    return [...map.entries()];
  }, [filtered]);

  const markAll = async () => {
    try {
      await api.seen();
      queryClient.setQueryData<Awaited<ReturnType<typeof api.notifications>>>(["notifications"], (current) =>
        current ? { ...current, unread: 0, items: current.items.map((item) => ({ ...item, read: true })) } : current
      );
      await refresh();
      push("Notificaciones marcadas como leídas.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo actualizar.", "error");
    }
  };

  const openItem = async (item: Notification) => {
    if (item.read) return;
    try {
      await api.seen();
      queryClient.setQueryData<Awaited<ReturnType<typeof api.notifications>>>(["notifications"], (current) =>
        current ? { ...current, unread: 0, items: current.items.map((row) => ({ ...row, read: true })) } : current
      );
      await refresh();
    } catch {
      // La navegación sigue aunque la marca de lectura falle.
    }
  };

  if (!user) {
    return (
      <GriidAppShell headerVariant="stack" title="Notificaciones" onBack={back}>
        <div className={styles.page}>
          <EmptyState
            icon="lock"
            title="Inicia sesión"
            body="El centro de notificaciones es privado."
            action={<Link className={styles.login} to="/entrar?next=%2Fnotificaciones">Entrar</Link>}
          />
        </div>
      </GriidAppShell>
    );
  }

  return (
    <GriidAppShell headerVariant="stack" title="Notificaciones" onBack={back}>
      <div className={styles.page} data-testid="notifications-page">
        <header className={styles.head}>
          <div>
            <span className={styles.eyebrow}>Centro de alertas</span>
            <h1>Notificaciones</h1>
            <p>Mensajes, actividad y avisos reales de tu cuenta.</p>
            <Link className={styles.settingsLink} to="/ajustes/notificaciones">
              <Icon name="notifications_active" size={16} />
              Activar avisos con sonido
            </Link>
          </div>
          {query.data?.unread ? (
            <div className={styles.headAction}>
              <GriidButton size="sm" variant="secondary" onClick={() => void markAll()} icon={<Icon name="done_all" size={16} />}>
                Marcar leídas
              </GriidButton>
            </div>
          ) : null}
        </header>

        <div className={styles.filters} role="tablist" aria-label="Filtrar notificaciones">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={filter === item.id}
              className={`${styles.filter} ${filter === item.id ? styles.filterActive : ""}`.trim()}
              onClick={() => setFilter(item.id)}
            >
              {item.label}
              <span>{counts[item.id]}</span>
            </button>
          ))}
        </div>

        {query.isLoading ? (
          <div className={styles.list} aria-busy="true">
            {[0, 1, 2].map((item) => (
              <GriidCard key={item} className={styles.skeleton}>
                <Skeleton width={46} height={46} circle />
                <span className={styles.skeletonCopy}>
                  <Skeleton width="55%" height={14} />
                  <Skeleton width="80%" height={11} />
                  <Skeleton width="30%" height={9} />
                </span>
              </GriidCard>
            ))}
          </div>
        ) : query.error ? (
          <ErrorState message={query.error instanceof Error ? query.error.message : "No se pudieron cargar las notificaciones."} onRetry={() => void query.refetch()} />
        ) : filtered.length ? (
          <div className={styles.list}>
            {groups.map(([bucket, rows]) => (
              <section className={styles.group} key={bucket}>
                <h2 className={styles.groupTitle}>{bucket}</h2>
                {rows.map((item) => (
                  <NotificationRow key={item.id} item={item} onOpen={() => void openItem(item)} />
                ))}
              </section>
            ))}
          </div>
        ) : (
          <EmptyState
            icon="notifications_none"
            title={filter === "all" ? "Sin notificaciones" : "Nada en este filtro"}
            body={filter === "all" ? "Cuando alguien interactúe contigo aparecerá aquí. No mostramos avisos de ejemplo." : "Prueba con otra categoría."}
          />
        )}

        <div className={styles.note}>
          <Icon name="info" size={16} />
          <span>Los enlaces de notificación abren el chat, la publicación o el perfil real. No hay avisos inventados.</span>
        </div>
      </div>
    </GriidAppShell>
  );
}
