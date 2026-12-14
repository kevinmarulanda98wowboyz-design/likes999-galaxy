import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { api, asset, type Post, type Story, type Tournament } from "../../lib/api";
import { useSession } from "../../lib/session";
import { uniqueById } from "../../lib/collections";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { PostCard } from "../../components/social/PostCard";
import { StoryRail } from "../../components/social/StoryRail";
import {
  GriidAppShell,
  GriidBadge,
  GriidButton,
  GriidCard,
  GriidChip,
  GriidSkeleton
} from "../../design-system";
import {
  homeKeys,
  replaceHomePost,
  replaceHomeStory,
  type HomeData
} from "../../services/api/home";
import { useHomeQuery } from "./useHomeQuery";
import styles from "./HomePage.module.css";

type FeedFilter = "all" | "following";

function homeErrorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) {
    return "El servidor no está disponible en este momento. Vuelve a intentarlo.";
  }
  return message;
}

function eventStatus(value: string): string {
  if (value === "live") return "En Vivo";
  if (value === "open") return "Inscripciones abiertas";
  return value || "Torneo";
}

function eventSchedule(event: Tournament): string {
  if (event.status === "live") return "En vivo ahora";
  if (!event.starts_at) return "Fecha por confirmar";
  const date = new Date(event.starts_at);
  if (Number.isNaN(date.getTime())) return "Fecha por confirmar";
  return `Comienza ${new Intl.DateTimeFormat("es-CO", {
    dateStyle: "medium",
    timeStyle: "short"
  }).format(date)}`;
}

function eventMode(event: Tournament): string {
  if (event.mode === "squad") return "Escuadras";
  return event.mode || "Competitivo";
}

function StatusRow({ balance, canOpenWallet }: { balance: number | null; canOpenWallet: boolean }) {
  const value = balance == null ? "— G" : `${balance.toLocaleString("es-CO")} G`;
  return (
    <div className={styles.statusRow}>
      <div className={styles.statusLeft}>
        <span className={styles.pulse} aria-hidden="true" />
        <span className={styles.statusLabel}>Temporada 38 • Activa</span>
      </div>
      <Link
        to={canOpenWallet ? "/wallet" : "/entrar?next=%2Fwallet"}
        className={styles.wallet}
        aria-label="Ver saldo de G Coins y billetera"
      >
        <Icon name="monetization_on" size={14} filled className={styles.walletIcon} />
        <span className={styles.walletValue}>{value}</span>
      </Link>
    </div>
  );
}

const BATTLE_COMMUNITY_ALT = "GRIID comunidad Free Fire: comparte videos, aprende y ayúdanos a mejorar tu nivel y potenciar tu cuenta. Juntos somos más fuertes.";
// Binary pending: place the 1536x864 (16:9) art at public/assets/stitch/griid-battle-community.webp.
// Until it exists, the banner swaps once to the existing home banner and never renders a broken icon.
const BATTLE_COMMUNITY_BANNER = asset("griid-battle-community.webp");
const BATTLE_COMMUNITY_FALLBACK = asset("home/banner-combo.png");

function BattleCommunityBanner() {
  const [src, setSrc] = useState(BATTLE_COMMUNITY_BANNER);
  const [failed, setFailed] = useState(false);

  return (
    <div className={styles.battleBanner}>
      {failed ? (
        <div className={styles.battleBannerFallback} role="img" aria-label={BATTLE_COMMUNITY_ALT} />
      ) : (
        <img
          className={styles.battleBannerImg}
          src={src}
          alt={BATTLE_COMMUNITY_ALT}
          width={1536}
          height={864}
          loading="eager"
          fetchPriority="high"
          decoding="async"
          onError={() => {
            if (src !== BATTLE_COMMUNITY_FALLBACK) setSrc(BATTLE_COMMUNITY_FALLBACK);
            else setFailed(true);
          }}
        />
      )}
    </div>
  );
}

function FeaturedEvent({ event }: { event: Tournament }) {
  const navigate = useNavigate();
  return (
    <GriidCard className={styles.eventCard} data-testid="home-event">
      <div
        className={styles.eventMedia}
        style={{ backgroundImage: `url(${asset("home/banner-combo.png")})` }}
      >
        <div className={styles.eventScrim} aria-hidden="true" />
        <div className={styles.eventTop}>
          <GriidBadge tone="gold">
            <Icon name="emoji_events" size={16} filled />
            Gran Torneo FF
          </GriidBadge>
          <span className={`${styles.eventStatus} ${event.status === "live" ? styles.eventLive : ""}`.trim()}>
            <span className={styles.eventDot} aria-hidden="true" />
            {eventStatus(event.status)}
          </span>
        </div>
        <div className={styles.eventBottom}>
          <span className={styles.eventKicker}>{eventMode(event)}</span>
          <h2 className={styles.eventTitle}>{event.name}</h2>
          <p className={styles.eventBody}>
            {event.description || "Convocatoria oficial de la comunidad GRIID."}
          </p>
          <div className={styles.eventFooter}>
            <div className={styles.eventMeta}>
              <span><Icon name="schedule" size={16} /> {eventSchedule(event)}</span>
              <span><Icon name="groups" size={16} /> {event.participants}/{event.max_participants}</span>
            </div>
            <GriidButton size="sm" onClick={() => navigate(`/torneos/${event.slug}`)}>
              Ver evento
              <Icon name="arrow_forward" size={16} />
            </GriidButton>
          </div>
        </div>
      </div>
    </GriidCard>
  );
}

