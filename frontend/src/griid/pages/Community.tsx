import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, avatarFor, relative, type Post, type Space, type SpaceMessage } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { PostCard } from "../PostCard";
import { Avatar, Badge, Button, Empty, ErrorState, Loader, Ms, PageHeader, SectionTitle, Tabs, useAsync } from "../ui";

function SpaceCard({ space }: { space: Space }) {
  const route = space.kind === "clan" ? `/clanes/${space.id}` : `/grupos/${space.id}`;
  return <Link to={route} className="card" style={{ overflow: "hidden" }}><div style={{ height: 92, background: "var(--surface-high)", position: "relative" }}><img src={space.banner || "/v2/assets/stitch/banner-2.png"} alt="" style={{ width: "100%", height: "100%", objectFit: "cover", opacity: .65 }} /><span className="badge badge-gold" style={{ position: "absolute", top: 10, left: 10 }}>{space.kind_label}</span></div><div className="card-pad row" style={{ marginTop: -26, position: "relative" }}><img className="avatar" src={space.emblem || avatarFor(null)} alt="" width={46} height={46} style={{ border: "2px solid var(--bg)" }} /><div className="list-main"><strong>{space.name}</strong><small>{space.member_count} miembros · {space.online_count} en línea · {space.region || "Global"}</small></div><Ms name="chevron_right" /></div><p className="small muted" style={{ padding: "0 14px 14px", margin: 0 }}>{space.description || "Sin descripción."}</p></Link>;
}

export function CommunityPage() {
  const [tab, setTab] = useState<"feed" | "groups" | "clans">("feed");
  const feed = useAsync(() => api.feed(30), []);
  const groups = useAsync(() => api.spaces({ kind: "group" }), []);
  const clans = useAsync(() => api.spaces({ kind: "clan" }), []);
  return <div className="pad stack"><PageHeader eyebrow="Comunidad" title="Comunidad" description="Publicaciones, grupos y clanes reales." action={<Link className="icon-btn" to="/crear" aria-label="Crear"><Ms name="add" size={20} /></Link>} /><Tabs value={tab} onChange={setTab} items={[{ value: "feed", label: "Feed" }, { value: "groups", label: "Grupos" }, { value: "clans", label: "Clanes" }]} />
    {tab === "feed" ? <section><div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}><span className="small muted">Publicaciones de la comunidad</span><Link className="link" to="/publicaciones">Ver feed completo</Link></div>{feed.loading ? <Loader /> : feed.error ? <ErrorState message={feed.error} onRetry={feed.reload} /> : feed.data?.items.length ? <div className="stack">{feed.data.items.map((post) => <PostCard key={post.id} post={post} onChange={(next) => feed.setData((current) => current ? { ...current, items: current.items.map((item) => item.id === next.id ? next : item) } : current)} />)}</div> : <Empty icon="dynamic_feed" title="Feed vacío" body="Publica la primera jugada de la comunidad." action={<Link className="btn btn-primary btn-sm" to="/crear">Crear publicación</Link>} />}</section> : null}
    {tab === "groups" ? <section><SectionTitle title="Grupos sociales" action={<Link className="link" to="/grupos">Ver todos</Link>} />{groups.loading ? <Loader /> : groups.error ? <ErrorState message={groups.error} onRetry={groups.reload} /> : groups.data?.items.length ? <div className="stack">{groups.data.items.slice(0, 5).map((space) => <SpaceCard key={space.id} space={space} />)}</div> : <Empty icon="groups" title="Sin grupos" body="Crea el primer grupo social de GRIID." action={<Link className="btn btn-primary btn-sm" to="/grupos/crear">Crear grupo</Link>} />}</section> : null}
    {tab === "clans" ? <section><SectionTitle title="Clanes Free Fire" action={<Link className="link" to="/clanes">Ver todos</Link>} />{clans.loading ? <Loader /> : clans.error ? <ErrorState message={clans.error} onRetry={clans.reload} /> : clans.data?.items.length ? <div className="stack">{clans.data.items.slice(0, 5).map((space) => <SpaceCard key={space.id} space={space} />)}</div> : <Empty icon="shield" title="Sin clanes" body="Crea el primer clan competitivo." action={<Link className="btn btn-primary btn-sm" to="/clanes/crear">Crear clan</Link>} />}</section> : null}
    <div className="card card-pad"><div className="between"><div><strong style={{ font: "700 13px var(--font-head)" }}>Personas</strong><p className="tiny muted" style={{ margin: "3px 0 0" }}>Encuentra jugadores y creadores verificados.</p></div><Link className="btn btn-secondary btn-sm" to="/directorio">Directorio</Link></div></div>
  </div>;
}

