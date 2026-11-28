import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { Icon } from "../components/Icon";
import { Card, ErrorBox, PageHeader, Spinner, useAsync } from "../components/UI";

export function ServicesPage() {
  const { data, loading, error, reload } = useAsync(() => api.services(), []);
  if (loading) return <Spinner label="Cargando servicios..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudieron cargar los servicios."} onRetry={reload} />;

  return (
    <div>
      <PageHeader eyebrow="Servicios" title="Todo GRIID, conectado" description="Accesos a las superficies reales de la plataforma. Sin botones muertos ni promesas vacias." />
      <div className="services-grid">
        {data.items.map((service, index) => (
          <Card className="service-card" key={service.key}>
            <span className="service-index">0{index + 1}</span>
            <span className="tool-icon"><Icon name={service.key === "portal" ? "globe" : service.key === "vendedores" ? "users" : service.key === "torneos" ? "target" : service.key === "soporte" ? "life" : "tools"} size={24} /></span>
            <h3>{service.name}</h3>
            <p>{service.description}</p>
            <div className="service-foot"><span className="status-pill ok"><span /> Disponible</span><Link to={service.href} className="text-link">Abrir <Icon name="arrow" size={15} /></Link></div>
          </Card>
        ))}
      </div>
      <Card className="honesty-card">
        <Icon name="shield" size={24} />
        <div><strong>Servicios con estado honesto</strong><p>Si una integracion externa no esta configurada, la interfaz lo dice y no simula resultados. Los pagos y el chat en vivo se activan solo con proveedores autorizados.</p></div>
      </Card>
    </div>
  );
}