function EventEmpty() {
  return (
    <GriidCard className={styles.eventCard} data-testid="home-event-empty">
      <div
        className={`${styles.eventMedia} ${styles.eventEmptyMedia}`.trim()}
        style={{ backgroundImage: `url(${asset("home/banner-combo.png")})` }}
      >
        <div className={styles.eventScrim} aria-hidden="true" />
        <div className={styles.eventBottom}>
          <span className={styles.eventKicker}>Torneos GRIID</span>
          <h2 className={styles.eventTitle}>Sin convocatoria activa</h2>
          <p className={styles.eventBody}>
            Cuando el equipo publique un torneo real aparecerá aquí con su fecha, cupos y reglas.
          </p>
          <div className={styles.eventFooter}>
            <Link to="/torneos" className={styles.eventEmptyLink}>Ver torneos</Link>
          </div>
        </div>
      </div>
    </GriidCard>
  );
}

function FeedFilters({ value, onChange, canFollow }: { value: FeedFilter; onChange: (value: FeedFilter) => void; canFollow: boolean }) {
  return (
    <div className={styles.filters} role="group" aria-label="Filtros del feed">
      <GriidChip selected={value === "all"} onClick={() => onChange("all")}>
        <Icon name="whatshot" size={16} filled />
        Destacados
      </GriidChip>
      <GriidChip
        selected={value === "following"}
        disabled={!canFollow}
        title={canFollow ? "Publicaciones de las cuentas que sigues" : "Inicia sesión para ver Siguiendo"}
        onClick={() => onChange("following")}
      >
        <Icon name="group" size={16} filled />
        Siguiendo
      </GriidChip>
    </div>
  );
}


const QUICK_ACCESS = [
  {
    title: "Herramientas",
    body: "Utilidades para jugar mejor",
    icon: "handyman",
    to: "/herramientas"
  },
  {
    title: "Grupos",
    body: "Encuentra tu próxima escuadra",
    icon: "groups",
    to: "/grupos"
  },
  {
    title: "Clanes",
    body: "Compite con tu clan",
    icon: "shield",
    to: "/clanes"
  },
  {
    title: "Ajustes",
    body: "Cuenta, privacidad y seguridad",
    icon: "settings",
    to: "/ajustes"
  }
] as const;

function QuickAccessCarousel() {
  const trackRef = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);

  const syncActive = () => {
    const track = trackRef.current;
    if (!track) return;
    const cards = Array.from(track.children) as HTMLElement[];
    if (!cards.length) return;
    const next = cards.reduce((best, card, index) => (
      Math.abs(card.offsetLeft - track.scrollLeft) < Math.abs(cards[best].offsetLeft - track.scrollLeft)
        ? index
        : best
    ), 0);
    setActive(next);
  };

  const goTo = (index: number) => {
    const track = trackRef.current;
    const card = track?.children[index] as HTMLElement | undefined;
    if (!track || !card) return;
    track.scrollTo({ left: card.offsetLeft, behavior: "smooth" });
    setActive(index);
  };

  return (
    <section className={styles.quickSection} aria-label="Accesos rápidos" data-testid="home-quick-access">
      <div className={styles.quickHead}>
        <div>
          <span className={styles.quickEyebrow}>Atajos GRIID</span>
          <h2 className={styles.quickTitle}>Accesos rápidos</h2>
        </div>
        <span className={styles.quickHint}>Desliza</span>
      </div>
      <div ref={trackRef} className={styles.quickTrack} onScroll={syncActive}>
        {QUICK_ACCESS.map((item) => (
          <Link key={item.title} to={item.to} className={styles.quickCard}>
            <span className={styles.quickIcon}><Icon name={item.icon} size={22} filled /></span>
            <span className={styles.quickCopy}>
              <strong>{item.title}</strong>
              <small>{item.body}</small>
            </span>
            <Icon name="chevron_right" size={18} className={styles.quickArrow} />
          </Link>
        ))}
      </div>
      <div className={styles.quickDots} role="group" aria-label="Posición del carrusel">
        {QUICK_ACCESS.map((item, index) => (
          <button
            key={item.title}
            type="button"
            className={`${styles.quickDot} ${active === index ? styles.quickDotActive : ""}`.trim()}
            onClick={() => goTo(index)}
            aria-label={`Ir a ${item.title}`}
            aria-current={active === index ? "true" : undefined}
          />
        ))}
      </div>
    </section>
  );
}

