import { Link } from "react-router-dom";
import { api, formatDate } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Avatar, Button, Card, Empty, ErrorBox, PageHeader, Spinner, useAsync } from "../components/UI";

export function NotificationsPage() {
  const { refresh } = useSession();
  const { push } = useToast();
  const { data, loading, error, reload } = useAsync(() => api.notifications(), []);

  const markSeen = async () => {
    try {
      await api.seen();
      await reload();
      await refresh();
      push("Notificaciones marcadas como leidas.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo marcar.", "error");
    }
  };

  if (loading) return <Spinner label="Cargando notificaciones..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudieron cargar."} onRetry={reload} />;

  return (
    <div>
      <PageHeader eyebrow="Actividad" title="Notificaciones" description="Reacciones, seguidores, mensajes y avisos de la plataforma." actions={data.unread ? <Button size="sm" variant="secondary" onClick={() => void markSeen()}>Marcar todas</Button> : null} />
      {data.items.length ? (
        <Card className="notification-list">
          {data.items.map((item) => (
            <Link to={item.link || "/"} className={`notification-row ${item.read ? "" : "unread"}`} key={item.id}>
              {item.actor ? <Avatar user={item.actor} size={42} /> : <span className="notification-icon"><Icon name={item.kind === "mensaje" ? "chat" : item.kind === "recompensa" ? "gift" : "bell"} size={20} /></span>}
              <div><strong>{item.title}</strong><p>{item.body}</p><small>{formatDate(item.created_at)} · {item.kind}</small></div>
              {!item.read ? <span className="unread-dot" /> : null}
            </Link>
          ))}
        </Card>
      ) : <Empty icon="bell" title="Sin notificaciones" body="Cuando alguien interactue contigo, aparecera aca." />}
    </div>
  );
}
