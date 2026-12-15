import { useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "../../components/foundation/Icon";
import {
  audioFromTrack,
  audioWindowMs,
  formatMs,
  searchStoryTracks,
  STORY_AUDIO_CLIP_MS,
  type StoryAudio,
  type StoryTrack
} from "./storyMusic";
import styles from "./StoryMusicSheet.module.css";

const CATEGORIES = ["phonk", "trap", "gaming", "electronic", "rock", "ambient", "epic"];

export function StoryMusicSheet({
  current,
  onClose,
  onConfirm
}: {
  current: StoryAudio | null;
  onClose: () => void;
  onConfirm: (audio: StoryAudio | null) => void;
}) {
  const [term, setTerm] = useState("");
  const [tracks, setTracks] = useState<StoryTrack[]>([]);
  const [provider, setProvider] = useState<"itunes" | "deezer">("itunes");
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "empty" | "error">("idle");
  const [picked, setPicked] = useState<StoryTrack | null>(null);
  const [startMs, setStartMs] = useState(current?.startMs ?? 0);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);

  const clipWindow = useMemo(() => {
    const start = Math.max(0, Math.min(30_000, startMs));
    return { start, end: Math.min(30_000, start + STORY_AUDIO_CLIP_MS) };
  }, [startMs]);

  useEffect(() => {
    dialogRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [onClose]);

  useEffect(() => {
    const query = term.trim();
    if (query.length < 3) {
      setTracks([]);
      setStatus("idle");
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setStatus("loading");
      setError("");
      const result = await searchStoryTracks(query);
      if (cancelled) return;
      setTracks(result.tracks);
      setProvider(result.provider);
      setStatus(result.tracks.length ? "ready" : "empty");
    }, 350);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [term]);

  const preview = (track: StoryTrack) => {
    setPicked(track);
    setStartMs(0);
    setError("");
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    audio.src = track.previewUrl;
    audio.currentTime = 0;
    void audio.play().then(
      () => setPlaying(true),
      () => setPlaying(false)
    );
  };

  const toggle = () => {
    const audio = audioRef.current;
    if (!audio || !picked) return;
    if (!audio.paused) {
      audio.pause();
      return;
    }
    audio.currentTime = clipWindow.start / 1000;
    void audio.play().then(
      () => setPlaying(true),
      (reason: unknown) => {
        setPlaying(false);
        setError(
          reason instanceof DOMException && reason.name === "NotAllowedError"
            ? "Toca el botón de reproducir otra vez."
            : "No se pudo reproducir este preview."
        );
      }
    );
  };

  const confirm = () => {
    if (!picked) {
      onConfirm(null);
      return;
    }
    onConfirm(audioFromTrack(picked, startMs));
  };

  return (
    <div className={styles.backdrop} role="presentation" onClick={onClose}>
      <div
        ref={dialogRef}
        className={styles.sheet}
        role="dialog"
        aria-modal="true"
        aria-label="Música para la historia"
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
        data-testid="story-music-sheet"
      >
        <header className={styles.head}>
          <div>
            <span className={styles.eyebrow}>{provider === "itunes" ? "Apple Music · preview" : "Deezer · preview"}</span>
            <h2>Música</h2>
          </div>
          <button type="button" className={styles.iconButton} onClick={onClose} aria-label="Cerrar música">
            <Icon name="close" size={20} />
          </button>
        </header>

        <label className={styles.search}>
          <Icon name="search" size={18} />
          <input
            value={term}
            onChange={(event) => setTerm(event.target.value)}
            placeholder="Busca una canción o artista"
            autoComplete="off"
            data-testid="story-music-search"
          />
        </label>

        <div className={styles.categories}>
          {CATEGORIES.map((category) => (
            <button key={category} type="button" className={styles.chip} onClick={() => setTerm(category)}>
              {category}
            </button>
          ))}
        </div>

        {status === "loading" ? <p className={styles.note}>Buscando previews reales…</p> : null}
        {status === "empty" ? <p className={styles.note}>Sin resultados. Prueba otra búsqueda o publica sin música.</p> : null}
        {error ? <p className={styles.error} role="alert">{error}</p> : null}

        <div className={styles.results} data-testid="story-music-results">
          {tracks.map((track) => (
            <div
              key={`${track.provider}-${track.id}`}
              className={`${styles.track} ${picked?.id === track.id ? styles.trackActive : ""}`.trim()}
            >
              <span className={styles.artwork}>
                {track.artwork ? <img src={track.artwork} alt="" loading="lazy" /> : <Icon name="music_note" size={20} />}
              </span>
              <button type="button" className={styles.trackCopy} onClick={() => preview(track)}>
                <strong>{track.title}</strong>
                <small>{track.artist}</small>
              </button>
              <button type="button" className={styles.trackPlay} onClick={() => preview(track)} aria-label={`Escuchar ${track.title}`}>
                <Icon name="play_arrow" size={20} />
              </button>
              <button
                type="button"
                className={styles.trackPick}
                onClick={() => {
                  setPicked(track);
                  setStartMs(0);
                }}
                aria-label={`Elegir ${track.title}`}
              >
                <Icon name="check" size={18} />
              </button>
            </div>
          ))}
        </div>

        {picked ? (
          <section className={styles.fragment} data-testid="story-music-fragment">
            <div className={styles.fragmentTop}>
              <span className={styles.artworkLarge}>
                {picked.artwork ? <img src={picked.artwork} alt="" /> : <Icon name="music_note" size={24} />}
              </span>
              <div className={styles.fragmentCopy}>
                <strong>{picked.title}</strong>
                <small>{picked.artist}</small>
                <span>{formatMs(clipWindow.start)}–{formatMs(clipWindow.end)} · 15 s</span>
              </div>
              <button type="button" className={styles.playButton} onClick={toggle} aria-label={playing ? "Pausar" : "Reproducir"}>
                <Icon name={playing ? "pause" : "play_arrow"} size={24} />
              </button>
            </div>
            <label className={styles.range}>
              <span>Inicio del fragmento</span>
              <input
                type="range"
                min={0}
                max={Math.max(0, 30_000 - STORY_AUDIO_CLIP_MS)}
                step={500}
                value={startMs}
                onChange={(event) => setStartMs(Number(event.target.value))}
              />
              <b>{formatMs(startMs)}</b>
            </label>
            {picked.store ? (
              <a className={styles.store} href={picked.store} target="_blank" rel="noreferrer">
                Escuchar en {picked.provider === "itunes" ? "Apple Music" : "Deezer"} <Icon name="open_in_new" size={14} />
              </a>
            ) : null}
          </section>
        ) : null}

        <footer className={styles.footer}>
          <button type="button" className={styles.soft} onClick={() => onConfirm(null)}>
            Sin música
          </button>
          <button type="button" className={styles.confirm} onClick={confirm} data-testid="story-music-confirm">
            {picked ? "Usar fragmento" : "Cerrar"}
          </button>
        </footer>

        <audio
          ref={audioRef}
          preload="auto"
          playsInline
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onEnded={() => setPlaying(false)}
          onError={() => {
            setPlaying(false);
            setError("El preview de esta pista ya no está disponible.");
          }}
          onTimeUpdate={(event) => {
            const audio = event.currentTarget;
            if (audio.currentTime >= clipWindow.end / 1000 || audio.currentTime < clipWindow.start / 1000) {
              audio.currentTime = clipWindow.start / 1000;
            }
          }}
        />
      </div>
    </div>
  );
}
