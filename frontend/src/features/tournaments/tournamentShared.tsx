import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Icon } from "../../components/foundation/Icon";
import { GriidBadge, type GriidBadgeTone } from "../../design-system";
import { api, asset, formatDate, type Tournament } from "../../lib/api";
import styles from "./Tournaments.module.css";

export type TournamentFilter = "all" | "open" | "upcoming" | "live" | "finished";

export const TOURNAMENT_FILTERS: Array<{ id: TournamentFilter; label: string }> = [
  { id: "all", label: "Todos" },
  { id: "open", label: "Abiertos" },
  { id: "upcoming", label: "Próximos" },
  { id: "live", label: "En vivo" },
  { id: "finished", label: "Finalizados" }
];

const ART = [
  asset("original/16aefb32605e.jpg"),
  asset("original/2aa16adf6696.jpg"),
  asset("original/693ee6c89591.jpg"),
  asset("original/6a736a9226ad.jpg"),
  asset("original/74913bdbe477.jpg")
];

export const FEATURED_ART = asset("original/c3bc70d5876bd13bead7.jpg");

export function tournamentPath(tournament: Pick<Tournament, "id" | "slug">): string {
  return `/torneos/${tournament.slug || tournament.id}`;
}

export function tournamentRegisterPath(tournament: Pick<Tournament, "id" | "slug">): string {
  return `${tournamentPath(tournament)}/inscripcion`;
}

export function tournamentArt(tournament: Pick<Tournament, "id">): string {
  return ART[Math.abs(tournament.id) % ART.length];
}

export function tournamentStatusLabel(status: string): string {
  if (status === "open") return "Inscripciones abiertas";
  if (status === "closed") return "Inscripciones cerradas";
  if (status === "live") return "En vivo";
  if (status === "finished") return "Finalizado";
  if (status === "cancelled") return "Cancelado";
  if (status === "draft") return "Borrador";
  return status || "Torneo";
}

export function tournamentStatusTone(status: string): GriidBadgeTone {
  if (status === "open") return "gold";
  if (status === "live") return "cyan";
  if (status === "closed") return "violet";
  if (status === "cancelled") return "danger";
  return "neutral";
}

export function modeLabel(mode: string): string {
  const value = (mode || "").toLowerCase();
  if (value === "squad" || value === "4v4") return "Escuadras 4v4";
  if (value === "solo") return "Solitario";
  if (value === "duo") return "Dúo";
  if (value === "clan") return "Guerra de clanes";
  return mode || "Competitivo";
}

export function startsAtLabel(tournament: Tournament): string {
  if (!tournament.starts_at) return "Fecha por confirmar";
  return formatDate(tournament.starts_at);
}

export function isUpcoming(tournament: Tournament): boolean {
  if (tournament.status === "live" || tournament.status === "finished" || tournament.status === "cancelled") return false;
  if (!tournament.starts_at) return tournament.status === "open" || tournament.status === "closed";
  return new Date(tournament.starts_at).getTime() > Date.now();
}

export function matchesFilter(tournament: Tournament, filter: TournamentFilter): boolean {
  if (filter === "all") return true;
  if (filter === "open") return tournament.status === "open";
  if (filter === "live") return tournament.status === "live";
  if (filter === "finished") return tournament.status === "finished";
  return isUpcoming(tournament);
}

export function capacityPercent(tournament: Tournament): number {
  if (!tournament.max_participants) return 0;
  return Math.min(100, Math.round((tournament.participants / tournament.max_participants) * 100));
}

export function remainingSlots(tournament: Tournament): number {
  return Math.max(0, tournament.max_participants - tournament.participants);
}

export function tournamentError(error: unknown, fallback: string): string {
  const message = error instanceof Error ? error.message : "";
  if (message === "HTTP 401") return "Entra para inscribirte o gestionar tu participación.";
  if (message === "HTTP 403") return "No tienes permiso para realizar esta acción.";
  if (message === "HTTP 404") return "Ese torneo ya no existe o no está publicado.";
  if (/failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) return "El servidor no está disponible en este momento.";
  return message || fallback;
}

export function TournamentStatus({ tournament }: { tournament: Tournament }) {
  return <GriidBadge tone={tournamentStatusTone(tournament.status)}>{tournamentStatusLabel(tournament.status)}</GriidBadge>;
}

export function TournamentStats({ items }: { items: Tournament[] }) {
  const open = items.filter((item) => item.status === "open").length;
  const registered = items.reduce((total, item) => total + item.participants, 0);
  const capacity = items.reduce((total, item) => total + item.max_participants, 0);
  return (
    <div className={styles.stats} aria-label="Datos reales de torneos">
      <div className={styles.stat}>
        <strong>{items.length}</strong>
        <span>Torneos</span>
      </div>
      <div className={styles.stat}>
        <strong>{open}</strong>
        <span>Abiertos</span>
      </div>
      <div className={styles.stat}>
        <strong>{registered}</strong>
        <span>Inscritos</span>
      </div>
      <div className={styles.stat}>
        <strong>{capacity ? `${Math.round((registered / capacity) * 100)}%` : "—"}</strong>
        <span>Cupos usados</span>
      </div>
    </div>
  );
}

export function TournamentCard({ tournament, featured = false }: { tournament: Tournament; featured?: boolean }) {
  return (
    <Link
      to={tournamentPath(tournament)}
      className={`${styles.card} ${featured ? styles.cardFeatured : ""}`.trim()}
      data-testid={`tournament-card-${tournament.id}`}
    >
      <span className={styles.cardBanner}>
        <img src={featured ? FEATURED_ART : tournamentArt(tournament)} alt="" loading="lazy" />
        <span className={styles.cardShade} />
        <TournamentStatus tournament={tournament} />
        {tournament.registered ? <span className={styles.registeredTag}><Icon name="check_circle" size={14} /> Inscrito</span> : null}
      </span>
      <span className={styles.cardBody}>
        <span className={styles.cardMeta}>
          <span>{modeLabel(tournament.mode)}</span>
          <span>·</span>
          <span>{startsAtLabel(tournament)}</span>
        </span>
        <strong className={styles.cardTitle}>{tournament.name}</strong>
        <span className={styles.cardDescription}>{tournament.description || "Sin descripción publicada."}</span>
        <span className={styles.cardFooter}>
          <span><Icon name="groups" size={15} /> {tournament.participants}/{tournament.max_participants} cupos</span>
          <span className={styles.cardCta}>Ver torneo <Icon name="arrow_forward" size={15} /></span>
        </span>
      </span>
    </Link>
  );
}

export function TournamentSkeleton() {
  return (
    <div className={styles.skeletonCard} aria-hidden="true">
      <span className={styles.skeletonBanner} />
      <span className={styles.skeletonBody}>
        <span className={styles.skeletonLineShort} />
        <span className={styles.skeletonLine} />
        <span className={styles.skeletonLineTiny} />
      </span>
    </div>
  );
}

export function useTournamentLookup(slug?: string) {
  const query = useQuery({
    queryKey: ["tournaments"],
    queryFn: () => api.tournaments(),
    staleTime: 15_000,
    retry: 1
  });
  const tournament = (query.data?.items ?? []).find((item) => item.slug === slug || String(item.id) === slug) ?? null;
  return { query, tournament };
}
