import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, formatDate, type Notification } from "../../lib/api";
import { appPath } from "../../lib/navigation";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import { EmptyState, ErrorState, Skeleton } from "../../components/feedback/Feedback";
import { GriidAppShell, GriidAvatar, GriidBadge, GriidButton, GriidCard } from "../../design-system";
import styles from "./Notifications.module.css";

function NotificationRow({ item, onOpen }: { item: Notification; onOpen: () => void }) {
  const content = (
    <>
      <GriidAvatar
        src={item.actor ? avatarFor(item.actor) : undefined}
        alt={item.actor?.display_name ? `Avatar de ${item.actor.display_name}` : "GRIID"}
        size={42}
        ring={item.read ? "muted" : "gold"}
        online={item.actor?.is_online}
        profileId={item.actor?.id ?? null}
      />
      <span className={styles.copy}>
        <strong>{item.title}</strong>
        <span>{item.body}</span>
        <small>{formatDate(item.created_at)}</small>
      </span>
      {!item.read ? <GriidBadge tone="gold">Nueva</GriidBadge> : <Icon name="chevron_right" size={18} className={styles.arrow} />}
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
  const { user } = useSession();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.notifications(),
    enabled: Boolean(user),
    staleTime: 20_000,
    retry: 1
  });

  const markAll = async () => {
    try {
      await api.seen();
      queryClient.setQueryData<Awaited<ReturnType<typeof api.notifications>>>(["notifications"], (current) =>
        current ? { ...current, unread: 0, items: current.items.map((item) => ({ ...item, read: true })) } : current
      );
      push("Notificaciones marcadas como leídas.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo actualizar.", "error");
    }
  };

  if (!user) {
    return (
      <GriidAppShell>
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

  const data = query.data;
  return (
    <GriidAppShell>
      <div className={styles.page} data-testid="notifications-page">
        <header className={styles.head}>
          <div>
            <span className={styles.eyebrow}>Centro de alertas</span>
            <h1>Notificaciones</h1>
            <p>Actividad real de tu cuenta.</p>
          </div>
          {data?.unread ? (
            <GriidButton size="sm" variant="secondary" onClick={() => void markAll()} icon={<Icon name="done_all" size={16} />}>
              Marcar leídas
            </GriidButton>
          ) : null}
        </header>

        {query.isLoading ? (
          <div className={styles.list} aria-busy="true">
            {[0, 1, 2].map((item) => (
              <GriidCard key={item} className={styles.skeleton}>
                <Skeleton width={42} height={42} circle />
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
        ) : data?.items.length ? (
          <div className={styles.list}>
            {data.items.map((item) => (
              <NotificationRow
                key={item.id}
                item={item}
                onOpen={() => {
                  if (!item.read) void api.seen().catch(() => undefined);
                }}
              />
            ))}
          </div>
        ) : (
          <EmptyState icon="notifications_none" title="Sin notificaciones" body="Cuando alguien interactúe contigo aparecerá aquí. No mostramos avisos de ejemplo." />
        )}

        <div className={styles.note}>
          <Icon name="info" size={16} />
          <span>Los enlaces de notificación abren la publicación o el perfil real. No hay avisos inventados.</span>
        </div>
      </div>
    </GriidAppShell>
  );
}
