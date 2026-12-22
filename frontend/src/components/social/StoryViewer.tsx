import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type PointerEvent as ReactPointerEvent,
  type TouchEvent as ReactTouchEvent
} from "react";
import { createPortal } from "react-dom";
import { api, avatarFor, relative, type Story, type StoryViewerEntry } from "../../lib/api";
import { useSession } from "../../lib/session";
import { GriidAvatar } from "../../design-system";
import { Icon } from "../foundation/Icon";
import { VerifiedMark } from "../foundation/VerifiedMark";
import { ProfileTap } from "./ProfileTap";
import styles from "./StoryViewer.module.css";
import { isStoryViewerInteractiveTarget, storyViewerDrag, storyViewerSwipe } from "./storyViewerKeys";
import { StoryCanvas } from "../../features/stories/StoryCanvas";
import { StoryLayerView } from "../../features/stories/StoryLayerView";
import { normalizeLayers } from "../../features/stories/storyLayers";
import { useStoryMusic } from "../../features/stories/useStoryMusic";

const STORY_DURATION = 6000;

type StoryDragState = {
  y: number;
  scale: number;
  opacity: number;
  blur: number;
  active: boolean;
  axis: "x" | "y" | null;
};

const IDLE_DRAG: StoryDragState = { y: 0, scale: 1, opacity: 1, blur: 0, active: false, axis: null };

type StoryViewerProps = {
  stories: Story[];
  initialStoryId?: number;
  onClose: () => void;
  onViewed?: (story: Story) => void;
  onStoryChange?: (story: Story) => void;
};

