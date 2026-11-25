import { Link } from "react-router-dom";
import { api, formatDate } from "../lib/api";
import { useSession } from "../lib/session";
import { Icon } from "../components/Icon";
import { Avatar, Card, ErrorBox, PageHeader, Spinner, useAsync } from "../components/UI";

export function AccountPage() {
  const { user } = useSession();
  const wallet = useAsync(() => api.wallet(), [user?.id]);

  if (!user) return null;
  if (wallet.loading) return <Spinner label="Cargando tu cuenta..." />;
  if (wallet.error || !wallet.data) return <ErrorBox message={wallet.error || "No se pudo cargar la cuenta."} onRetry={wallet.reload} />;

  return (
    <div>
      <PageHeader eyebrow="Mi cuenta" title="Tu centro de mando" description="Identidad, creditos y accesos rapidos. Todo lo importante de tu cuenta en un lugar." actions={<Link to="/ajustes" className="btn btn-secondary btn-sm"><Icon name="settings" size={16} /> Editar perfil</Link>} />
      <div className="account-hero">
        <Avatar user={user} size={92} />
        <div><h2>{user.display_name}</h2><p>{user.email}</p><div className="profile-meta"><span>{user.country || "LATAM"}</span><span>{user.squad || "Sin escuadra"}</span><span>{user.is_private ? "Perfil privado" : "Perfil publico"}</span></div></div>
        <Link to={`/u/${user.id}`} className="btn btn-secondary btn-sm">Ver perfil publico</Link>
      </div>
      <div className="account-grid">
        <Card className="account-balance">
          <span className="eyebrow">Saldo</span>
          <strong>{wallet.data.balance}</strong>
          <span>creditos GRIID</span>
          <div className="split-stats"><span><strong>{user.followers_count}</strong> seguidores</span><span><strong>{user.following_count}</strong> siguiendo</span></div>
          <div className="account-actions">
            <Link to="/misiones" className="btn btn-primary btn-sm">Ganar creditos</Link>
            <Link to="/recompensas" className="btn btn-gold btn-sm">Canjear</Link>
          </div>
        </Card>
        <Card>
          <div className="rail-head"><span className="eyebrow">Accesos</span></div>
          <div className="account-links">
            <Link to="/planes/vip"><Icon name="crown" size={18} /><span><strong>Planes</strong><small>Amplia tus cupos</small></span><Icon name="chevron" size={15} /></Link>
            <Link to="/chat"><Icon name="chat" size={18} /><span><strong>Mensajes</strong><small>Habla con tu squad</small></span><Icon name="chevron" size={15} /></Link>
            <Link to="/torneos"><Icon name="target" size={18} /><span><strong>Torneos</strong><small>Compite con tu equipo</small></span><Icon name="chevron" size={15} /></Link>
            <Link to="/soporte"><Icon name="life" size={18} /><span><strong>Soporte</strong><small>Tickets con seguimiento</small></span><Icon name="chevron" size={15} /></Link>
          </div>
        </Card>
        <Card className="account-ledger">
          <div className="rail-head"><span className="eyebrow">Movimientos</span><Icon name="wallet" size={18} /></div>
          {wallet.data.ledger.length ? wallet.data.ledger.map((row) => (
            <div className="ledger-row" key={row.id}><span>{row.reason.replaceAll("_", " ")}</span><strong className={row.amount < 0 ? "negative" : "positive"}>{row.amount > 0 ? "+" : ""}{row.amount}</strong><small>{formatDate(row.created_at)} · saldo {row.balance_after}</small></div>
          )) : <p className="muted small">Todavia no hay movimientos. Las misiones y el bono de bienvenida apareceran aca.</p>}
        </Card>
      </div>
    </div>
  );
}