export function SpacesPage({ kind }: { kind: "group" | "clan" }) {
  const [query, setQuery] = useState("");
  const { data, loading, error, reload } = useAsync(() => api.spaces({ kind, q: query }), [kind, query]);
  return <div className="pad stack"><PageHeader eyebrow="Comunidad" title={kind === "clan" ? "Clanes" : "Grupos"} description={kind === "clan" ? "Escuadras competitivas con reglas y chat táctico." : "Espacios para compartir configuraciones e intereses."} action={<Link className="btn btn-primary btn-sm" to={`/${kind === "clan" ? "clanes" : "grupos"}/crear`}><Ms name="add" size={16} />Crear</Link>} /><form className="row" onSubmit={(event) => { event.preventDefault(); reload(); }}><input className="input grow" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`Buscar ${kind === "clan" ? "clanes" : "grupos"}`} /><Button type="submit" size="sm">Buscar</Button></form>{loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data?.items.length ? <div className="stack">{data.items.map((space) => <SpaceCard key={space.id} space={space} />)}</div> : <Empty icon={kind === "clan" ? "shield" : "groups"} title={`Sin ${kind === "clan" ? "clanes" : "grupos"}`} body="Todavía no hay espacios publicados." action={<Link className="btn btn-primary btn-sm" to={`/${kind === "clan" ? "clanes" : "grupos"}/crear`}>Crear ahora</Link>} />}</div>;
}

