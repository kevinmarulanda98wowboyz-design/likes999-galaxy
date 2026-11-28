import { useEffect, useId, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { GriidAppShell } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import styles from "./Create.module.css";

type Mode = "post" | "clip" | "story";

const MODES: Array<{ id: Mode; label: string; icon: string; hint: string }> = [
  { id: "post", label: "Publicación", icon: "photo_library", hint: "Texto, imagen y contexto de juego" },
  { id: "clip", label: "Clip", icon: "videocam", hint: "Video corto con portada opcional" },
  { id: "story", label: "Historia", icon: "auto_stories", hint: "Un momento que desaparece" }
];

function FilePicker({
  label,
  accept,
  file,
  onChange
}: {
  label: string;
  accept: string;
  file: File | null;
  onChange: (file: File | null) => void;
}) {
  const id = useId();
  return (
    <div className={styles.filePicker}>
      <label htmlFor={id} className={styles.fileButton}>
        <Icon name="upload" size={17} /> {file ? "Cambiar archivo" : label}
      </label>
      <input
        id={id}
        className={styles.fileInput}
        type="file"
        accept={accept}
        onChange={(event) => onChange(event.target.files?.[0] || null)}
      />
      {file ? (
        <button type="button" className={styles.fileRemove} onClick={() => onChange(null)}>
          <Icon name="close" size={16} /> Quitar
        </button>
      ) : null}
      {file ? <small className={styles.fileMeta}>{file.name} · {(file.size / 1024 / 1024).toFixed(1)} MB</small> : null}
    </div>
  );
}

export function CreatePage() {
  const [params] = useSearchParams();
  const tab = params.get("tab");
  const initial: Mode = tab === "historia" ? "story" : tab === "clip" ? "clip" : "post";
  const [mode, setMode] = useState<Mode>(initial);
  const [body, setBody] = useState("");
  const [uid, setUid] = useState("");
  const [region, setRegion] = useState("");
  const [publish, setPublish] = useState(true);
  const [file, setFile] = useState<File | null>(null);
  const [poster, setPoster] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [posterPreview, setPosterPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const { push } = useToast();
  const navigate = useNavigate();

  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  useEffect(() => {
    if (!poster) {
      setPosterPreview("");
      return;
    }
    const url = URL.createObjectURL(poster);
    setPosterPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [poster]);

  const chooseMode = (next: Mode) => {
    if (next === mode) return;
    setMode(next);
    setFile(null);
    setPoster(null);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!body.trim() && !file) {
      push("Escribe algo o adjunta un archivo.", "info");
      return;
    }
    setBusy(true);
    try {
      if (mode === "story") {
        let media_url = "";
        if (file) media_url = (await api.uploadImage(file)).url;
        await api.createStory({ body: body.trim(), media_url });
        push("Historia publicada.", "success");
        navigate("/");
        return;
      }
      let media_url = "";
      let clip_url = "";
      let clip_poster_url = "";
      if (file) {
        if (mode === "clip") {
          if (file.size > 25 * 1024 * 1024) throw new Error("El clip supera los 25 MB permitidos.");
          clip_url = (await api.uploadVideo(file)).url;
          if (poster) clip_poster_url = (await api.uploadImage(poster)).url;
        } else {
          media_url = (await api.uploadImage(file)).url;
        }
      }
      await api.post({ body: body.trim(), game_uid: uid.trim(), region: region.trim(), media_url, clip_url, clip_poster_url, allow_feed_publish: publish });
      push(mode === "clip" ? "Clip publicado." : "Publicación creada.", "success");
      navigate(mode === "clip" ? "/explorar/videos" : "/comunidad");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo publicar.", "error");
    } finally {
      setBusy(false);
    }
  };

  const selected = MODES.find((item) => item.id === mode) ?? MODES[0];
  const maxBody = mode === "story" ? 280 : 1000;

  return (
    <GriidAppShell headerVariant="stack" title="Crear contenido">
      <div className={styles.page} data-testid="create-content-page">
        <div className={styles.contextBar}>
          <span>Centro de creación</span>
          <span className={styles.contextStatus}><span className={styles.dot} aria-hidden="true" /> GRIID 2.0</span>
        </div>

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

        <form className={styles.form} onSubmit={submit}>
          <section className={styles.mediaSection} aria-label={selected.hint}>
            <div className={`${styles.mediaCanvas} ${preview ? styles.hasPreview : ""}`.trim()}>
              {preview ? (
                mode === "clip" ? (
                  <video src={preview} className={styles.mediaPreview} controls playsInline />
                ) : (
                  <img src={preview} className={styles.mediaPreview} alt="Vista previa del archivo" />
                )
              ) : (
                <div className={styles.dropCopy}>
                  <span className={styles.dropIcon}><Icon name={mode === "clip" ? "video_call" : mode === "story" ? "auto_stories" : "add_photo_alternate"} size={30} filled /></span>
                  <strong>{mode === "clip" ? "Cargar clip de partida" : mode === "story" ? "Adjuntar una historia" : "Añadir una imagen"}</strong>
                  <small>{mode === "clip" ? "MP4 o WebM · máximo 25 MB" : mode === "story" ? "Imagen JPG, PNG o WebP · máximo 5 MB" : "JPG, PNG, WebP o GIF · máximo 5 MB"}</small>
                </div>
              )}
              <div className={styles.mediaTools}>
                <FilePicker
                  label={mode === "clip" ? "Elegir clip" : "Elegir imagen"}
                  accept={mode === "clip" ? "video/mp4,video/webm,video/ogg" : "image/png,image/jpeg,image/webp,image/gif"}
                  file={file}
                  onChange={setFile}
                />
              </div>
            </div>
            {mode === "clip" ? (
              <div className={styles.posterRow}>
                <div className={styles.posterPreview}>
                  {posterPreview ? <img src={posterPreview} alt="" /> : <Icon name="aspect_ratio" size={22} />}
                </div>
                <div className={styles.posterCopy}>
                  <strong>Portada del clip</strong>
                  <small>Opcional. Se usa en el feed y en la vista de video.</small>
                </div>
                <FilePicker label="Elegir portada" accept="image/png,image/jpeg,image/webp" file={poster} onChange={setPoster} />
              </div>
            ) : null}
          </section>

          <section className={styles.section}>
            <div className={styles.sectionHead}>
              <span className={styles.step}>01</span>
              <div>
                <h2>{mode === "clip" ? "Describe el clip" : mode === "story" ? "Cuenta el momento" : "Escribe la publicación"}</h2>
                <p>{selected.hint}. El contenido se valida en el servidor antes de publicarse.</p>
              </div>
            </div>
            <label className={styles.field}>
              <span className={styles.fieldLabel}>
                <span>{mode === "story" ? "Texto de la historia" : mode === "clip" ? "Título o contexto del clip" : "¿Qué está pasando en la escuadra?"}</span>
                <small>{body.length}/{maxBody}</small>
              </span>
              <textarea
                className={styles.textarea}
                value={body}
                onChange={(event) => setBody(event.target.value)}
                maxLength={maxBody}
                rows={mode === "story" ? 3 : 4}
                placeholder={mode === "story" ? "Una jugada, un aviso, un momento..." : mode === "clip" ? "Cuenta qué se ve en el clip, el mapa y la jugada..." : "Comparte una jugada, una idea o una convocatoria..."}
              />
            </label>
            {mode !== "story" ? (
              <div className={styles.fieldGrid}>
                <label className={styles.field}>
                  <span className={styles.fieldLabel}><span>UID de Free Fire</span><small>Opcional</small></span>
                  <input className={styles.input} value={uid} onChange={(event) => setUid(event.target.value)} inputMode="numeric" placeholder="12345678" maxLength={20} />
                </label>
                <label className={styles.field}>
                  <span className={styles.fieldLabel}><span>Región</span><small>Opcional</small></span>
                  <input className={styles.input} value={region} onChange={(event) => setRegion(event.target.value)} placeholder="SAC" maxLength={24} />
                </label>
              </div>
            ) : null}
            {mode !== "story" ? (
              <label className={styles.publishRow}>
                <input type="checkbox" checked={publish} onChange={(event) => setPublish(event.target.checked)} />
                <span><strong>Mostrar también en el feed público</strong><small>Si lo desactivas, queda solo en tu perfil y en el módulo correspondiente.</small></span>
              </label>
            ) : null}
          </section>

          <section className={styles.submitSection}>
            <button type="submit" className={styles.submitButton} disabled={busy}>
              <Icon name={mode === "clip" ? "videocam" : mode === "story" ? "auto_stories" : "send"} size={20} filled />
              {busy ? "Publicando..." : mode === "clip" ? "Publicar clip" : mode === "story" ? "Publicar historia" : "Publicar"}
            </button>
            <p className={styles.hint}>Las imágenes y clips se validan por sus bytes en el servidor. Un video puede pesar hasta 25 MB.</p>
          </section>
        </form>

        <section className={styles.communityCta}>
          <span className={styles.communityIcon}><Icon name="diversity_3" size={22} /></span>
          <div>
            <strong>¿Quieres crear una comunidad?</strong>
            <p>Crea un grupo social o un clan Free Fire con su propio chat y panel de gestión.</p>
          </div>
          <Link to="/crear/espacio">Elegir <Icon name="arrow_forward" size={16} /></Link>
        </section>
      </div>
    </GriidAppShell>
  );
}
