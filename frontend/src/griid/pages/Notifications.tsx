import { Link } from "react-router-dom";
import { api, formatDate } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { Avatar, Badge, Button, Empty, ErrorState, Loader, Ms, PageHeader, useAsync } from "../ui";

function appPath(link: string) {
  if (!link) return "/notificaciones";
  return link.replace(/^\/v2/, "").replace(/^\/v2$/, "/") || "/notificaciones";
}

export function NotificationsPage() {
  const { user } = useSession();
  const { push } = useToast();
  const { data, loading, error, reload, setData } = useAsync(() => api.notifications(), [user?.id]);
  if (!user) return <div className="pad"><Empty icon="lock" title="Inicia sesión" body="El centro de notificaciones es privado." action={<Link className="btn btn-primary btn-sm" to="/entrar?next=%2Fnotificaciones">Entrar</Link>} /></div>;
  const markAll = async () => {
    try { await api.seen(); setData((current) => current ? { ...current, unread: 0, items: current.items.map((item) => ({ ...item, read: true })) } : current); push("Notificaciones marcadas como leídas.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo actualizar.", "error"); }
  };
  return <div className="pad stack"><PageHeader eyebrow="Centro de alertas" title="Notificaciones" description="Actividad real de tu cuenta." action={data?.unread ? <Button size="sm" variant="secondary" onClick={() => void markAll()}><Ms name="done_all" size={16} />Leer</Button> : undefined} />{loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data?.items.length ? <div className="stack">{data.items.map((item) => { const content = <><div className="row"><Avatar user={item.actor} size={38} /><div className="list-main"><strong>{item.title}</strong><p>{item.body}</p><small>{formatDate(item.created_at)}</small></div>{!item.read ? <span className="badge badge-gold">Nueva</span> : null}</div></>; return item.link ? <Link to={appPath(item.link)} className="card card-pad" key={item.id} onClick={() => { if (!item.read) void api.seen().catch(() => undefined); }}>{content}</Link> : <div className="card card-pad" key={item.id}>{content}</div>; })}</div> : <Empty icon="notifications_none" title="Sin notificaciones" body="Cuando alguien interactúe contigo aparecerá aquí. No mostramos avisos de ejemplo." />}<div className="alert"><Ms name="info" size={16} /> Los enlaces de notificación abren la publicación o el perfil real. No hay avisos inventados.</div></div>;
}
