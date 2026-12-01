import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, avatarFor } from "../../lib/api";
import { useSession } from "../../lib/session";
import { Icon } from "../../components/foundation/Icon";
import { MusicSheet } from "../music/MusicSheet";
import { StoryCanvas } from "./StoryCanvas";
import {
  canPublishStory,
  musicTagLabel,
  queueProgress,
  type StoryMusicSelection
} from "./storyMath";
import styles from "./StoryStudio.module.css";

type Picked = {
  file: File;
  kind: "image" | "video";
  url: string;
};

const MAX_STORY_ITEMS = 10;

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

function kindOf(file: File): "image" | "video" {
  return file.type.startsWith("video") ? "video" : "image";
}

function formatClock(seconds: number): string {
  const safe = Math.max(0, Math.round(seconds));
  return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
}

/** Emblema oficial en linea: no se inventa un logotipo ni se pide un archivo. */
function BrandMark() {
  return (
    <svg viewBox="0 0 256 256" role="img" aria-label="GRIID" className={styles.brandMark}>
      <rect x="8" y="8" width="240" height="240" rx="58" fill="#18212B" />
      <circle cx="128" cy="128" r="86" fill="none" stroke="#D7B56D" strokeWidth="10" />
      <path
        d="M72 62h79c35 0 57 19 57 50 0 22-12 38-31 45l39 58h-48l-34-51h-19v51H72V62zm43 37v29h33c11 0 17-5 17-15s-6-14-17-14h-33z"
        fill="#F7F8FA"
      />
    </svg>
  );
}

