import { useState } from "react";
import { Link } from "react-router-dom";
import { avatarFor, type StoryHighlight } from "../../lib/api";
import { Icon } from "../foundation/Icon";
import { StoryViewer } from "./StoryViewer";
import styles from "./StoryHighlights.module.css";

export function StoryHighlights({
  highlights,
  isOwner
}: {
  highlights: StoryHighlight[];
  isOwner: boolean;
}) {
  const [open, setOpen] = useState<StoryHighlight | null>(null);

  if (!highlights.length && !isOwner) return null;

  return (
    <>
      <section className={styles.wrap} aria-label="Historias destacadas" data-testid="story-highlights">
        <div className={styles.head}>
          <h2>Destacadas</h2>
          {isOwner ? <Link to="/historias/archivo" className={styles.archiveLink}>Archivo</Link> : null}
        </div>
        <div className={styles.track}>
          {isOwner ? (
            <Link to="/historias/archivo" className={styles.item} aria-label="Crear una historia destacada">
              <span className={`${styles.ring} ${styles.addRing}`.trim()}>
                <Icon name="add" size={24} />
              </span>
              <span className={styles.name}>Nueva</span>
            </Link>
          ) : null}
          {highlights.map((highlight) => {
            const first = highlight.stories[0];
            return (
              <button
                key={highlight.id}
                type="button"
                className={styles.item}
                onClick={() => setOpen(highlight)}
                aria-label={`Abrir destacada ${highlight.title}`}
              >
                <span className={styles.ring}>
                  <img
                    className={styles.cover}
                    src={highlight.cover || (first ? avatarFor(first.author) : "")}
                    alt=""
                    loading="lazy"
                  />
                  {highlight.count > 1 ? <span className={styles.count}>{highlight.count}</span> : null}
                </span>
                <span className={styles.name}>{highlight.title}</span>
              </button>
            );
          })}
        </div>
      </section>
      {open ? (
        <StoryViewer
          stories={open.stories}
          initialStoryId={open.stories[0]?.id}
          onClose={() => setOpen(null)}
        />
      ) : null}
    </>
  );
}
