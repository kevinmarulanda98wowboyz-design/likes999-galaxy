import { Link } from "react-router-dom";
import { postMediaFor, type Post } from "../../lib/api";
import { Icon } from "../../components/foundation/Icon";
import styles from "./ProfilePostGrid.module.css";

function viewsLabel(post: Post): string | null {
  const views = (post as Post & { views?: number }).views;
  if (typeof views !== "number" || views <= 0) return null;
  if (views >= 1000) {
    const compact = views / 1000;
    return `${compact >= 10 ? Math.round(compact) : compact.toFixed(1).replace(".", ",")}K`;
  }
  return String(views);
}

export function ProfilePostGrid({ posts }: { posts: Post[] }) {
  return (
    <ul className={styles.grid} data-testid="profile-post-grid">
      {posts.map((post) => {
        const cover = postMediaFor(post.clip_poster_url || post.media_url);
        const gallery = (post as Post & { media?: string[] }).media;
        const slides = Array.isArray(gallery) ? gallery.filter(Boolean).length : 0;
        const views = viewsLabel(post);
        return (
          <li key={post.id} className={styles.cell}>
            <Link
              to={`/p/${post.id}`}
              className={styles.thumb}
              aria-label={post.clip_url ? "Abrir vídeo de la publicación" : "Abrir publicación"}
            >
              {cover ? (
                <img src={cover} alt="" loading="lazy" decoding="async" />
              ) : (
                <span className={styles.fallback} aria-hidden="true">
                  <Icon name="image" size={22} />
                </span>
              )}
              <span className={styles.badges} aria-hidden="true">
                {post.clip_url ? (
                  <span className={styles.badge}>
                    <Icon name="videocam" size={13} filled />
                    {views ?? ""}
                  </span>
                ) : slides > 1 ? (
                  <span className={styles.badge}>
                    <Icon name="collections" size={13} filled />
                    {slides}
                  </span>
                ) : null}
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
