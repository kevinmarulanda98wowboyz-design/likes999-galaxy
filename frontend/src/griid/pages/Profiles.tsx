import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, avatarFor, coverFor, formatDate, type User } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { PostCard } from "../PostCard";
import { Avatar, Badge, Button, Empty, ErrorState, Loader, Ms, PageHeader, SectionTitle, Tabs, useAsync, userLine } from "../ui";

export function ProfilesPage() {
  const [metric, setMetric] = useState<"activity" | "followers" | "likes">("activity");
  const { data, loading, error, reload } = useAsync(() => api.leaderboard(metric), [metric]);
  return <div className="pad stack">
    <PageHeader eyebrow="Ranking" title="Perfiles" description="Jugadores ordenados por actividad, seguidores y likes reales." action={<Link className="icon-btn" to="/directorio" aria-label="Directorio"><Ms name="search" size={18} /></Link>} />
    <Tabs value={metric} onChange={setMetric} items={[{ value: "activity", label: "Actividad" }, { value: "followers", label: "Seguidores" }, { value: "likes", label: "Likes" }]} />
    {loading ? <Loader label="Calculando ranking..." /> : error ? <ErrorState message={error} onRetry={reload} /> : data?.items.length ? <div className="stack">{data.items.map((row, index) => <Link to={`/u/${row.user.id}`} className="card card-pad row" key={row.user.id}><span style={{ width: 24, font: "700 16px var(--font-head)", color: index < 3 ? "var(--money)" : "var(--muted-2)", textAlign: "center" }}>{index + 1}</span><Avatar user={row.user} size={44} /><div className="list-main"><strong>{row.user.display_name} {row.user.is_verified ? <Badge tone="gold">✓</Badge> : null}</strong><small>{userLine(row.user)} · {row.followers} seguidores · {row.likes} likes</small></div><div style={{ textAlign: "right" }}><strong style={{ font: "700 16px var(--font-head)", color: "var(--money)" }}>{row.score}</strong><small className="tiny muted" style={{ display: "block" }}>score</small></div></Link>)}</div> : <Empty icon="leaderboard" title="Sin ranking" body="Aún no hay actividad suficiente para calcular el ranking." />}
    <div className="alert"><Ms name="info" size={16} /> El ranking usa las métricas reales de la API. No hay cifras de demostración.</div>
  </div>;
}

