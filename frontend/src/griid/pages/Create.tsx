import { useId, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { GriidAppShell } from "../../design-system";
import { Button, Ms, PageHeader, Tabs } from "../ui";

type Mode = "post" | "clip" | "story";

function FileField({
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
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        style={{ position: "absolute", width: 1, height: 1, padding: 0, margin: -1, overflow: "hidden", clip: "rect(0 0 0 0)", whiteSpace: "nowrap", border: 0 }}
        type="file"
        accept={accept}
        onChange={(event) => onChange(event.target.files?.[0] || null)}
      />
      <div className="row" style={{ alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <label htmlFor={id} className="btn btn-secondary btn-sm" style={{ cursor: "pointer" }}>
          <Ms name="upload" size={17} /> {file ? "Cambiar archivo" : "Elegir archivo"}
        </label>
        {file ? <small className="tiny" style={{ color: "var(--muted-2)" }}>{file.name} · {(file.size / 1024 / 1024).toFixed(1)} MB</small> : null}
      </div>
    </div>
  );
}

export function CreatePage() {
  const [params] = useSearchParams();
  const tab = params.get("tab");
  const initial = tab === "historia" ? "story" : tab === "clip" ? "clip" : "post";
  const [mode, setMode] = useState<Mode>(initial);
  const [body, setBody] = useState("");
  const [uid, setUid] = useState("");
  const [region, setRegion] = useState("");
  const [publish, setPublish] = useState(true);
  const [file, setFile] = useState<File | null>(null);
  const [poster, setPoster] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const { push } = useToast();
  const navigate = useNavigate();

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!body.trim() && !file) { push("Escribe algo o adjunta un archivo.", "info"); return; }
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
      navigate(mode === "clip" ? "/videos" : "/publicaciones");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo publicar.", "error");
    } finally { setBusy(false); }
  };

  return <GriidAppShell headerVariant="stack" title="Crear publicación">
    <div className="pad stack">
    <Tabs value={mode} onChange={setMode} items={[{ value: "post", label: "Publicación" }, { value: "clip", label: "Clip" }, { value: "story", label: "Historia" }]} />
    <form className="card card-pad stack" onSubmit={submit}>
      <div className="field"><label>{mode === "story" ? "Texto de la historia" : "¿Qué está pasando en la escuadra?"}</label><textarea className="input" value={body} onChange={(event) => setBody(event.target.value)} maxLength={mode === "story" ? 280 : 1000} placeholder={mode === "story" ? "Una jugada, un aviso, un momento..." : "Comparte una jugada, una idea o una convocatoria..."} /></div>
      {mode !== "story" ? <div className="form-grid"><div className="field"><label>UID de Free Fire (opcional)</label><input className="input" value={uid} onChange={(event) => setUid(event.target.value)} inputMode="numeric" placeholder="12345678" /></div><div className="field"><label>Región</label><input className="input" value={region} onChange={(event) => setRegion(event.target.value)} placeholder="SAC" /></div></div> : null}
      <FileField label={mode === "clip" ? "Clip de video" : "Imagen"} accept={mode === "clip" ? "video/mp4,video/webm,video/ogg" : "image/png,image/jpeg,image/webp,image/gif"} file={file} onChange={setFile} />
      {mode === "clip" ? <FileField label="Portada del clip (opcional)" accept="image/png,image/jpeg,image/webp" file={poster} onChange={setPoster} /> : null}
      {mode !== "story" ? <label className="row" style={{ fontSize: 11, color: "var(--muted)" }}><input type="checkbox" checked={publish} onChange={(event) => setPublish(event.target.checked)} /> Mostrar también en el feed público</label> : null}
      <Button type="submit" loading={busy} size="lg"><Ms name={mode === "clip" ? "videocam" : mode === "story" ? "auto_stories" : "send"} size={18} />{mode === "clip" ? "Publicar clip" : mode === "story" ? "Publicar historia" : "Publicar"}</Button>
      <p className="tiny" style={{ color: "var(--muted-2)", margin: 0 }}>Las imágenes y clips se validan por sus bytes en el servidor. Un video puede pesar hasta 25 MB.</p>
    </form>
    <div className="card card-pad"><div className="between"><div><strong style={{ font: "700 13px var(--font-head)" }}>¿Quieres crear una comunidad?</strong><p className="small muted" style={{ margin: "3px 0 0" }}>Crea un grupo social o un clan Free Fire con su propio chat.</p></div><Link className="btn btn-secondary btn-sm" to="/crear/espacio">Elegir</Link></div></div>
    </div>
  </GriidAppShell>;
}

export function SpaceSelectorPage() {
  return <div className="pad stack"><PageHeader eyebrow="Crear" title="¿Qué quieres crear?" description="Elige el tipo de espacio. Los dos usan las mismas APIs reales de comunidades." back /><div className="grid-2"><Link to="/grupos/crear" className="card card-pad tile clickable"><Ms name="groups" size={32} /><strong>Grupo social</strong><small>Personas con intereses, configuraciones y conversaciones.</small><span className="badge badge-cyan">Comunidad</span></Link><Link to="/clanes/crear" className="card card-pad tile clickable"><Ms name="shield" size={32} /><strong>Clan Free Fire</strong><small>Escuadra competitiva con reglas, rango y chat táctico.</small><span className="badge badge-gold">Competitivo</span></Link></div><div className="card card-pad"><strong style={{ font: "700 13px var(--font-head)" }}>También puedes publicar contenido</strong><p className="small muted" style={{ margin: "3px 0 10px" }}>El botón + también abre el compositor de publicaciones, clips e historias.</p><Link className="btn btn-primary btn-sm" to="/crear">Ir al compositor</Link></div></div>;
}
