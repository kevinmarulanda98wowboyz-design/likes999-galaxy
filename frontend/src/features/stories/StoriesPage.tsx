import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, avatarFor, type Story } from "../../lib/api";
import { useSession } from "../../lib/session";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import { StoryViewer } from "../../components/social/StoryViewer";
import { groupStories, type StoryGroup } from "../../components/social/storyGroups";
import { GriidAppShell, GriidAvatar, GriidSkeleton } from "../../design-system";
import styles from "./StoriesPage.module.css";

function storiesError(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudieron cargar las historias. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

function StoryGroupCard({ group, onOpen }: { group: StoryGroup; onOpen: (group: StoryGroup) => void }) {
  return (
    <article className={styles.card}>
      <Link to={`/u/${group.author.id}`} className={styles.authorLink}>
        <GriidAvatar
          src={avatarFor(group.author)}
          alt={`Avatar de ${group.author.display_name}`}
          size={42}
          ring={group.author.is_verified ? "gold" : "muted"}
          online={group.author.is_online}
          frame={group.author.frame}
        />
        <span>
          <span className={styles.nameRow}>
            <strong>{group.author.display_name}</strong>
            {group.author.is_verified ? <VerifiedMark size={13} /> : null}
          </span>
          <small>@{group.author.handle || group.author.id}</small>
        </span>
        <Icon name="chevron_right" size={18} className={styles.chevron} />
      </Link>

      <button type="button" className={styles.thumbButton} onClick={() => onOpen(group)} aria-label={`Abrir historias de ${group.author.display_name}`}>
        <img
          className={styles.thumb}
          src={group.preview || avatarFor(group.author)}
          alt=""
          loading="lazy"
        />
        <span className={styles.thumbShade} aria-hidden="true" />
        <span className={styles.thumbCount}>
          <Icon name="auto_stories" size={16} />
          {group.stories.length} {group.stories.length === 1 ? "historia" : "historias"}
        </span>
        {group.unviewed > 0 ? <span className={styles.unviewed}>{group.unviewed} nueva{group.unviewed === 1 ? "" : "s"}</span> : null}
      </button>
    </article>
  );
}

export function StoriesPage() {
  const { user } = useSession();
  const viewerId = user?.id;
  const [viewed, setViewed] = useState<Set<number>>(() => new Set());
  const [openGroup, setOpenGroup] = useState<StoryGroup | null>(null);

  useEffect(() => {
    setViewed(new Set());
    setOpenGroup(null);
  }, [viewerId]);

  const query = useQuery({
    queryKey: ["stories", "active", viewerId ?? "guest"],
    queryFn: () => api.stories(),
    staleTime: 30_000,
    retry: 1
  });

  const items: Story[] = (query.data?.items ?? []).map((story) =>
    viewed.has(story.id) ? { ...story, viewed: true } : story
  );
  const groups = groupStories(items);

  const markViewed = (story: Story) => {
    setViewed((current) => {
      const next = new Set(current);
      next.add(story.id);
      return next;
    });
  };

  return (
    <GriidAppShell headerVariant="stack" title="Historias">
      <div className={styles.page} data-testid="stories-page">
        <header className={styles.head}>
          <span className={styles.eyebrow}>GRIID · Historias</span>
          <h1>Historias activas</h1>
          <p>Lo que la comunidad compartió en las últimas 24 horas, agrupado por creador.</p>
        </header>

        {query.isLoading ? (
          <div className={styles.grid} aria-busy="true" aria-label="Cargando historias">
            {[0, 1, 2, 3].map((item) => <GriidSkeleton key={item} width="100%" height={236} />)}
          </div>
        ) : query.isError ? (
          <div className={styles.state}>
            <ErrorState message={storiesError(query.error)} onRetry={() => void query.refetch()} />
          </div>
        ) : groups.length ? (
          <div className={styles.grid} aria-label="Historias agrupadas por autor">
            {groups.map((group) => <StoryGroupCard key={group.key} group={group} onOpen={setOpenGroup} />)}
          </div>
        ) : (
          <div className={styles.state}>
            <EmptyState
              icon="auto_stories"
              title="Todavía no hay historias activas"
              body="Las historias duran 24 horas. Cuando alguien publique una, aparecerá aquí agrupada por creador."
              action={user ? <Link to="/crear/historia" className={styles.emptyAction}>Crear historia</Link> : undefined}
            />
          </div>
        )}
      </div>

      {openGroup ? (
        <StoryViewer
          stories={openGroup.stories}
          initialStoryId={(openGroup.stories.find((story) => !story.viewed) ?? openGroup.stories[0])?.id}
          onClose={() => setOpenGroup(null)}
          onViewed={markViewed}
        />
      ) : null}
    </GriidAppShell>
  );
}
