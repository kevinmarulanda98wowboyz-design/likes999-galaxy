import { Link } from "react-router-dom";
import { api, type Plan } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Badge, Button, Card, ErrorBox, PageHeader, Spinner, useAsync } from "../components/UI";

export function PlansPage() {
  const { user } = useSession();
  const { push } = useToast();
  const { data, loading, error, reload } = useAsync(() => api.plans(), []);

  if (loading) return <Spinner label="Cargando planes..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudieron cargar los planes."} onRetry={reload} />;

  const checkout = async (plan: Plan) => {
    if (!user) { push("Entra para contratar un plan.", "info"); return; }
    try {
      const result = await api.checkout(plan.code);
      window.location.assign(result.url);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "El pago no esta disponible.", "error");
    }
  };

  return (
    <div>
      <PageHeader eyebrow="Planes" title="Elige como quieres jugar" description="Los planes agregan cupos y herramientas. Los pagos solo se activan cuando hay una pasarela y un proveedor de entrega autorizados." />
      <div className="plan-status">
        <span className={`status-pill ${data.checkout_enabled ? "ok" : "off"}`}><span /> {data.checkout_enabled ? "Pagos activos" : "Pagos desactivados"}</span>
        <span className="muted small">Modo: {data.payment_mode} · Proveedor: {data.provider_authorized ? "autorizado" : "no autorizado"}</span>
      </div>
      <div className="plan-grid">
        {data.items.map((plan) => (
          <Card className={`plan-card ${plan.recommended ? "recommended" : ""}`} key={plan.code}>
            {plan.recommended ? <Badge tone="gold">Recomendado</Badge> : null}
            <span className="eyebrow">{plan.name}</span>
            <div className="plan-price"><strong>${plan.price_usd}</strong><span>/mes</span></div>
            <p>{plan.tagline}</p>
            <ul>
              <li><Icon name="check" size={15} /> {plan.likes_per_day} likes por dia</li>
              <li><Icon name="check" size={15} /> {plan.uid_queries_label}</li>
              <li><Icon name="check" size={15} /> {plan.history}</li>
              <li><Icon name="check" size={15} /> {plan.support}</li>
            </ul>
            <Button variant={plan.recommended ? "gold" : "secondary"} disabled={!data.checkout_enabled} onClick={() => void checkout(plan)}>{data.checkout_enabled ? "Contratar" : "Pago no disponible"}</Button>
          </Card>
        ))}
      </div>
      <Card className="honesty-card">
        <Icon name="shield" size={24} />
        <div><strong>Sin cobros silenciosos</strong><p>GRIID no activa un plan sin una pasarela configurada. Los creditos de bienvenida y las misiones son gratis.</p><Link to="/recompensas" className="text-link">Ganar creditos sin pagar <Icon name="arrow" size={15} /></Link></div>
      </Card>
    </div>
  );
}
