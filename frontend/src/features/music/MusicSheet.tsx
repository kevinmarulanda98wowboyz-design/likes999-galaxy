import { useEffect, useRef, useState } from "react";
import { api, type MusicFilters, type MusicTrack } from "../../lib/api";
import { Icon } from "../../components/foundation/Icon";
import {
  clampSegment,
  formatSeconds,
  STORY_DEFAULT_FRAGMENT_SECONDS,
  STORY_MAX_FRAGMENT_SECONDS
} from "../stories/storyMath";
import { creditText, licenseBadge, playbackHint, providerLabel } from "./musicPolicy";
import styles from "./MusicSheet.module.css";

export type MusicSelection = {
  track_id: string;
  title: string;
  artists: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number | null;
  preview_url: string;
  preview_available: boolean;
};

//: Categorias de GRIID sobre los ids reales de Uncommon Ear. Son sugerencias de
//: busqueda: el catalogo disponible lo decide el proveedor, no esta lista.
const CATEGORIES = [
  { id: "gaming", label: "Gaming", q: "gaming" },
  { id: "phonk", label: "Phonk", q: "phonk" },
  { id: "dark-phonk", label: "Dark Phonk", q: "dark phonk" },
  { id: "trap", label: "Trap", q: "trap" },
  { id: "hip-hop", label: "Hip-Hop", q: "hip-hop", genre: "hip-hop" },
  { id: "electronic", label: "Electronic", q: "electronic", genre: "electronic" },
  { id: "synthwave", label: "Synthwave", q: "synthwave", genre: "synthwave" },
  { id: "epic", label: "Epic", q: "epic", mood: "epic" },
  { id: "intense", label: "Intense", q: "intense", mood: "intense" },
  { id: "chiptune", label: "Chiptune", q: "chiptune", genre: "chiptune" },
  { id: "rock", label: "Rock / Metal", q: "rock", genre: "rock" },
  { id: "ambient", label: "Ambient", q: "ambient", genre: "ambient" },
  { id: "stories", label: "Para Stories", q: "story", mood: "calm" },
  { id: "recuerdos", label: "Fotos y recuerdos", q: "memories", mood: "warm" }
];

