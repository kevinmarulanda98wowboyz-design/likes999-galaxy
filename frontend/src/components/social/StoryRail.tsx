import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { api, avatarFor, relative, type Story } from "../../lib/api";
import { useSession } from "../../lib/session";
import { Avatar } from "../brand/Avatar";
import { Icon } from "../foundation/Icon";
import styles from "./StoryRail.module.css";

const RINGS = [styles.ringGold, styles.ringViolet, styles.ringCyan] as const;

export function StoryRail({
  stories,
  onCreate,
  onViewed
}: {
  stories: Story[];
  onCreate?: () => void;
  onViewed?: (story: Story) => void;
}) {
  const { user } = useSession();
  const [open, setOpen] = useState<Story | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const view = (story: Story) => {
    setOpen(story);
    if (!story.viewed) {
      void api.viewStory(story.id)
        .then(() => onViewed?.({ ...story, viewed: true }))
        .catch(() => undefined);
    }
  };

  const storyImage = (story: Story) => story.author.avatar || avatarFor(story.author);

  return (
    <section className={styles.wrap} aria-labelledby="griid-stories-title">
      <div className={styles.headingRow}>
        <h2 id="griid-stories-title" className={styles.heading}>
          Historias de Escuadra
        </h2>
        <Link to="/comunidad" className={styles.allLink}>
          Ver todas
        </Link>
      </div>

      <div className={styles.track} aria-label="Historias activas">
        {onCreate ? (
          <button type="button" className={styles.item} onClick={onCreate} aria-label="Crear una historia">
            <span className={`${styles.ring} ${styles.ringViewed}`.trim()}>
              <span className={styles.imageWrap}>
                <img className={styles.image} src={user ? avatarFor(user) : `${import.meta.env.BASE_URL}assets/stitch/original/44280865f52a7dc955e7.jpg`} alt="" />
              </span>
              <span className={styles.addBadge}>
                <Icon name="add" size={14} />
              </span>
            </span>
            <span className={`${styles.name} ${styles.mutedName}`.trim()}>Tu historia</span>
          </button>
        ) : null}

        {stories.map((story, index) => (
          <button
            key={story.id}
            type="button"
            className={styles.item}
            onClick={() => view(story)}
            aria-label={`Abrir historia de ${story.author.display_name}`}
          >
            <span className={`${styles.ring} ${story.viewed ? styles.ringViewed : RINGS[index % RINGS.length]}`.trim()}>
              <span className={styles.imageWrap}>
                <img className={styles.image} src={storyImage(story)} alt="" loading="lazy" />
              </span>
              {!story.viewed ? (
                <span className={styles.addBadge} aria-hidden="true">
                  <Icon name="local_fire_department" size={12} />
                </span>
              ) : null}
            </span>
            <span className={`${styles.name} ${story.viewed ? styles.mutedName : ""}`.trim()}>{story.author.display_name}</span>
          </button>
        ))}

        {!stories.length ? (
          <div className={styles.empty}>
            <span className={styles.emptyStrong}>Sé el primero en publicar</span>
            <span className={styles.emptyText}>Comparte una jugada real con la comunidad.</span>
          </div>
        ) : null}
      </div>

      {open
        ? createPortal(
            <div
              className={styles.viewerScrim}
              role="dialog"
              aria-modal="true"
              aria-label={`Historia de ${open.author.display_name}`}
              onMouseDown={(event) => {
                if (event.target === event.currentTarget) setOpen(null);
              }}
            >
              <div className={styles.viewer}>
                <div className={styles.viewerHead}>
                  <Avatar user={open.author} size={40} ring="gold" />
                  <div className={styles.viewerIdentity}>
                    <p className={styles.viewerName}>{open.author.display_name}</p>
                    <p className={styles.viewerTime}>{relative(open.created_at)}</p>
                  </div>
                  <button type="button" className={styles.close} onClick={() => setOpen(null)} aria-label="Cerrar historia">
                    <Icon name="close" size={20} />
                  </button>
                </div>
                <div className={styles.viewerMedia}>
                  {open.media_url ? (
                    <img className={styles.viewerImage} src={open.media_url} alt="" />
                  ) : (
                    <div className={styles.viewerText}>{open.body || "Historia de GRIID"}</div>
                  )}
                </div>
                {open.body && open.media_url ? <p className={styles.viewerBody}>{open.body}</p> : null}
              </div>
            </div>,
            document.body
          )
        : null}
    </section>
  );
}
