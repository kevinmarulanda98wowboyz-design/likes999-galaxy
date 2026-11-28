import { useState } from "react";
import { Link } from "react-router-dom";
import { api, formatDate, type Reward } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Spinner, useAsync } from "../components/UI";

export function RewardsPage() {
  const { user, refresh } = useSession();
  const { push } = useToast();
  const { data, loading, error, reload } = useAsync(() => api.rewards(), [user?.id]);
  const [selected, setSelected] = useState<Reward | null>(null);
  const [busy, setBusy] = useState(false);
  const [key] = useState(() => `web-${Date.now()}-${Math.random().toString(36).slice(2)}`);

  if (loading) return <Spinner label="Abriendo el catalogo..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudo cargar el catalogo."} onRetry={reload} />;

  const redeem = async () => {
    if (!selected) return;
    if (!user) { push("Entra para canjear.", "info"); return; }
    setBusy(true);
    try {
      const result = await api.redeem(selected.id, key);
      push(result.already_processed ? "Ese canje ya estaba procesado." : `Canjeaste ${selected.name}.`, "success");
      setSelected(null);
      await reload();
      await refresh();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo canjear.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader eyebrow="Economia" title="Recompensas que se ganan" description="Canjea los creditos que ganas con misiones y actividad. Sin pagos obligatorios." actions={<Link to="/misiones" className="btn btn-secondary btn-sm"><Icon name="flame" size={16} /> Ganar creditos</Link>} />
      <div className="wallet-banner">
        <div><span className="eyebrow">Tu saldo</span><strong>{data.balance ?? user?.credits_balance ?? 0}</strong><span>creditos GRIID</span></div>
        <div className="wallet-banner-art"><img src={`${import.meta.env.BASE_URL}assets/stitch/chest.png`} alt="" /></div>
        <Link to="/planes/vip" className="btn btn-gold btn-md">Ver planes</Link>
      </div>

      {data.items.length ? (
        <div className="reward-grid">
          {data.items.map((reward) => (
            <Card className="reward-card" key={reward.id}>
              <div className="reward-top">
                <span className="reward-icon"><Icon name={reward.kind === "frame" ? "shield" : reward.kind === "theme" ? "sparkles" : "gift"} size={24} /></span>
                <Badge tone={reward.kind === "frame" ? "gold" : "accent"}>{reward.kind}</Badge>
              </div>
              <h3>{reward.name}</h3>
              <p>{reward.description}</p>
              <div className="reward-foot">
                <strong>{reward.cost_credits} <small>creditos</small></strong>
                <Button size="sm" onClick={() => setSelected(reward)} disabled={(data.balance ?? 0) < reward.cost_credits || reward.stock === 0}>{reward.stock === 0 ? "Agotado" : "Canjear"}</Button>
              </div>
            </Card>
          ))}
        </div>
      ) : <Empty icon="gift" title="Catalogo vacio" body="La consola de administracion puede crear recompensas." />}

      {data.redemptions.length ? (
        <Card className="ledger-card">
          <div className="rail-head"><span className="eyebrow">Tus canjes</span><Icon name="clock" size={18} /></div>
          {data.redemptions.map((row) => (
            <div className="ledger-row" key={row.id}><span>Recompensa #{row.item_id}</span><span>-{row.cost_credits}</span><small>{formatDate(row.created_at)} · {row.status}</small></div>
          ))}
        </Card>
      ) : null}

      {selected ? (
        <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setSelected(null); }}>
          <div className="modal">
            <div className="modal-head"><h2>Canjear {selected.name}</h2><button className="icon-btn" type="button" onClick={() => setSelected(null)}><Icon name="x" /></button></div>
            <div className="modal-body">
              <p>{selected.description}</p>
              <div className="confirm-line"><span>Costo</span><strong>{selected.cost_credits} creditos</strong></div>
              <div className="confirm-line"><span>Tu saldo despues</span><strong>{(data.balance ?? 0) - selected.cost_credits} creditos</strong></div>
              <p className="muted small">El canje es idempotente: si la red falla, no se cobra dos veces.</p>
            </div>
            <div className="modal-foot"><Button variant="ghost" onClick={() => setSelected(null)}>Cancelar</Button><Button loading={busy} onClick={() => void redeem()}>Confirmar canje</Button></div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
