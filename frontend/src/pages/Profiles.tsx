import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type User } from "../lib/api";
import { Icon } from "../components/Icon";
import { Avatar, Card, Empty, ErrorBox, PageHeader, Spinner, Tabs, useAsync } from "../components/UI";

type Metric = "activity" | "followers" | "likes";

export function ProfilesPage() {
  const [metric, setMetric] = useState<Metric>("activity");
  const { data, loading, error, reload } = useAsync(() => api.leaderboard(metric), [metric]);
  const items = data?.items || [];
  const podium = items.slice(0, 3);

  return (
    <div>
      <PageHeader eyebrow="Ranking" title="Los que estan construyendo leyenda" description="Ranking calculado con actividad real: publicaciones, seguidores, comentarios y reacciones." />
      <div className="podium">
        {podium.map((row, index) => (
          <Link to={`/u/${row.user.id}`} className={`podium-card place-${index + 1}`} key={row.user.id}>
            <span className="podium-place">{index === 0 ? "01" : index === 1 ? "02" : "03"}</span>
            <Avatar user={row.user} size={index === 0 ? 84 : 64} />
            <strong>{row.user.display_name}</strong>
            <small>{row.user.squad || "Jugador GRIID"}</small>
            <span className="podium-score">{metric === "followers" ? `${row.followers} seguidores` : metric === "likes" ? `${row.likes} me gusta` : `${row.score} pts`}</span>
          </Link>
        ))}
        {!podium.length && !loading ? <Empty icon="trophy" title="El ranking esta vacio" body="Las cuentas aparecen cuando empiezan a publicar y conectar." /> : null}
      </div>
      <div className="feed-toolbar">
        <Tabs value={metric} onChange={setMetric} items={[{ value: "activity", label: "Actividad" }, { value: "followers", label: "Seguidores" }, { value: "likes", label: "Me gusta" }]} />
        <button className="icon-btn" type="button" onClick={reload} aria-label="Actualizar"><Icon name="zap" size={17} /></button>
      </div>
      {loading ? <Spinner label="Calculando ranking..." /> : error ? <ErrorBox message={error} onRetry={reload} /> : (
        <Card className="ranking-table">
          {items.map((row, index) => (
            <Link to={`/u/${row.user.id}`} className="ranking-row" key={row.user.id}>
              <span className={`rank-number ${index < 3 ? "top" : ""}`}>{String(index + 1).padStart(2, "0")}</span>
              <Avatar user={row.user} size={42} />
              <span className="ranking-name"><strong>{row.user.display_name}</strong><small>{row.user.squad || "Jugador GRIID"}</small></span>
              <span className="ranking-stat">{metric === "followers" ? row.followers : metric === "likes" ? row.likes : row.score}</span>
              <Icon name="chevron" size={16} />
            </Link>
          ))}
          {!items.length ? <p className="muted small">Sin datos suficientes.</p> : null}
        </Card>
      )}
    </div>
  );
}
