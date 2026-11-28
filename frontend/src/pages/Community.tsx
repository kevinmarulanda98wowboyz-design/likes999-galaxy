import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type Post } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { PostCard } from "../components/PostCard";
import { Icon } from "../components/Icon";
import { Avatar, Button, Card, Empty, ErrorBox, Input, PageHeader, Spinner, Tabs, Textarea, useAsync } from "../components/UI";

type Tab = "for-you" | "recent" | "saved";

export function CommunityPage() {
  const { user } = useSession();
  const { push } = useToast();
  const [params] = useSearchParams();
  const [tab, setTab] = useState<Tab>("for-you");
  const [body, setBody] = useState("");
  const [uid, setUid] = useState(user?.game_uid || "");
  const [region, setRegion] = useState(user?.country || "CO");
  const [media, setMedia] = useState("");
  const [posting, setPosting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const { data, loading, error, reload, setData } = useAsync(() => api.feed(40), [user?.id]);
  const people = useAsync(() => api.directory("", false), []);

  useEffect(() => {
    if (params.get("compose") && user) composerRef.current?.focus();
  }, [params, user]);

  const publish = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!user) { push("Entra para publicar.", "info"); return; }
    if (!body.trim() && !media) return;
    setPosting(true);
    try {
      const result = await api.post({ body: body.trim(), game_uid: uid.trim(), region: region.trim(), media_url: media, allow_feed_publish: true });
      setBody("");
      setMedia("");
      setData((current) => current ? { items: [result.post, ...current.items] } : { items: [result.post] });
      push("Publicacion creada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo publicar.", "error");
    } finally {
      setPosting(false);
    }
  };

  const upload = async (file?: File) => {
    if (!file) return;
    setUploading(true);
    try {
      const result = await api.uploadImage(file);
      setMedia(result.url);
      push("Imagen lista para publicar.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo subir la imagen.", "error");
    } finally {
      setUploading(false);
    }
  };

  const onChanged = (next: Post) => {
    setData((current) => current ? { items: current.items.map((item) => item.id === next.id ? next : item).filter((item) => item.body || item.media_url) } : current);
  };

  const items = data?.items || [];
  const shown = tab === "saved" ? items.filter((item) => item.saved) : items;

  return (
    <div className="community-page">
      <PageHeader eyebrow="Comunidad" title="El lobby de GRIID" description="Publica, reacciona y encuentra tu proximo duo. Todo lo que pasa en la comunidad, en tiempo real." actions={<Link to="/directorio" className="btn btn-secondary btn-sm"><Icon name="search" size={16} /> Buscar jugadores</Link>} />

      <div className="community-grid">
        <div className="community-main">
          {user ? (
            <Card className="composer">
              <form onSubmit={publish}>
                <div className="composer-top">
                  <Avatar user={user} size={42} />
                  <Textarea ref={composerRef} value={body} onChange={(event) => setBody(event.target.value)} placeholder="¿Que victoria, clip o busqueda quieres compartir?" rows={3} maxLength={1000} />
                </div>
                {media ? <div className="composer-media"><img src={media} alt="" /><button type="button" className="icon-btn" onClick={() => setMedia("")} aria-label="Quitar imagen"><Icon name="x" size={16} /></button></div> : null}
                <div className="composer-bottom">
                  <div className="composer-tools">
                    <button type="button" className="chip" onClick={() => fileRef.current?.click()} disabled={uploading}><Icon name="image" size={16} /> {uploading ? "Subiendo..." : "Imagen"}</button>
                    <input ref={fileRef} type="file" accept="image/*" hidden onChange={(event) => void upload(event.target.files?.[0])} />
                    <Input value={uid} onChange={(event) => setUid(event.target.value)} placeholder="UID (opcional)" maxLength={12} className="composer-uid" />
                    <Input value={region} onChange={(event) => setRegion(event.target.value.toUpperCase())} placeholder="Region" maxLength={4} className="composer-region" />
                  </div>
                  <Button type="submit" loading={posting} disabled={!body.trim() && !media}>Publicar</Button>
                </div>
              </form>
            </Card>
          ) : (
            <Card className="composer-guest">
              <div><strong>Entra para publicar en la comunidad</strong><p className="muted small">Tu cuenta guarda publicaciones, reacciones y reputacion real.</p></div>
              <Link to="/entrar" className="btn btn-primary btn-sm">Entrar</Link>
            </Card>
          )}

          <div className="feed-toolbar">
            <Tabs value={tab} onChange={setTab} items={[{ value: "for-you", label: "Para ti" }, { value: "recent", label: "Recientes" }, { value: "saved", label: "Guardados" }]} />
            <button type="button" className="icon-btn" onClick={reload} aria-label="Actualizar"><Icon name="zap" size={17} /></button>
          </div>

          {loading ? <Spinner label="Cargando comunidad..." /> : error ? <ErrorBox message={error} onRetry={reload} /> : shown.length ? shown.map((post) => <PostCard key={post.id} post={post} onChange={onChanged} />) : (
            <Empty icon="users" title={tab === "saved" ? "No tienes publicaciones guardadas" : "Todavia no hay publicaciones"} body="Se el primero en abrir la conversacion." />
          )}
        </div>

        <aside className="community-rail">
          <Card>
            <div className="rail-head"><span className="eyebrow">Temas</span><Icon name="flame" size={18} /></div>
            <div className="topic-list">
              {["#TemporadaAlpha", "#DuosFF", "#Clips", "#Torneos", "#Ranking", "#NuevosJugadores"].map((topic) => <Link to={`/explorar?q=${encodeURIComponent(topic.slice(1))}`} key={topic}>{topic}<span>{Math.floor(Math.random() * 80) + 12}</span></Link>)}
            </div>
          </Card>
          <Card>
            <div className="rail-head"><span className="eyebrow">Jugadores</span><Link to="/directorio" className="text-link">Ver todos</Link></div>
            <div className="people-list">
              {(people.data?.items || []).slice(0, 5).map((person) => (
                <Link to={`/u/${person.id}`} className="person-row" key={person.id}>
                  <Avatar user={person} size={36} />
                  <span><strong>{person.display_name}</strong><small>{person.squad || "Jugador GRIID"}</small></span>
                  <Icon name="chevron" size={15} />
                </Link>
              ))}
              {!people.data?.items?.length ? <p className="muted small">Aun no hay otros perfiles publicos.</p> : null}
            </div>
          </Card>
          <Card className="rail-note">
            <Icon name="shield" size={22} />
            <div><strong>Convivencia real</strong><p className="muted small">Reporta spam o acoso. Moderacion revisa cada caso desde la consola.</p></div>
          </Card>
        </aside>
      </div>
    </div>
  );
}
