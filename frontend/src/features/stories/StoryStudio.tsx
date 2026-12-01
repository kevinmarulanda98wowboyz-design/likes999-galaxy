import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../../lib/api";
import { useSession } from "../../lib/session";
import { Icon } from "../../components/foundation/Icon";
import { MusicSheet } from "../music/MusicSheet";
import { StoryCanvas } from "./StoryCanvas";
import {
  canPublishStory,
  queueProgress,
  type StoryMusicSelection
} from "./storyMath";
import {
  clearDeviceSelection,
  clearItems as clearPickedItems,
  getItems,
  setItems as setPickedItems,
  subscribe
} from "./pickerStore";
import styles from "./StoryStudio.module.css";

/** Primer fotograma del video como fondo: se decodifica una vez, en pequeño. */
async function posterFromVideo(url: string): Promise<string> {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    video.src = url;
    video.muted = true;
    video.playsInline = true;
    video.preload = "auto";
    const finish = (value: string) => resolve(value);
    const fail = () => finish("");
    video.onerror = fail;
    video.onloadeddata = () => {
      try {
        const width = 96;
        const height = Math.max(1, Math.round((video.videoHeight / Math.max(1, video.videoWidth)) * width));
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const context = canvas.getContext("2d");
        if (!context) return fail();
        context.drawImage(video, 0, 0, width, height);
        finish(canvas.toDataURL("image/jpeg", 0.6));
      } catch {
        fail();
      }
    };
  });
}

