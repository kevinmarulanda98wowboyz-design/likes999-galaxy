import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, avatarFor, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { GriidAppShell, GriidAvatar } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import { MusicSheet, type MusicSelection } from "../../features/music/MusicSheet";
import {
  addFiles,
  canAddMore,
  MAX_PHOTOS,
  moveTo,
  removeAt,
  setCover,
  type GalleryItem
} from "../../features/create/gallery";
import styles from "./Create.module.css";

type Mode = "post" | "clip" | "story";

const MODES: Array<{ id: Mode; label: string; icon: string; hint: string }> = [
  { id: "post", label: "Publicación", icon: "photo_library", hint: "Texto, fotos y contexto de juego" },
  { id: "clip", label: "Video", icon: "videocam", hint: "Clip corto con portada opcional" },
  { id: "story", label: "Historia", icon: "auto_stories", hint: "Un momento que desaparece" }
];

type Step = 1 | 2 | 3;

function useObjectUrls(items: GalleryItem[]): string[] {
  const [urls, setUrls] = useState<string[]>([]);
  useEffect(() => {
    const next = items.map((item) => URL.createObjectURL(item.file));
    setUrls(next);
    return () => next.forEach((url) => URL.revokeObjectURL(url));
  }, [items]);
  return urls;
}

/** Dimensiones reales de la foto: el feed las usa para no recortarla. */
async function imageSize(file: File): Promise<{ width: number; height: number } | null> {
  if (typeof createImageBitmap === "function") {
    try {
      const bitmap = await createImageBitmap(file);
      const size = { width: bitmap.width, height: bitmap.height };
      bitmap.close?.();
      return size;
    } catch {
      // Safari antiguo: se cae al objeto Image.
    }
  }
  const url = URL.createObjectURL(file);
  try {
    return await new Promise((resolve) => {
      const image = new Image();
      image.onload = () => resolve({ width: image.naturalWidth, height: image.naturalHeight });
      image.onerror = () => resolve(null);
      image.src = url;
    });
  } finally {
    URL.revokeObjectURL(url);
  }
}

