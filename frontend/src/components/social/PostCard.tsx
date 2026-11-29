import {
  useEffect,
  useRef,
  useState,
  type MouseEvent,
  type PointerEvent as ReactPointerEvent
} from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, avatarFor, postMediaFor, relative, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { useSocial } from "../../features/social/SocialProvider";
import { PostMenuSheet, PostShareSheet } from "../../features/social/PostActionSheets";
import { GriidAvatar } from "../../design-system/components/ui/GriidAvatar";
import { Avatar } from "../brand/Avatar";
import { Icon } from "../foundation/Icon";
import {
  applyServerReaction,
  optimisticReaction,
  reactionViewFromPost
} from "./reactionState";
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

function durationLabel(seconds?: number): string {
  if (!seconds || seconds < 1) return "";
  const minutes = Math.floor(seconds / 60);
  return `${String(minutes).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

function authorContext(post: Post): string {
  const squad = post.author.squad?.trim();
  if (squad) return squad;
  const mode = post.author.main_mode?.trim();
  if (mode) return mode;
  return post.author.handle ? `@${post.author.handle}` : "Miembro GRIID";
}

function HeartIcon({
  size = 20,
  filled = false,
  className
}: {
  size?: number;
  filled?: boolean;
  className?: string;
}) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78L12 21.23l8.84-8.84a5.5 5.5 0 0 0 0-7.78Z" />
    </svg>
  );
}

export function PostCard({
  post,
  onChange,
  onDeleted,
  variant = "default",
  priority = false
}: {
  post: Post;
  onChange?: (post: Post) => void;
  onDeleted?: (id: number) => void;
  variant?: "default" | "home";
  priority?: boolean;
}) {
  const { user } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const { openComments, openMedia } = useSocial();
  const [busy, setBusy] = useState<"react" | "save" | "">("");
  const [mediaFailed, setMediaFailed] = useState(false);
  const [mediaLoaded, setMediaLoaded] = useState(false);
  const [reactionView, setReactionView] = useState(() => reactionViewFromPost(post));
  const { reaction, likes } = reactionView;
  const [commentsCount, setCommentsCount] = useState(post.comments_count || 0);
  const [heartBurst, setHeartBurst] = useState(0);
  const [shareOpen, setShareOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [deleted, setDeleted] = useState(false);
  const mediaRef = useRef<HTMLImageElement>(null);
  const mediaClickTimer = useRef<number | null>(null);
  const burstTimer = useRef<number | null>(null);
  const lastBodyTap = useRef(0);
  const lastMediaTap = useRef(0);
  const ignoreMediaClick = useRef(false);
  const suppressDoubleClick = useRef(false);
  const reactionInFlight = useRef(false);

  const update = (patch: Partial<Post>) => onChange?.({ ...post, ...patch });
  const detailPath = `/p/${post.id}`;
  const media = postMediaFor(post.clip_poster_url || post.media_url);
  const isHome = variant === "home";
  const liked = Boolean(reaction);

  useEffect(() => {
    setMediaLoaded(false);
    setMediaFailed(false);
    const image = mediaRef.current;
    if (image?.complete) {
      if (image.naturalWidth > 0) setMediaLoaded(true);
      else setMediaFailed(true);
    }
  }, [media]);

  useEffect(() => {
    setReactionView(reactionViewFromPost(post));
  }, [post.my_reaction, post.likes, post.reactions]);

  useEffect(() => {
    setCommentsCount(post.comments_count || 0);
  }, [post.comments_count]);

  useEffect(() => () => {
    if (mediaClickTimer.current) window.clearTimeout(mediaClickTimer.current);
    if (burstTimer.current) window.clearTimeout(burstTimer.current);
  }, []);

  const clipDuration = durationLabel(post.clip_seconds);

  const requireSession = () => {
    if (user) return true;
    push("Inicia sesión para usar esta acción.", "info");
    navigate(`/entrar?next=${encodeURIComponent(detailPath)}`);
    return false;
  };

  const applyLike = async (target: "like" | "") => {
    if (!requireSession() || reactionInFlight.current) return;
    const previous = reactionView;
    setReactionView(optimisticReaction(previous, target));
    reactionInFlight.current = true;
    setBusy("react");
    try {
      const data = await api.react(post.id, target);
      const next = applyServerReaction(previous, data.state);
      setReactionView(next);
      update({
        my_reaction: next.reaction,
        likes: next.likes,
        reactions: next.breakdown
      });
    } catch (reason) {
      setReactionView(previous);
      push(reason instanceof Error ? reason.message : "No se pudo reaccionar.", "error");
    } finally {
      reactionInFlight.current = false;
      setBusy("");
    }
  };

  const showHeartBurst = () => {
    setHeartBurst((current) => current + 1);
    if (burstTimer.current) window.clearTimeout(burstTimer.current);
    burstTimer.current = window.setTimeout(() => {
      setHeartBurst(0);
      burstTimer.current = null;
    }, 700);
  };

  const activateFromDoubleTap = () => {
    showHeartBurst();
    if (!reaction) void applyLike("like");
  };

  const activateFromTouchDoubleTap = () => {
    suppressDoubleClick.current = true;
    window.setTimeout(() => {
      suppressDoubleClick.current = false;
    }, 500);
    activateFromDoubleTap();
  };

  const handleDoubleTap = (event: MouseEvent<HTMLElement>) => {
    if (suppressDoubleClick.current) return;
    const target = event.target as Element | null;
    if (target?.closest("button, a, video, input, textarea, select")) return;
    activateFromDoubleTap();
  };

  const handleArticlePointerUp = (event: ReactPointerEvent<HTMLElement>) => {
    if (event.pointerType !== "touch") return;
    const target = event.target as Element | null;
    if (target?.closest("button, a, video, input, textarea, select")) return;
    const now = Date.now();
    if (now - lastBodyTap.current < 300) {
      lastBodyTap.current = 0;
      activateFromTouchDoubleTap();
    } else {
      lastBodyTap.current = now;
    }
  };

  const handleMediaPointerUp = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (event.pointerType !== "touch") return;
    const now = Date.now();
    if (now - lastMediaTap.current < 300) {
      lastMediaTap.current = 0;
      if (mediaClickTimer.current) {
        window.clearTimeout(mediaClickTimer.current);
        mediaClickTimer.current = null;
      }
      ignoreMediaClick.current = true;
      window.setTimeout(() => {
        ignoreMediaClick.current = false;
      }, 500);
      activateFromTouchDoubleTap();
    } else {
      lastMediaTap.current = now;
    }
  };

  const handleVideoPointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.pointerType !== "touch") return;
    const target = event.target as Element | null;
    if (target?.closest("button, a, input, textarea, select")) return;
    const now = Date.now();
    if (now - lastBodyTap.current < 300) {
      lastBodyTap.current = 0;
      activateFromTouchDoubleTap();
    } else {
      lastBodyTap.current = now;
    }
  };

  const handleImageClick = () => {
    if (ignoreMediaClick.current) {
      ignoreMediaClick.current = false;
      return;
    }
    if (mediaClickTimer.current) {
      window.clearTimeout(mediaClickTimer.current);
      mediaClickTimer.current = null;
      return;
    }
    mediaClickTimer.current = window.setTimeout(() => {
      mediaClickTimer.current = null;
      openMedia([{ type: "image", src: media || "", alt: `Imagen de ${post.author.display_name}` }]);
    }, 220);
  };

  const toggleLike = () => {
    void applyLike(reaction ? "" : "like");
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

  const openCommentSheet = () => {
    openComments({ ...post, comments_count: commentsCount }, (next) => {
      setCommentsCount(next.comments_count || 0);
      update({ comments_count: next.comments_count });
    });
  };

  if (deleted) return null;

  return (
    <article
      className={`${styles.card} ${isHome ? styles.homeCard : ""}`.trim()}
      data-post-id={post.id}
      data-testid="post-card"
      data-variant={variant}
      onDoubleClick={handleDoubleTap}
      onPointerUp={handleArticlePointerUp}
    >
      <header className={`${styles.head} ${isHome ? styles.homeHead : ""}`.trim()}>
        <Link to={`/u/${post.author.id}`} className={styles.authorLink} aria-label={`Perfil de ${post.author.display_name}`}>
          {isHome ? (
            <GriidAvatar
              src={avatarFor(post.author)}
              alt={`Avatar de ${post.author.display_name}`}
              size={40}
              ring={post.author.is_verified ? "gold" : "muted"}
            />
          ) : (
            <Avatar user={post.author} size={40} ring="gold" />
          )}
          <span className={styles.identity}>
            <span className={styles.nameRow}>
              <span className={styles.name}>{post.author.display_name}</span>
              {post.author.is_verified ? <Icon name="verified" size={16} filled className={styles.verified} /> : null}
            </span>
            <span className={`${styles.meta} ${isHome ? styles.homeMeta : ""}`.trim()}>
              <span>{timeLabel(post.created_at)}</span>
              {isHome ? (
                <>
                  <span className={styles.metaDot} aria-hidden="true">•</span>
                  <span className={styles.authorContext}>{authorContext(post)}</span>
                </>
              ) : post.author.handle ? (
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
          aria-label="Opciones de la publicación"
          aria-haspopup="dialog"
          onClick={() => setMenuOpen(true)}
        >
          <Icon name="more_vert" size={20} />
        </button>
      </header>

      {post.body ? <p className={styles.body}>{post.body}</p> : null}

      {post.clip_url ? (
        <div
          className={`${styles.mediaLink} ${isHome ? styles.homeMediaLink : ""}`.trim()}
          onDoubleClick={(event) => {
            if (suppressDoubleClick.current) return;
            event.preventDefault();
            event.stopPropagation();
            activateFromDoubleTap();
          }}
          onPointerUp={handleVideoPointerUp}
        >
          <video
            className={styles.media}
            src={post.clip_url}
            poster={post.clip_poster_url || undefined}
            controls
            playsInline
            preload="metadata"
          />
          <button
            type="button"
            className={styles.mediaExpand}
            onClick={() => openMedia([{ type: "video", src: post.clip_url || "", poster: post.clip_poster_url }])}
            aria-label="Ver vídeo en pantalla completa"
          >
            <Icon name="fullscreen" size={18} />
          </button>
          {isHome ? (
            <span className={styles.mediaBadges} aria-hidden="true">
              <span className={styles.mediaBadge}>
                <Icon name="videocam" size={14} filled />
                {clipDuration || "Clip"}
              </span>
              <span className={styles.mediaMode}>{post.author.main_mode || "Clip GRIID"}</span>
            </span>
          ) : null}
        </div>
      ) : media && !mediaFailed ? (
        <button
          type="button"
          className={`${styles.mediaLink} ${isHome ? styles.homeMediaLink : ""}`.trim()}
          aria-label="Ampliar imagen de la publicación"
          onClick={handleImageClick}
          onPointerUp={handleMediaPointerUp}
          onDoubleClick={(event) => {
            if (suppressDoubleClick.current) return;
            event.preventDefault();
            event.stopPropagation();
            activateFromDoubleTap();
          }}
        >
          <img
            ref={mediaRef}
            className={`${styles.media} ${mediaLoaded ? styles.mediaLoaded : styles.mediaLoading}`.trim()}
            src={media}
            alt=""
            loading={priority ? "eager" : "lazy"}
            decoding="async"
            onLoad={() => setMediaLoaded(true)}
            onError={() => setMediaFailed(true)}
          />
          {!mediaLoaded ? (
            <span className={styles.mediaPlaceholder} aria-hidden="true">
              <Icon name="image" size={28} />
              <span>Cargando imagen</span>
            </span>
          ) : null}
        </button>
      ) : mediaFailed ? (
        <div className={styles.mediaFallback} role="img" aria-label="Imagen no disponible">
          <Icon name="image_not_supported" size={30} />
          <span>Imagen no disponible</span>
        </div>
      ) : null}

      {heartBurst ? (
        <span key={heartBurst} className={styles.heartBurst} aria-hidden="true">
          <HeartIcon size={96} filled />
        </span>
      ) : null}

      <footer className={styles.actions}>
        <div className={styles.actionGroup}>
          <button
            type="button"
            className={`${styles.action} ${styles.reactionAction} ${liked ? styles.liked : ""}`.trim()}
            onClick={toggleLike}
            disabled={busy === "react"}
            aria-label="Me gusta"
            aria-pressed={liked}
            title={liked ? "Quitar Me gusta" : "Me gusta"}
            data-testid="like-button"
          >
            <span className={styles.heartShell}>
              <HeartIcon size={21} filled={liked} className={styles.reactionGlyph} />
            </span>
            <span className={styles.actionLabel}>Me gusta</span>
            <span className={styles.reactionCount}>{formatCount(likes)}</span>
          </button>
          <button type="button" className={styles.action} onClick={openCommentSheet} aria-label="Ver comentarios">
            <Icon name="chat_bubble" size={20} />
            <span>{formatCount(commentsCount)}</span>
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
            onClick={() => setShareOpen(true)}
            aria-label="Compartir publicación"
            aria-haspopup="dialog"
          >
            <Icon name="share" size={20} />
          </button>
        </div>
      </footer>

      <PostShareSheet post={post} open={shareOpen} onClose={() => setShareOpen(false)} />
      <PostMenuSheet
        post={post}
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
        onPostChange={(patch) => update(patch)}
        onDeleted={(id) => {
          setDeleted(true);
          onDeleted?.(id);
        }}
        onShare={() => setShareOpen(true)}
      />
    </article>
  );
}
