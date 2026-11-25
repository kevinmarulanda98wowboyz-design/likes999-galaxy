import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, relative, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { Avatar } from "../brand/Avatar";
import { Icon } from "../foundation/Icon";
import styles from "./PostCard.module.css";

function formatCount(value: number): string {
  if (value >= 1000) {
    const compact = value / 1000;
    return `${compact >= 10 ? Math.round(compact) : compact.toFixed(1).replace(".", ",")}K`;
  }
  return String(value || 0);
}

function timeLabel(value: string): string {
  const text = relative(value);
  return text ? `${text.charAt(0).toUpperCase()}${text.slice(1)}` : "";
}

export function PostCard({
  post,
  onChange
}: {
  post: Post;
  onChange?: (post: Post) => void;
}) {
  const { user } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const [busy, setBusy] = useState<"react" | "save" | "share" | "">("");

  const update = (patch: Partial<Post>) => onChange?.({ ...post, ...patch });
  const detailPath = `/p/${post.id}`;
  const media = post.clip_poster_url || post.media_url;
  const mediaIsClip = Boolean(post.clip_url && post.clip_poster_url);

  const requireSession = () => {
    if (user) return true;
    push("Inicia sesión para usar esta acción.", "info");
    navigate(`/entrar?next=${encodeURIComponent(detailPath)}`);
    return false;
  };

  const react = async () => {
    if (!requireSession() || busy) return;
    setBusy("react");
    try {
      const active = Boolean(post.my_reaction);
      await api.react(post.id, "like");
      update({
        my_reaction: active ? "" : "like",
        likes: Math.max(0, post.likes + (active ? -1 : 1))
      });
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo reaccionar.", "error");
    } finally {
      setBusy("");
    }
  };

  const save = async () => {
    if (!requireSession() || busy) return;
    setBusy("save");
    try {
      await api.savePost(post.id);
      update({ saved: !post.saved });
      push(post.saved ? "Publicación quitada de guardados." : "Publicación guardada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo guardar.", "error");
    } finally {
      setBusy("");
    }
  };

  const share = async () => {
    if (busy) return;
    setBusy("share");
    const base = import.meta.env.BASE_URL.replace(/\/$/, "");
    const url = `${window.location.origin}${base}${detailPath}`;
    try {
      if (user) await api.sharePost(post.id);
      if (navigator.share) {
        await navigator.share({ title: "GRIID", text: post.body || "Publicación GRIID", url });
      } else if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(url);
        push("Enlace copiado.", "success");
      } else {
        const area = document.createElement("textarea");
        area.value = url;
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        const copied = document.execCommand("copy");
        area.remove();
        if (!copied) throw new Error("El navegador no permite copiar el enlace.");
        push("Enlace copiado.", "success");
      }
    } catch (reason) {
      if (reason instanceof Error && reason.name === "AbortError") return;
      push(reason instanceof Error ? reason.message : "No se pudo compartir.", "error");
    } finally {
      setBusy("");
    }
  };

  return (
    <article className={styles.card} data-post-id={post.id} data-testid="post-card">
      <header className={styles.head}>
        <Link to={`/u/${post.author.id}`} className={styles.authorLink} aria-label={`Perfil de ${post.author.display_name}`}>
          <Avatar user={post.author} size={40} ring="gold" />
          <span className={styles.identity}>
            <span className={styles.nameRow}>
              <span className={styles.name}>{post.author.display_name}</span>
              {post.author.is_verified ? <Icon name="verified" size={16} filled className={styles.verified} /> : null}
            </span>
            <span className={styles.meta}>
              <span>{timeLabel(post.created_at)}</span>
              {post.author.handle ? (
                <>
                  <span className={styles.metaDot} aria-hidden="true">•</span>
                  <span>@{post.author.handle}</span>
                </>
              ) : null}
            </span>
          </span>
        </Link>
        <button
          type="button"
          className={styles.more}
          aria-label="Abrir publicación"
          onClick={() => navigate(detailPath)}
        >
          <Icon name="more_vert" size={20} />
        </button>
      </header>

      {post.body ? <p className={styles.body}>{post.body}</p> : null}

      {media ? (
        <Link to={detailPath} className={styles.mediaLink} aria-label={mediaIsClip ? "Abrir publicación con clip" : "Abrir publicación"}>
          <img className={styles.media} src={media} alt="" loading="lazy" />
          {mediaIsClip ? (
            <span className={styles.clipOverlay} aria-hidden="true">
              <span className={styles.play}>
                <Icon name="play_arrow" size={32} filled />
              </span>
            </span>
          ) : null}
        </Link>
      ) : null}

      <footer className={styles.actions}>
        <div className={styles.actionGroup}>
          <button
            type="button"
            className={`${styles.action} ${post.my_reaction ? styles.liked : ""}`.trim()}
            onClick={() => void react()}
            disabled={busy === "react"}
            aria-label={post.my_reaction ? "Quitar me gusta" : "Me gusta"}
            aria-pressed={Boolean(post.my_reaction)}
          >
            <Icon name="favorite" size={20} filled={Boolean(post.my_reaction)} />
            <span>{formatCount(post.likes)}</span>
          </button>
          <button
            type="button"
            className={styles.action}
            onClick={() => navigate(detailPath)}
            aria-label="Ver comentarios"
          >
            <Icon name="chat_bubble" size={20} />
            <span>{formatCount(post.comments_count)}</span>
          </button>
        </div>
        <div className={styles.actionGroup}>
          <button
            type="button"
            className={`${styles.iconButton} ${post.saved ? styles.saved : ""}`.trim()}
            onClick={() => void save()}
            disabled={busy === "save"}
            aria-label={post.saved ? "Quitar de guardados" : "Guardar publicación"}
            aria-pressed={post.saved}
          >
            <Icon name="bookmark" size={20} filled={post.saved} />
          </button>
          <button
            type="button"
            className={styles.iconButton}
            onClick={() => void share()}
            disabled={busy === "share"}
            aria-label="Compartir publicación"
          >
            <Icon name="share" size={20} />
          </button>
        </div>
      </footer>
    </article>
  );
}