export function SpaceDetailPage({ kind }: { kind: "group" | "clan" }) {
  const { id } = useParams();
  const spaceId = Number(id);
  const { user } = useSession();
  const { push } = useToast();
  const { data, loading, error, reload, setData } = useAsync(() => api.space(spaceId), [spaceId]);
  const [post, setPost] = useState("");
  const [busy, setBusy] = useState("");
  if (!Number.isFinite(spaceId)) return <div className="pad"><ErrorState message="Espacio no válido." /></div>;
  if (loading) return <Loader label="Cargando espacio..." />;
  if (error || !data) return <div className="pad"><ErrorState message={error || "No se encontró el espacio."} onRetry={reload} /></div>;
  const space = data.space;
  const join = async () => {
    if (!user) { push("Inicia sesión para unirte.", "info"); return; }
    setBusy("join");
    try { const result = space.is_member ? await api.leaveSpace(spaceId) : await api.joinSpace(spaceId); setData({ space: result.space }); push(result.space.is_member ? "Te uniste al espacio." : "Saliste del espacio.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo completar.", "error"); }
    finally { setBusy(""); }
  };
  const publish = async (event: React.FormEvent) => {
    event.preventDefault(); if (!post.trim()) return; setBusy("post");
    try { const result = await api.createSpacePost(spaceId, post.trim()); setPost(""); setData({ space: { ...space, posts: [result.post, ...(space.posts || [])], post_count: space.post_count + 1 } }); push("Publicado en el espacio.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo publicar.", "error"); }
    finally { setBusy(""); }
  };
  const route = kind === "clan" ? `/clanes/${spaceId}` : `/grupos/${spaceId}`;
  return <div className="stack"><div className="cover" style={{ margin: "0 -16px" }}><img src={space.banner || "/v2/assets/stitch/banner-3.png"} alt="" /></div><div className="pad stack"><div className="row" style={{ marginTop: -44, position: "relative", alignItems: "flex-end" }}><img className="avatar" src={space.emblem || avatarFor(null)} alt="" width={76} height={76} style={{ border: "3px solid var(--bg)" }} /><div className="grow" style={{ paddingBottom: 3 }}><h1 style={{ font: "700 22px var(--font-head)", margin: 0 }}>{space.name}</h1><p className="tiny muted" style={{ margin: "2px 0 0" }}>{space.kind_label} · {space.member_count} miembros · {space.visibility === "private" ? "Privado" : "Público"}</p></div></div><div className="row"><Button size="sm" loading={busy === "join"} onClick={() => void join()}>{space.is_member ? "Salir" : space.membership_status === "pending" ? "Solicitud pendiente" : "Unirme"}</Button><Link className="btn btn-secondary btn-sm" to={`${route}/chat`}><Ms name="chat_bubble" size={15} />Chat</Link>{space.can_manage ? <Badge tone="gold">Gestionas</Badge> : null}</div>{space.description ? <p className="lead">{space.description}</p> : null}<div className="card stat-row"><div className="stat"><strong>{space.member_count}</strong><span>Miembros</span></div><div className="stat"><strong>{space.online_count}</strong><span>En línea</span></div><div className="stat"><strong>{space.post_count}</strong><span>Posts</span></div><div className="stat"><strong>{space.min_kd || 0}</strong><span>K/D mín.</span></div></div>{space.rules ? <div className="card card-pad"><span className="eyebrow">Reglas</span><p className="small muted" style={{ margin: 0 }}>{space.rules}</p></div> : null}{space.is_member ? <form className="card card-pad stack" onSubmit={publish}><div className="field"><label>Publicar en {space.name}</label><textarea className="input" value={post} onChange={(event) => setPost(event.target.value)} placeholder="Comparte una jugada, una convocatoria o una idea..." /></div><Button type="submit" size="sm" loading={busy === "post"}>Publicar</Button></form> : null}<SectionTitle title="Publicaciones" />{space.posts?.length ? <div className="stack">{space.posts.map((item) => <article className="card card-pad" key={item.id}><div className="row"><img className="avatar" src={avatarFor(item.author as never)} alt="" width={32} height={32} /><div className="list-main"><strong>{item.author.display_name || item.author.displayName || "Jugador"}</strong><small>{relative(item.created_at)}</small></div></div>{item.media_url ? <img src={item.media_url} alt="" className="post-media" style={{ borderRadius: 10, marginTop: 8 }} /> : null}<p className="small" style={{ whiteSpace: "pre-wrap", marginBottom: 0 }}>{item.body}</p></article>)}</div> : <Empty icon="dynamic_feed" title="Sin publicaciones" body="Este espacio todavía no tiene actividad." />}</div></div>;
}