export function MusicSheet({
  onClose,
  onConfirm,
  current,
  maxSeconds = STORY_MAX_FRAGMENT_SECONDS
}: {
  onClose: () => void;
  onConfirm: (selection: MusicSelection | null) => void;
  current: MusicSelection | null;
  /** Tope del formato que se esta editando (historia: 30 s). */
  maxSeconds?: number;
}) {
  const [term, setTerm] = useState("");
  const [genre, setGenre] = useState("");
  const [mood, setMood] = useState("");
  const [category, setCategory] = useState("");
  const [filters, setFilters] = useState<MusicFilters | null>(null);
  const [provider, setProvider] = useState("");
  const [cursor, setCursor] = useState("");
  const [filteredOut, setFilteredOut] = useState(0);
  const [tracks, setTracks] = useState<MusicTrack[]>([]);
  const [status, setStatus] = useState<"idle" | "loading" | "error" | "empty" | "ready">("idle");
  const [message, setMessage] = useState("");
  const [picked, setPicked] = useState<MusicTrack | null>(null);
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(Math.min(STORY_DEFAULT_FRAGMENT_SECONDS, maxSeconds));
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [playbackError, setPlaybackError] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const timelineRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<{ mode: "move" | "start" | "end"; originX: number; from: number; to: number } | null>(null);

  const duration = picked?.duration_seconds ?? null;
  const total = duration && duration > 0 ? duration : Math.max(maxSeconds, end);

  useEffect(() => {
    let cancelled = false;
    void api
      .musicStatus()
      .then((status) => {
        if (!cancelled) setProvider(status.provider);
      })
      .catch(() => undefined);
    void api
      .musicFilters()
      .then((data) => {
        if (!cancelled) setFilters(data);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    dialogRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  useEffect(() => {
    let cancelled = false;
    const query = term.trim();
    if (!query) {
      setTracks([]);
      setStatus("idle");
      return;
    }
    const timer = window.setTimeout(async () => {
      setStatus("loading");
      try {
        const data = await api.musicSearch(query, genre, 20, { mood });
        if (cancelled) return;
        setTracks(data.tracks);
        setCursor(data.cursor);
        setFilteredOut(data.filtered_out);
        setProvider(data.provider);
        setStatus(data.tracks.length ? "ready" : "empty");
        setMessage("");
      } catch (reason) {
        if (cancelled) return;
        setTracks([]);
        setStatus("error");
        setMessage(reason instanceof Error ? reason.message : "No se pudo consultar la biblioteca.");
      }
    }, 320);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [term, genre, mood]);

  // El fragmento se corta al tope del formato; el servidor lo vuelve a cortar.
  useEffect(() => {
    const next = clampSegment(duration, start, end, maxSeconds);
    if (next.start !== start) setStart(next.start);
    if (next.end !== end) setEnd(next.end);
  }, [duration, end, maxSeconds, start]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || audio.paused) return;
    audio.currentTime = start;
  }, [start]);

  const stopAtEnd = () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.currentTime >= end) {
      audio.pause();
      setPlaying(false);
    }
  };

  const pick = (track: MusicTrack) => {
    audioRef.current?.pause();
    setPicked(track);
    setPlaying(false);
    setCurrentTime(0);
    setPlaybackError("");
    setStart(0);
    setEnd(Math.min(track.duration_seconds ?? STORY_DEFAULT_FRAGMENT_SECONDS, maxSeconds));
  };

  const togglePreview = () => {
    const audio = audioRef.current;
    if (!audio) {
      setPlaybackError("La pista aún no está lista para reproducirse.");
      return;
    }
    if (!audio.paused) {
      audio.pause();
      return;
    }
    setPlaybackError("");
    try {
      if (audio.readyState === 0) audio.load();
      audio.currentTime = start;
      const attempt = audio.play();
      if (attempt) {
        void attempt.catch((reason: unknown) => {
          setPlaying(false);
          setPlaybackError(audioErrorMessage(reason));
        });
      }
    } catch (reason) {
      setPlaybackError(audioErrorMessage(reason));
    }
  };

  const confirm = () => {
    if (!picked) return;
    const window = clampSegment(duration, start, end, maxSeconds);
    onConfirm({
      track_id: picked.id,
      title: picked.title,
      artists: picked.artists.join(", "),
      start_seconds: window.start,
      end_seconds: window.end,
      duration_seconds: picked.duration_seconds,
      preview_url: picked.preview_url,
      preview_available: picked.preview_available
    });
  };

  const beginDrag = (mode: "move" | "start" | "end") => (event: React.PointerEvent<HTMLElement>) => {
    event.preventDefault();
    dragRef.current = { mode, originX: event.clientX, from: start, to: end };
    const onMove = (move: PointerEvent) => {
      const drag = dragRef.current;
      if (!drag) return;
      const width = timelineRef.current?.clientWidth || 1;
      const delta = ((move.clientX - drag.originX) / width) * total;
      if (drag.mode === "move") {
        const length = drag.to - drag.from;
        const nextStart = Math.min(Math.max(0, drag.from + delta), Math.max(0, total - length));
        setStart(round(nextStart));
        setEnd(round(nextStart + length));
      } else if (drag.mode === "start") {
        const next = clampSegment(duration, Math.min(drag.from + delta, drag.to - 1), drag.to, maxSeconds);
        setStart(next.start);
        setEnd(next.end);
      } else {
        const next = clampSegment(duration, drag.from, Math.max(drag.to + delta, drag.from + 1), maxSeconds);
        setStart(next.start);
        setEnd(next.end);
      }
    };
    const onUp = () => {
      dragRef.current = null;
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  const nudge = (mode: "start" | "end", direction: number) => {
    const step = direction * 0.5;
    const next =
      mode === "start"
        ? clampSegment(duration, start + step, end, maxSeconds)
        : clampSegment(duration, start, end + step, maxSeconds);
    setStart(next.start);
    setEnd(next.end);
  };

  const leftPct = (start / Math.max(0.001, total)) * 100;
  const widthPct = Math.max(1, ((end - start) / Math.max(0.001, total)) * 100);

  return (
    <div className={styles.backdrop} role="presentation" onClick={onClose}>
      <div
        ref={dialogRef}
        className={styles.sheet}
        role="dialog"
        aria-modal="true"
        aria-label="Biblioteca musical"
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
        data-testid="music-sheet"
      >
        <header className={styles.head}>
          <div>
            <span className={styles.eyebrow}>{providerLabel(provider)}</span>
            <h2>Agregar música</h2>
          </div>
          <button type="button" className={styles.iconButton} onClick={onClose} aria-label="Cerrar biblioteca">
            <Icon name="close" size={20} />
          </button>
        </header>

        <label className={styles.search}>
          <Icon name="search" size={18} />
          <input
            value={term}
            onChange={(event) => setTerm(event.target.value)}
            placeholder="Busca por tema, artista o ambiente"
            aria-label="Buscar música"
            autoFocus
          />
        </label>

        <div className={styles.filters} role="group" aria-label="Categorías musicales">
          <button
            type="button"
            className={`${styles.chip} ${!category ? styles.chipActive : ""}`.trim()}
            onClick={() => {
              setCategory("");
              setGenre("");
              setMood("");
              setTerm("");
            }}
          >
            Todo
          </button>
          {CATEGORIES.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`${styles.chip} ${category === item.id ? styles.chipActive : ""}`.trim()}
              onClick={() => {
                setCategory(item.id);
                setGenre(item.genre || "");
                setMood(item.mood || "");
                setTerm(item.q);
              }}
            >
              {item.label}
            </button>
          ))}
        </div>

        {filters && filters.source === "provider" && filters.genre.length ? (
          <div className={styles.filters} role="group" aria-label="Géneros del catálogo">
            {filters.genre.slice(0, 10).map((item) => (
              <button
                key={item.id}
                type="button"
                className={`${styles.chip} ${genre === item.id ? styles.chipActive : ""}`.trim()}
                onClick={() => {
                  setCategory("");
                  setMood("");
                  setGenre(genre === item.id ? "" : item.id);
                  setTerm(item.label);
                }}
              >
                {item.label}
                {item.track_count !== null ? ` · ${item.track_count}` : ""}
              </button>
            ))}
          </div>
        ) : null}

        <div className={styles.results} aria-live="polite">
          {status === "idle" ? <p className={styles.hint}>Escribe un término para consultar el catálogo licenciado.</p> : null}
          {status === "loading" ? <p className={styles.hint}>Consultando el catálogo…</p> : null}
          {status === "empty" ? <p className={styles.hint}>Sin resultados para esa búsqueda.</p> : null}
          {status === "error" ? <p className={styles.error}>{message}</p> : null}
          {status === "ready"
            ? tracks.map((track) => (
                <button
                  key={track.id}
                  type="button"
                  className={`${styles.track} ${picked?.id === track.id ? styles.trackActive : ""}`.trim()}
                  onClick={() => pick(track)}
                >
                  <span className={styles.cover}>
                    {track.image_url ? <img src={track.image_url} alt="" loading="lazy" /> : <Icon name="music_note" size={18} />}
                  </span>
                  <span className={styles.trackCopy}>
                    <strong>{track.title}</strong>
                    <small>{track.artists.join(", ") || "Artista no indicado"}</small>
                    <small className={styles.trackMeta}>
                      {formatSeconds(track.duration_seconds)} · {track.genres.slice(0, 2).join(" · ") || "sin género"}
                    </small>
                    <small className={`${styles.trackMeta} ${styles.license}`}>{licenseBadge(track).label}</small>
                  </span>
                  <Icon name={picked?.id === track.id ? "check_circle" : "chevron_right"} size={20} filled={picked?.id === track.id} />
                </button>
              ))
            : null}
          {status === "ready" && filteredOut > 0 ? (
            <p className={styles.hint} data-testid="music-filtered">
              {filteredOut} pista{filteredOut === 1 ? "" : "s"} oculta{filteredOut === 1 ? "" : "s"} por licencia.
            </p>
          ) : null}
          {status === "ready" && cursor ? (
            <button
              type="button"
              className={styles.ghost}
              data-testid="music-more"
              onClick={async () => {
                try {
                  const data = await api.musicSearch(term.trim(), genre, 20, { mood, cursor });
                  setTracks((current) => [...current, ...data.tracks]);
                  setCursor(data.cursor);
                  setFilteredOut((current) => current + data.filtered_out);
                } catch (reason) {
                  setMessage(reason instanceof Error ? reason.message : "No se pudo cargar más.");
                }
              }}
            >
              Cargar más resultados
            </button>
          ) : null}
        </div>

        {picked ? (
          <section className={styles.fragment} aria-label="Fragmento seleccionado">
            <div className={styles.fragmentHead}>
              <div>
                <strong>{picked.title}</strong>
                <small>{picked.artists.join(", ")}</small>
                <small className={styles.license}>{licenseBadge(picked).label}</small>
              </div>
              <span className={styles.badge}>Se verifica al publicar</span>
            </div>
            {creditText(picked) ? (
              <p className={styles.credit} data-testid="music-credit">
                Crédito obligatorio: {creditText(picked)}
              </p>
            ) : null}

            {picked.preview_available && picked.preview_url ? (
              <div className={styles.previewRow}>
                <button
                  type="button"
                  className={styles.ghost}
                  onClick={togglePreview}
                  data-testid="music-preview-toggle"
                >
                  <Icon name={playing ? "pause" : "play_arrow"} size={18} />
                  {playing ? "Pausar" : "Escuchar fragmento"}
                </button>
                <small className={styles.previewHint} data-testid="music-progress">
                  {formatSeconds(currentTime)} / {formatSeconds(end)} · {playbackHint(picked)}
                </small>
                <audio
                  key={picked.id}
                  ref={audioRef}
                  src={picked.preview_url}
                  preload="auto"
                  playsInline
                  onPlay={() => setPlaying(true)}
                  onPause={() => setPlaying(false)}
                  onEnded={() => setPlaying(false)}
                  onError={() => {
                    setPlaying(false);
                    setPlaybackError("El navegador no pudo cargar el audio de esta pista.");
                  }}
                  onTimeUpdate={(event) => {
                    const audio = event.currentTarget;
                    setCurrentTime(audio.currentTime);
                    stopAtEnd();
                  }}
                  hidden
                />
              </div>
            ) : (
              <p className={styles.hint}>
                El proveedor no entrega una previsualización de audio con esta credencial. El fragmento se guarda con
                sus tiempos y se marca como previsualización.
              </p>
            )}

            {playbackError ? (
              <p className={styles.error} role="alert" data-testid="music-playback-error">
                {playbackError}
              </p>
            ) : null}

            <div
              ref={timelineRef}
              className={styles.timeline}
              role="group"
              aria-label="Fragmento de la canción"
              data-testid="music-timeline"
            >
              <span className={styles.timelineTrack} aria-hidden="true" />
              <span
                className={styles.timelineWindow}
                style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                onPointerDown={beginDrag("move")}
                title="Arrastra para mover el fragmento"
              />
              <button
                type="button"
                className={styles.timelineHandle}
                style={{ left: `${leftPct}%` }}
                onPointerDown={beginDrag("start")}
                onKeyDown={(event) => {
                  if (event.key === "ArrowLeft") nudge("start", -1);
                  if (event.key === "ArrowRight") nudge("start", 1);
                }}
                aria-label="Inicio del fragmento"
                aria-valuemin={0}
                aria-valuemax={total}
                aria-valuenow={start}
              />
              <button
                type="button"
                className={styles.timelineHandle}
                style={{ left: `${leftPct + widthPct}%` }}
                onPointerDown={beginDrag("end")}
                onKeyDown={(event) => {
                  if (event.key === "ArrowLeft") nudge("end", -1);
                  if (event.key === "ArrowRight") nudge("end", 1);
                }}
                aria-label="Fin del fragmento"
                aria-valuemin={0}
                aria-valuemax={total}
                aria-valuenow={end}
              />
            </div>

            <div className={styles.rangeLabels} aria-live="polite">
              <span>Inicio {formatSeconds(start)}</span>
              <span>Duración {formatSeconds(end - start)} / {formatSeconds(maxSeconds)}</span>
              <span>Fin {formatSeconds(end)}</span>
            </div>

            <div className={styles.actions}>
              <button type="button" className={styles.ghost} onClick={() => { onConfirm(null); setPicked(null); setPlaying(false); }}>
                Quitar música
              </button>
              <button type="button" className={styles.primary} onClick={confirm}>
                Usar este fragmento
              </button>
            </div>
          </section>
        ) : current ? (
          <p className={styles.hint}>
            Ahora suena: <strong>{current.title}</strong> · {current.artists}
          </p>
        ) : null}
      </div>
    </div>
  );
}

function round(value: number): number {
  return Math.round(value * 10) / 10;
}

function audioErrorMessage(reason: unknown): string {
  if (reason instanceof DOMException && reason.name === "NotAllowedError") {
    return "Chrome bloqueó el audio. Toca el botón de reproducir otra vez.";
  }
  if (reason instanceof DOMException && reason.name === "NotSupportedError") {
    return "El navegador no puede reproducir este formato de audio.";
  }
  return "No se pudo reproducir la pista. Revisa la conexión e inténtalo de nuevo.";
}
