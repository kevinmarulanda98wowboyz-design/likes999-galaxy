import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useInfiniteQuery } from "@tanstack/react-query";
import { api, avatarFor, type DirectorySort, type User } from "../../lib/api";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { FollowButton } from "../../components/social/FollowButton";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge,
  GriidButton,
  GriidSearchBar,
  GriidSkeleton
} from "../../design-system";
import { useBack } from "../../lib/useBack";
import styles from "./UsersDirectoryPage.module.css";

const PAGE_SIZE = 24;

const SORTS: Array<{ id: DirectorySort; label: string; icon: string }> = [
  { id: "oldest", label: "Más antiguos", icon: "history" },
  { id: "newest", label: "Más nuevos", icon: "schedule" },
  { id: "random", label: "Aleatorios", icon: "casino" }
];

const newSeed = () => Math.floor(Math.random() * 999_999) + 1;

function memberSince(value?: string): string {
  if (!value) return "Miembro GRIID";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Miembro GRIID";
  return `Miembro desde ${date.toLocaleDateString("es-CO", { month: "short", year: "numeric" })}`;
}

function directoryError(error: unknown): string {
  return error instanceof Error ? error.message : "No se pudo cargar el directorio de usuarios.";
}

function UserCard({ person }: { person: User }) {
  return (
    <article className={styles.card}>
      <div className={styles.cardTop}>
        <Link to={`/u/${person.id}`} className={styles.cardLink}>
          <GriidAvatar
            src={avatarFor(person)}
            alt={person.display_name}
            size={54}
            ring={person.is_verified ? "gold" : "muted"}
            online={person.is_online}
            frame={person.frame}
          />
          <span className={styles.identity}>
            <strong>
              {person.display_name}
              {person.is_verified ? <Icon name="verified" size={15} filled className={styles.verified} /> : null}
            </strong>
            <small>{person.handle ? `@${person.handle}` : "Jugador GRIID"}</small>
          </span>
        </Link>
        <FollowButton userId={person.id} displayName={person.display_name} size="sm" />
      </div>
      <span className={styles.meta}>
        <span><Icon name="military_tech" size={14} />{person.squad || person.main_mode || "Sin escuadra"}</span>
        <span><Icon name="public" size={14} />{person.country || "LATAM"}</span>
        <span><Icon name="group" size={14} />{person.followers_count} seguidores</span>
      </span>
      <span className={styles.footer}>
        <span>{memberSince(person.created_at)}</span>
        {person.is_moderator ? <GriidBadge tone="gold">Equipo GRIID</GriidBadge> : null}
      </span>
    </article>
  );
}

export function UsersDirectoryPage() {
  const back = useBack("/comunidad");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<DirectorySort>("oldest");
  const [seed, setSeed] = useState(0);

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [search]);

  const directory = useInfiniteQuery({
    queryKey: ["directory", "users", query, sort, seed],
    queryFn: ({ pageParam }) => api.directory(query, false, { sort, seed: seed || undefined, limit: PAGE_SIZE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last) =>
      last.offset + last.items.length < last.total ? last.offset + last.items.length : undefined,
    staleTime: 30_000,
    retry: 1
  });

  const items = useMemo(
    () => directory.data?.pages.flatMap((page) => page.items) ?? [],
    [directory.data]
  );
  const total = directory.data?.pages[0]?.total ?? 0;
  const canLoadMore = Boolean(directory.hasNextPage);

  const chooseSort = (next: DirectorySort) => {
    setSort(next);
    setSeed(next === "random" ? newSeed() : 0);
  };

  return (
    <GriidAppShell
      active="comunidad"
      headerVariant="stack"
      title="Usuarios GRIID"
      onBack={back}
    >
      <div className={styles.page} data-testid="users-directory-page">
        <header className={styles.head}>
          <span className={styles.eyebrow}>Comunidad · GRIID</span>
          <h1>Usuarios GRIID</h1>
          <p>Jugadores registrados con perfil público. Busca por nombre, handle o escuadra y descubre a quién seguir.</p>
          <span className={styles.count}>
            <strong>{total}</strong> {query ? "perfiles encontrados" : "perfiles públicos"}
          </span>
        </header>

        <div className={styles.toolbar}>
          <GriidSearchBar
            value={search}
            onChange={setSearch}
            placeholder="Buscar por nombre, @handle o escuadra"
            label="Buscar usuarios de GRIID"
          />
          <div className={styles.sortTabs} role="group" aria-label="Ordenar usuarios">
            {SORTS.map((option) => (
              <button
                key={option.id}
                type="button"
                className={`${styles.sortTab} ${sort === option.id ? styles.sortTabActive : ""}`.trim()}
                aria-pressed={sort === option.id}
                onClick={() => chooseSort(option.id)}
              >
                <Icon name={option.icon} size={15} />
                {option.label}
              </button>
            ))}
          </div>
        </div>

        {directory.isLoading ? (
          <div className={styles.grid} aria-busy="true">
            {[0, 1, 2, 3, 4, 5].map((item) => <GriidSkeleton key={item} width="100%" height={142} />)}
          </div>
        ) : directory.isError ? (
          <div className={styles.emptyWrap}>
            <ErrorState message={directoryError(directory.error)} onRetry={() => void directory.refetch()} />
          </div>
        ) : items.length ? (
          <>
            <div className={styles.grid}>
              {items.map((person) => <UserCard key={person.id} person={person} />)}
            </div>
            <div className={styles.actions}>
              {canLoadMore ? (
                <GriidButton
                  variant="secondary"
                  loading={directory.isFetchingNextPage}
                  onClick={() => void directory.fetchNextPage()}
                  icon={<Icon name="expand_more" size={17} />}
                >
                  Cargar más usuarios
                </GriidButton>
              ) : null}
              {sort === "random" ? (
                <GriidButton
                  variant="secondary"
                  loading={directory.isFetching && !directory.isFetchingNextPage}
                  onClick={() => setSeed(newSeed())}
                  icon={<Icon name="refresh" size={17} />}
                >
                  Mezclar de nuevo
                </GriidButton>
              ) : null}
            </div>
          </>
        ) : (
          <div className={styles.emptyWrap}>
            <EmptyState
              icon="person_search"
              title={query ? "Sin usuarios para esa búsqueda" : "Todavía no hay perfiles públicos"}
              body={query
                ? `No encontramos cuentas que coincidan con “${query}”. Prueba con otro nombre o handle.`
                : "Los usuarios aparecerán aquí cuando completen su perfil público."}
            />
          </div>
        )}
      </div>
    </GriidAppShell>
  );
}
