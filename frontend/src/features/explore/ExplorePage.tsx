import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, avatarFor, type Post, type Space, type Tournament, type User } from "../../lib/api";
import { TOURNAMENTS_ENABLED } from "../../lib/features";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import { FollowButton } from "../../components/social/FollowButton";
import { PostCard } from "../../components/social/PostCard";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge,
  GriidCard,
  GriidChip,
  GriidSearchBar,
  GriidSkeleton
} from "../../design-system";
import styles from "./ExplorePage.module.css";

type ExploreFilter = "todos" | "juegos" | "eventos" | "noticias" | "creadores" | "clanes";

const ALL_FILTERS: Array<{ id: ExploreFilter; label: string }> = [
  { id: "todos", label: "Todo" },
  { id: "juegos", label: "Juegos" },
  { id: "eventos", label: "Eventos" },
  { id: "noticias", label: "Noticias" },
  { id: "creadores", label: "Creadores" },
  { id: "clanes", label: "Clanes" }
];

const FILTERS = TOURNAMENTS_ENABLED
  ? ALL_FILTERS
  : ALL_FILTERS.filter((item) => item.id !== "eventos");

const FEATURES = [
  {
    id: "eventos",
    title: "Eventos",
    subtitle: "En vivo & Salas",
    icon: "celebration",
    tone: "violet",
    to: "/torneos"
  },
  {
    id: "torneos",
    title: "Torneos",
    subtitle: "Premios & Copas",
    icon: "emoji_events",
    tone: "emerald",
    to: "/torneos"
  },
  {
    id: "noticias",
    title: "Noticias",
    subtitle: "Parches & Meta",
    icon: "campaign",
    tone: "gold",
    to: "/novedades"
  },
  {
    id: "creadores",
    title: "Creadores",
    subtitle: "Clips & Directos",
    icon: "sports_esports",
    tone: "cyan",
    to: "/directorio"
  }
] as const;

const VISIBLE_FEATURES = TOURNAMENTS_ENABLED
  ? FEATURES
  : FEATURES.filter((feature) => feature.id !== "eventos" && feature.id !== "torneos");

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) {
    return "El servidor no está disponible en este momento. Vuelve a intentarlo.";
  }
  return message;
}

function formatFollowers(value: number): string {
  return new Intl.NumberFormat("es-CO", { notation: "compact", maximumFractionDigits: 1 }).format(value || 0);
}

function tournamentStatus(value: string): string {
  if (value === "live") return "En vivo";
  if (value === "open") return "Inscripciones abiertas";
  return value || "Torneo";
}

function SectionHead({
  icon,
  title,
  action,
  tone = "gold"
}: {
  icon: string;
  title: string;
  action?: ReactNode;
  tone?: "gold" | "cyan";
}) {
  return (
    <div className={styles.sectionHead}>
      <div className={styles.sectionTitleWrap}>
        <Icon name={icon} size={20} filled className={tone === "cyan" ? styles.cyanIcon : styles.goldIcon} />
        <h2 className={styles.sectionTitle}>{title}</h2>
      </div>
      {action ? <div className={styles.sectionAction}>{action}</div> : null}
    </div>
  );
}

function RecommendedTournament({ tournament }: { tournament: Tournament }) {
  return (
    <Link to={`/torneos/${tournament.slug}`} className={styles.recommendCard}>
      <span className={styles.recommendIcon}>
        <Icon name="emoji_events" size={34} filled />
        <span className={styles.recommendSpark} aria-hidden="true" />
      </span>
      <span className={styles.recommendCopy}>
        <span className={styles.recommendMeta}>
          <GriidBadge tone="gold">Oficial GRIID</GriidBadge>
          <span className={styles.recommendLive}>
            <span className={styles.liveDot} aria-hidden="true" />
            {tournament.participants}/{tournament.max_participants} cupos
          </span>
        </span>
        <strong className={styles.recommendTitle}>{tournament.name}</strong>
        <span className={styles.recommendBody}>
          {tournament.description || `${tournamentStatus(tournament.status)} · ${tournament.mode || "Competitivo"}`}
        </span>
      </span>
      <span className={styles.recommendArrow} aria-hidden="true">
        <Icon name="chevron_right" size={18} />
      </span>
    </Link>
  );
}