export function CreatePage({ initialMode }: { initialMode?: Mode } = {}) {
  const [params] = useSearchParams();
  const locked = Boolean(initialMode);
  const fromQuery = params.get("tab");
  const initial: Mode =
    initialMode ?? (fromQuery === "clip" ? "clip" : fromQuery === "historia" ? "story" : "post");

  const [mode, setMode] = useState<Mode>(initial);
  const [step, setStep] = useState<Step>(1);
  const [body, setBody] = useState("");
  const [audience, setAudience] = useState<"public" | "profile">("public");
  const [photos, setPhotos] = useState<GalleryItem[]>([]);
  const [clip, setClip] = useState<File | null>(null);
  const [poster, setPoster] = useState<File | null>(null);
  const [music, setMusic] = useState<MusicSelection | null>(null);
  const [musicOpen, setMusicOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  //: M123: sin esta declaracion no se publica un video.
  const [rights, setRights] = useState(false);
  const [published, setPublished] = useState<Post | null>(null);
  const galleryInput = useRef<HTMLInputElement | null>(null);
  const clipInput = useRef<HTMLInputElement | null>(null);
  const posterInput = useRef<HTMLInputElement | null>(null);
  const { user } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const photoUrls = useObjectUrls(photos);

  useEffect(() => {
    setMode(initial);
  }, [initial]);

  const maxBody = mode === "story" ? 280 : 500;
  const isVideo = mode === "clip";
  const hasMedia = isVideo ? Boolean(clip) : photos.length > 0;
  const canLeaveStep1 = body.trim().length > 0 || hasMedia;

  const chooseMode = (next: Mode) => {
    if (next === mode) return;
    setMode(next);
    setStep(1);
    setPhotos([]);
    setClip(null);
    setPoster(null);
    setMusic(null);
  };

  const publish = async () => {
    if (busy) return;
    setBusy(true);
    try {
      if (mode === "story") {
        let media_url = "";
        if (photos[0]) media_url = (await api.uploadStoryImage(photos[0].file)).media_key;
        await api.createStory({ body: body.trim(), media_url });
        push("Historia publicada.", "success");
        setPublished({ id: 0 } as Post);
        return;
      }

      const musicPayload = music
        ? {
            track_id: music.track_id,
            title: music.title,
            artists: music.artists,
            start_seconds: music.start_seconds,
            end_seconds: music.end_seconds
          }
        : null;

      if (mode === "clip") {
        if (!clip) throw new Error("Selecciona un video para publicar.");
        if (clip.size > 60 * 1024 * 1024) throw new Error("El clip supera los 60 MB permitidos.");
        if (!rights) throw new Error("Declara que tienes autorizacion para usar el video y su musica.");
        const clip_url = (await api.uploadVideo(clip)).url;
        const clip_poster_url = poster ? (await api.uploadImage(poster)).url : "";
        const created = await api.post({
          body: body.trim(),
          clip_url,
          clip_poster_url,
          allow_feed_publish: audience === "public",
          music: musicPayload,
          rights_declared: true
        });
        push("Video publicado en Explorar.", "success");
        setPublished(created.post);
        return;
      }

      // Las fotos se suben en el orden elegido: la primera es la portada y el
      // backend guarda ese mismo orden, que es el que pinta el carrusel.
      const media_urls: Array<{ url: string; width: number | null; height: number | null }> = [];
      for (const item of photos) {
        const { url } = await api.uploadImage(item.file);
        const size = await imageSize(item.file);
        media_urls.push({ url, width: size?.width ?? null, height: size?.height ?? null });
      }
      const created = await api.post({
        body: body.trim(),
        media_urls,
        allow_feed_publish: audience === "public",
        music: musicPayload
      });
      push("Publicación creada.", "success");
      setPublished(created.post);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo publicar.", "error");
    } finally {
      setBusy(false);
    }
  };

  const publishLabel = mode === "clip" ? "Publicar video" : mode === "story" ? "Publicar historia" : "Publicar";
  const blockedByRights = isVideo && Boolean(clip) && !rights;

  if (published) {
    return (
      <GriidAppShell headerVariant="stack" title="Publicado" showBottomNav={false} onBack={() => navigate("/")}>
        <div className={styles.page} data-testid="publish-done">
          <div className={styles.doneCard}>
            <span className={styles.doneIcon}><Icon name="check_circle" size={34} filled /></span>
            <h1>{mode === "story" ? "Historia publicada" : "Publicación publicada"}</h1>
            <p>
              {mode === "story"
                ? "Tu historia estará visible 24 horas."
                : "Ya aparece en tu perfil y en el feed de la comunidad."}
            </p>
            {music ? <p className={styles.doneMeta}>Música: {music.title} · {music.artists}</p> : null}
            <div className={styles.doneActions}>
              {published.id ? (
                <button type="button" className={styles.primary} onClick={() => navigate(`/p/${published.id}`)}>
                  Ver publicación
                </button>
              ) : null}
              <button
                type="button"
                className={styles.ghost}
                onClick={() => {
                  setPublished(null);
                  setBody("");
                  setPhotos([]);
                  setClip(null);
                  setPoster(null);
                  setMusic(null);
                  setStep(1);
                }}
              >
                Crear otra
              </button>
              <Link to="/" className={styles.ghost}>Ir al inicio</Link>
            </div>
          </div>
        </div>
      </GriidAppShell>
    );
  }

  return (
    <GriidAppShell
      headerVariant="stack"
      title={mode === "story" ? "Crear historia" : mode === "clip" ? "Crear video" : "Crear publicación"}
      showBottomNav={false}
    >
      <div className={styles.page} data-testid="create-content-page">
        <div className={styles.steps} role="list" aria-label="Pasos de publicación">
          {[1, 2, 3].map((value) => (
            <span
              key={value}
              role="listitem"
              className={`${styles.stepDot} ${step === value ? styles.stepActive : ""} ${step > value ? styles.stepDone : ""}`.trim()}
            >
              {step > value ? <Icon name="check" size={14} /> : value}
            </span>
          ))}
          <span className={styles.stepLabel}>
            {step === 1 ? "Escribe" : step === 2 ? (isVideo ? "Elige el video" : "Elige las fotos") : "Configura y publica"}
          </span>
        </div>

        {!locked && step === 1 ? (
          <div className={styles.formatTabs} role="tablist" aria-label="Formato de contenido">
            {MODES.map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={mode === item.id}
                className={`${styles.formatTab} ${mode === item.id ? styles.formatActive : ""}`.trim()}
                onClick={() => chooseMode(item.id)}
              >
                <Icon name={item.icon} size={18} filled={mode === item.id} />
                {item.label}
              </button>
            ))}
          </div>
        ) : null}

        {step === 1 ? (
          <section className={styles.section}>
            <div className={styles.authorRow}>
              <GriidAvatar src={user ? avatarFor(user) : undefined} alt="" size={44} ring="gold" />
              <div className={styles.authorCopy}>
                <strong>{user?.display_name || "Tu cuenta GRIID"}</strong>
                <small>{mode === "story" ? "Historia · 24 horas" : mode === "clip" ? "Video vertical" : "Publicación en tu perfil"}</small>
              </div>
            </div>

            <label className={styles.field}>
              <span className={styles.fieldLabel}>
                <span>{mode === "story" ? "¿Qué momento compartes?" : mode === "clip" ? "¿Qué se ve en el video?" : "¿Qué estás pensando?"}</span>
                <small>{body.length}/{maxBody}</small>
              </span>
              <textarea
                className={styles.textarea}
                value={body}
                onChange={(event) => setBody(event.target.value)}
                maxLength={maxBody}
                rows={4}
                data-testid="create-body"
                placeholder={mode === "story" ? "Un momento, un aviso, una jugada..." : "Comparte una jugada, una idea o una convocatoria..."}
              />
            </label>

            <div className={styles.quickRow}>
              <button type="button" className={styles.quickAction} onClick={() => setStep(2)}>
                <Icon name={isVideo ? "video_call" : "add_photo_alternate"} size={18} />
                {isVideo ? "Elegir video" : "Añadir fotos"}
                {photos.length ? <span className={styles.quickBadge}>{photos.length}</span> : null}
              </button>
              <button type="button" className={styles.quickAction} onClick={() => setMusicOpen(true)} disabled={mode === "story"}>
                <Icon name="music_note" size={18} />
                {music ? "Cambiar música" : "Agregar música"}
              </button>
            </div>

            {photos.length ? (
              <div className={styles.miniStrip}>
                {photoUrls.map((url, index) => (
                  <span key={url} className={styles.miniCell}>
                    <img src={url} alt="" />
                    {index === 0 ? <span className={styles.coverTag}>Portada</span> : null}
                  </span>
                ))}
              </div>
            ) : null}

            {music ? (
              <p className={styles.musicChip} data-testid="music-chip">
                <Icon name="music_note" size={16} /> {music.title} · {music.artists}
              </p>
            ) : null}

            <div className={styles.stepNav}>
              <button type="button" className={styles.ghost} onClick={() => navigate(-1)}>Cancelar</button>
              <button type="button" className={styles.primary} disabled={!canLeaveStep1} onClick={() => setStep(2)}>
                Continuar
              </button>
            </div>
          </section>
        ) : null}

        {step === 2 ? (
          <section className={styles.section} aria-label={isVideo ? "Selección de video" : "Galería del dispositivo"}>
            {mode === "story" ? (
              <p className={styles.hint}>
                Una historia admite una imagen. Se guarda en el espacio privado y caduca a las 24 horas.
              </p>
            ) : null}

            <input
              ref={galleryInput}
              type="file"
              accept={isVideo ? "video/mp4,video/webm" : "image/png,image/jpeg,image/webp,image/gif"}
              multiple={!isVideo && mode === "post"}
              hidden
              data-testid="gallery-input"
              onChange={(event) => {
                const files = Array.from(event.target.files || []);
                if (isVideo) setClip(files[0] || null);
                else if (mode === "story") setPhotos(files[0] ? [{ id: `story-${Date.now()}`, file: files[0] }] : []);
                else setPhotos((current) => addFiles(current, files));
                event.target.value = "";
              }}
            />

            {isVideo ? (
              <div className={styles.videoPicker}>
                <div className={`${styles.mediaCanvas} ${clip ? styles.hasPreview : ""}`.trim()}>
                  {clip ? (
                    <video src={URL.createObjectURL(clip)} className={styles.mediaPreview} controls playsInline />
                  ) : (
                    <div className={styles.dropCopy}>
                      <span className={styles.dropIcon}><Icon name="video_call" size={30} filled /></span>
                      <strong>Elegir video del dispositivo</strong>
                      <small>MP4 o WebM · hasta 60 s · 60 MB · vertical 9:16 recomendado</small>
                    </div>
                  )}
                </div>
                <div className={styles.quickRow}>
                  <button type="button" className={styles.quickAction} onClick={() => clipInput.current?.click()}>
                    <Icon name="upload" size={18} /> {clip ? "Cambiar video" : "Elegir video"}
                  </button>
                  <button type="button" className={styles.quickAction} onClick={() => posterInput.current?.click()}>
                    <Icon name="image" size={18} /> {poster ? `Portada: ${poster.name}` : "Portada (opcional)"}
                  </button>
                  <input
                    ref={clipInput}
                    type="file"
                    accept="video/mp4,video/webm"
                    hidden
                    onChange={(event) => setClip(event.target.files?.[0] || null)}
                  />
                  <input
                    ref={posterInput}
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    hidden
                    onChange={(event) => setPoster(event.target.files?.[0] || null)}
                  />
                </div>
              </div>
            ) : photos.length ? (
              <>
                <div className={styles.galleryHead}>
                  <span>{photos.length} de {MAX_PHOTOS} fotos</span>
                  <button
                    type="button"
                    className={styles.ghostSmall}
                    onClick={() => galleryInput.current?.click()}
                    disabled={!canAddMore(photos)}
                  >
                    <Icon name="add" size={16} /> Añadir más
                  </button>
                </div>
                <ul className={styles.galleryGrid} data-testid="gallery-grid">
                  {photos.map((item, index) => (
                    <li key={item.id} className={styles.galleryCell}>
                      <img src={photoUrls[index]} alt={`Foto ${index + 1}`} />
                      <span className={styles.numberBadge}>{index + 1}</span>
                      {index === 0 ? <span className={styles.coverTag}>Portada</span> : null}
                      <div className={styles.cellTools}>
                        <button type="button" aria-label={`Mover foto ${index + 1} a la izquierda`} onClick={() => setPhotos((c) => moveTo(c, item.id, index - 1))} disabled={index === 0}>
                          <Icon name="chevron_left" size={16} />
                        </button>
                        <button type="button" aria-label={`Mover foto ${index + 1} a la derecha`} onClick={() => setPhotos((c) => moveTo(c, item.id, index + 1))} disabled={index === photos.length - 1}>
                          <Icon name="chevron_right" size={16} />
                        </button>
                        <button type="button" aria-label={`Hacer portada la foto ${index + 1}`} onClick={() => setPhotos((c) => setCover(c, item.id))} disabled={index === 0}>
                          <Icon name="star" size={16} />
                        </button>
                        <button type="button" aria-label={`Quitar foto ${index + 1}`} onClick={() => setPhotos((c) => removeAt(c, item.id))}>
                          <Icon name="close" size={16} />
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
                <p className={styles.hint}>Las fotos se publican en este orden. La primera es la portada del carrusel.</p>
              </>
            ) : (
              <button type="button" className={styles.dropZone} onClick={() => galleryInput.current?.click()}>
                <span className={styles.dropIcon}><Icon name="add_photo_alternate" size={30} filled /></span>
                <strong>{mode === "story" ? "Elegir imagen de la historia" : "Elegir fotos del dispositivo"}</strong>
                <small>{mode === "story" ? "JPG, PNG o WebP · máximo 5 MB" : `Hasta ${MAX_PHOTOS} fotos · JPG, PNG, WebP o GIF`}</small>
              </button>
            )}

            <div className={styles.stepNav}>
              <button type="button" className={styles.ghost} onClick={() => setStep(1)}>Atrás</button>
              <button
                type="button"
                className={styles.primary}
                disabled={mode === "story" ? photos.length === 0 : !hasMedia}
                onClick={() => setStep(3)}
              >
                Continuar
              </button>
            </div>
          </section>
        ) : null}

        {step === 3 ? (
          <section className={styles.section} aria-label="Configuración final">
            <div className={styles.previewCard}>
              <header className={styles.previewHead}>
                <GriidAvatar src={user ? avatarFor(user) : undefined} alt="" size={38} ring="gold" />
                <div>
                  <strong>{user?.display_name || "Tu cuenta"}</strong>
                  <small>{audience === "public" ? "Público · toda la comunidad" : "Solo en tu perfil"}</small>
                </div>
              </header>
              {body.trim() ? <p className={styles.previewBody}>{body.trim()}</p> : null}
              {isVideo && clip ? (
                <video src={URL.createObjectURL(clip)} className={styles.previewVideo} controls playsInline />
              ) : photos.length ? (
                <div className={styles.previewCarousel}>
                  {photoUrls.map((url, index) => (
                    <img key={url} src={url} alt={`Vista previa ${index + 1}`} />
                  ))}
                </div>
              ) : null}
              {music ? (
                <p className={styles.musicChip}>
                  <Icon name="music_note" size={16} /> {music.title} · {music.artists}
                  <small> · {music.start_seconds}s–{music.end_seconds}s</small>
                </p>
              ) : null}
            </div>

            <div className={styles.options}>
              {mode !== "story" ? (
                <label className={styles.optionRow}>
                  <span><Icon name="public" size={18} /> Audiencia</span>
                  <select value={audience} onChange={(event) => setAudience(event.target.value as "public" | "profile")}>
                    <option value="public">Toda la comunidad</option>
                    <option value="profile">Solo en mi perfil</option>
                  </select>
                </label>
              ) : null}
              <button type="button" className={styles.optionRow} onClick={() => setMusicOpen(true)} disabled={mode === "story"}>
                <span><Icon name="music_note" size={18} /> {music ? "Cambiar música" : "Agregar música"}</span>
                <Icon name="chevron_right" size={18} />
              </button>
              {mode !== "story" ? (
                <button type="button" className={styles.optionRow} onClick={() => setStep(2)}>
                  <span><Icon name={isVideo ? "videocam" : "photo_library"} size={18} /> {isVideo ? "Cambiar video" : "Editar fotos"}</span>
                  <Icon name="chevron_right" size={18} />
                </button>
              ) : null}
            </div>

            {isVideo ? (
              <label className={styles.optionRow} data-testid="rights-declaration">
                <span>
                  <input
                    type="checkbox"
                    checked={rights}
                    onChange={(event) => setRights(event.target.checked)}
                  />{" "}
                  Declaro que tengo autorización para usar este video y su audio o música.
                </span>
              </label>
            ) : null}

            {music && !isVideo ? (
              <p className={styles.hint}>
                Una foto estática no contiene audio. La pista queda registrada como música asociada a la publicación,
                con su licencia y fragmento, y se reproduce cuando el contenido tenga video.
              </p>
            ) : null}

            <div className={styles.stepNav}>
              <button type="button" className={styles.ghost} onClick={() => setStep(2)}>Atrás</button>
              <button type="button" className={styles.primary} disabled={busy || blockedByRights} onClick={publish} data-testid="publish-button">
                {busy ? "Publicando..." : publishLabel}
              </button>
            </div>
          </section>
        ) : null}
      </div>

      {musicOpen ? (
        <MusicSheet
          current={music}
          onClose={() => setMusicOpen(false)}
          onConfirm={(selection) => {
            setMusic(selection);
            setMusicOpen(false);
          }}
        />
      ) : null}
    </GriidAppShell>
  );
}