export function StoryViewer({ stories, initialStoryId, onClose, onViewed, onStoryChange }: StoryViewerProps) {
  const { user } = useSession();
  const initialIndex = Math.max(0, stories.findIndex((story) => story.id === initialStoryId));
  const [index, setIndex] = useState(initialIndex);
  const [progress, setProgress] = useState(0);
  const [paused, setPaused] = useState(false);
  const [hidden, setHidden] = useState(() =>
    typeof document !== "undefined" && document.visibilityState === "hidden"
  );
  const [drag, setDrag] = useState<StoryDragState>(IDLE_DRAG);
  const [reduceMotion, setReduceMotion] = useState(false);
  const viewedRef = useRef(new Set<number>());
  const closeRef = useRef(onClose);
  const onStoryChangeRef = useRef(onStoryChange);
  const totalRef = useRef(stories.length);
  const dragGesture = useRef<{ x: number; y: number; axis: "x" | "y" | null; active: boolean } | null>(null);
  const closeTimer = useRef<number | null>(null);
  const viewerRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  closeRef.current = onClose;
  onStoryChangeRef.current = onStoryChange;
  totalRef.current = stories.length;

  const goPrevious = useCallback(() => {
    setPaused(false);
    setDrag({ ...IDLE_DRAG });
    setIndex((current) => Math.max(0, current - 1));
    setProgress(0);
  }, []);

  const goNext = useCallback(() => {
    setPaused(false);
    setDrag({ ...IDLE_DRAG });
    setIndex((current) => {
      if (current >= totalRef.current - 1) {
        closeRef.current();
        return current;
      }
      return current + 1;
    });
    setProgress(0);
  }, []);

  const current = stories[index];
  const isVideo = current?.media_kind === "video";
  const music = current?.audio ?? null;
  const musicPlayback = useStoryMusic({ music, active: !paused && !hidden, storyId: current?.id });
  const storyDuration = music ? 15_000 : STORY_DURATION;
  const layers = normalizeLayers(current?.layers);
  const [reaction, setReaction] = useState<string | null>(current?.my_reaction ?? null);
  const [reactionCount, setReactionCount] = useState(
    Number(current?.reactions?.heart ?? 0)
  );
  const [replyText, setReplyText] = useState("");
  const [replyState, setReplyState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [replyError, setReplyError] = useState("");
  const [viewersOpen, setViewersOpen] = useState(false);
  const [viewersState, setViewersState] = useState<"idle" | "loading" | "ready" | "error">("idle");
  const [viewers, setViewers] = useState<StoryViewerEntry[]>([]);
  const replyInputRef = useRef<HTMLInputElement>(null);
  const isOwner = Boolean(user && current && current.author.id === user.id);
  const canReply = Boolean(user && current && current.author.id !== user.id);
  const viewCount = Number(current?.viewers_count ?? current?.views ?? 0);

  const markViewed = useCallback(() => {
    if (!current || !user || current.author.id === user.id || current.viewed || viewedRef.current.has(current.id)) return;
    viewedRef.current.add(current.id);
    void api.viewStory(current.id)
      .then(() => onViewed?.({ ...current, viewed: true }))
      .catch(() => undefined);
  }, [current, onViewed, user]);

  useEffect(() => {
    if (current) onStoryChangeRef.current?.(current);
  }, [current?.id]);

  useEffect(() => {
    setIndex((currentIndex) => Math.min(currentIndex, Math.max(0, stories.length - 1)));
  }, [stories.length]);

  useEffect(() => {
    setReaction(current?.my_reaction ?? null);
    setReactionCount(Number(current?.reactions?.heart ?? 0));
  }, [current?.id, current?.my_reaction, current?.reactions?.heart]);

  useEffect(() => {
    setReplyText("");
    setReplyState("idle");
    setReplyError("");
    setViewersOpen(false);
    setViewers([]);
    setViewersState("idle");
    setDrag({ ...IDLE_DRAG });
    if (closeTimer.current !== null) {
      window.clearTimeout(closeTimer.current);
      closeTimer.current = null;
    }
  }, [current?.id]);

  const openViewers = () => {
    if (!current || !isOwner) return;
    setViewersOpen(true);
    setViewersState("loading");
    void api.storyViewers(current.id)
      .then((result) => {
        setViewers(result.items);
        setViewersState("ready");
      })
      .catch(() => setViewersState("error"));
  };

  const submitReply = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!current || !user || !canReply || replyState === "sending") return;
    const text = replyText.trim();
    if (!text) return;
    setPaused(true);
    setReplyState("sending");
    setReplyError("");
    void api.startConversation(current.author.id)
      .then((result) => api.sendMessage(result.conversation.id, `En respuesta a tu historia: ${text}`, undefined, undefined, undefined, result.conversation.other.id))
      .then(() => {
        setReplyText("");
        setReplyState("sent");
        window.setTimeout(() => setReplyState("idle"), 2200);
      })
      .catch((reason) => {
        setReplyState("error");
        setReplyError(reason instanceof Error ? reason.message : "No se pudo enviar la respuesta.");
      });
  };

  const toggleReaction = () => {
    if (!current || !user) return;
    const request = reaction ? api.unreactStory(current.id) : api.reactStory(current.id, "heart");
    void request
      .then((result) => {
        setReaction(result.my_reaction);
        setReactionCount(Number(result.reactions?.heart ?? 0));
      })
      .catch(() => undefined);
  };

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduceMotion(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    const sync = () => setHidden(document.visibilityState === "hidden");
    sync();
    document.addEventListener("visibilitychange", sync);
    return () => document.removeEventListener("visibilitychange", sync);
  }, []);

  useEffect(() => {
    // Un video avanza cuando termina; el temporizador es para fotos y texto.
    // Al pasar la app a segundo plano se detiene para no cerrar la historia.
    if (!current || paused || hidden || reduceMotion || current.media_kind === "video") return;
    const startedAt = performance.now() - progress * storyDuration;
    let frame = 0;
    const tick = (now: number) => {
      const next = Math.min(1, (now - startedAt) / storyDuration);
      setProgress(next);
      if (next >= 0.6) markViewed();
      if (next >= 1) {
        goNext();
        return;
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [current, goNext, hidden, markViewed, paused, reduceMotion, storyDuration]);

  useEffect(() => () => {
    if (closeTimer.current !== null) window.clearTimeout(closeTimer.current);
  }, []);

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeButtonRef.current?.focus({ preventScroll: true });
    return () => {
      document.body.style.overflow = previousOverflow;
      previousFocusRef.current?.focus?.({ preventScroll: true });
    };
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeRef.current();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        goPrevious();
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        goNext();
      } else if (event.key === " ") {
        if (isStoryViewerInteractiveTarget(event.target)) return;
        event.preventDefault();
        setPaused((value) => !value);
      } else if (event.key === "Tab") {
        const focusable = Array.from(
          viewerRef.current?.querySelectorAll<HTMLElement>(
            'button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])'
          ) ?? []
        );
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (!first || !last) return;
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [goNext, goPrevious]);

  if (!current) return null;

  const pauseOnPress = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (isStoryViewerInteractiveTarget(event.target)) return;
    musicPlayback.unmute();
    setPaused(true);
  };

  const resumeOnRelease = () => {
    if (dragGesture.current?.active) return;
    if (isStoryViewerInteractiveTarget(document.activeElement)) return;
    setPaused(false);
  };

  const dismissWithDrag = (dy: number) => {
    const direction = dy >= 0 ? 1 : -1;
    const out = storyViewerDrag(direction * Math.max(window.innerHeight, 480), window.innerHeight);
    setDrag({ ...out, opacity: 0, active: false, axis: "y" });
    if (closeTimer.current !== null) window.clearTimeout(closeTimer.current);
    closeTimer.current = window.setTimeout(() => {
      closeTimer.current = null;
      closeRef.current();
    }, 180);
  };

  const onTouchStart = (event: ReactTouchEvent<HTMLDivElement>) => {
    if (isStoryViewerInteractiveTarget(event.target)) return;
    const touch = event.touches[0];
    dragGesture.current = touch
      ? { x: touch.clientX, y: touch.clientY, axis: null, active: true }
      : null;
    if (touch) setPaused(true);
  };

  const onTouchMove = (event: ReactTouchEvent<HTMLDivElement>) => {
    const gesture = dragGesture.current;
    const touch = event.touches[0];
    if (!gesture?.active || !touch) return;
    const dx = touch.clientX - gesture.x;
    const dy = touch.clientY - gesture.y;
    if (!gesture.axis && Math.max(Math.abs(dx), Math.abs(dy)) > 6) {
      gesture.axis = Math.abs(dy) >= Math.abs(dx) ? "y" : "x";
    }
    if (gesture.axis !== "y") return;
    setDrag({ ...storyViewerDrag(dy, window.innerHeight), active: true, axis: "y" });
  };

  const onTouchEnd = (event: ReactTouchEvent<HTMLDivElement>) => {
    const gesture = dragGesture.current;
    dragGesture.current = null;
    if (!gesture?.active) return;
    const touch = event.changedTouches[0];
    if (!touch) {
      setDrag({ ...IDLE_DRAG });
      setPaused(false);
      return;
    }
    const dx = touch.clientX - gesture.x;
    const dy = touch.clientY - gesture.y;
    if (gesture.axis === "y") {
      if (Math.abs(dy) > 90) dismissWithDrag(dy);
      else {
        setDrag({ ...IDLE_DRAG });
        setPaused(false);
      }
      return;
    }
    const swipe = storyViewerSwipe(dx, dy);
    if (swipe === "next") goNext();
    else if (swipe === "previous") goPrevious();
    else if (swipe === "close") dismissWithDrag(dy);
    else {
      setDrag({ ...IDLE_DRAG });
      setPaused(false);
    }
  };

  const onTouchCancel = () => {
    dragGesture.current = null;
    setDrag({ ...IDLE_DRAG });
    setPaused(false);
  };

  return createPortal(
    <div
      className={styles.scrim}
      role="dialog"
      aria-modal="true"
      aria-label={`Historia de ${current.author.display_name}`}
      style={{ background: `rgba(3, 4, 6, ${0.97 * (0.35 + 0.65 * drag.opacity)})` }}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={viewerRef}
        className={styles.viewer}
        data-testid="story-viewer"
        style={{
          transform: `translate3d(0, ${drag.y}px, 0) scale(${drag.scale})`,
          opacity: drag.opacity,
          filter: drag.blur > 0.05 ? `blur(${drag.blur}px)` : undefined,
          transition: drag.active
            ? "none"
            : "transform 220ms cubic-bezier(0.2, 0.8, 0.2, 1), opacity 220ms ease, filter 220ms ease"
        }}
        onPointerDown={pauseOnPress}
        onPointerUp={resumeOnRelease}
        onPointerLeave={resumeOnRelease}
        onPointerCancel={resumeOnRelease}
        onTouchStart={onTouchStart}
        onTouchMove={onTouchMove}
        onTouchEnd={onTouchEnd}
        onTouchCancel={onTouchCancel}
      >
        <div className={styles.progress} aria-hidden="true" data-testid="story-progress">
          {stories.map((story, storyIndex) => (
            <span key={story.id} className={styles.progressTrack}>
              <span
                className={styles.progressValue}
                data-testid="story-progress-value"
                style={{ width: `${storyIndex < index ? 100 : storyIndex === index ? progress * 100 : 0}%` }}
              />
            </span>
          ))}
        </div>

        <header className={styles.head}>
          <GriidAvatar
            src={avatarFor(current.author)}
            alt={`Avatar de ${current.author.display_name}`}
            size={40}
            ring={current.author.is_verified ? "gold" : "muted"}
            online={current.author.is_online}
            profileId={current.author.id}
            frame={current.author.frame}
          />
          <div className={styles.identity}>
            <div className={styles.nameRow}>
              <ProfileTap userId={current.author.id} label={`Abrir perfil de ${current.author.display_name}`}>
                <strong>{current.author.display_name}</strong>
              </ProfileTap>
              {current.author.is_verified ? <VerifiedMark size={15} /> : null}
            </div>
            <span>{relative(current.created_at)}</span>
          </div>
          <span className={styles.counter} aria-label={`Historia ${index + 1} de ${stories.length}`}>{index + 1} / {stories.length}</span>
          {isOwner ? (
            <button
              type="button"
              className={styles.viewersButton}
              onClick={openViewers}
              aria-label={`Ver quién vio esta historia (${viewCount})`}
              data-testid="story-viewers-button"
            >
              <Icon name="visibility" size={16} />
              <span>{viewersState === "ready" ? viewers.length : viewCount}</span>
            </button>
          ) : null}
          {paused ? <span className={styles.paused}>Pausa</span> : null}
          <button ref={closeButtonRef} type="button" className={styles.close} onClick={onClose} aria-label="Cerrar historia">
            <Icon name="close" size={21} />
          </button>
        </header>

        <div className={styles.stage}>
          {current.media_url ? (
            <div className={styles.canvasFrame}>
              <StoryCanvas
                kind={isVideo ? "video" : "image"}
                src={current.media_url}
                poster={current.poster_url}
                active={!paused && !hidden}
                onEnded={() => {
                  markViewed();
                  goNext();
                }}
                muted={Boolean(music)}
                body={current.body}
                overlay={<StoryLayerView layers={layers} />}
              />
            </div>
          ) : (
            <div className={styles.textStory}>
              <StoryLayerView layers={layers} />
              {layers.length === 0 ? <p>{current.body || "Historia de GRIID"}</p> : null}
            </div>
          )}
        </div>

        {music ? (
          <div className={styles.musicDock} data-testid="story-music-dock" data-state={musicPlayback.state}>
            <span className={styles.musicDisc} aria-hidden="true">
              {music.artwork ? <img src={music.artwork} alt="" /> : <Icon name={musicPlayback.state === "playing" ? "graphic_eq" : "music_note"} size={18} />}
            </span>
            <span className={styles.musicCopy}>
              <strong>{music.title || "Pista sin título"}</strong>
              <small>
                {music.artist || "Artista no informado"} · 15 s
              </small>
            </span>
            {musicPlayback.available ? (
              <span className={styles.musicActions}>
                <button
                  type="button"
                  className={styles.musicButton}
                  onClick={musicPlayback.toggle}
                  aria-label={musicPlayback.state === "playing" ? "Pausar música" : "Reproducir música"}
                  data-testid="story-music-toggle"
                >
                  <Icon name={musicPlayback.state === "playing" ? "pause" : "play_arrow"} size={18} />
                </button>
                <button
                  type="button"
                  className={styles.musicButton}
                  onClick={musicPlayback.toggleMute}
                  aria-label={musicPlayback.muted ? "Activar sonido" : "Silenciar música"}
                  aria-pressed={musicPlayback.muted}
                  data-testid="story-music-mute"
                >
                  <Icon name={musicPlayback.muted ? "volume_off" : "volume_up"} size={18} />
                </button>
              </span>
            ) : (
              <span className={styles.musicNote}>Preview no disponible</span>
            )}
            {musicPlayback.state === "blocked" ? (
              <span className={styles.musicNote}>Toca play para escuchar</span>
            ) : null}
            {musicPlayback.error ? (
              <span className={styles.musicError} role="alert">{musicPlayback.error}</span>
            ) : null}
          </div>
        ) : null}

        {canReply ? (
          <form className={styles.replyDock} onSubmit={submitReply} data-testid="story-reply-form">
            <input
              ref={replyInputRef}
              className={styles.replyInput}
              value={replyText}
              onChange={(event) => {
                setReplyText(event.target.value);
                setReplyState("idle");
                setReplyError("");
              }}
              onFocus={() => setPaused(true)}
              onBlur={() => setPaused(false)}
              placeholder={`Responder a ${current.author.display_name}...`}
              aria-label={`Responder a ${current.author.display_name}`}
              maxLength={500}
              autoComplete="off"
            />
            <button
              type="submit"
              className={styles.replySend}
              disabled={!replyText.trim() || replyState === "sending"}
              aria-label="Enviar respuesta"
              data-testid="story-reply-send"
            >
              <Icon name={replyState === "sending" ? "progress_activity" : replyState === "sent" ? "check" : "send"} size={18} />
            </button>
            {replyState === "sent" ? <span className={styles.replyStatus}>Enviado</span> : null}
            {replyState === "error" ? <span className={styles.replyError} role="alert">{replyError}</span> : null}
          </form>
        ) : null}

        <button
          type="button"
          className={`${styles.reactionDock} ${canReply ? styles.reactionDockRaised : ""} ${reaction ? styles.reactionActive : ""}`.trim()}
          onClick={toggleReaction}
          aria-label={reaction ? "Quitar reacción" : "Reaccionar con corazón"}
          aria-pressed={Boolean(reaction)}
          data-testid="story-reaction"
        >
          <Icon name="favorite" size={19} />
          <span>{reactionCount || "Me gusta"}</span>
        </button>

        {viewersOpen ? (
          <div className={styles.viewersOverlay} role="presentation" onMouseDown={(event) => {
            if (event.target === event.currentTarget) setViewersOpen(false);
          }}>
            <section className={styles.viewersSheet} role="dialog" aria-modal="true" aria-label="Personas que vieron esta historia" data-testid="story-viewers-sheet">
              <header className={styles.viewersHead}>
                <div>
                  <strong>Vistas de la historia</strong>
                  <small>{viewersState === "ready" ? `${viewers.length} ${viewers.length === 1 ? "persona" : "personas"}` : "Cargando..."}</small>
                </div>
                <button type="button" className={styles.viewersClose} onClick={() => setViewersOpen(false)} aria-label="Cerrar vistas">
                  <Icon name="close" size={18} />
                </button>
              </header>
              {viewersState === "loading" ? <p className={styles.viewersNote}>Cargando vistas...</p> : null}
              {viewersState === "error" ? <p className={styles.replyError} role="alert">No se pudieron cargar las vistas.</p> : null}
              {viewersState === "ready" && !viewers.length ? (
                <p className={styles.viewersNote}>Todavía nadie vio esta historia.</p>
              ) : null}
              {viewers.length ? (
                <ul className={styles.viewersList}>
                  {viewers.map((entry) => (
                    <li key={entry.user.id} className={styles.viewerRow}>
                      <GriidAvatar
                        src={avatarFor(entry.user)}
                        alt={`Avatar de ${entry.user.display_name}`}
                        size={38}
                        ring={entry.user.is_verified ? "gold" : "muted"}
                        online={entry.user.is_online}
                        profileId={entry.user.id}
                        frame={entry.user.frame}
                      />
                      <div className={styles.viewerCopy}>
                        <strong>{entry.user.display_name}</strong>
                        <small>
                          {entry.follows_you ? "Te sigue" : "No te sigue"}
                          {entry.viewed_at ? ` · ${relative(entry.viewed_at)}` : ""}
                        </small>
                      </div>
                      {!entry.you_follow ? (
                        <button
                          type="button"
                          className={styles.viewerFollow}
                          onClick={() => {
                            void api.follow(entry.user.id).then(() => {
                              setViewers((currentViewers) => currentViewers.map((item) => (
                                item.user.id === entry.user.id ? { ...item, you_follow: true } : item
                              )));
                            }).catch(() => undefined);
                          }}
                        >
                          Seguir
                        </button>
                      ) : <span className={styles.viewerFollowing}>Siguiendo</span>}
                    </li>
                  ))}
                </ul>
              ) : null}
            </section>
          </div>
        ) : null}

        <button
          type="button"
          className={`${styles.nav} ${styles.previous}`}
          onClick={goPrevious}
          disabled={index === 0}
          aria-label="Historia anterior"
        >
          <Icon name="chevron_left" size={26} />
        </button>
        <button
          type="button"
          className={`${styles.nav} ${styles.next}`}
          onClick={goNext}
          disabled={index === stories.length - 1}
          aria-label="Historia siguiente"
        >
          <Icon name="chevron_right" size={26} />
        </button>
      </div>
    </div>,
    document.body
  );
}
