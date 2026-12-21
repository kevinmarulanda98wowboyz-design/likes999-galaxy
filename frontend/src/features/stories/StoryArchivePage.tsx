import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, relative, type Story, type StoryHighlight } from "../../lib/api";
import { useSession } from "../../lib/session";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { StoryViewer } from "../../components/social/StoryViewer";
import { GriidAppShell, GriidButton, GriidInput, GriidSkeleton } from "../../design-system";
import styles from "./StoryArchivePage.module.css";

function storyDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Sin fecha";
  return date.toLocaleDateString("es-CO", { day: "numeric", month: "long", year: "numeric" });
}

function storyThumb(story: Story): string {
  return story.poster_url || (story.media_kind === "video" ? "" : story.media_url) || avatarFor(story.author);
}

export function StoryArchivePage() {
  const { user } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<Set<number>>(() => new Set());
  const [title, setTitle] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<{ stories: Story[]; initialId?: number } | null>(null);

  const archive = useQuery({
    queryKey: ["stories", "archive"],
    queryFn: () => api.storyArchive(),
    staleTime: 20_000
  });
  const highlights = useQuery({
    queryKey: ["story-highlights", user?.id ?? 0],
    queryFn: () => api.storyHighlights(user?.id ?? 0),
    enabled: Boolean(user?.id),
    staleTime: 20_000
  });

  const stories = archive.data?.items ?? [];
  const groups = useMemo(() => {
    const byDate = new Map<string, Story[]>();
    for (const story of stories) {
      const key = storyDate(story.created_at);
      const current = byDate.get(key);
      if (current) current.push(story);
      else byDate.set(key, [story]);
    }
    return Array.from(byDate.entries());
  }, [stories]);

  const toggle = (storyId: number) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(storyId)) next.delete(storyId);
      else next.add(storyId);
      return next;
    });
    setError("");
  };

  const createHighlight = async () => {
    if (!selected.size) {
      setError("Elige al menos una historia.");
      return;
    }
    if (!title.trim()) {
      setError("Ponle un nombre a la destacada.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await api.createStoryHighlight(title.trim(), Array.from(selected));
      setSelected(new Set());
      setTitle("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["stories", "archive"] }),
        queryClient.invalidateQueries({ queryKey: ["story-highlights"] }),
        queryClient.invalidateQueries({ queryKey: ["profile"] })
      ]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo crear la destacada.");
    } finally {
      setSaving(false);
    }
  };

  const removeHighlight = async (highlight: StoryHighlight) => {
    if (!window.confirm(`¿Eliminar la destacada “${highlight.title}”? Las historias no se borran.`)) return;
    try {
      await api.deleteStoryHighlight(highlight.id);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["story-highlights"] }),
        queryClient.invalidateQueries({ queryKey: ["profile"] })
      ]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo eliminar la destacada.");
    }
  };

  return (
    <GriidAppShell headerVariant="stack" title="Archivo de historias">
      <div className={styles.page} data-testid="story-archive-page">
        <header className={styles.head}>
          <button type="button" className={styles.back} onClick={() => navigate(-1)} aria-label="Volver">
            <Icon name="arrow_back" size={19} />
          </button>
          <div>
            <span className={styles.eyebrow}>GRIID · Historias</span>
            <h1>Archivo</h1>
            <p>Tus historias activas y caducadas. Elige las que quieras fijar en tu perfil.</p>
          </div>
        </header>

        <section className={styles.createCard} aria-label="Crear historia destacada">
          <div className={styles.createCopy}>
            <strong>Nueva destacada</strong>
            <small>{selected.size ? `${selected.size} historia${selected.size === 1 ? "" : "s"} seleccionada${selected.size === 1 ? "" : "s"}` : "Toca una historia para seleccionarla."}</small>
          </div>
          <GriidInput
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Ej. Mejores jugadas"
            maxLength={40}
            aria-label="Nombre de la destacada"
            fieldClassName={styles.titleField}
          />
          <GriidButton onClick={() => void createHighlight()} loading={saving} disabled={!selected.size}>
            Destacar seleccionadas
          </GriidButton>
          {error ? <p className={styles.error} role="alert">{error}</p> : null}
        </section>

        {highlights.data?.items.length ? (
          <section className={styles.highlights} aria-label="Destacadas actuales">
            <div className={styles.sectionHead}>
              <h2>Destacadas actuales</h2>
              <span>{highlights.data.items.length}</span>
            </div>
            <div className={styles.highlightTrack}>
              {highlights.data.items.map((highlight) => (
                <article key={highlight.id} className={styles.highlightCard}>
                  <button type="button" className={styles.highlightOpen} onClick={() => setOpen({ stories: highlight.stories, initialId: highlight.stories[0]?.id })}>
                    <span className={styles.highlightCover}>
                      <img src={highlight.cover || (highlight.stories[0] ? avatarFor(highlight.stories[0].author) : "")} alt="" />
                    </span>
                    <span>
                      <strong>{highlight.title}</strong>
                      <small>{highlight.count} historia{highlight.count === 1 ? "" : "s"}</small>
                    </span>
                  </button>
                  <button type="button" className={styles.highlightDelete} onClick={() => void removeHighlight(highlight)} aria-label={`Eliminar destacada ${highlight.title}`}>
                    <Icon name="delete" size={16} />
                  </button>
                </article>
              ))}
            </div>
          </section>
        ) : null}

        {archive.isLoading ? (
          <div className={styles.list}>
            {[0, 1, 2].map((item) => <GriidSkeleton key={item} width="100%" height={92} />)}
          </div>
        ) : archive.isError ? (
          <ErrorState message="No se pudo cargar tu archivo. Vuelve a intentarlo." onRetry={() => void archive.refetch()} />
        ) : !stories.length ? (
          <EmptyState
            icon="auto_stories"
            title="Tu archivo está vacío"
            body="Cuando publiques una historia, se guardará aquí incluso después de caducar."
            action={<Link to="/crear/historia" className={styles.emptyAction}>Crear historia</Link>}
          />
        ) : (
          <div className={styles.groups}>
            {groups.map(([date, items]) => (
              <section key={date} className={styles.group} aria-label={`Historias del ${date}`}>
                <div className={styles.sectionHead}>
                  <h2>{date}</h2>
                  <span>{items.length}</span>
                </div>
                <div className={styles.list}>
                  {items.map((story) => {
                    const active = selected.has(story.id);
                    return (
                      <article key={story.id} className={`${styles.row} ${active ? styles.rowSelected : ""}`.trim()}>
                        <button
                          type="button"
                          className={styles.check}
                          onClick={() => toggle(story.id)}
                          aria-pressed={active}
                          aria-label={`${active ? "Quitar" : "Seleccionar"} historia del ${storyDate(story.created_at)}`}
                        >
                          <Icon name={active ? "check_circle" : "radio_button_unchecked"} size={20} />
                        </button>
                        <button type="button" className={styles.thumbButton} onClick={() => setOpen({ stories: [story], initialId: story.id })} aria-label="Ver historia">
                          <img className={styles.thumb} src={storyThumb(story)} alt="" loading="lazy" />
                          {story.media_kind === "video" ? <span className={styles.videoBadge}><Icon name="play_arrow" size={14} /></span> : null}
                        </button>
                        <div className={styles.rowCopy}>
                          <strong>{story.body || "Historia sin texto"}</strong>
                          <small>
                            {story.expired ? "Caducada" : "Activa"} · {relative(story.created_at)}
                            {typeof story.viewers_count === "number" ? ` · ${story.viewers_count} vista${story.viewers_count === 1 ? "" : "s"}` : ""}
                          </small>
                        </div>
                        <button type="button" className={styles.openButton} onClick={() => setOpen({ stories: [story], initialId: story.id })}>
                          Ver
                        </button>
                      </article>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>

      {open ? (
        <StoryViewer
          stories={open.stories}
          initialStoryId={open.initialId}
          onClose={() => setOpen(null)}
        />
      ) : null}
    </GriidAppShell>
  );
}
