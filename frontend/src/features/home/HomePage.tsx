import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { useSession } from "../../lib/session";
import { api, asset, type Post, type Story, type Tournament } from "../../lib/api";
import { EmptyState, ErrorState, Skeleton } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { PostCard } from "../../components/social/PostCard";
import { StoryRail } from "../../components/social/StoryRail";
import {
  homeKeys,
  replaceHomePost,
  replaceHomeStory,
  type HomeData
} from "../../services/api/home";
import { useHomeQuery } from "./useHomeQuery";
import styles from "./HomePage.module.css";

function homeErrorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

function StatusRow({ balance, canOpenWallet }: { balance: number | null; canOpenWallet: boolean }) {
  const value = balance == null ? "— FF" : `${balance.toLocaleString("es-CO")} FF`;
  return (
    <div className={styles.statusRow}>
      <div className={styles.statusLeft}>
        <span className={styles.pulse} aria-hidden="true" />
        <span className={styles.statusLabel}>GRIID • Activa</span>
      </div>
      <Link
        to={canOpenWallet ? "/wallet" : "/entrar?next=%2Fwallet"}
        className={styles.wallet}
        aria-label="Ver saldo y billetera"
      >
        <Icon name="monetization_on" size={14} filled className={styles.walletIcon} />
        <span className={styles.walletValue}>{value}</span>
      </Link>
    </div>
  );
}

function eventDate(value: string | null): string {
  if (!value) return "Fecha por confirmar";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Fecha por confirmar";
  return new Intl.DateTimeFormat("es-CO", {
    dateStyle: "medium",
    timeStyle: "short"
  }).format(date);
}

function eventStatus(value: string): string {
  if (value === "live") return "En vivo";
  if (value === "open") return "Inscripciones abiertas";
  return value || "Torneo";
}

