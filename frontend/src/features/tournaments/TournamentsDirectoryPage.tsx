import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type Tournament } from "../../lib/api";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidChip, GriidSearchBar } from "../../design-system";
import {
  FEATURED_ART,
  TOURNAMENT_FILTERS,
  TournamentCard,
  TournamentSkeleton,
  TournamentStats,
  TournamentStatus,
  capacityPercent,
  matchesFilter,
  modeLabel,
  remainingSlots,
  startsAtLabel,
  tournamentError,
  tournamentPath,
  type TournamentFilter
} from "./tournamentShared";
import styles from "./Tournaments.module.css";

function matchesSearch(tournament: Tournament, query: string): boolean {
  if (!query) return true;
  const haystack = `${tournament.name} ${tournament.description} ${tournament.slug} ${tournament.mode}`.toLowerCase();
  return haystack.includes(query.toLowerCase());
}

function FeaturedTournament({ tournament }: { tournament: Tournament }) {
  const percent = capacityPercent(tournament);
  return (
    <Link to={tournamentPath(tournament)} className={styles.featuredCard} data-testid="tournament-featured-card">
      <img className={styles.featuredImage} src={FEATURED_ART} alt="" />
      <span className={styles.featuredShade} />
      <span className={styles.featuredTop}>
        <TournamentStatus tournament={tournament} />
        <span className={styles.featuredMode}><Icon name="sports_esports" size={15} /> {modeLabel(tournament.mode)}</span>
      </span>
      <span className={styles.featuredContent}>
        <span className={styles.featuredKicker}>Circuito competitivo GRIID</span>
        <strong className={styles.featuredTitle}>{tournament.name}</strong>
        <span className={styles.featuredDescription}>{tournament.description || "Sin descripción publicada."}</span>
        <span className={styles.featuredMeta}>
          <span><Icon name="calendar_month" size={16} /> {startsAtLabel(tournament)}</span>
          <span><Icon name="groups" size={16} /> {tournament.participants}/{tournament.max_participants} cupos</span>
        </span>
        <span className={styles.featuredProgress}>
          <span className={styles.progressTrack}><span className={styles.progressFill} style={{ width: `${percent}%` }} /></span>
          <small>{remainingSlots(tournament)} cupos disponibles</small>
        </span>
        <span className={styles.featuredCta}>Ver torneo <Icon name="arrow_forward" size={18} /></span>
      </span>
    </Link>
  );
}

export function TournamentsDirectoryPage() {
  const [filter, setFilter] = useState<TournamentFilter>("all");
  const [query, setQuery] = useState("");

  const tournamentsQuery = useQuery({
    queryKey: ["tournaments"],
    queryFn: () => api.tournaments(),
    staleTime: 15_000,
    retry: 1
  });

  const items = tournamentsQuery.data?.items ?? [];
  const filtered = useMemo(
    () => items.filter((item) => matchesFilter(item, filter) && matchesSearch(item, query.trim())),
    [items, filter, query]
  );
  const featured = useMemo(() => {
    const priority: Record<string, number> = { open: 1, live: 2, closed: 3, finished: 4, cancelled: 5 };
    return [...filtered].sort((a, b) => {
      const byStatus = (priority[a.status] ?? 9) - (priority[b.status] ?? 9);
      if (byStatus !== 0) return byStatus;
      return (a.starts_at ? new Date(a.starts_at).getTime() : Number.MAX_SAFE_INTEGER) - (b.starts_at ? new Date(b.starts_at).getTime() : Number.MAX_SAFE_INTEGER);
    })[0] ?? null;
  }, [filtered]);
  const rest = featured ? filtered.filter((item) => item.id !== featured.id) : [];
  const error = tournamentsQuery.error ? tournamentError(tournamentsQuery.error, "No se pudieron cargar los torneos.") : "";

  return (
    <GriidAppShell active="explorar" headerVariant="hub">
      <div className={styles.page} data-testid="tournaments-directory-page">
        <div className={styles.topbar}>
          <Link to="/explorar" className={styles.back} aria-label="Volver a Explorar">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.topbarTitle}>
            <strong><Icon name="emoji_events" size={18} filled /> Torneos</strong>
            <small>Circuito competitivo · datos reales</small>
          </div>
          <span className={styles.countPill}>{items.length} públicos</span>
        </div>

        <GriidSearchBar
          value={query}
          onChange={setQuery}
          onClear={() => setQuery("")}
          onSubmit={() => undefined}
          placeholder="Buscar torneo por nombre o modalidad..."
          label="Buscar torneos"
          className={styles.search}
        />

        <div className={styles.filters} role="group" aria-label="Filtros de torneos">
          {TOURNAMENT_FILTERS.map((item) => (
            <GriidChip key={item.id} selected={filter === item.id} onClick={() => setFilter(item.id)}>
              {item.label}
            </GriidChip>
          ))}
        </div>

        {tournamentsQuery.isLoading ? (
          <div className={styles.loading}>
            <TournamentSkeleton />
            <TournamentSkeleton />
            <TournamentSkeleton />
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void tournamentsQuery.refetch()} />
        ) : !items.length ? (
          <EmptyState
            icon="emoji_events"
            title="Sin torneos publicados"
            body="Cuando la administración publique una convocatoria real aparecerá aquí."
          />
        ) : (
          <>
            <TournamentStats items={items} />
            {featured ? (
              <section className={styles.section} aria-label="Torneo destacado">
                <div className={styles.sectionHead}>
                  <h2>Destacado</h2>
                  <small>{modeLabel(featured.mode)}</small>
                </div>
                <FeaturedTournament tournament={featured} />
              </section>
            ) : null}
            <section className={styles.section} aria-label="Listado de torneos">
              <div className={styles.sectionHead}>
                <h2>{filter === "finished" ? "Torneos finalizados" : filter === "live" ? "En vivo" : "Más torneos"}</h2>
                <small>{rest.length} resultados</small>
              </div>
              {rest.length ? (
                <div className={styles.grid}>
                  {rest.map((tournament) => <TournamentCard key={tournament.id} tournament={tournament} />)}
                </div>
              ) : filtered.length ? (
                <EmptyState icon="filter_alt_off" title="Sin más torneos en este filtro" body="Prueba otro estado o limpia la búsqueda." />
              ) : (
                <EmptyState icon="search_off" title="Sin resultados" body="No encontramos torneos con ese nombre o modalidad." />
              )}
            </section>
          </>
        )}
      </div>
    </GriidAppShell>
  );
}
