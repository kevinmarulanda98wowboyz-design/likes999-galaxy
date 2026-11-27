import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, avatarFor, type Post, type Tournament, type User } from "../../lib/api";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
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

type ExploreFilter = "publicaciones" | "videos";

const FILTERS: Array<{ id: ExploreFilter; label: string }> = [
  { id: "publicaciones", label: "Publicaciones" },
  { id: "videos", label: "Videos" }
];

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
        <GriidAvatar src={avatarFor(post.author)} alt="" size={64} ring="violet" />
        <span className={styles.communityLabel}>GRIID</span>
      </span>
      <span className={styles.recommendCopy}>
        <span className={styles.recommendMeta}>
          <GriidBadge tone="violet">Comunidad</GriidBadge>
          <span className={styles.recommendMuted}>Oficial GRIID</span>
        </span>
        <strong className={styles.recommendTitle}>{post.author.display_name}</strong>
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
    <Link to={`/u/${person.id}`} className={styles.creatorCard}>
      <span className={styles.creatorAvatarWrap}>
        <GriidAvatar src={avatarFor(person)} alt="" size={56} ring={person.is_verified ? "gold" : "cyan"} />
        <span className={styles.creatorMark} aria-hidden="true">
          <Icon name={person.is_verified ? "verified" : "bolt"} size={12} filled />
        </span>
      </span>
      <strong className={styles.creatorName}>{person.display_name}</strong>
      <span className={styles.creatorMeta}>{formatFollowers(person.followers_count)} seguidores</span>
    </Link>
  );
}

function CreatorRow({ person }: { person: User }) {
  return (
    <GriidCard className={styles.userRow}>
      <Link to={`/u/${person.id}`} className={styles.userLink}>
        <GriidAvatar src={avatarFor(person)} alt="" size={44} ring={person.is_verified ? "gold" : "muted"} />
        <span className={styles.userCopy}>
          <strong className={styles.userName}>
            {person.display_name}
            {person.is_verified ? <Icon name="verified" size={15} filled className={styles.verifiedIcon} /> : null}
          </strong>
          <span className={styles.userMeta}>
            @{person.handle || person.id} · {formatFollowers(person.followers_count)} seguidores
          </span>
        </span>
        <Icon name="chevron_right" size={18} className={styles.rowChevron} />
      </Link>
    </GriidCard>
  );
}

function PostList({ posts, onChange }: { posts: Post[]; onChange: (post: Post) => void }) {
  return (
    <div className={styles.postList}>
      {posts.map((post) => <PostCard key={post.id} post={post} onChange={onChange} />)}
    </div>
  );
}

export function ExplorePage({ initialFilter = "publicaciones" }: { initialFilter?: ExploreFilter }) {
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [submitted, setSubmitted] = useState((params.get("q") ?? "").trim());
  const [filter, setFilter] = useState<ExploreFilter>(initialFilter);
  const [postOverrides, setPostOverrides] = useState<Record<number, Post>>({});

  const searchEnabled = submitted.length >= 2;
  const searching = submitted.length > 0;
  const feedScope = filter === "videos" ? "videos" : "all";

  const feedQuery = useQuery({
    queryKey: ["explore", "feed", feedScope],
    queryFn: () => api.feed(30, feedScope),
    enabled: !searching,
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
    staleTime: 60_000,
    retry: 1
  });
  const officialQuery = useQuery({
    queryKey: ["explore", "official"],
    queryFn: () => api.feed(6, "official"),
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
  const officialPost = officialQuery.data?.items?.[0];

  const contentLoading = searching ? searchEnabled && searchQuery.isLoading : feedQuery.isLoading;
  const contentError = searching ? (searchEnabled ? searchQuery.error : null) : feedQuery.error;

  const retryContent = () => {
    if (searching) {
      if (searchEnabled) void searchQuery.refetch();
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
    : filter === "videos"
      ? "Videos de la comunidad"
      : "Publicaciones de la comunidad";

  return (
    <GriidAppShell active="explorar" headerVariant="hub">
      <div className={styles.page} data-testid="explore-page">
        <header className={styles.pageHead}>
          <div>
            <span className={styles.eyebrow}>Descubre GRIID</span>
            <h1 className={styles.title}>Explorar</h1>
          </div>
          <Link to="/explorar/buscar" className={styles.headAction} aria-label="Abrir búsqueda">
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
          <section className={styles.section} aria-label="Recomendados">
            <SectionHead
              icon="stars"
              title="Recomendados"
              action={<Link to="/torneos" className={styles.seeAll}>Ver torneos <Icon name="arrow_forward" size={15} /></Link>}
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
                body="Cuando haya torneos o publicaciones oficiales aparecerán aquí."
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
            icon={searching ? "search" : filter === "videos" ? "videocam" : "dynamic_feed"}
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
          ) : (feedQuery.data?.items?.length ?? 0) ? (
            <PostList posts={(feedQuery.data?.items ?? []).map(withOverride)} onChange={applyPost} />
          ) : (
            <EmptyState
              icon={filter === "videos" ? "videocam_off" : "dynamic_feed"}
              title={filter === "videos" ? "Sin videos todavía" : "Sin publicaciones todavía"}
              body="Cuando la comunidad publique contenido real aparecerá aquí."
            />
          )}
        </section>
      </div>
    </GriidAppShell>
  );
}
