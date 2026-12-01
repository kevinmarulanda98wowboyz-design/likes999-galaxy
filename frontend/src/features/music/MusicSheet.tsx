import { useEffect, useRef, useState } from "react";
import { api, type MusicTrack } from "../../lib/api";
import { Icon } from "../../components/foundation/Icon";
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

const FILTERS = [
  "gaming",
  "phonk",
  "edm",
  "electronic",
  "hip-hop",
  "trap",
  "epic",
  "cinematic",
  "instrumental",
  "latin",
  "brazilian",
  "colombian",
  "ambient"
];

function seconds(value: number | null): string {
  if (!value && value !== 0) return "—";
  const total = Math.max(0, Math.round(value));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export function MusicSheet({
  onClose,
  onConfirm,
  current
}: {
  onClose: () => void;
  onConfirm: (selection: MusicSelection | null) => void;
  current: MusicSelection | null;
}) {
  const [term, setTerm] = useState("");
  const [genre, setGenre] = useState("");
  const [tracks, setTracks] = useState<MusicTrack[]>([]);
  const [status, setStatus] = useState<"idle" | "loading" | "error" | "empty" | "ready">("idle");
  const [message, setMessage] = useState("");
  const [picked, setPicked] = useState<MusicTrack | null>(null);
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(30);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);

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
        const data = await api.musicSearch(query, genre);
        if (cancelled) return;
        setTracks(data.tracks);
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
  }, [term, genre]);

  const pick = (track: MusicTrack) => {
    setPicked(track);
    setStart(0);
    setEnd(Math.min(track.duration_seconds ?? 30, 30));
  };

  const confirm = () => {
    if (!picked) return;
    onConfirm({
      track_id: picked.id,
      title: picked.title,
      artists: picked.artists.join(", "),
      start_seconds: start,
      end_seconds: end,
      duration_seconds: picked.duration_seconds,
      preview_url: picked.preview_url,
      preview_available: picked.preview_available
    });
  };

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
            <span className={styles.eyebrow}>Epidemic Sound</span>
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

        <div className={styles.filters} role="group" aria-label="Filtros de género">
          <button
            type="button"
            className={`${styles.chip} ${genre === "" ? styles.chipActive : ""}`.trim()}
            onClick={() => setGenre("")}
          >
            Todo
          </button>
          {FILTERS.map((item) => (
            <button
              key={item}
              type="button"
              className={`${styles.chip} ${genre === item ? styles.chipActive : ""}`.trim()}
              onClick={() => setGenre(item)}
            >
              {item}
            </button>
          ))}
        </div>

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
                      {seconds(track.duration_seconds)} · {track.genres.slice(0, 2).join(" · ") || "sin género"}
                      {track.is_preview_only ? " · previsualización" : ""}
                    </small>
                  </span>
                  <Icon name={picked?.id === track.id ? "check_circle" : "chevron_right"} size={20} filled={picked?.id === track.id} />
                </button>
              ))
            : null}
        </div>

        {picked ? (
          <section className={styles.fragment} aria-label="Fragmento seleccionado">
            <div className={styles.fragmentHead}>
              <div>
                <strong>{picked.title}</strong>
                <small>{picked.artists.join(", ")}</small>
              </div>
              <span className={styles.badge}>Licencia verificada al publicar</span>
            </div>

            {picked.preview_available && picked.preview_url ? (
              <audio ref={audioRef} src={picked.preview_url} controls className={styles.audio} />
            ) : (
              <p className={styles.hint}>
                El proveedor no entrega una previsualización de audio con esta credencial. La pista se guarda con su
                identificador y queda marcada como previsualización.
              </p>
            )}

            <div className={styles.rangeRow}>
              <label>
                Inicio
                <input
                  type="range"
                  min={0}
                  max={Math.max(0, (picked.duration_seconds ?? 60) - 1)}
                  value={start}
                  onChange={(event) => {
                    const value = Number(event.target.value);
                    setStart(value);
                    if (end <= value) setEnd(Math.min(value + 15, picked.duration_seconds ?? value + 15));
                  }}
                />
                <small>{seconds(start)}</small>
              </label>
              <label>
                Fin
                <input
                  type="range"
                  min={1}
                  max={picked.duration_seconds ?? 120}
                  value={end}
                  onChange={(event) => setEnd(Math.max(Number(event.target.value), start + 1))}
                />
                <small>{seconds(end)}</small>
              </label>
            </div>

            <div className={styles.actions}>
              <button type="button" className={styles.ghost} onClick={() => { onConfirm(null); setPicked(null); }}>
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