function OfficialPostCard({ post }: { post: Post }) {
  return (
    <Link to={`/p/${post.id}`} className={`${styles.recommendCard} ${styles.recommendCommunity}`}>
      <span className={styles.communityThumb}>
        <GriidAvatar src={avatarFor(post.author)} alt="" size={64} ring="violet" online={post.author.is_online} profileId={post.author.id} frame={post.author.frame} />
        <span className={styles.communityLabel}>GRIID</span>
      </span>
      <span className={styles.recommendCopy}>
        <span className={styles.recommendMeta}>
          <GriidBadge tone="violet">Comunidad</GriidBadge>
          <span className={styles.recommendMuted}>Oficial GRIID</span>
        </span>
        <strong className={styles.recommendTitle}>{post.author.display_name}{post.author.is_verified ? <VerifiedMark size={13} /> : null}</strong>
        <span className={styles.recommendBody}>{post.body || "Publicación oficial de la comunidad."}</span>
      </span>
      <span className={styles.recommendArrow} aria-hidden="true">
        <Icon name="arrow_forward" size={18} />
      </span>
    </Link>
  );
}

function TrendingCreator({ person }: { person: User }) {
  return (
    <article className={styles.creatorCard}>
      <Link to={`/u/${person.id}`} className={styles.creatorLink}>
        <span className={styles.creatorAvatarWrap}>
          <GriidAvatar src={avatarFor(person)} alt="" size={56} ring={person.is_verified ? "gold" : "cyan"} online={person.is_online} frame={person.frame} />
          <span className={styles.creatorMark} aria-hidden="true">
            <Icon name={person.is_verified ? "verified" : "bolt"} size={12} filled />
          </span>
        </span>
        <strong className={styles.creatorName}>{person.display_name}{person.is_verified ? <VerifiedMark size={12} /> : null}</strong>
        <span className={styles.creatorMeta}>{formatFollowers(person.followers_count)} seguidores</span>
      </Link>
      <FollowButton userId={person.id} displayName={person.display_name} size="xs" />
    </article>
  );
}

function CreatorRow({ person }: { person: User }) {
  return (
    <GriidCard className={styles.userRow}>
      <div className={styles.userLink}>
        <Link to={`/u/${person.id}`} className={styles.userIdentity}>
          <GriidAvatar src={avatarFor(person)} alt="" size={44} ring={person.is_verified ? "gold" : "muted"} online={person.is_online} frame={person.frame} />
          <span className={styles.userCopy}>
            <strong className={styles.userName}>
              {person.display_name}
              {person.is_verified ? <Icon name="verified" size={15} filled className={styles.verifiedIcon} /> : null}
            </strong>
            <span className={styles.userMeta}>
              @{person.handle || person.id} · {formatFollowers(person.followers_count)} seguidores
            </span>
          </span>
        </Link>
        <FollowButton userId={person.id} displayName={person.display_name} size="sm" />
      </div>
    </GriidCard>
  );
}

function TournamentRow({ tournament }: { tournament: Tournament }) {
  return (
    <Link to={`/torneos/${tournament.slug}`} className={styles.tournamentRow}>
      <span className={styles.tournamentIcon}>
        <Icon name="emoji_events" size={24} filled />
      </span>
      <span className={styles.tournamentCopy}>
        <span className={styles.tournamentMeta}>
          <span>{tournamentStatus(tournament.status)}</span>
          <span>·</span>
          <span>{tournament.participants}/{tournament.max_participants} cupos</span>
        </span>
        <strong>{tournament.name}</strong>
        <span className={styles.tournamentBody}>{tournament.description || "Convocatoria oficial de GRIID."}</span>
      </span>
      <Icon name="chevron_right" size={18} className={styles.rowChevron} />
    </Link>
  );
}