function HomeFooter() {
  return (
    <footer className={styles.homeFooter}>
      <span className={styles.footerBrand}>GRIID.online</span>
      <span className={styles.footerDot} aria-hidden="true" />
      <span>Tu comunidad Free Fire oficial</span>
      <small>© 2026 GRIID · Todos los derechos reservados</small>
    </footer>
  );
}

function HomeSkeleton() {
  return (
    <div className={styles.skeleton} aria-busy="true" aria-label="Cargando inicio">
      <div className={styles.skeletonStories}>
        <div className={styles.skeletonHead}>
          <GriidSkeleton width={156} height={20} />
          <GriidSkeleton width={58} height={12} />
        </div>
        <div className={styles.skeletonStoryTrack}>
          {[0, 1, 2, 3, 4].map((item) => (
            <div key={item} className={styles.skeletonStory}>
              <GriidSkeleton width={64} height={64} circle />
              <GriidSkeleton width={48} height={9} />
            </div>
          ))}
        </div>
      </div>
      <GriidSkeleton width="100%" height={208} />
      <div className={styles.skeletonChips}>
        {[92, 78, 96, 110].map((width, index) => (
          <GriidSkeleton key={index} width={width} height={30} />
        ))}
      </div>
      {[0, 1].map((item) => (
        <div key={item} className={styles.skeletonCard}>
          <div className={styles.skeletonHead}>
            <GriidSkeleton width={40} height={40} circle />
            <div className={styles.skeletonCopy}>
              <GriidSkeleton width="42%" height={14} />
              <GriidSkeleton width="28%" height={10} />
            </div>
          </div>
          <GriidSkeleton width="92%" height={12} />
          <GriidSkeleton width="70%" height={12} />
          {item === 0 ? <GriidSkeleton width="100%" height={224} /> : null}
        </div>
      ))}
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
  const [filter, setFilter] = useState<FeedFilter>("all");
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
  const feed = uniqueById(data?.feed ?? []);
  const followingQuery = useQuery({
    queryKey: ["home", "following", user?.id],
    queryFn: () => api.feed(40, "following"),
    enabled: filter === "following" && Boolean(user),
    staleTime: 45_000,
    retry: 1
  });
  const filteredFeed = filter === "following" ? uniqueById(followingQuery.data?.items ?? []) : feed;
  const feedLoading = filter === "following" ? followingQuery.isLoading : false;
  const feedError = filter === "following" ? followingQuery.error : null;

  return (
    <GriidAppShell active="inicio" headerVariant="hub" fixedHeader>
      <div className={styles.home} data-testid="home-page">
        <StatusRow balance={balance} canOpenWallet={Boolean(user)} />

        <BattleCommunityBanner />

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
              onCreate={user ? () => navigate("/crear/historia") : undefined}
              onViewed={updateStory}
            />

            {tournamentsQuery.isLoading ? (
              <GriidSkeleton width="100%" height={208} />
            ) : event ? (
              <FeaturedEvent event={event} />
            ) : (
              <EventEmpty />
            )}

            <QuickAccessCarousel />

            <FeedFilters value={filter} onChange={setFilter} canFollow={Boolean(user)} />

            <section className={styles.feed} aria-label="Publicaciones de la comunidad" data-testid="home-feed">
              {feedLoading ? (
                <GriidSkeleton width="100%" height={220} />
              ) : feedError ? (
                <ErrorState message={homeErrorMessage(feedError)} onRetry={() => void followingQuery.refetch()} />
              ) : filteredFeed.length ? (
                filteredFeed.map((post, index) => (
                  <PostCard key={post.id} post={post} onChange={updatePost} variant="home" priority={index < 3} />
                ))
              ) : (
                <EmptyState
                  icon={filter === "following" ? "group" : "campaign"}
                  title={filter === "following" ? "Tu feed Siguiendo está vacío" : "Aún no hay publicaciones"}
                  body={
                    filter === "following"
                      ? "Sigue a más jugadores para ver aquí sus publicaciones."
                      : "La actividad oficial y de la comunidad aparecerá aquí cuando exista contenido real."
                  }
                />
              )}
            </section>
          </>
        )}
      </div>
      <HomeFooter />
    </GriidAppShell>
  );
}
