import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../../lib/api";
import { useSession } from "../../lib/session";
import { Icon } from "../../components/foundation/Icon";
import { MusicSheet } from "../music/MusicSheet";
import { StoryCanvas } from "./StoryCanvas";
import {
  canPublishStory,
  musicTagLabel,
  type StoryMusicSelection
} from "./storyMath";
import styles from "./StoryStudio.module.css";

type Picked = {
  file: File;
  kind: "image" | "video";
  url: string;
};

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

export function StoryStudio() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useSession();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const cameraRef = useRef<HTMLInputElement | null>(null);
  const autoOpened = useRef(false);

  const [picked, setPicked] = useState<Picked | null>(null);
  const [poster, setPoster] = useState("");
  const [body, setBody] = useState("");
  const [textOpen, setTextOpen] = useState(false);
  const [musicOpen, setMusicOpen] = useState(false);
  const [music, setMusic] = useState<StoryMusicSelection | null>(null);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState("");
  //: M123: el video propio exige declaracion de derechos; la musica es opcional.
  const [rights, setRights] = useState(false);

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

  useEffect(
    () => () => {
      if (picked) URL.revokeObjectURL(picked.url);
    },
    [picked]
  );

  const choose = (file: File | null) => {
    if (!file) return;
    if (picked) URL.revokeObjectURL(picked.url);
    const kind = kindOf(file);
    setError("");
    setPicked({ file, kind, url: URL.createObjectURL(file) });
    setBody("");
    setMusic(null);
  };

  const reset = () => {
    if (picked) URL.revokeObjectURL(picked.url);
    setPicked(null);
    setBody("");
    setMusic(null);
    setError("");
  };

  const close = () => navigate("/historias");

  const publish = useCallback(async () => {
    if (!picked) return;
    setPublishing(true);
    setError("");
    try {
      const uploaded = await api.uploadStoryMedia(picked.file);
      await api.createStory({
        body: body.trim(),
        media_url: uploaded.media_key,
        media_kind: picked.kind === "video" ? "video" : "image",
        rights_declared: picked.kind === "video" ? rights : false,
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
      await queryClient.invalidateQueries({ queryKey: ["stories"] });
      await queryClient.invalidateQueries({ queryKey: ["home"] });
      navigate("/historias", { replace: true });
    } catch (reason) {
      const message =
        reason instanceof ApiError
          ? reason.message
          : reason instanceof Error
            ? reason.message
            : "No se pudo publicar la historia.";
      setError(message);
    } finally {
      setPublishing(false);
    }
  }, [body, music, navigate, picked, queryClient]);

  const publishable = useMemo(
    () =>
      canPublishStory({
        mediaKey: picked ? "picked" : "",
        uploading: false,
        publishing,
        musicConfigured,
        music
      }) && (picked?.kind !== "video" || rights),
    [music, musicConfigured, picked, publishing, rights]
  );

  if (!user) return null;

  return (
    <div className={styles.page} data-testid="story-studio">
      <input
        ref={inputRef}
        className={styles.hiddenInput}
        type="file"
        accept="image/*,video/*"
        data-testid="story-file-input"
        onChange={(event) => choose(event.target.files?.[0] ?? null)}
      />
      <input
        ref={cameraRef}
        className={styles.hiddenInput}
        type="file"
        accept="image/*,video/*"
        capture="environment"
        onChange={(event) => choose(event.target.files?.[0] ?? null)}
      />

      {!picked ? (
        <section className={styles.picker} aria-label="Elegir foto o video para la historia">
          <header className={styles.pickerHead}>
            <button type="button" className={styles.ghostIcon} onClick={close} aria-label="Volver">
              <Icon name="arrow_back" size={22} />
            </button>
            <div>
              <span className={styles.eyebrow}>Nueva historia</span>
              <h1>Elige una foto o un video</h1>
            </div>
            <button type="button" className={styles.ghostIcon} onClick={close} aria-label="Cerrar">
              <Icon name="close" size={22} />
            </button>
          </header>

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
            Una historia lleva una pieza. Si eliges un video, se reproduce en el visor; si la foto no es 9:16, se
            muestra completa sobre un fondo difuminado de la misma imagen.
          </p>
        </section>
      ) : (
        <section className={styles.editor} aria-label="Editor de historia">
          <header className={styles.editorHead}>
            <button type="button" className={styles.ghostIcon} onClick={reset} aria-label="Volver a la galería">
              <Icon name="arrow_back" size={22} />
            </button>
            <div className={styles.editorTitle}>
              <span className={styles.eyebrow}>Historia</span>
              <strong>{picked.kind === "video" ? "Video" : "Foto"}</strong>
            </div>
            <button type="button" className={styles.ghostIcon} onClick={close} aria-label="Cerrar editor">
              <Icon name="close" size={22} />
            </button>
          </header>

          <div className={styles.stageWrap}>
            <div className={styles.stage}>
              <StoryCanvas
                kind={picked.kind}
                src={picked.url}
                poster={poster}
                body={body}
                musicLabel={music ? musicTagLabel(music) : ""}
              />
            </div>
          </div>

          {picked.kind === "video" ? (
            <label className={styles.rightsRow} data-testid="story-rights-declaration">
              <input
                type="checkbox"
                checked={rights}
                onChange={(event) => setRights(event.target.checked)}
              />
              <span>
                Declaro que tengo autorización para usar este video y su audio o música. La
                biblioteca de GRIID es opcional y no se sustituye tu audio original.
              </span>
            </label>
          ) : null}

          {music ? (
            <div className={styles.musicChip}>
              <span className={styles.musicChipText}>
                <Icon name="music_note" size={16} />
                {musicTagLabel(music)}
              </span>
              <button type="button" className={styles.chipAction} onClick={() => setMusicOpen(true)}>
                Cambiar
              </button>
              <button type="button" className={styles.chipAction} onClick={() => setMusic(null)} aria-label="Quitar música">
                Quitar
              </button>
            </div>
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
            </label>
          ) : null}

          {error ? (
            <p className={styles.error} role="alert">
              {error}
            </p>
          ) : null}

          <nav className={styles.toolbar} aria-label="Herramientas de la historia">
            <button
              type="button"
              className={`${styles.tool} ${music ? styles.toolActive : ""}`.trim()}
              onClick={() => setMusicOpen(true)}
              data-testid="story-tool-music"
            >
              <Icon name="music_note" size={20} />
              <span>Música</span>
            </button>
            <button
              type="button"
              className={`${styles.tool} ${textOpen ? styles.toolActive : ""}`.trim()}
              onClick={() => setTextOpen((value) => !value)}
            >
              <Icon name="text_fields" size={20} />
              <span>Texto</span>
            </button>
            <button
              type="button"
              className={styles.tool}
              onClick={() => inputRef.current?.click()}
              data-testid="story-tool-change"
            >
              <Icon name="photo_library" size={20} />
              <span>Cambiar</span>
            </button>
            <button
              type="button"
              className={styles.publish}
              onClick={() => void publish()}
              disabled={!publishable}
              data-testid="story-publish"
            >
              {publishing ? "Publicando…" : "Compartir historia"}
            </button>
          </nav>

          {music && !musicConfigured ? (
            <p className={styles.note}>
              La biblioteca musical no está configurada en este despliegue: quita la música para publicar.
            </p>
          ) : null}
        </section>
      )}

      {musicOpen ? (
        <MusicSheet
          current={music}
          maxSeconds={30}
          onClose={() => setMusicOpen(false)}
          onConfirm={(selection) => {
            setMusic(selection);
            setMusicOpen(false);
          }}
        />
      ) : null}
    </div>
  );
}
