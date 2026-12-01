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
  const [mediaAspect, setMediaAspect] = useState<number | null>(null);
  const [slideIndex, setSlideIndex] = useState(0);
  const videoRef = useRef<HTMLVideoElement>(null);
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
  // El backend aun sirve una sola pieza por publicacion. Si una respuesta trae
  // varias (`media`), el carrusel se activa solo con datos reales; nunca se
  // rellena con elementos inventados.
  const galleryRaw = post.media ?? [];
  const gallery = Array.isArray(galleryRaw)
    ? galleryRaw
        .map((item) => (typeof item === "string" ? item : item?.url || ""))
        .filter(Boolean)
        .map(postMediaFor)
    : [];
  const carousel = gallery.length > 1 ? gallery : [];
  const wide = mediaAspect !== null && mediaAspect > 1.15;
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
    const video = videoRef.current;
    if (!video) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting && entry.intersectionRatio >= 0.6) {
            void video.play().catch(() => undefined);
          } else if (!video.paused) {
            video.pause();
          }
        }
      },
      { threshold: [0, 0.6, 1] }
    );
    observer.observe(video);
    return () => observer.disconnect();
  }, [post.clip_url]);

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

      {post.music ? (
        <p className={styles.musicNote} data-testid="post-music">
          <Icon name="music_note" size={15} />
          <span>
            {post.music.title || "Pista seleccionada"}
            {post.music.artists ? ` · ${post.music.artists}` : ""}
          </span>
          <small>
            {post.music.license_status === "catalog_verified" ? "Licencia verificada" : "Sin verificar"}
          </small>
        </p>
      ) : null}

      {post.clip_url ? (
        <div
          className={`${styles.mediaLink} ${styles.mediaLinkVideo} ${isHome ? styles.homeMediaLink : ""}`.trim()}
          onDoubleClick={(event) => {
            if (suppressDoubleClick.current) return;
            event.preventDefault();
            event.stopPropagation();
            activateFromDoubleTap();
          }}
          onPointerUp={handleVideoPointerUp}
        >
          <video
            ref={videoRef}
            className={styles.media}
            muted
            loop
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
      ) : carousel.length > 1 ? (
        <div className={styles.carousel} data-testid="post-carousel">
          <div
            className={styles.carouselTrack}
            onScroll={(event) => {
              const track = event.currentTarget;
              if (!track.clientWidth) return;
              const next = Math.round(track.scrollLeft / track.clientWidth);
              if (next !== slideIndex) setSlideIndex(next);
            }}
          >
            {carousel.map((src, index) => (
              <button
                key={`${src}-${index}`}
                type="button"
                className={styles.carouselSlide}
                aria-label={`Abrir imagen ${index + 1} de ${carousel.length}`}
                onClick={() =>
                  openMedia(carousel.map((item) => ({
                    type: "image" as const,
                    src: item,
                    alt: `Imagen de ${post.author.display_name}`
                  })))
                }
              >
                <img
                  src={src}
                  alt=""
                  loading={priority && index === 0 ? "eager" : "lazy"}
                  decoding="async"
                />
              </button>
            ))}
          </div>
          <span className={styles.dots} aria-hidden="true">
            {carousel.map((src, index) => (
              <span
                key={`dot-${src}-${index}`}
                className={`${styles.dot} ${index === slideIndex ? styles.dotActive : ""}`.trim()}
              />
            ))}
          </span>
        </div>
      ) : media && !mediaFailed ? (
        <button
          type="button"
          className={`${styles.mediaLink} ${styles.mediaLinkImage} ${wide ? styles.mediaWide : ""} ${isHome ? styles.homeMediaLink : ""}`.trim()}
          style={wide && media ? { backgroundImage: `url("${media}")` } : undefined}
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
            className={`${styles.media} ${wide ? styles.mediaContain : ""} ${mediaLoaded ? styles.mediaLoaded : styles.mediaLoading}`.trim()}
            src={media}
            alt=""
            loading={priority ? "eager" : "lazy"}
            decoding="async"
            onLoad={(event) => {
              const image = event.currentTarget;
              if (image.naturalWidth && image.naturalHeight) {
                setMediaAspect(image.naturalWidth / image.naturalHeight);
              }
              setMediaLoaded(true);
            }}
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
          <Icon name="favorite" size={96} filled />
        </span>
      ) : null}

      <footer className={styles.actions}>
        <div className={styles.actionGroup}>
          <button
            type="button"
            className={`${styles.action} ${liked ? styles.liked : ""}`.trim()}
            onClick={toggleLike}
            disabled={busy === "react"}
            aria-label={liked ? "Quitar me gusta" : "Me gusta"}
            aria-pressed={liked}
            data-testid="like-button"
          >
            <Icon name="favorite" size={20} filled={liked} />
            <span>{formatCount(likes)}</span>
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