function SpaceRow({ space }: { space: Space }) {
  return (
    <Link to={`/${space.kind === "clan" ? "clanes" : "grupos"}/${space.id}`} className={styles.tournamentRow}>
      <span className={styles.spaceIcon}>
        <Icon name={space.kind === "clan" ? "shield" : "groups"} size={24} filled />
      </span>
      <span className={styles.tournamentCopy}>
        <span className={styles.tournamentMeta}>
          <span>{space.kind_label || "Clan"}</span>
          <span>·</span>
          <span>{space.member_count || 0} miembros</span>
        </span>
        <strong>{space.name}</strong>
        <span className={styles.tournamentBody}>{space.description || "Comunidad de GRIID."}</span>
      </span>
      <Icon name="chevron_right" size={18} className={styles.rowChevron} />
    </Link>
  );
}

function PostList({ posts, onChange }: { posts: Post[]; onChange: (post: Post) => void }) {
  return (
    <div className={styles.postList}>
      {posts.map((post) => <PostCard key={post.id} post={post} onChange={onChange} />)}
    </div>
  );
}

export function ExplorePage({ initialFilter = "todos" }: { initialFilter?: ExploreFilter }) {
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [submitted, setSubmitted] = useState((params.get("q") ?? "").trim());
  const [filter, setFilter] = useState<ExploreFilter>(initialFilter);
  const [postOverrides, setPostOverrides] = useState<Record<number, Post>>({});

  const searchEnabled = submitted.length >= 2;
  const searching = submitted.length > 0;
  const feedScope = filter === "juegos" ? "videos" : filter === "noticias" ? "official" : "all";

  const feedQuery = useQuery({
    queryKey: ["explore", "feed", feedScope],
    queryFn: () => api.feed(30, feedScope),
    enabled: !searching && (filter === "todos" || filter === "juegos" || filter === "noticias"),
    staleTime: 30_000,
    retry: 1
  });
  const directoryQuery = useQuery({
    queryKey: ["explore", "directory"],
    queryFn: () => api.directory("", false),
    staleTime: 60_000,
    retry: 1
  });
  const tournamentsQuery = useQuery({
    queryKey: ["explore", "tournaments"],
    queryFn: () => api.tournaments(),
    enabled: TOURNAMENTS_ENABLED,
    staleTime: 60_000,
    retry: 1
  });
  const officialQuery = useQuery({
    queryKey: ["explore", "official"],
    queryFn: () => api.feed(6, "official"),
    staleTime: 60_000,
    retry: 1
  });
  const spacesQuery = useQuery({
    queryKey: ["explore", "clanes"],
    queryFn: () => api.spaces({ kind: "clan" }),
    enabled: !searching && filter === "clanes",
    staleTime: 60_000,
    retry: 1
  });
  const searchQuery = useQuery({
    queryKey: ["explore", "search", submitted],
    queryFn: () => api.search(submitted),
    enabled: searchEnabled,
    staleTime: 15_000,
    retry: 1
  });

  const applyPost = (post: Post) => setPostOverrides((current) => ({ ...current, [post.id]: post }));
  const withOverride = (post: Post) => postOverrides[post.id] ?? post;

  const tournaments = tournamentsQuery.data?.items ?? [];
  const trending = (directoryQuery.data?.items ?? []).slice(0, 3);
  const creators = directoryQuery.data?.items ?? [];
  const officialPost = officialQuery.data?.items?.[0];

  const contentLoading = searching
    ? searchEnabled && searchQuery.isLoading
    : filter === "eventos"
      ? tournamentsQuery.isLoading
      : filter === "clanes"
        ? spacesQuery.isLoading
        : filter === "creadores"
          ? directoryQuery.isLoading
          : feedQuery.isLoading;
  const contentError = searching
    ? searchEnabled ? searchQuery.error : null
    : filter === "eventos"
      ? tournamentsQuery.error
      : filter === "clanes"
        ? spacesQuery.error
        : filter === "creadores"
          ? directoryQuery.error
          : feedQuery.error;

  const retryContent = () => {
    if (searching) {
      if (searchEnabled) void searchQuery.refetch();
    } else if (filter === "eventos") {
      void tournamentsQuery.refetch();
    } else if (filter === "clanes") {
      void spacesQuery.refetch();
    } else if (filter === "creadores") {
      void directoryQuery.refetch();
    } else {
      void feedQuery.refetch();
    }
  };

  const chooseFilter = (next: ExploreFilter) => {
    setFilter(next);
    setQuery("");
    setSubmitted("");
    setParams({});
  };

  const submitSearch = (value: string) => {
    const term = value.trim();
    setQuery(value);
    setSubmitted(term);
    setParams(term ? { q: term } : {});
  };

  const clearSearch = () => {
    setQuery("");
    setSubmitted("");
    setParams({});
  };

  const contentTitle = searching
    ? `Resultados para “${submitted}”`
    : filter === "juegos"
      ? "Clips y partidas"
      : filter === "eventos"
        ? "Torneos y eventos"
        : filter === "noticias"
          ? "Comunicados oficiales"
          : filter === "creadores"
            ? "Creadores de GRIID"
            : filter === "clanes"
              ? "Clanes en GRIID"
              : "Descubrir publicaciones";

  return (
    <GriidAppShell active="explorar" headerVariant="hub">
      <div className={styles.page} data-testid="explore-page">
        <header className={styles.pageHead}>
          <div>
            <span className={styles.eyebrow}>Descubre GRIID</span>
            <h1 className={styles.title}>Explorar</h1>
          </div>
          <Link to="/buscar" className={styles.headAction} aria-label="Abrir búsqueda">
            <Icon name="search" size={20} />
          </Link>
        </header>

        <GriidSearchBar
          value={query}
          onChange={setQuery}
          onClear={clearSearch}
          onSubmit={submitSearch}
          placeholder="Buscar en GRIID..."
          label="Buscar en GRIID"
        />

        <div className={styles.filters} role="group" aria-label="Categorías de exploración">
          {FILTERS.map((item) => (
            <GriidChip
              key={item.id}
              selected={filter === item.id}
              onClick={() => chooseFilter(item.id)}
            >
              {item.label}
            </GriidChip>
          ))}
        </div>

        {!searching ? (
          <section className={styles.featureGrid} aria-label="Categorías destacadas">
            {VISIBLE_FEATURES.map((feature) => (
              <Link
                key={feature.id}
                to={feature.to}
                className={`${styles.featureCard} ${styles[feature.tone]}`.trim()}
              >
                <span className={styles.featureIcon}>
                  <Icon name={feature.icon} size={26} filled />
                </span>
                <span className={styles.featureCopy}>
                  <strong>{feature.title}</strong>
                  <span>{feature.subtitle}</span>
                </span>
              </Link>
            ))}
          </section>
        ) : null}

        {!searching ? (
          <section className={styles.section} aria-label="Recomendados">
            <SectionHead
              icon="stars"
              title="Recomendados"
              action={TOURNAMENTS_ENABLED ? <Link to="/torneos" className={styles.seeAll}>Ver torneos <Icon name="arrow_forward" size={15} /></Link> : null}
            />
            {tournamentsQuery.isLoading || officialQuery.isLoading ? (
              <GriidSkeleton width="100%" height={112} />
            ) : tournamentsQuery.isError && officialQuery.isError ? (
              <ErrorState
                message={errorMessage(tournamentsQuery.error || officialQuery.error)}
                onRetry={() => { void tournamentsQuery.refetch(); void officialQuery.refetch(); }}
              />
            ) : tournaments[0] || officialPost ? (
              <div className={styles.recommendList}>
                {tournaments[0] ? <RecommendedTournament tournament={tournaments[0]} /> : null}
                {officialPost ? <OfficialPostCard post={withOverride(officialPost)} /> : null}
              </div>
            ) : (
              <EmptyState
                icon="stars"
                title="Sin recomendaciones todavía"
                body={TOURNAMENTS_ENABLED ? "Cuando haya torneos o publicaciones oficiales aparecerán aquí." : "Cuando haya publicaciones oficiales aparecerán aquí."}
              />
            )}
          </section>
        ) : null}

        {!searching ? (
          <section className={styles.section} aria-label="En tendencia">
            <SectionHead
              icon="local_fire_department"
              title="En Tendencia"
              tone="cyan"
              action={<Link to="/directorio" className={styles.topRegion}>Top Región</Link>}
            />
            {directoryQuery.isLoading ? (
              <div className={styles.creatorGrid}>
                {[0, 1, 2].map((item) => <GriidSkeleton key={item} width="100%" height={132} />)}
              </div>
            ) : directoryQuery.isError ? (
              <ErrorState message={errorMessage(directoryQuery.error)} onRetry={() => void directoryQuery.refetch()} />
            ) : trending.length ? (
              <div className={styles.creatorGrid}>
                {trending.map((person) => <TrendingCreator key={person.id} person={person} />)}
              </div>
            ) : (
              <EmptyState icon="group" title="Sin creadores todavía" body="La comunidad aparecerá aquí cuando haya perfiles públicos." />
            )}
          </section>
        ) : null}

        <section className={styles.section} aria-label={contentTitle}>
          <SectionHead
            icon={searching ? "search" : filter === "clanes" ? "groups" : filter === "eventos" ? "emoji_events" : filter === "creadores" ? "group" : "dynamic_feed"}
            title={contentTitle}
          />
          {contentLoading ? (
            <div className={styles.skeleton}>
              <GriidSkeleton width="100%" height={148} />
              <GriidSkeleton width="100%" height={148} />
            </div>
          ) : contentError ? (
            <ErrorState message={errorMessage(contentError)} onRetry={retryContent} />
          ) : searching && !searchEnabled ? (
            <EmptyState icon="search" title="Escribe al menos 2 caracteres" body="La búsqueda necesita un término más largo para consultar GRIID." />
          ) : searching ? (
            (searchQuery.data?.users?.length || searchQuery.data?.posts?.length) ? (
              <div className={styles.searchResults}>
                {searchQuery.data?.users?.length ? (
                  <div className={styles.userList}>
                    {searchQuery.data.users.slice(0, 5).map((person) => <CreatorRow key={person.id} person={person} />)}
                  </div>
                ) : null}
                {searchQuery.data?.posts?.length ? (
                  <PostList posts={searchQuery.data.posts.map(withOverride)} onChange={applyPost} />
                ) : null}
              </div>
            ) : (
              <EmptyState
                icon="search_off"
                title="Sin resultados"
                body={`No encontramos publicaciones ni perfiles para “${submitted}”. Prueba otra búsqueda.`}
              />
            )
          ) : filter === "eventos" ? (
            tournaments.length ? (
              <div className={styles.list}>
                {tournaments.map((tournament) => <TournamentRow key={tournament.id} tournament={tournament} />)}
              </div>
            ) : (
              <EmptyState icon="emoji_events" title="Sin torneos publicados" body="Las convocatorias reales aparecerán aquí." />
            )
          ) : filter === "clanes" ? (
            spacesQuery.data?.items.length ? (
              <div className={styles.list}>
                {spacesQuery.data.items.map((space) => <SpaceRow key={space.id} space={space} />)}
              </div>
            ) : (
              <EmptyState icon="groups" title="Sin clanes públicos" body="Cuando existan clanes públicos aparecerán en esta sección." />
            )
          ) : filter === "creadores" ? (
            creators.length ? (
              <div className={styles.userList}>
                {creators.map((person) => <CreatorRow key={person.id} person={person} />)}
              </div>
            ) : (
              <EmptyState icon="group" title="Sin creadores públicos" body="La comunidad aparecerá aquí cuando haya perfiles disponibles." />
            )
          ) : (feedQuery.data?.items?.length ?? 0) ? (
            <PostList posts={(feedQuery.data?.items ?? []).map(withOverride)} onChange={applyPost} />
          ) : (
            <EmptyState
              icon={filter === "juegos" ? "videocam_off" : filter === "noticias" ? "campaign" : "dynamic_feed"}
              title={filter === "juegos" ? "Sin clips todavía" : filter === "noticias" ? "Sin comunicados oficiales" : "Sin publicaciones todavía"}
              body="Cuando la comunidad publique contenido real aparecerá aquí."
            />
          )}
        </section>
      </div>
    </GriidAppShell>
  );
}
