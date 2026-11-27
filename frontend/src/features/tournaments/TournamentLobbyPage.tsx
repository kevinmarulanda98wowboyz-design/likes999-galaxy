import { Link, useParams } from "react-router-dom";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidSkeleton } from "../../design-system";
import { tournamentError, tournamentPath, useTournamentLookup } from "./tournamentShared";
import styles from "./Tournaments.module.css";

export function TournamentLobbyPage() {
  const { slug } = useParams();
  const { query, tournament } = useTournamentLookup(slug);
  const error = query.error ? tournamentError(query.error, "No se pudo cargar el torneo.") : "";

  return (
    <GriidAppShell active="explorar" headerVariant="hub">
      <div className={styles.page} data-testid="tournament-lobby-page">
        <div className={styles.topbar}>
          <Link to={tournament ? tournamentPath(tournament) : "/torneos"} className={styles.back} aria-label="Volver al torneo">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.topbarTitle}>
            <strong>Sala del torneo</strong>
            <small>{tournament?.name || "Torneo GRIID"}</small>
          </div>
        </div>
        {query.isLoading ? (
          <GriidSkeleton width="100%" height={180} />
        ) : error ? (
          <ErrorState message={error} onRetry={() => void query.refetch()} />
        ) : !tournament ? (
          <EmptyState icon="search_off" title="Torneo no encontrado" body="No está publicado o el enlace ya no es válido." />
        ) : (
          <EmptyState
            icon="meeting_room"
            title="Sala en vivo no disponible"
            body="El backend actual no expone salas, credenciales, brackets ni resultados. Esta pantalla no muestra datos simulados."
            action={<Link to={tournamentPath(tournament)} className={styles.inlineLink}>Volver al torneo</Link>}
          />
        )}
      </div>
    </GriidAppShell>
  );
}