export function SpaceChatPage({ kind }: { kind: "group" | "clan" }) {
  const { id } = useParams();
  const spaceId = Number(id);
  const { data, loading, error, reload, setData } = useAsync(() => api.spaceMessages(spaceId), [spaceId]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (!data) return; const timer = window.setInterval(() => { void api.spaceMessages(spaceId).then(setData).catch(() => undefined); }, 5000); return () => window.clearInterval(timer); }, [data, spaceId, setData]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [data?.items.length]);
  if (loading) return <Loader />;
  if (error || !data) return <div className="pad"><ErrorState message={error || "No se pudo abrir el chat."} onRetry={reload} /></div>;
  const send = async (event: React.FormEvent) => { event.preventDefault(); if (!text.trim()) return; setBusy(true); try { const result = await api.sendSpaceMessage(spaceId, text.trim()); setText(""); setData({ ...data, items: [...data.items, result.message] }); } catch (reason) { alert(reason instanceof Error ? reason.message : "No se pudo enviar."); } finally { setBusy(false); } };
  return <div className="pad stack" style={{ paddingBottom: 14 }}><PageHeader eyebrow={data.space.kind_label} title={data.space.name} description="Chat táctico del espacio" back /><div className="card card-pad stack" style={{ minHeight: 360 }}>{data.items.length ? data.items.map((message: SpaceMessage) => <div key={message.id} style={{ alignSelf: message.mine ? "flex-end" : "flex-start", maxWidth: "84%" }}><div className="row" style={{ justifyContent: message.mine ? "flex-end" : "flex-start", marginBottom: 3 }}><small className="tiny muted">{message.mine ? "Tú" : message.sender?.display_name || message.sender?.displayName || "Jugador"} · {relative(message.created_at)}</small></div><div className={message.mine ? "btn btn-primary" : "btn btn-secondary"} style={{ display: "block", textAlign: "left", whiteSpace: "pre-wrap", padding: "9px 11px", fontWeight: 400 }}>{message.body}</div></div>) : <Empty icon="chat_bubble" title="Sin mensajes" body="Abre la conversación del espacio." />}<div ref={endRef} /></div><form className="row" onSubmit={send}><input className="input grow" value={text} onChange={(event) => setText(event.target.value)} placeholder="Escribe al espacio..." /><Button type="submit" loading={busy}><Ms name="send" size={17} /></Button></form></div>;
}

export function CreateSpacePage({ kind }: { kind: "group" | "clan" }) {
  const { push } = useToast();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", tag: "", description: "", category: kind === "clan" ? "competitive" : "social", region: "SAC", visibility: "public", join_mode: "open", rules: "", min_kd: 0 });
  const [busy, setBusy] = useState(false);
  const submit = async (event: React.FormEvent) => {
    event.preventDefault(); setBusy(true);
    try { const result = await api.createSpace({ ...form, kind }); push(kind === "clan" ? "Clan creado." : "Grupo creado.", "success"); navigate(`/${kind === "clan" ? "clanes" : "grupos"}/${result.space.id}`); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo crear.", "error"); }
    finally { setBusy(false); }
  };
  return <div className="pad stack"><PageHeader eyebrow="Crear" title={kind === "clan" ? "Crear clan" : "Crear grupo"} description="El espacio se guarda en la base real y tendrá su propio chat." back /><form className="card card-pad stack" onSubmit={submit}><div className="field"><label>Nombre</label><input className="input" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required maxLength={60} /></div><div className="form-grid"><div className="field"><label>Tag</label><input className="input" value={form.tag} onChange={(event) => setForm({ ...form, tag: event.target.value })} maxLength={8} placeholder="LRP" /></div><div className="field"><label>Región</label><input className="input" value={form.region} onChange={(event) => setForm({ ...form, region: event.target.value })} maxLength={12} /></div></div><div className="field"><label>Descripción</label><textarea className="input" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} maxLength={500} /></div><div className="form-grid"><div className="field"><label>Visibilidad</label><select className="input" value={form.visibility} onChange={(event) => setForm({ ...form, visibility: event.target.value })}><option value="public">Público</option><option value="private">Privado</option></select></div><div className="field"><label>Ingreso</label><select className="input" value={form.join_mode} onChange={(event) => setForm({ ...form, join_mode: event.target.value })}><option value="open">Abierto</option><option value="request">Solicitud</option><option value="invite">Invitación</option></select></div></div><div className="field"><label>Reglas</label><textarea className="input" value={form.rules} onChange={(event) => setForm({ ...form, rules: event.target.value })} maxLength={1000} /></div>{kind === "clan" ? <div className="field"><label>K/D mínimo</label><input className="input" type="number" min={0} step={0.1} value={form.min_kd} onChange={(event) => setForm({ ...form, min_kd: Number(event.target.value) })} /></div> : null}<Button type="submit" loading={busy} size="lg">Crear {kind === "clan" ? "clan" : "grupo"}</Button></form></div>;
}
