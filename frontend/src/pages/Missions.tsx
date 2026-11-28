import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Button, Card, ErrorBox, PageHeader, Progress, Spinner, Tabs, useAsync } from "../components/UI";

type Period = "daily" | "weekly" | "monthly";

export function MissionsPage() {
  const { user, refresh } = useSession();
  const { push } = useToast();
  const { data, loading, error, reload } = useAsync(() => api.missions(), [user?.id]);
  const [period, setPeriod] = useState<Period>("daily");
  const [busy, setBusy] = useState("");

  if (!user) return <div className="auth-gate"><Icon name="lock" size={30} /><h2>Entra para ver tus misiones</h2><p>Las misiones se calculan con tu actividad real.</p><Link to="/entrar" className="btn btn-primary btn-md">Entrar</Link></div>;
  if (loading) return <Spinner label="Calculando misiones..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudieron cargar las misiones."} onRetry={reload} />;

  const category = data.snapshot.categories[period];
  const claim = async (key: string) => {
    setBusy(key);
    try {
      const result = await api.claim(key);
      push(`Ganaste ${result.credits} creditos.`, "success");
      await reload();
      await refresh();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo reclamar.", "error");
    } finally {
      setBusy("");
    }
  };

  return (
    <div>
      <PageHeader eyebrow="Progreso" title="Misiones que pagan de verdad" description="Cada mision se calcula con datos de tu cuenta. Cuando completas el objetivo, el boton de cobro se activa." actions={<Link to="/recompensas" className="btn btn-gold btn-sm"><Icon name="gift" size={16} /> Ir a recompensas</Link>} />
      <div className="mission-summary">
        <div><span className="eyebrow">Saldo</span><strong>{data.balance}</strong><span>creditos</span></div>
        <div><span className="eyebrow">Completadas</span><strong>{category?.done || 0}/{category?.total || 0}</strong><span>en este periodo</span></div>
        <div><span className="eyebrow">Reinicio</span><strong>{category ? Math.ceil(category.reset_seconds / 3600) : 0}h</strong><span>restantes</span></div>
      </div>
      <Tabs value={period} onChange={setPeriod} items={[{ value: "daily", label: "Diarias" }, { value: "weekly", label: "Semanales" }, { value: "monthly", label: "Mensuales" }]} />
      <div className="mission-grid">
        {(category?.items || []).map((mission) => (
          <Card className={`mission-card ${mission.complete ? "complete" : ""}`} key={mission.key}>
            <div className="mission-top"><span className="mission-icon"><Icon name={mission.complete ? "check" : "target"} size={20} /></span><span className="mission-credits">+{mission.credits}</span></div>
            <h3>{mission.label}</h3>
            <p>{mission.detail}</p>
            <Progress value={mission.progress} max={mission.goal} label={`${mission.progress}/${mission.goal}`} />
            <Button size="sm" variant={mission.claimed ? "ghost" : mission.complete ? "gold" : "secondary"} disabled={!mission.complete || mission.claimed} loading={busy === mission.key} onClick={() => void claim(mission.key)}>{mission.claimed ? "Cobrada" : mission.complete ? "Reclamar" : "En progreso"}</Button>
          </Card>
        ))}
      </div>
      {!category?.items?.length ? <ErrorBox message="No hay misiones definidas para este periodo." /> : null}
    </div>
  );
}
