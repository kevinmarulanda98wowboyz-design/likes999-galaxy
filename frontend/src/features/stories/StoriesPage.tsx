import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type Story } from "../../lib/api";
import { useSession } from "../../lib/session";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { StoryViewer } from "../../components/social/StoryViewer";
import { GriidAppShell, GriidSkeleton } from "../../design-system";
import styles from "./StoriesPage.module.css";

function storiesError(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudieron cargar las historias. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

export function StoriesPage() {
  const { user } = useSession();
  const navigate = useNavigate();
  const viewerId = user?.id;
  const [viewed, setViewed] = useState<Set<number>>(() => new Set());
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setViewed(new Set());
    setOpen(false);
  }, [viewerId]);

  const query = useQuery({
    queryKey: ["stories", "active", viewerId ?? "guest"],
    queryFn: () => api.stories(),
    staleTime: 30_000,
    retry: 1
  });

  const stories: Story[] = (query.data?.items ?? []).map((story) =>
    viewed.has(story.id) ? { ...story, viewed: true } : story
  );

  useEffect(() => {
    if (stories.length && !open) setOpen(true);
  }, [open, stories.length]);

  const markViewed = (story: Story) => {
    setViewed((current) => {
      const next = new Set(current);
      next.add(story.id);
      return next;
    });
  };

  if (query.isLoading) {
    return (
      <GriidAppShell headerVariant="stack" title="Historias">
        <div className={styles.page} data-testid="stories-page">
          <div className={styles.grid} aria-busy="true" aria-label="Cargando historias">
            {[0, 1, 2, 3].map((item) => <GriidSkeleton key={item} width="100%" height={236} />)}
          </div>
        </div>
      </GriidAppShell>
    );
  }

  if (query.isError) {
    return (
      <GriidAppShell headerVariant="stack" title="Historias">
        <div className={styles.page} data-testid="stories-page">
          <div className={styles.state}>
            <ErrorState message={storiesError(query.error)} onRetry={() => void query.refetch()} />
          </div>
        </div>
      </GriidAppShell>
    );
  }

  if (!stories.length) {
    return (
      <GriidAppShell headerVariant="stack" title="Historias">
        <div className={styles.page} data-testid="stories-page">
          <div className={styles.state}>
            <EmptyState
              icon="auto_stories"
              title="Todavía no hay historias activas"
              body="Las historias duran 24 horas. Cuando alguien publique una, aparecerá aquí en el visor."
              action={user ? <Link to="/crear/historia" className={styles.emptyAction}>Crear historia</Link> : undefined}
            />
          </div>
        </div>
      </GriidAppShell>
    );
  }

  if (!open) return null;

  const initial = stories.find((story) => !story.viewed) ?? stories[0];
  return (
    <StoryViewer
      stories={stories}
      initialStoryId={initial.id}
      onClose={() => {
        setOpen(false);
        navigate(-1);
      }}
      onViewed={markViewed}
    />
  );
}