function formatClock(seconds: number): string {
  const safe = Math.max(0, Math.round(seconds));
  return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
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

export function StoryStudio() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useSession();

  const items = useSyncExternalStore(subscribe, getItems, getItems);
  const [activeIndex, setActiveIndex] = useState(0);
  const [publishedCount, setPublishedCount] = useState(0);
  const [poster, setPoster] = useState("");
  const [body, setBody] = useState("");
  const [textOpen, setTextOpen] = useState(false);
  const [musicOpen, setMusicOpen] = useState(false);
  const [music, setMusic] = useState<StoryMusicSelection | null>(null);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState("");
  //: M123: el video propio exige declaracion de derechos; la musica es opcional.
  const [rights, setRights] = useState(false);
  const [audioPlaying, setAudioPlaying] = useState(false);
  const [musicError, setMusicError] = useState("");
  const [moreOpen, setMoreOpen] = useState(false);
  const [toast, setToast] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const toastTimer = useRef<number | undefined>(undefined);

  const picked = items[activeIndex] ?? null;

  const musicStatus = useQuery({
    queryKey: ["music", "status"],
    queryFn: () => api.musicStatus(),
    staleTime: 60_000,
    retry: 1
  });
  const musicConfigured = Boolean(musicStatus.data?.configured);

  useEffect(() => {
    if (!user) navigate("/entrar?next=/crear/historia", { replace: true });
  }, [navigate, user]);

  // El selector es su propia pantalla: sin piezas, se vuelve a él.
  useEffect(() => {
    if (user && items.length === 0) navigate("/crear/historia", { replace: true });
  }, [items.length, navigate, user]);

  useEffect(() => {
    if (!picked || picked.kind !== "video") {
      setPoster("");
      return;
    }
    let cancelled = false;
    void posterFromVideo(picked.url).then((value) => {
      if (!cancelled) setPoster(value);
    });
    return () => {
      cancelled = true;
    };
  }, [picked]);

  const reset = () => {
    clearPickedItems();
    clearDeviceSelection();
    setActiveIndex(0);
    setPublishedCount(0);
    setBody("");
    setMusic(null);
    setError("");
    setRights(false);
    navigate("/crear/historia");
  };

  const close = () => navigate("/historias");

  const publish = useCallback(async () => {
    if (!items.length) return;
    setPublishing(true);
    setError("");
    setPublishedCount(0);
    let done = 0;
    try {
      for (const item of items) {
        const uploaded = await api.uploadStoryMedia(item.file);
        await api.createStory({
          body: body.trim(),
          media_url: uploaded.media_key,
          media_kind: item.kind === "video" ? "video" : "image",
          rights_declared: item.kind === "video" ? rights : false,
          music: music
            ? {
                track_id: music.track_id,
                title: music.title,
                artists: music.artists,
                start_seconds: music.start_seconds,
                end_seconds: music.end_seconds
              }
            : null
        });
        done += 1;
        setPublishedCount(done);
      }
      await queryClient.invalidateQueries({ queryKey: ["stories"] });
      await queryClient.invalidateQueries({ queryKey: ["home"] });
      setAudioPlaying(false);
      clearPickedItems();
      clearDeviceSelection();
      notify(items.length > 1 ? `Publicadas ${items.length} historias` : "Historia publicada");
      await new Promise((resolve) => window.setTimeout(resolve, 650));
      navigate("/historias", { replace: true });
    } catch (reason) {
      const detail =
        reason instanceof ApiError
          ? reason.message
          : reason instanceof Error
            ? reason.message
            : "No se pudo publicar la historia.";
      // Lo ya publicado se queda publicado: reintentar solo las piezas que faltan.
      const remaining = items.slice(done);
      if (done) {
        setPickedItems(remaining);
        setActiveIndex(0);
        setPublishedCount(0);
      }
      setError(`${detail} Publicadas ${queueProgress(done, items.length)}.`);
    } finally {
      setPublishing(false);
    }
  }, [body, items, music, navigate, queryClient, rights]);

  const hasVideo = items.some((item) => item.kind === "video");
  const publishable = useMemo(
    () =>
      canPublishStory({
        mediaKey: items.length ? "picked" : "",
        uploading: false,
        publishing,
        musicConfigured,
        music
      }) && (!hasVideo || rights),
    [hasVideo, items.length, music, musicConfigured, publishing, rights]
  );

  function notify(message: string) {
    setToast(message);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(""), 2400);
  }

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    setAudioPlaying(false);
    setMusicError("");
  }, [music?.track_id]);

  function toggleMusicPreview() {
    const audio = audioRef.current;
    if (!audio || !music) {
      setMusicError("Esta pista no trae una previsualización reproducible.");
      return;
    }
    if (!audio.paused) {
      audio.pause();
      return;
    }
    setMusicError("");
    try {
      if (audio.readyState === 0) audio.load();
      audio.currentTime = music.start_seconds;
      const attempt = audio.play();
      if (attempt) {
        void attempt.catch((reason: unknown) => {
          setAudioPlaying(false);
          setMusicError(audioErrorMessage(reason));
        });
      }
    } catch (reason) {
      setMusicError(audioErrorMessage(reason));
    }
  }

  useEffect(() => () => window.clearTimeout(toastTimer.current), []);

  if (!user) return null;

  return (
    <div className={styles.page} data-testid="story-studio">
      {!picked ? null : (
        <section className={styles.editor} aria-label="Editor de historia">
          <header className={styles.topBar}>
            <button type="button" className={styles.iconBtn} onClick={reset} aria-label="Volver a la galería">
              <Icon name="arrow_back" size={22} />
            </button>
            <div className={styles.titleBlock}>
              <span className={styles.eyebrow}>GRIID Stories</span>
              <strong>Nueva historia</strong>
            </div>
            <button
              type="button"
              className={styles.iconBtn}
              onClick={() => setMoreOpen(true)}
              aria-label="Opciones de la historia"
              data-testid="story-more"
            >
              <Icon name="more_horiz" size={22} />
            </button>
          </header>

          {items.length > 1 ? (
            <div className={styles.strip} role="tablist" aria-label="Piezas de la historia" data-testid="story-queue">
              {items.map((item, index) => (
                <button
                  key={item.url}
                  type="button"
                  role="tab"
                  aria-selected={index === activeIndex}
                  aria-label={`Pieza ${index + 1} de ${items.length}`}
                  className={`${styles.stripItem} ${index === activeIndex ? styles.stripItemActive : ""}`.trim()}
                  onClick={() => setActiveIndex(index)}
                >
                  {item.kind === "video" ? <Icon name="videocam" size={14} /> : <Icon name="photo" size={14} />}
                  {index + 1}
                </button>
              ))}
            </div>
          ) : null}

          <div className={styles.stageWrap}>
            <div className={styles.stage} data-testid="story-stage">
              <StoryCanvas
                kind={picked.kind}
                src={picked.url}
                poster={poster}
                body={body}
                muted={Boolean(music?.preview_url)}
              />
            </div>
          </div>

          {music ? (
            <div className={styles.musicBar} data-testid="story-music-bar">
              <button
                type="button"
                className={styles.musicMain}
                onClick={() => setMusicOpen(true)}
                aria-label="Cambiar la música de la historia"
              >
                <span className={`${styles.vinyl} ${audioPlaying ? styles.vinylSpin : ""}`.trim()} aria-hidden="true">
                  <Icon name="music_note" size={16} />
                </span>
                <span className={styles.musicCopy}>
                  <strong>{music.title || "Pista sin título"}</strong>
                  <small>
                    {music.artists || "Artista no informado"}
                    {music.preview_available ? " · preview" : ""}
                  </small>
                </span>
                <span className={styles.musicTime}>
                  {formatClock(music.start_seconds)}–{formatClock(music.end_seconds)}
                </span>
              </button>
              <button
                type="button"
                className={styles.musicPlay}
                onClick={toggleMusicPreview}
                disabled={!music.preview_url}
                aria-label={audioPlaying ? "Pausar la música" : "Escuchar la música"}
                data-testid="story-music-toggle"
              >
                <Icon name={audioPlaying ? "pause" : "play_arrow"} size={22} />
              </button>
              {music.preview_url ? (
                <audio
                  key={music.track_id}
                  ref={audioRef}
                  className={styles.hiddenAudio}
                  src={music.preview_url}
                  preload="auto"
                  playsInline
                  onPlay={() => setAudioPlaying(true)}
                  onPause={() => setAudioPlaying(false)}
                  onEnded={() => setAudioPlaying(false)}
                  onError={() => {
                    setAudioPlaying(false);
                    setMusicError("No se pudo reproducir el audio de esta pista.");
                  }}
                  onTimeUpdate={(event) => {
                    if (event.currentTarget.currentTime >= music.end_seconds) event.currentTarget.pause();
                  }}
                />
              ) : null}
            </div>
          ) : null}

          {musicError ? (
            <p className={styles.error} role="alert">
              {musicError}
            </p>
          ) : null}

          {textOpen ? (
            <label className={styles.textField}>
              <span>Texto de la historia</span>
              <input
                value={body}
                maxLength={280}
                onChange={(event) => setBody(event.target.value)}
                placeholder="Escribe algo breve"
                data-testid="story-text-input"
              />
              <small>{body.length}/280</small>
            </label>
          ) : null}

          {picked.kind === "video" ? (
            <label className={styles.rightsRow} data-testid="story-rights-declaration">
              <input type="checkbox" checked={rights} onChange={(event) => setRights(event.target.checked)} />
              <span>
                Declaro que tengo autorización para usar este video y su audio o música. La biblioteca de GRIID es
                opcional y no se sustituye tu audio original.
              </span>
            </label>
          ) : null}

          {error ? (
            <p className={styles.error} role="alert">
              {error}
            </p>
          ) : null}

          <nav className={styles.toolRow} aria-label="Herramientas de la historia">
            <button
              type="button"
              className={`${styles.tool} ${music ? styles.toolActive : ""}`.trim()}
              onClick={() => setMusicOpen(true)}
              data-testid="story-tool-music"
            >
              <span className={styles.toolCircle}>
                <Icon name="music_note" size={22} />
              </span>
              <span className={styles.toolLabel}>Música</span>
            </button>
            <button
              type="button"
              className={`${styles.tool} ${textOpen ? styles.toolActive : ""}`.trim()}
              onClick={() => setTextOpen((value) => !value)}
              data-testid="story-tool-text"
            >
              <span className={styles.toolCircle}>
                <Icon name="text_fields" size={22} />
              </span>
              <span className={styles.toolLabel}>Texto</span>
            </button>
            <button
              type="button"
              className={styles.tool}
              onClick={() => navigate("/crear/historia")}
              data-testid="story-tool-change"
            >
              <span className={styles.toolCircle}>
                <Icon name="photo_library" size={22} />
              </span>
              <span className={styles.toolLabel}>Cambiar</span>
            </button>
            <button type="button" className={styles.tool} disabled title="Los stickers llegarán con el lienzo de capas.">
              <span className={styles.toolCircle}>
                <Icon name="sentiment_satisfied" size={22} />
              </span>
              <span className={styles.toolLabel}>Stickers</span>
              <span className={styles.toolBadge}>Pronto</span>
            </button>
            <button
              type="button"
              className={styles.tool}
              disabled
              title="Los filtros se aplicarán cuando el servidor procese la imagen."
            >
              <span className={styles.toolCircle}>
                <Icon name="auto_awesome" size={22} />
              </span>
              <span className={styles.toolLabel}>Efectos</span>
              <span className={styles.toolBadge}>Pronto</span>
            </button>
            <button
              type="button"
              className={styles.tool}
              disabled
              title="Mencionar exige búsqueda de usuarios en el servidor."
            >
              <span className={styles.toolCircle}>
                <Icon name="alternate_email" size={22} />
              </span>
              <span className={styles.toolLabel}>Mencionar</span>
              <span className={styles.toolBadge}>Pronto</span>
            </button>
          </nav>

          <div className={styles.bottomBar}>
            <button
              type="button"
              className={styles.softPill}
              onClick={() => notify("Tus historias son públicas para la comunidad.")}
            >
              <Icon name="public" size={18} />
              Público
              <Icon name="expand_more" size={16} />
            </button>
            <button
              type="button"
              className={styles.softPill}
              onClick={() => notify("Publicar en el feed del clan aún no está disponible.")}
            >
              <Icon name="open_in_new" size={18} />
              Clan
            </button>
            <button
              type="button"
              className={styles.publish}
              onClick={() => void publish()}
              disabled={!publishable}
              data-testid="story-publish"
            >
              {publishing ? (
                <>
                  <Icon name="sync" size={20} />
                  Publicando {queueProgress(publishedCount + 1, items.length)}…
                </>
              ) : (
                <>
                  <Icon name="send" size={20} />
                  Compartir
                </>
              )}
            </button>
          </div>

          {music && !musicConfigured ? (
            <p className={styles.note}>La biblioteca musical no está configurada: quita la música para publicar.</p>
          ) : null}

          {moreOpen ? (
            <div className={styles.sheetBackdrop} role="presentation" onClick={() => setMoreOpen(false)}>
              <div
                className={styles.sheetCard}
                role="dialog"
                aria-label="Más opciones"
                onClick={(event) => event.stopPropagation()}
              >
                <span className={styles.sheetTitle}>Más opciones</span>
                {music ? (
                  <button
                    type="button"
                    className={styles.sheetItem}
                    onClick={() => {
                      setAudioPlaying(false);
                      setMusic(null);
                      setMoreOpen(false);
                      notify("Música quitada");
                    }}
                  >
                    <Icon name="music_off" size={20} /> Quitar música
                  </button>
                ) : null}
                <button
                  type="button"
                  className={styles.sheetItem}
                  onClick={() => {
                    setMoreOpen(false);
                    setTextOpen(true);
                  }}
                >
                  <Icon name="text_fields" size={20} /> Editar texto
                </button>
                <button
                  type="button"
                  className={styles.sheetItem}
                  onClick={() => {
                    setMoreOpen(false);
                    navigate("/crear/historia");
                  }}
                >
                  <Icon name="photo_library" size={20} /> Cambiar foto o video
                </button>
                <button
                  type="button"
                  className={styles.sheetItem}
                  onClick={() => {
                    setMoreOpen(false);
                    close();
                  }}
                >
                  <Icon name="close" size={20} /> Cerrar editor
                </button>
                <button
                  type="button"
                  className={`${styles.sheetItem} ${styles.sheetDanger}`}
                  onClick={() => {
                    setMoreOpen(false);
                    reset();
                  }}
                >
                  <Icon name="delete" size={20} /> Descartar historia
                </button>
              </div>
            </div>
          ) : null}
        </section>
      )}

      {toast ? (
        <div className={styles.toast} role="status" data-testid="story-toast">
          <Icon name="verified" size={18} />
          {toast}
        </div>
      ) : null}

      {musicOpen ? (
        <MusicSheet
          current={music}
          maxSeconds={30}
          onClose={() => setMusicOpen(false)}
          onConfirm={(selection) => {
            setMusicOpen(false);
            if (!selection) return;
            setMusic(selection);
            setAudioPlaying(false);
          }}
        />
      ) : null}
    </div>
  );
}
