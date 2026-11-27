import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type Space } from "../../lib/api";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidChip, GriidSearchBar } from "../../design-system";
import { SpaceCard, SpaceSkeleton, formatCount, spaceError } from "./spaceShared";
import styles from "./Spaces.module.css";

type SpaceFilter = "all" | "clan" | "group";
type CategoryFilter = "all" | "competitivo" | "comunidad" | "configuraciones" | "esports" | "noticias";

export function SpacesDirectoryPage({ kind }: { kind: Space["kind"] }) {
  const [filter, setFilter] = useState<SpaceFilter>(kind);
  const [category, setCategory] = useState<CategoryFilter>("all");
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");

  const spacesQuery = useQuery({
    queryKey: ["spaces", "directory", filter, category, submitted],
    queryFn: () => api.spaces({
      kind: filter === "all" ? undefined : filter,
      category: category === "all" ? undefined : category,
      q: submitted.length >= 2 ? submitted : undefined
    }),
    staleTime: 15_000,
    retry: 1
  });

  const items = spacesQuery.data?.items ?? [];
  const featured = useMemo(() => {
    const oldestFirst = [...items].sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime());
    return oldestFirst.find((item) => item.kind === "clan") ?? oldestFirst[0] ?? null;
  }, [items]);
  const recommended = useMemo(() => items.filter((item) => item.id !== featured?.id), [items, featured?.id]);
  const createPath = filter === "clan" ? "/clanes/crear" : filter === "group" ? "/grupos/crear" : "/crear/espacio";
  const error = spacesQuery.error ? spaceError(spacesQuery.error, "No se pudieron cargar los grupos y clanes.") : "";

  return (
    <GriidAppShell active="comunidad" headerVariant="hub">
      <div className={styles.page} data-testid="spaces-directory-page">
        <div className={styles.topbar}>
          <Link to="/comunidad" className={styles.back} aria-label="Volver a Comunidad">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.topbarTitle}>
            <strong>Grupos & Clanes</strong>
            <small>{spacesQuery.isLoading ? "Cargando espacios reales..." : `${formatCount(items.length)} activos en GRIID`}</small>
          </div>
          <div className={styles.topbarActions}>
            <Link to={createPath} className={styles.iconButton} aria-label="Crear grupo o clan">
              <Icon name="add" size={21} />
            </Link>
          </div>
        </div>

        <GriidSearchBar
          value={query}
          onChange={setQuery}
          onClear={() => { setQuery(""); setSubmitted(""); }}
          onSubmit={(value) => setSubmitted(value.trim())}
          placeholder="Buscar clanes, grupos o comunidades..."
          label="Buscar clanes, grupos o comunidades"
          className={styles.search}
        />

        <div className={styles.filters} role="group" aria-label="Filtrar por tipo">
          <GriidChip selected={filter === "all"} onClick={() => setFilter("all")}>Todos</GriidChip>
          <GriidChip selected={filter === "clan"} onClick={() => setFilter("clan")}>Clanes</GriidChip>
          <GriidChip selected={filter === "group"} onClick={() => setFilter("group")}>Grupos</GriidChip>
          <GriidChip selected={category === "competitivo"} onClick={() => setCategory(category === "competitivo" ? "all" : "competitivo")}>Competitivos</GriidChip>
        </div>

        {spacesQuery.isLoading ? (
          <div className={styles.grid} aria-busy="true">
            {[0, 1, 2].map((item) => <SpaceSkeleton key={item} />)}
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void spacesQuery.refetch()} />
        ) : !items.length ? (
          <EmptyState
            icon="groups"
            title="Sin grupos ni clanes"
            body={submitted ? "No encontramos espacios con esa búsqueda. Prueba otro nombre, TAG o región." : "Todavía no hay espacios publicados. Crea el primero."}
            action={<Link to={createPath} className={styles.back} aria-label="Crear espacio"><Icon name="add" size={20} /></Link>}
          />
        ) : (
          <>
            {featured ? (
              <>
                <div className={styles.featuredLabel}>
                  <span>{featured.kind === "clan" ? "Clan destacado" : "Espacio destacado"}</span>
                  <small>{featured.region || "Global"}</small>
                </div>
                <SpaceCard space={featured} featured />
              </>
            ) : null}

            <div className={styles.featuredLabel}>
              <span>{recommended.length ? "Más espacios" : "Directorio"}</span>
              <small>{recommended.length ? `${formatCount(recommended.length)} resultados` : "Sin más resultados"}</small>
            </div>

            {recommended.length ? (
              <div className={styles.grid}>
                {recommended.map((space) => <SpaceCard space={space} key={space.id} />)}
              </div>
            ) : (
              <EmptyState icon="explore" title="Esto es todo por ahora" body="Cambia el filtro o la búsqueda para ver más espacios." />
            )}
          </>
        )}
      </div>
    </GriidAppShell>
  );
}
