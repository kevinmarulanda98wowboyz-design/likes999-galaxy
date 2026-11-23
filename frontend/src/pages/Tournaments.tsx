import { useState } from "react";
import { Link } from "react-router-dom";
import { api, formatDate, type Tournament } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Badge, Button, Card, Empty, ErrorBox, Input, PageHeader, Progress, Spinner, useAsync } from "../components/UI";

export function TournamentsPage() {
  const { user } = useSession();
  const { push } = useToast();
  const { data, loading, error, reload } = useAsync(() => api.tournaments(), [user?.id]);
  const [team, setTeam] = useState("");
  const [busy, setBusy] = useState(0);

  if (loading) return <Spinner label="Cargando torneos..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudieron cargar los torneos."} onRetry={reload} />;

  const register = async (tournament: Tournament) => {
    if (!user) { push("Entra para inscribirte.", "info"); return; }
    setBusy(tournament.id);
    try {
      await api.registerTournament(tournament.id, team);
      push("Inscripcion confirmada.", "success");
      await reload();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo inscribir.", "error");
    } finally {
      setBusy(0);
    }
  };

  return (
    <div>
      <PageHeader eyebrow="Competencia" title="Torneos GRIID" description="Inscripciones reales, cupos reales y estado en vivo. Organiza tu escuadra y compite." actions={<Link to="/comunidad" className="btn btn-secondary btn-sm"><Icon name="users" size={16} /> Buscar equipo</Link>} />
      <div className="tournament-hero">
        <div><span className="eyebrow">Temporada Alpha</span><h2>La arena esta abierta</h2><p>Los torneos se crean desde la consola de administracion. Cuando hay cupo, la inscripcion queda guardada en tu cuenta.</p></div>
        <div className="tournament-hero-art"><Icon name="trophy" size={72} /></div>
      </div>
      {data.items.length ? (
        <div className="tournament-grid">
          {data.items.map((tournament) => (
            <Card className="tournament-card" key={tournament.id}>
              <div className="tournament-top"><Badge tone={tournament.status === "open" ? "success" : tournament.status === "live" ? "danger" : "muted"}>{tournament.status}</Badge><span className="tournament-mode">{tournament.mode}</span></div>
              <h3>{tournament.name}</h3>
              <p>{tournament.description || "Torneo de la comunidad GRIID."}</p>
              <div className="tournament-meta"><span><Icon name="calendar" size={15} /> {tournament.starts_at ? formatDate(tournament.starts_at) : "Fecha por anunciar"}</span><span><Icon name="users" size={15} /> {tournament.participants}/{tournament.max_participants}</span></div>
              <Progress value={tournament.participants} max={tournament.max_participants} />
              {tournament.registered ? <Button variant="secondary" disabled>Ya inscrito</Button> : <div className="tournament-register"><Input value={team} onChange={(event) => setTeam(event.target.value)} placeholder="Nombre del equipo" maxLength={60} /><Button loading={busy === tournament.id} disabled={tournament.status !== "open"} onClick={() => void register(tournament)}>{tournament.status === "open" ? "Inscribirme" : "Cerrado"}</Button></div>}
            </Card>
          ))}
        </div>
      ) : <Empty icon="target" title="Todavia no hay torneos publicados" body="Cuando la consola cree el primero, aparecera aca con su cupo real." />}
    </div>
  );
}
