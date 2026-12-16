import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type TouchEvent as ReactTouchEvent
} from "react";
import { createPortal } from "react-dom";
import { api, avatarFor, relative, type Story } from "../../lib/api";
import { useSession } from "../../lib/session";
import { GriidAvatar } from "../../design-system";
import { Icon } from "../foundation/Icon";
import { VerifiedMark } from "../foundation/VerifiedMark";
import { ProfileTap } from "./ProfileTap";
import styles from "./StoryViewer.module.css";
import { isStoryViewerInteractiveTarget } from "./storyViewerKeys";
import { StoryCanvas } from "../../features/stories/StoryCanvas";
import { StoryLayerView } from "../../features/stories/StoryLayerView";
import { normalizeLayers } from "../../features/stories/storyLayers";
import { useStoryMusic } from "../../features/stories/useStoryMusic";

const STORY_DURATION = 6000;

type StoryViewerProps = {
  stories: Story[];
  initialStoryId?: number;
  onClose: () => void;
  onViewed?: (story: Story) => void;
};

export function StoryViewer({ stories, initialStoryId, onClose, onViewed }: StoryViewerProps) {
  const { user } = useSession();
  const initialIndex = Math.max(0, stories.findIndex((story) => story.id === initialStoryId));
  const [index, setIndex] = useState(initialIndex);
  const [progress, setProgress] = useState(0);
  const [paused, setPaused] = useState(false);
  const [reduceMotion, setReduceMotion] = useState(false);
  const viewedRef = useRef(new Set<number>());
  const closeRef = useRef(onClose);
  const totalRef = useRef(stories.length);
  const touchStart = useRef<{ x: number; y: number } | null>(null);
  const viewerRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  closeRef.current = onClose;
  totalRef.current = stories.length;

  const goPrevious = useCallback(() => {
    setPaused(false);
    setIndex((current) => Math.max(0, current - 1));
    setProgress(0);
  }, []);

  const goNext = useCallback(() => {
    setPaused(false);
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
  const musicPlayback = useStoryMusic({ music, active: !paused, storyId: current?.id });
  const storyDuration = music ? 15_000 : STORY_DURATION;
  const layers = normalizeLayers(current?.layers);
  const [reaction, setReaction] = useState<string | null>(current?.my_reaction ?? null);
  const [reactionCount, setReactionCount] = useState(
    Number(current?.reactions?.heart ?? 0)
  );

  const markViewed = useCallback(() => {
    if (!current || !user || current.viewed || viewedRef.current.has(current.id)) return;
    viewedRef.current.add(current.id);
    void api.viewStory(current.id)
      .then(() => onViewed?.({ ...current, viewed: true }))
      .catch(() => undefined);
  }, [current, onViewed, user]);

  useEffect(() => {
    setIndex((currentIndex) => Math.min(currentIndex, Math.max(0, stories.length - 1)));
  }, [stories.length]);

  useEffect(() => {
    setReaction(current?.my_reaction ?? null);
    setReactionCount(Number(current?.reactions?.heart ?? 0));
  }, [current?.id, current?.my_reaction, current?.reactions?.heart]);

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
    // Un video avanza cuando termina; el temporizador es para fotos y texto.
    if (!current || paused || reduceMotion || current.media_kind === "video") return;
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
  }, [current, goNext, markViewed, paused, reduceMotion, storyDuration]);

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
    if ((event.target as Element | null)?.closest("button, a")) return;
    musicPlayback.unmute();
    setPaused(true);
  };

  const resumeOnRelease = () => setPaused(false);

  const onTouchStart = (event: ReactTouchEvent<HTMLDivElement>) => {
    if ((event.target as Element | null)?.closest("button, a")) return;
    const touch = event.touches[0];
    touchStart.current = touch ? { x: touch.clientX, y: touch.clientY } : null;
  };

  const onTouchEnd = (event: ReactTouchEvent<HTMLDivElement>) => {
    const start = touchStart.current;
    touchStart.current = null;
    const touch = event.changedTouches[0];
    if (!start || !touch) return;
    const dx = touch.clientX - start.x;
    const dy = touch.clientY - start.y;
    if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy)) {
      if (dx < 0) goNext();
      else goPrevious();
    } else if (dy > 80 && Math.abs(dy) > Math.abs(dx)) {
      onClose();
    }
  };

  return createPortal(
    <div
      className={styles.scrim}
      role="dialog"
      aria-modal="true"
      aria-label={`Historia de ${current.author.display_name}`}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={viewerRef}
        className={styles.viewer}
        data-testid="story-viewer"
        onPointerDown={pauseOnPress}
        onPointerUp={resumeOnRelease}
        onPointerLeave={resumeOnRelease}
        onPointerCancel={resumeOnRelease}
        onTouchStart={onTouchStart}
        onTouchEnd={onTouchEnd}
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
                active={!paused}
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

        <button
          type="button"
          className={`${styles.reactionDock} ${reaction ? styles.reactionActive : ""}`.trim()}
          onClick={toggleReaction}
          aria-label={reaction ? "Quitar reacción" : "Reaccionar con corazón"}
          aria-pressed={Boolean(reaction)}
          data-testid="story-reaction"
        >
          <Icon name="favorite" size={19} />
          <span>{reactionCount || "Me gusta"}</span>
        </button>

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
