import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, avatarFor, type Post, type Space, type User } from "../../lib/api";
import { useSession } from "../../lib/session";
import { uniqueById } from "../../lib/collections";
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
import styles from "./CommunityPage.module.css";

type CommunityTab = "todo" | "amigos" | "siguiendo" | "clanes";

const TABS: Array<{ id: CommunityTab; label: string }> = [
  { id: "todo", label: "Todo" },
  { id: "amigos", label: "Amigos" },
  { id: "siguiendo", label: "Siguiendo" },
  { id: "clanes", label: "Clanes Top" }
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

function formatCount(value: number): string {
  return new Intl.NumberFormat("es-CO", { notation: "compact", maximumFractionDigits: 1 }).format(value || 0);
}

function CommunitySkeleton() {
  return (
    <div className={styles.skeleton} aria-busy="true" aria-label="Cargando comunidad">
      <div className={styles.skeletonComposer}>
        <GriidSkeleton width={36} height={36} circle />
        <GriidSkeleton width="100%" height={38} />
      </div>
      {[0, 1, 2].map((item) => (
        <div key={item} className={styles.skeletonPost}>
          <div className={styles.skeletonHead}>
            <GriidSkeleton width={40} height={40} circle />
            <div className={styles.skeletonCopy}>
              <GriidSkeleton width="42%" height={13} />
              <GriidSkeleton width="28%" height={9} />
            </div>
          </div>
          <GriidSkeleton width="94%" height={12} />
          <GriidSkeleton width="72%" height={12} />
          {item === 0 ? <GriidSkeleton width="100%" height={190} /> : null}
        </div>
      ))}
    </div>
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
            @{person.handle || person.id} · {formatCount(person.followers_count)} seguidores
          </span>
        </span>
        <Icon name="chevron_right" size={18} className={styles.rowChevron} />
      </Link>
    </GriidCard>
  );
}

function ClanCard({ space }: { space: Space }) {
  return (
    <Link to={`/clanes/${space.id}`} className={styles.clanCard}>
      <span className={styles.clanEmblem}>
        <Icon name="shield" size={25} filled />
      </span>
      <span className={styles.clanCopy}>
        <span className={styles.clanMeta}>
          <GriidBadge tone="gold">{space.kind_label || "Clan"}</GriidBadge>
          <span>{space.member_count || 0} miembros</span>
          {space.online_count ? <span>· {space.online_count} en línea</span> : null}
        </span>
        <strong>{space.name}</strong>
        <span className={styles.clanBody}>{space.description || "Escuadra competitiva de GRIID."}</span>
      </span>
      <Icon name="chevron_right" size={18} className={styles.rowChevron} />
    </Link>
  );
}

function Composer({ user }: { user: User | null }) {
  return (
    <div className={styles.composer}>
      <GriidAvatar
        src={user ? avatarFor(user) : undefined}
        alt={user ? `Avatar de ${user.display_name}` : "Avatar de GRIID"}
        size={36}
        ring={user ? "gold" : "muted"}
      />
      <Link to="/crear" className={styles.composerInput}>
        <span>Crear publicación...</span>
        <Icon name="image" size={18} />
      </Link>
      <Link to="/crear" className={styles.composerMedia} aria-label="Publicar imagen o clip">
        <Icon name="videocam" size={18} />
      </Link>
    </div>
  );
}

export function CommunityPage() {
  const { user } = useSession();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<CommunityTab>("todo");
  const [showSearch, setShowSearch] = useState(Boolean(params.get("q")));
  const [showFilters, setShowFilters] = useState(false);
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [submitted, setSubmitted] = useState((params.get("q") ?? "").trim());
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [clipsOnly, setClipsOnly] = useState(false);
  const [postOverrides, setPostOverrides] = useState<Record<number, Post>>({});

  const searchEnabled = submitted.length >= 2;
  const searching = submitted.length > 0;
  const followingEnabled = tab === "siguiendo" && Boolean(user);

  const feedScope = clipsOnly ? "videos" : tab === "siguiendo" ? "following" : "all";
  const feedQuery = useQuery({
    queryKey: ["community", "feed", feedScope],
    queryFn: () => api.feed(clipsOnly ? 60 : 30, feedScope),
    enabled: !searching && (tab === "todo" || followingEnabled),
    staleTime: 30_000,
    retry: 1
  });
  const clansQuery = useQuery({
    queryKey: ["community", "clanes"],
    queryFn: () => api.spaces({ kind: "clan" }),
    enabled: !searching && tab === "clanes",
    staleTime: 60_000,
    retry: 1
  });
  const searchQuery = useQuery({
    queryKey: ["community", "search", submitted],
    queryFn: () => api.search(submitted),
    enabled: searchEnabled,
    staleTime: 15_000,
    retry: 1
  });

  const applyPost = (post: Post) => setPostOverrides((current) => ({ ...current, [post.id]: post }));
  const withOverride = (post: Post) => postOverrides[post.id] ?? post;

  const feed = uniqueById(feedQuery.data?.items ?? [])
    .filter((post) => !verifiedOnly || post.author.is_verified)
    .filter((post) => !clipsOnly || Boolean(post.clip_url))
    .map(withOverride);
  const clans = clansQuery.data?.items ?? [];

  const contentLoading = searching
    ? searchEnabled && searchQuery.isLoading
    : tab === "clanes"
      ? clansQuery.isLoading
      : followingEnabled || tab === "todo"
        ? feedQuery.isLoading
        : false;
  const contentError = searching
    ? searchEnabled ? searchQuery.error : null
    : tab === "clanes"
      ? clansQuery.error
      : followingEnabled || tab === "todo"
        ? feedQuery.error
        : null;

  const retryContent = () => {
    if (searching) {
      if (searchEnabled) void searchQuery.refetch();
    } else if (tab === "clanes") {
      void clansQuery.refetch();
    } else if (followingEnabled || tab === "todo") {
      void feedQuery.refetch();
    }
  };

  const chooseTab = (next: CommunityTab) => {
    setTab(next);
    setShowSearch(false);
    setSubmitted("");
    setQuery("");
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

  return (
    <GriidAppShell active="comunidad" headerVariant="hub">
      <div className={styles.page} data-testid="community-page">
        <header className={styles.pageHead}>
          <h1 className={styles.title}>Comunidad</h1>
          <div className={styles.headActions}>
            <button
              type="button"
              className={styles.iconButton}
              aria-label="Buscar en Comunidad"
              aria-pressed={showSearch}
              onClick={() => setShowSearch((current) => !current)}
            >
              <Icon name="search" size={19} />
            </button>
            <button
              type="button"
              className={`${styles.iconButton} ${showFilters ? styles.iconButtonActive : ""}`.trim()}
              aria-label="Mostrar filtros de Comunidad"
              aria-pressed={showFilters}
              onClick={() => setShowFilters((current) => !current)}
            >
              <Icon name="tune" size={19} />
            </button>
          </div>
        </header>

        <section className={styles.hub} aria-label="Explorar comunidad">
          <Link to="/grupos" className={styles.hubCard}>
            <span className={styles.hubIcon}><Icon name="groups" size={20} filled /></span>
            <span className={styles.hubCopy}><strong>Grupos</strong><small>Encuentra tu escuadra</small></span>
          </Link>
          <Link to="/clanes" className={styles.hubCard}>
            <span className={styles.hubIcon}><Icon name="shield" size={20} filled /></span>
            <span className={styles.hubCopy}><strong>Clanes</strong><small>Compite en equipo</small></span>
          </Link>
          <Link to="/torneos" className={styles.hubCard}>
            <span className={styles.hubIcon}><Icon name="emoji_events" size={20} filled /></span>
            <span className={styles.hubCopy}><strong>Torneos</strong><small>Inscríbete y compite</small></span>
          </Link>
        </section>

        {showSearch ? (
          <GriidSearchBar
            value={query}
            onChange={setQuery}
            onClear={clearSearch}
            onSubmit={submitSearch}
            placeholder="Buscar en GRIID..."
            label="Buscar en Comunidad"
          />
        ) : null}

        <div className={styles.tabs} role="group" aria-label="Filtros de Comunidad">
          {TABS.map((item) => (
            <GriidChip key={item.id} selected={tab === item.id} onClick={() => chooseTab(item.id)}>
              {item.label}
            </GriidChip>
          ))}
        </div>

        {showFilters ? (
          <div className={styles.filterBar} role="group" aria-label="Filtros del feed">
            <GriidChip selected={verifiedOnly} onClick={() => setVerifiedOnly((current) => !current)}>
              Solo verificados
            </GriidChip>
            <GriidChip selected={clipsOnly} onClick={() => setClipsOnly((current) => !current)}>
              Con clips
            </GriidChip>
          </div>
        ) : null}

        {!searching && tab !== "clanes" ? <Composer user={user} /> : null}

        <section className={styles.content} aria-label={searching ? `Resultados para ${submitted}` : "Comunidad"}>
          {contentLoading ? (
            <CommunitySkeleton />
          ) : contentError ? (
            <ErrorState message={errorMessage(contentError)} onRetry={retryContent} />
          ) : searching ? (
            !searchEnabled ? (
              <EmptyState icon="search" title="Escribe al menos 2 caracteres" body="La búsqueda necesita un término más largo para consultar GRIID." />
            ) : (searchQuery.data?.users?.length || searchQuery.data?.posts?.length) ? (
              <div className={styles.searchResults}>
                {searchQuery.data?.users?.length ? (
                  <div className={styles.userList}>
                    {searchQuery.data.users.slice(0, 5).map((person) => <CreatorRow key={person.id} person={person} />)}
                  </div>
                ) : null}
                {searchQuery.data?.posts?.length ? (
                  <div className={styles.postList}>
                    {searchQuery.data.posts.map((post) => <PostCard key={post.id} post={withOverride(post)} onChange={applyPost} />)}
                  </div>
                ) : null}
              </div>
            ) : (
              <EmptyState icon="search_off" title="Sin resultados" body={`No encontramos publicaciones ni perfiles para “${submitted}”.`} />
            )
          ) : tab === "amigos" ? (
            <EmptyState
              icon="group"
              title="Amigos todavía no tiene feed propio"
              body="GRIID aún no expone un endpoint de publicaciones solo para amigos. Mientras tanto, revisa Siguiendo o el directorio."
              action={<Link to="/directorio" className={styles.emptyLink}>Abrir directorio</Link>}
            />
          ) : tab === "siguiendo" && !user ? (
            <EmptyState
              icon="lock"
              title="Inicia sesión para ver Siguiendo"
              body="El feed de las cuentas que sigues necesita una sesión activa."
              action={<Link to="/entrar?next=%2Fcomunidad" className={styles.emptyLink}>Iniciar sesión</Link>}
            />
          ) : tab === "clanes" ? (
            <>
              <Link to="/clanes" className={styles.emptyLink}>Ver directorio completo de grupos y clanes →</Link>
              {clans.length ? (
                <div className={styles.clanList}>
                  {clans.map((space) => <ClanCard key={space.id} space={space} />)}
                </div>
              ) : (
                <EmptyState icon="shield" title="Sin clanes públicos" body="Cuando existan clanes públicos aparecerán aquí." />
              )}
            </>
          ) : feed.length ? (
            <div className={styles.postList}>
              {feed.map((post) => <PostCard key={post.id} post={post} onChange={applyPost} />)}
            </div>
          ) : (
            <EmptyState
              icon={clipsOnly ? "videocam_off" : verifiedOnly ? "verified" : "dynamic_feed"}
              title={clipsOnly ? "Sin clips en este feed" : verifiedOnly ? "Sin publicaciones verificadas" : "Comunidad vacía"}
              body={tab === "siguiendo" ? "Sigue a más jugadores para llenar esta vista." : "Cuando la comunidad publique contenido real aparecerá aquí."}
            />
          )}
        </section>
      </div>
    </GriidAppShell>
  );
}