function EventHero({ event }: { event: Tournament }) {
  return (
    <section className={styles.event} aria-label={`Torneo ${event.name}`} data-testid="home-event">
      <div
        className={styles.eventMedia}
        style={{ backgroundImage: `url(${asset("original/aa299c235b923bafa36d.jpg")})` }}
      >
        <div className={styles.eventScrim} aria-hidden="true" />
        <div className={styles.eventTop}>
          <span className={styles.eventBadge}>
            <Icon name="emoji_events" size={16} filled />
            <span>Torneo GRIID</span>
          </span>
          <span className={`${styles.eventStatus} ${event.status === "live" ? styles.eventLive : ""}`.trim()}>
            <span className={styles.eventDot} aria-hidden="true" />
            {eventStatus(event.status)}
          </span>
        </div>
        <div className={styles.eventBottom}>
          <span className={styles.eventKicker}>{event.mode === "squad" ? "Escuadras" : event.mode || "Competitivo"}</span>
          <h2 className={styles.eventTitle}>{event.name}</h2>
          <p className={styles.eventBody}>{event.description || "Convocatoria oficial de la comunidad GRIID."}</p>
          <div className={styles.eventFooter}>
            <div className={styles.eventMeta}>
              <span><Icon name="schedule" size={16} /> {eventDate(event.starts_at)}</span>
              <span><Icon name="groups" size={16} /> {event.participants}/{event.max_participants}</span>
            </div>
            <Link to={`/torneos/${event.slug}`} className={styles.eventCta}>
              Ver torneo
              <Icon name="arrow_forward" size={16} />
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}

function EventEmpty() {
  return (
    <section className={styles.eventEmpty} aria-label="Torneos" data-testid="home-event-empty">
      <span className={styles.eventEmptyIcon}><Icon name="emoji_events" size={22} /></span>
      <div>
        <p className={styles.eventEmptyTitle}>Sin convocatoria activa</p>
        <p className={styles.eventEmptyBody}>Cuando el equipo publique un torneo real aparecerá aquí.</p>
      </div>
      <Link to="/torneos" className={styles.eventEmptyLink}>Ver torneos</Link>
    </section>
  );
}

function HomeSkeleton() {
  return (
    <div className={styles.section} aria-busy="true" aria-label="Cargando inicio">
      <div className={styles.skeletonHead} style={{ marginBottom: 10 }}>
        <Skeleton width={128} height={20} />
        <Skeleton width={54} height={12} style={{ marginLeft: "auto" }} />
      </div>
      <div style={{ display: "flex", gap: 8, overflow: "hidden" }}>
        {[0, 1, 2, 3, 4].map((item) => (
          <div key={item} style={{ display: "grid", gap: 6, justifyItems: "center" }}>
            <Skeleton width={64} height={64} circle />
            <Skeleton width={48} height={9} />
          </div>
        ))}
      </div>
      <div style={{ height: 58, marginTop: 12, borderRadius: 12, background: "var(--griid-surface-container-low)" }} />
      <div style={{ display: "flex", gap: 6, marginTop: 14 }}>
        {[92, 78, 96, 110].map((width, index) => (
          <Skeleton key={index} width={width} height={30} style={{ borderRadius: 9999, flex: "0 0 auto" }} />
        ))}
      </div>
      <div className={styles.feed} style={{ marginTop: 14 }}>
        {[0, 1].map((item) => (
          <div key={item} className={styles.skeletonCard}>
            <div className={styles.skeletonHead}>
              <Skeleton width={40} height={40} circle />
              <div className={styles.skeletonCopy}>
                <Skeleton width="42%" height={14} />
                <Skeleton width="28%" height={10} />
              </div>
            </div>
            <Skeleton width="92%" height={12} />
            <Skeleton width="70%" height={12} />
            {item === 0 ? <div className={styles.skeletonMedia} /> : null}
            <div className={styles.skeletonActions}>
              <Skeleton width={48} height={16} />
              <Skeleton width={40} height={16} />
              <Skeleton width={56} height={16} style={{ marginLeft: "auto" }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function HomePage() {
  const { user, loading: sessionLoading } = useSession();
  const { data, isLoading, isError, error, refetch } = useHomeQuery();
  const tournamentsQuery = useQuery({
    queryKey: ["tournaments", "home"],
    queryFn: () => api.tournaments(),
    staleTime: 60_000,
    retry: 1
  });
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const queryKey = homeKeys.viewer(user?.id);

  const updatePost = (post: Post) => {
    queryClient.setQueryData<HomeData>(queryKey, (current) => replaceHomePost(current, post));
  };

  const updateStory = (story: Story) => {
    queryClient.setQueryData<HomeData>(queryKey, (current) => replaceHomeStory(current, story));
  };

  const balance = data?.wallet?.balance ?? user?.credits_balance ?? null;
  const loading = sessionLoading || isLoading;
  const events = tournamentsQuery.data?.items ?? [];
  const event = events.find((item) => item.status === "live")
    ?? events.find((item) => item.status === "open")
    ?? events[0];

  return (
    <div className={styles.home} data-testid="home-page">
      <StatusRow balance={balance} canOpenWallet={Boolean(user)} />

      {loading ? (
        <HomeSkeleton />
      ) : isError || !data ? (
        <div className={styles.errorWrap}>
          <ErrorState message={homeErrorMessage(error)} onRetry={() => void refetch()} />
        </div>
      ) : (
        <>
          <StoryRail
            stories={data.stories}
            onCreate={user ? () => navigate("/crear?tab=historia") : undefined}
            onViewed={updateStory}
          />

          {tournamentsQuery.isLoading ? (
            <div className={styles.eventLoading} aria-busy="true" aria-label="Cargando torneos">
              <Skeleton width="100%" height={208} />
            </div>
          ) : event ? (
            <EventHero event={event} />
          ) : (
            <EventEmpty />
          )}

          <div className={styles.filters} role="group" aria-label="Filtros de comunidad">
            <button type="button" className={`${styles.chip} ${styles.chipActive}`.trim()}>
              <Icon name="whatshot" size={16} filled />
              <span>Destacados</span>
            </button>
            <button type="button" className={styles.chip} disabled title="Disponible en una siguiente fase">
              Escuadras
            </button>
            <button type="button" className={styles.chip} disabled title="Disponible en una siguiente fase">
              Clips Épicos
            </button>
            <button type="button" className={styles.chip} disabled title="Disponible en una siguiente fase">
              Reclutamiento
            </button>
          </div>

          <section className={styles.feed} aria-label="Publicaciones de la comunidad" data-testid="home-feed">
            {data.feed.length ? (
              data.feed.map((post) => <PostCard key={post.id} post={post} onChange={updatePost} />)
            ) : (
              <EmptyState
                icon="campaign"
                title="Aún no hay publicaciones"
                body="La actividad oficial y de la comunidad aparecerá aquí cuando exista contenido real."
              />
            )}
          </section>
        </>
      )}
    </div>
  );
}