export function ProfilePage() {
  const { id } = useParams();
  const userId = Number(id);
  const { user } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const { data, loading, error, reload, setData } = useAsync(() => api.profile(userId), [userId]);
  const [busy, setBusy] = useState("");
  const [tab, setTab] = useState<"posts" | "about">("posts");

  if (!Number.isFinite(userId)) return <div className="pad"><ErrorState message="Perfil no válido." /></div>;
  if (loading) return <Loader label="Cargando perfil..." />;
  if (error || !data) return <div className="pad"><ErrorState message={error || "No se encontró el perfil."} onRetry={reload} /></div>;
  const person = data.profile;
  const stats = data.stats || {};
  const toggleFollow = async () => {
    if (!user) { navigate(`/entrar?next=${encodeURIComponent(`/u/${userId}`)}`); return; }
    setBusy("follow");
    try {
      if (data.is_following) await api.unfollow(userId); else await api.follow(userId);
      setData({ ...data, is_following: !data.is_following, profile: { ...person, followers_count: Math.max(0, (person.followers_count || 0) + (data.is_following ? -1 : 1)) } });
    } catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo seguir.", "error"); }
    finally { setBusy(""); }
  };
  const message = async () => {
    if (!user) { navigate(`/entrar?next=${encodeURIComponent(`/u/${userId}`)}`); return; }
    try { const result = await api.startConversation(userId); navigate(`/chat/${result.conversation.id}`); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo abrir el chat.", "error"); }
  };

  return <div className="stack" style={{ paddingBottom: 8 }}>
    <div className="profile-hero"><div className="cover"><img src={coverFor(person)} alt="" /></div><div className="profile-identity"><Avatar user={person} size={76} /><div className="profile-copy"><h1>{person.display_name} {person.is_verified ? <Badge tone="gold">Verificado</Badge> : null}</h1><p>{userLine(person)} {person.country ? `· ${person.country}` : ""} {person.is_private ? "· Privado" : ""}</p></div></div></div>
    <div className="pad stack">
      {data.restricted ? <div className="card card-pad"><Empty icon="lock" title="Perfil privado" body="Esta cuenta decide quién puede ver su contenido." /></div> : <>
        <div className="row" style={{ justifyContent: "flex-end" }}>{data.is_owner ? <Link className="btn btn-secondary btn-sm" to="/cuenta/editar"><Ms name="edit" size={15} />Editar perfil</Link> : <><Button size="sm" variant="secondary" onClick={() => void message()}><Ms name="chat_bubble" size={15} />Mensaje</Button><Button size="sm" loading={busy === "follow"} onClick={() => void toggleFollow()}>{data.is_following ? "Siguiendo" : "Seguir"}</Button></>}</div>
        {person.bio ? <p className="lead">{person.bio}</p> : null}
        <div className="card stat-row"><Link to={`/u/${userId}/conexiones?tab=followers`} className="stat"><strong>{stats.followers ?? person.followers_count ?? 0}</strong><span>Seguidores</span></Link><Link to={`/u/${userId}/conexiones?tab=following`} className="stat"><strong>{stats.following ?? person.following_count ?? 0}</strong><span>Siguiendo</span></Link><div className="stat"><strong>{stats.posts ?? data.posts.length}</strong><span>Posts</span></div><div className="stat"><strong>{stats.likes ?? 0}</strong><span>Likes</span></div></div>
        <Tabs value={tab} onChange={setTab} items={[{ value: "posts", label: "Publicaciones" }, { value: "about", label: "Ficha" }]} />
        {tab === "posts" ? <div className="stack">{data.posts.length ? data.posts.map((post) => <PostCard key={post.id} post={post} onChange={(next) => setData({ ...data, posts: data.posts.map((item) => item.id === next.id ? next : item) })} />) : <Empty icon="dynamic_feed" title="Sin publicaciones" body="Esta cuenta todavía no ha publicado." />}</div> : <div className="card card-pad"><div className="kv"><span>País</span><span>{person.country || "No indicado"}</span></div><div className="kv"><span>UID</span><span>{person.game_uid || "No vinculado"}</span></div><div className="kv"><span>Modo principal</span><span>{person.main_mode || "No indicado"}</span></div><div className="kv"><span>Escuadra</span><span>{person.squad || "Sin escuadra"}</span></div><div className="kv"><span>Miembro desde</span><span>{person.created_at ? formatDate(person.created_at) : "—"}</span></div>{data.is_owner ? <Link className="btn btn-secondary btn-sm" to="/cuenta/editar" style={{ marginTop: 10 }}>Completar ficha</Link> : null}</div>}
      </>}
    </div>
  </div>;
}

export function ConnectionsPage() {
  const { id } = useParams();
  const userId = Number(id);
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "following" ? "following" : "followers";
  const { data, loading, error, reload } = useAsync(() => tab === "followers" ? api.followers(userId) : api.following(userId), [userId, tab]);
  return <div className="pad stack"><PageHeader eyebrow="Conexiones" title={tab === "followers" ? "Seguidores" : "Siguiendo"} back /><Tabs value={tab} onChange={(value) => setParams({ tab: value })} items={[{ value: "followers", label: "Seguidores" }, { value: "following", label: "Siguiendo" }]} />{loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data?.items.length ? <div className="stack">{data.items.map((person) => <Link to={`/u/${person.id}`} className="card card-pad row" key={person.id}><img className="avatar" src={avatarFor(person)} alt="" width={42} height={42} /><div className="list-main"><strong>{person.display_name} {person.is_verified ? <Badge tone="gold">✓</Badge> : null}</strong><small>{userLine(person)}</small></div><Ms name="chevron_right" /></Link>)}</div> : <Empty icon="group" title={`Sin ${tab === "followers" ? "seguidores" : "seguidos"}`} body="Las relaciones aparecerán cuando existan en la base real." />}</div>;
}

export function DirectoryPage() {
  const [query, setQuery] = useState("");
  const { data, loading, error, reload } = useAsync(() => api.directory(query), [query]);
  return <div className="pad stack"><PageHeader eyebrow="Comunidad" title="Directorio" description="Cuentas verificadas y jugadores de GRIID." /><form className="row" onSubmit={(event) => { event.preventDefault(); reload(); }}><input className="input grow" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Buscar por nombre o handle" /><Button type="submit" size="sm">Buscar</Button></form>{loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data?.items.length ? <div className="stack">{data.items.map((person) => <Link to={`/u/${person.id}`} className="card card-pad row" key={person.id}><Avatar user={person} size={44} /><div className="list-main"><strong>{person.display_name} {person.is_verified ? <Badge tone="gold">Verificado</Badge> : null}</strong><small>{userLine(person)} · {person.followers_count || 0} seguidores</small></div><Ms name="chevron_right" /></Link>)}</div> : <Empty icon="group" title="Sin resultados" body="No hay cuentas para esa búsqueda." />}</div>;
}

export function PublicCard({ person }: { person: Partial<User> }) {
  return <Link to={`/u/${person.id}`} className="card card-pad row"><img className="avatar" src={avatarFor(person)} alt="" width={40} height={40} /><div className="list-main"><strong>{person.display_name}</strong><small>{userLine(person)}</small></div><Ms name="chevron_right" /></Link>;
}