export function StoryStudio() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useSession();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const cameraRef = useRef<HTMLInputElement | null>(null);
  const autoOpened = useRef(false);

  const [items, setItems] = useState<Picked[]>([]);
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

  // El destino es la galería: al entrar se intenta abrir el selector real.
  useEffect(() => {
    if (autoOpened.current || !user) return;
    autoOpened.current = true;
    const timer = window.setTimeout(() => inputRef.current?.click(), 120);
    return () => window.clearTimeout(timer);
  }, [user]);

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

  const itemsRef = useRef<Picked[]>([]);
  itemsRef.current = items;

  useEffect(
    () => () => {
      itemsRef.current.forEach((item) => URL.revokeObjectURL(item.url));
    },
    []
  );

  const clearItems = () => {
    itemsRef.current.forEach((item) => URL.revokeObjectURL(item.url));
    setItems([]);
    setActiveIndex(0);
    setPublishedCount(0);
  };

  const choose = (files: FileList | null) => {
    const picked = Array.from(files ?? []).filter((file) => file.size > 0);
    if (!picked.length) return;
    clearItems();
    setError("");
    setItems(
      picked.slice(0, MAX_STORY_ITEMS).map((file) => ({
        file,
        kind: kindOf(file),
        url: URL.createObjectURL(file)
      }))
    );
    setActiveIndex(0);
    setBody("");
    setMusic(null);
    setRights(false);
  };

  const reset = () => {
    clearItems();
    setBody("");
    setMusic(null);
    setError("");
    setRights(false);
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
        clearItems();
        setItems(remaining);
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
    if (audioPlaying) void audio.play().catch(() => setAudioPlaying(false));
    else audio.pause();
  }, [audioPlaying, music]);

  useEffect(() => () => window.clearTimeout(toastTimer.current), []);

  if (!user) return null;

  return (
    <div className={styles.page} data-testid="story-studio">
      <input
        ref={inputRef}
        className={styles.hiddenInput}
        type="file"
        accept="image/*,video/*"
        multiple
        data-testid="story-file-input"
        onChange={(event) => {
          choose(event.target.files);
          event.target.value = "";
        }}
      />
      <input
        ref={cameraRef}
        className={styles.hiddenInput}
        type="file"
        accept="image/*,video/*"
        capture="environment"
        onChange={(event) => {
          choose(event.target.files);
          event.target.value = "";
        }}
      />

      {!picked ? (
        <section className={styles.picker} aria-label="Elegir foto o video para la historia">
          <div className={styles.topBar}>
            <button type="button" className={styles.iconBtn} onClick={close} aria-label="Volver">
              <Icon name="arrow_back" size={22} />
            </button>
            <div className={styles.brand}>
              <BrandMark />
              <span>Story Editor</span>
            </div>
            <button type="button" className={styles.iconBtn} onClick={close} aria-label="Cerrar">
              <Icon name="close" size={22} />
            </button>
          </div>

          <div className={styles.pickerBody}>
            <span className={styles.eyebrow}>Nueva historia</span>
            <h1 className={styles.pickerTitle}>Elige una foto o un video</h1>
            <div className={styles.pickerTiles}>
              <button
                type="button"
                className={styles.tile}
                onClick={() => inputRef.current?.click()}
                data-testid="story-open-gallery"
              >
                <span className={styles.tileArt} aria-hidden="true">
                  <Icon name="photo_library" size={30} />
                </span>
                <strong>Galería</strong>
                <small>Fotos y videos del dispositivo</small>
              </button>
              <button
                type="button"
                className={styles.tile}
                onClick={() => cameraRef.current?.click()}
                data-testid="story-open-camera"
              >
                <span className={styles.tileArt} aria-hidden="true">
                  <Icon name="photo_camera" size={30} />
                </span>
                <strong>Cámara</strong>
                <small>Captura al momento</small>
              </button>
            </div>
            <p className={styles.note}>
              Varias piezas se publican como historias en orden. Si la foto no es 9:16 se muestra completa sobre un
              fondo difuminado de la misma imagen.
            </p>
          </div>
        </section>
      ) : (
        <section className={styles.editor} aria-label="Editor de historia">
          <div className={styles.topBar}>
            <button type="button" className={styles.iconBtn} onClick={reset} aria-label="Volver a la galería">
              <Icon name="arrow_back" size={22} />
            </button>
            <div className={styles.brand}>
              <BrandMark />
              <span>Story Editor</span>
            </div>
            <div className={styles.topActions}>
              <button type="button" className={styles.iconBtn} onClick={close} aria-label="Cerrar editor">
                <Icon name="close" size={20} />
              </button>
              <img className={styles.avatar} src={avatarFor(user)} alt="Perfil" />
            </div>
          </div>

          <div className={styles.actionRow}>
            <button type="button" className={styles.iconBtn} onClick={reset} aria-label="Descartar y volver">
              <Icon name="chevron_left" size={22} />
            </button>

            {music ? (
              <div className={styles.audioPill} data-testid="story-audio-pill">
                <span className={`${styles.vinyl} ${audioPlaying ? styles.vinylSpin : ""}`} aria-hidden="true">
                  <Icon name="music_note" size={16} />
                </span>
                <span className={styles.pillText}>
                  <strong>{music.title || "Pista sin título"}</strong>
                  <small>
                    {music.artists || "Artista no informado"}
                    {music.preview_available ? " · preview" : ""}
                  </small>
                </span>
                <button
                  type="button"
                  className={styles.pillBtn}
                  onClick={() => setAudioPlaying((value) => !value)}
                  aria-label={audioPlaying ? "Pausar pista" : "Reproducir pista"}
                  disabled={!music.preview_url}
                >
                  <Icon name={audioPlaying ? "volume_up" : "volume_off"} size={16} />
                </button>
                {music.preview_url ? <audio ref={audioRef} src={music.preview_url} preload="none" loop /> : null}
              </div>
            ) : (
              <button
                type="button"
                className={styles.audioPill}
                onClick={() => setMusicOpen(true)}
                data-testid="story-audio-pill"
              >
                <span className={styles.vinyl} aria-hidden="true">
                  <Icon name="music_note" size={16} />
                </span>
                <span className={styles.pillText}>
                  <strong>Añadir música</strong>
                  <small>Opcional · biblioteca GRIID</small>
                </span>
                <span className={styles.pillBtn}>
                  <Icon name="add" size={16} />
                </span>
              </button>
            )}

            <button
              type="button"
              className={styles.iconBtn}
              onClick={() => setMoreOpen(true)}
              aria-label="Más opciones"
              data-testid="story-more"
            >
              <Icon name="more_horiz" size={20} />
            </button>
          </div>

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
                musicLabel={music ? musicTagLabel(music) : ""}
              />
              <div className={styles.stageShade} aria-hidden="true" />
              <div className={styles.stageMeta}>
                <span className={styles.metaChip}>
                  <i className={styles.liveDot} aria-hidden="true" />
                  {picked.kind === "video" ? "VIDEO" : "FOTO"} {activeIndex + 1}/{items.length}
                </span>
                <span className={`${styles.metaChip} ${styles.metaGold}`}>
                  <Icon name="aspect_ratio" size={13} />
                  9:16
                </span>
              </div>
              <div className={styles.stageBottom}>
                {music ? (
                  <>
                    <span className={`${styles.waveBars} ${audioPlaying ? styles.waveOn : ""}`} aria-hidden="true">
                      {[0, 1, 2, 3, 4].map((index) => (
                        <i key={index} className={styles.waveBar} style={{ animationDelay: `${index * 0.11}s` }} />
                      ))}
                    </span>
                    <span className={styles.waveText}>
                      {formatClock(music.start_seconds)} / {formatClock(music.end_seconds)}
                    </span>
                    <span className={styles.waveRight}>
                      <Icon name="graphic_eq" size={14} />
                      {music.preview_available ? "PREVIEW" : "MÚSICA"}
                    </span>
                  </>
                ) : (
                  <button type="button" className={styles.waveText} onClick={() => setMusicOpen(true)}>
                    <Icon name="music_note" size={14} /> Añadir música
                  </button>
                )}
              </div>
            </div>
          </div>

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
              onClick={() => inputRef.current?.click()}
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
            setAudioPlaying(Boolean(selection.preview_url));
            notify(`Música: ${selection.title || "pista seleccionada"}`);
          }}
        />
      ) : null}
    </div>
  );
}
