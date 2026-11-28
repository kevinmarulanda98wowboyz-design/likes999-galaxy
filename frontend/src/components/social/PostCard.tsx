import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, avatarFor, postMediaFor, relative, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { useSocial } from "../../features/social/SocialProvider";
import { PostMenuSheet, PostShareSheet } from "../../features/social/PostActionSheets";
import { GriidAvatar } from "../../design-system/components/ui/GriidAvatar";
import { Avatar } from "../brand/Avatar";
import { Icon } from "../foundation/Icon";
import { FACEBOOK_REACTIONS, reactionFor } from "./reactions";
import { ReactionIcon } from "./ReactionIcon";
import {
  playReactionSound,
  primeReactionAudio,
  reactionSoundEnabled,
  setReactionSoundEnabled
} from "./reactionSound";
import {
  applyServerReaction,
  optimisticReaction,
  reactionViewFromPost,
  summaryBreakdown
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

function reactionStyle(tone: string, ink = "#FFFFFF"): CSSProperties {
  return {
    "--reaction-tone": tone,
    "--reaction-ink": ink
  } as CSSProperties;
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
  const [pickerOpen, setPickerOpen] = useState(false);
  const [soundOn, setSoundOn] = useState(() => reactionSoundEnabled());
  const [shareOpen, setShareOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [deleted, setDeleted] = useState(false);
  const mediaRef = useRef<HTMLImageElement>(null);
  const pickerRef = useRef<HTMLDivElement>(null);
  const pickerOpenRef = useRef(false);
  const pressTimer = useRef<number | null>(null);
  const longPressed = useRef(false);
  const reactionInFlight = useRef(false);

  const update = (patch: Partial<Post>) => onChange?.({ ...post, ...patch });
  const detailPath = `/p/${post.id}`;
  const media = postMediaFor(post.clip_poster_url || post.media_url);
  const isHome = variant === "home";
  const selected = reactionFor(reaction);
  const summary = summaryBreakdown(reactionView);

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

  useEffect(() => {
    if (!pickerOpen) return;
    const closePicker = (event: PointerEvent) => {
      if (pickerRef.current?.contains(event.target as Node)) return;
      pickerOpenRef.current = false;
      setPickerOpen(false);
    };
    document.addEventListener("pointerdown", closePicker);
    return () => document.removeEventListener("pointerdown", closePicker);
  }, [pickerOpen]);

  useEffect(() => () => {
    if (pressTimer.current) window.clearTimeout(pressTimer.current);
  }, []);

  const clipDuration = durationLabel(post.clip_seconds);

  const requireSession = () => {
    if (user) return true;
    push("Inicia sesión para usar esta acción.", "info");
    navigate(`/entrar?next=${encodeURIComponent(detailPath)}`);
    return false;
  };

  const applyReaction = async (kind?: string) => {
    if (!requireSession() || reactionInFlight.current) return;
    const current = reactionView.reaction;
    const target = kind === undefined ? (current ? "" : "like") : current === kind ? "" : kind;
    const previous = reactionView;
    playReactionSound(target ? "select" : "remove");
    pickerOpenRef.current = false;
    setPickerOpen(false);
    setReactionView(optimisticReaction(previous, target, reactionFor(target)));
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

  const openPicker = () => {
    if (pickerOpenRef.current) return;
    pickerOpenRef.current = true;
    setPickerOpen(true);
    playReactionSound("open");
  };

  const startPress = () => {
    longPressed.current = false;
    primeReactionAudio();
    if (pressTimer.current) window.clearTimeout(pressTimer.current);
    pressTimer.current = window.setTimeout(() => {
      longPressed.current = true;
      openPicker();
    }, 450);
  };

  const stopPress = () => {
    if (pressTimer.current) {
      window.clearTimeout(pressTimer.current);
      pressTimer.current = null;
    }
  };

  const toggleSound = () => {
    setSoundOn((current) => {
      const next = !current;
      setReactionSoundEnabled(next);
      return next;
    });
  };

  const clickReaction = () => {
    if (longPressed.current) {
      longPressed.current = false;
      return;
    }
    void applyReaction();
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
        <div className={`${styles.mediaLink} ${isHome ? styles.homeMediaLink : ""}`.trim()}>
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
          onClick={() => openMedia([{ type: "image", src: media, alt: `Imagen de ${post.author.display_name}` }])}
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

      {summary.length || commentsCount ? (
        <div className={styles.reactionSummary} aria-label="Resumen de otras reacciones">
          {summary.map((item) => (
            <span key={item.key} title={`${item.label}: ${item.count}`}>
              <ReactionIcon name={item.key} size={14} />
              {formatCount(item.count)}
            </span>
          ))}
          {commentsCount ? <span className={styles.summaryComments}>{formatCount(commentsCount)} comentarios</span> : null}
        </div>
      ) : null}

      <footer className={styles.actions}>
        <div className={`${styles.actionGroup} ${styles.reactionGroup}`.trim()}>
          {pickerOpen ? (
            <div className={styles.reactionPicker} ref={pickerRef}>
              <div className={styles.pickerTop}>
                <span className={styles.pickerTitle}>Reaccionar</span>
                <button
                  type="button"
                  className={`${styles.soundToggle} ${soundOn ? styles.soundToggleOn : ""}`.trim()}
                  onClick={toggleSound}
                  aria-label={soundOn ? "Silenciar sonidos de reacciones" : "Activar sonidos de reacciones"}
                  aria-pressed={soundOn}
                  title={soundOn ? "Silenciar sonidos" : "Activar sonidos"}
                >
                  <Icon name={soundOn ? "volume_up" : "volume_off"} size={15} />
                </button>
              </div>
              <div className={styles.reactionChoices} role="menu" aria-label="Elegir reacción">
                {FACEBOOK_REACTIONS.map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    role="menuitem"
                    className={`${styles.reactionChoice} ${reaction === item.key ? styles.reactionChoiceActive : ""}`.trim()}
                    style={reactionStyle(item.tone, item.ink)}
                    title={item.label}
                    aria-label={item.label}
                    data-reaction={item.key}
                    onClick={() => void applyReaction(item.key)}
                  >
                    <span className={styles.reactionChoiceGlow} aria-hidden="true" />
                    <ReactionIcon name={item.key} size={27} className={styles.reactionGlyph} />
                  </button>
                ))}
              </div>
            </div>
          ) : null}
          <button
            type="button"
            className={`${styles.action} ${styles.reactionAction} ${selected ? styles.liked : ""}`.trim()}
            style={selected ? reactionStyle(selected.tone, selected.ink) : undefined}
            onClick={clickReaction}
            onPointerDown={startPress}
            onPointerUp={stopPress}
            onPointerLeave={stopPress}
            onPointerCancel={stopPress}
            onBlur={stopPress}
            onContextMenu={(event) => {
              event.preventDefault();
              openPicker();
            }}
            onKeyDown={(event) => {
              if (event.key === "ArrowUp") {
                event.preventDefault();
                openPicker();
              }
            }}
            disabled={busy === "react"}
            aria-label={selected ? `Reacción: ${selected.label}` : "Me gusta"}
            aria-pressed={Boolean(reaction)}
            aria-haspopup="menu"
            aria-expanded={pickerOpen}
            title="Toca para reaccionar; mantén pulsado para elegir otra reacción"
          >
            <ReactionIcon name={selected?.key ?? "like"} size={20} className={styles.reactionGlyph} />
            <span className={styles.actionLabel}>{selected?.label ?? "Me gusta"}</span>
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
