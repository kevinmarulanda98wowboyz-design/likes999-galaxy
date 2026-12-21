import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, asset, avatarFor, postMediaFor, relative, type Post, type Story, type Tournament } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useRemoteConfig } from "../../lib/remoteConfig";
import { uniqueById } from "../../lib/collections";
import { prefetchRoute } from "../../lib/prefetch";
import { TOURNAMENTS_ENABLED } from "../../lib/features";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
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
  const { copy } = useRemoteConfig();
  const value = balance == null ? "— G" : `${balance.toLocaleString("es-CO")} G`;
  return (
    <div className={styles.statusRow}>
      <div className={styles.statusLeft}>
        <span className={styles.pulse} aria-hidden="true" />
        <span className={styles.statusLabel}>{copy("home.season", "Temporada 38 • Activa")}</span>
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
// The 1536x864 (16:9) art lives at public/assets/stitch/griid-battle-community.webp.
// If it fails to load, the banner falls back once to the existing home banner and then to a gradient.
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

function FeedFilters({
  value,
  onChange,
  canFollow,
  compact,
  onCompact
}: {
  value: FeedFilter;
  onChange: (value: FeedFilter) => void;
  canFollow: boolean;
  compact: boolean;
  onCompact: () => void;
}) {
  return (
    <div className={styles.filters} role="group" aria-label="Filtros del feed">
      <GriidChip className={styles.feedFilter} selected={value === "all"} onClick={() => onChange("all")}>
        <Icon name="whatshot" size={16} filled />
        Destacados
      </GriidChip>
      <GriidChip
        className={styles.feedFilter}
        selected={value === "following"}
        disabled={!canFollow}
        title={canFollow ? "Publicaciones de las cuentas que sigues" : "Inicia sesión para ver Siguiendo"}
        onClick={() => onChange("following")}
      >
        <Icon name="group" size={16} filled />
        Siguiendo
      </GriidChip>
      <GriidChip className={styles.feedFilter} selected={compact} onClick={onCompact}>
        <Icon name="view_stream" size={16} filled={compact} />
        Compacto
      </GriidChip>
    </div>
  );
}

function CompactPostRow({ post }: { post: Post }) {
  const media = postMediaFor(post.clip_poster_url || post.media_url);
  return (
    <Link to={`/p/${post.id}`} className={styles.compactRow}>
      <img className={styles.compactAvatar} src={avatarFor(post.author)} alt="" />
      <span className={styles.compactCopy}>
        <strong>{post.author.display_name}{post.author.is_verified ? <VerifiedMark size={11} /> : null} <small>{relative(post.created_at)}</small></strong>
        <span>{post.body || "Publicación con multimedia"}</span>
      </span>
      {media ? <img className={styles.compactThumb} src={media} alt="" loading="lazy" /> : null}
      <span className={styles.compactLikes}><Icon name="favorite" size={13} />{post.likes}</span>
    </Link>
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
        <div className={styles.quickHeadCopy}>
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
  const { feature } = useRemoteConfig();
  const tournamentsEnabled = TOURNAMENTS_ENABLED && feature("tournaments", true);
  const { data, isLoading, isError, error, refetch } = useHomeQuery();
  const [refreshing, setRefreshing] = useState(false);
  const tournamentsQuery = useQuery({
    queryKey: ["tournaments", "home"],
    queryFn: () => api.tournaments(),
    enabled: tournamentsEnabled,
    staleTime: 60_000,
    retry: 1
  });
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const filter: FeedFilter = searchParams.get("feed") === "following" ? "following" : "all";
  const setFilter = (value: FeedFilter) => {
    setSearchParams(value === "following" ? { feed: "following" } : {}, { replace: true });
  };
  const queryKey = homeKeys.viewer(user?.id);
  const feedRef = useRef<HTMLElement>(null);
  const [seenTop, setSeenTop] = useState<number | null>(null);
  const [pendingTop, setPendingTop] = useState<number | null>(null);
  const [newPosts, setNewPosts] = useState(0);
  const [pull, setPull] = useState(0);
  const [compact, setCompact] = useState(() => {
    try { return window.localStorage.getItem("griid.feed.compact") === "1"; } catch { return false; }
  });
  const pullRef = useRef(0);
  const toggleCompact = () => {
    setCompact((current) => {
      try { window.localStorage.setItem("griid.feed.compact", current ? "0" : "1"); } catch { /* storage may be blocked */ }
      return !current;
    });
  };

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
  useEffect(() => {
    const urls = new Set<string>();
    for (const post of (data?.feed ?? []).slice(0, 6)) {
      const cover = postMediaFor(post.clip_poster_url || post.media_url);
      if (cover) urls.add(cover);
      for (const item of post.media?.slice(0, 2) ?? []) {
        const media = postMediaFor(item.url);
        if (media) urls.add(media);
      }
      const avatar = avatarFor(post.author);
      if (avatar) urls.add(avatar);
    }
    for (const story of (data?.stories ?? []).slice(0, 8)) {
      if (story.media_kind !== "video" && story.media_url) urls.add(story.media_url);
      const avatar = avatarFor(story.author);
      if (avatar) urls.add(avatar);
    }
    for (const url of urls) {
      const image = new window.Image();
      image.decoding = "async";
      image.src = url;
    }
  }, [data?.feed, data?.stories]);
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
  const topPostId = filteredFeed[0]?.id ?? null;

  useEffect(() => {
    if (topPostId == null) return;
    if (seenTop == null) {
      setSeenTop(topPostId);
      return;
    }
    if (topPostId === seenTop) return;
    if (window.scrollY > 240) {
      if (pendingTop !== topPostId) {
        setPendingTop(topPostId);
        setNewPosts((count) => count + 1);
      }
    } else {
      setSeenTop(topPostId);
      setPendingTop(null);
    }
  }, [pendingTop, seenTop, topPostId]);

  useEffect(() => {
    const start = { x: null as number | null, y: null as number | null, axis: null as "x" | "y" | null };
    const isHorizontalScroller = (target: EventTarget | null) => {
      let node = target instanceof Element ? target : null;
      while (node && node !== document.body) {
        const style = window.getComputedStyle(node);
        if ((style.overflowX === "auto" || style.overflowX === "scroll") && node.scrollWidth > node.clientWidth + 1) {
          return true;
        }
        node = node.parentElement;
      }
      return false;
    };
    const resetPull = () => {
      pullRef.current = 0;
      setPull(0);
    };
    const onStart = (event: TouchEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      if (
        window.scrollY > 0 ||
        event.touches.length !== 1 ||
        target?.closest("[data-pull-ignore]") ||
        isHorizontalScroller(target)
      ) {
        start.x = null;
        start.y = null;
        start.axis = null;
        return;
      }
      start.x = event.touches[0].clientX;
      start.y = event.touches[0].clientY;
      start.axis = null;
    };
    const onMove = (event: TouchEvent) => {
      if (start.x == null || start.y == null || event.touches.length !== 1) return;
      const touch = event.touches[0];
      const dx = touch.clientX - start.x;
      const dy = touch.clientY - start.y;
      if (start.axis == null && (Math.abs(dx) > 6 || Math.abs(dy) > 6)) {
        start.axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y";
      }
      if (start.axis === "x") {
        resetPull();
        return;
      }
      if (dy <= 0 || window.scrollY > 0) {
        resetPull();
        return;
      }
      const resisted = Math.min(72, dy * 0.45);
      pullRef.current = resisted;
      setPull(resisted);
      if (dy > 8) event.preventDefault();
    };
    const onEnd = () => {
      if (start.y == null) return;
      const shouldRefresh = pullRef.current >= 56;
      start.x = null;
      start.y = null;
      start.axis = null;
      resetPull();
      if (shouldRefresh) {
        setRefreshing(true);
        const minimumVisible = new Promise((resolve) => window.setTimeout(resolve, 450));
        void Promise.allSettled([refetch(), minimumVisible]).then(() => setRefreshing(false));
      }
    };
    window.addEventListener("touchstart", onStart, { passive: true });
    window.addEventListener("touchmove", onMove, { passive: false });
    window.addEventListener("touchend", onEnd);
    window.addEventListener("touchcancel", onEnd);
    return () => {
      window.removeEventListener("touchstart", onStart);
      window.removeEventListener("touchmove", onMove);
      window.removeEventListener("touchend", onEnd);
      window.removeEventListener("touchcancel", onEnd);
    };
  }, [refetch]);

  useEffect(() => {
    let done = false;
    const onScroll = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight;
      if (!done && max > 0 && window.scrollY / max >= 0.8) {
        done = true;
        prefetchRoute("/explorar");
      }
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const revealNewPosts = () => {
    setSeenTop(topPostId);
    setPendingTop(null);
    setNewPosts(0);
    feedRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <GriidAppShell active="inicio" headerVariant="hub">
      <div
        className={styles.pullIndicator}
        style={{
          opacity: refreshing ? 1 : Math.min(1, pull / 36),
          transform: `scale(${refreshing ? 1 : 0.72 + Math.min(0.28, pull / 128)})`
        }}
        role="status"
        aria-label={refreshing ? "Actualizando" : undefined}
        aria-hidden={refreshing ? undefined : pull === 0}
      >
        <span
          className={`${styles.pullSpinner} ${refreshing ? styles.pullSpinnerActive : ""}`.trim()}
          style={refreshing ? undefined : { transform: `rotate(${Math.min(300, pull * 5)}deg)` }}
        />
      </div>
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
              onCreate={user ? () => navigate("/crear/historia") : undefined}
              onViewed={updateStory}
              align="left"
              seeAll
            />

            <BattleCommunityBanner />

            {tournamentsEnabled ? (
              tournamentsQuery.isLoading ? (
                <GriidSkeleton width="100%" height={208} />
              ) : event ? (
                <FeaturedEvent event={event} />
              ) : (
                <EventEmpty />
              )
            ) : null}

            <QuickAccessCarousel />

            <FeedFilters
              value={filter}
              onChange={setFilter}
              canFollow={Boolean(user)}
              compact={compact}
              onCompact={toggleCompact}
            />

            <section ref={feedRef} className={styles.feed} aria-label="Publicaciones de la comunidad" data-testid="home-feed">
              {newPosts > 0 ? (
                <button type="button" className={styles.newPostsPill} onClick={revealNewPosts}>
                  <Icon name="arrow_upward" size={15} />
                  {newPosts === 1 ? "Nueva publicación" : `${newPosts} publicaciones nuevas`}
                </button>
              ) : null}
              {feedLoading ? (
                <GriidSkeleton width="100%" height={220} />
              ) : feedError ? (
                <ErrorState message={homeErrorMessage(feedError)} onRetry={() => void followingQuery.refetch()} />
              ) : filteredFeed.length ? (
                compact ? (
                  filteredFeed.map((post) => <CompactPostRow key={post.id} post={post} />)
                ) : (
                  filteredFeed.map((post, index) => (
                    <PostCard key={post.id} post={post} onChange={updatePost} variant="home" priority={index < 3} />
                  ))
                )
              ) : (
                <EmptyState
                  icon={filter === "following" ? "group" : "campaign"}
                  title={filter === "following" ? "Tu feed Siguiendo está vacío" : "Aún no hay publicaciones"}
                  body={
                    filter === "following"
                      ? "Sigue a más jugadores para ver aquí sus publicaciones."
                      : "La actividad oficial y de la comunidad aparecerá aquí cuando exista contenido real."
                  }
                  action={
                    filter === "following" ? (
                      <Link to="/explorar" className={styles.emptyCta}>Descubrir jugadores</Link>
                    ) : user ? (
                      <Link to="/crear/publicacion" className={styles.emptyCta}>Crear la primera publicación</Link>
                    ) : (
                      <Link to="/entrar" className={styles.emptyCta}>Entrar y participar</Link>
                    )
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
