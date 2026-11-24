import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type Post, type Reward, type User } from "../../lib/api";
import { useSession } from "../../lib/session";
import { PostCard } from "../PostCard";
import { Avatar, Badge, Empty, ErrorState, Loader, Ms, PageHeader, SectionTitle, Tabs, money, useAsync, userLine } from "../ui";

type ExploreTab = "todo" | "publicaciones" | "videos" | "personas";
type Scope = "all" | "following" | "official";

function UserCard({ person }: { person: User }) {
  return <Link to={`/u/${person.id}`} className="card card-pad row"><Avatar user={person} size={44} /><div className="list-main"><strong>{person.display_name} {person.is_verified ? <Badge tone="gold">Verificado</Badge> : null}</strong><small>{userLine(person)} · {person.followers_count || 0} seguidores</small></div><Ms name="chevron_right" className="chev" /></Link>;
}

function RewardCard({ item }: { item: Reward }) {
  return <Link to="/recompensas" className="tile clickable"><Ms name={item.kind === "theme" ? "palette" : item.kind === "frame" ? "crop_square" : "workspace_premium"} /><strong>{item.name}</strong><small>{item.description}</small><span className="badge badge-gold">{money(item.cost_credits)} créditos</span></Link>;
}

export function ExplorePage({ initialTab = "todo" }: { initialTab?: ExploreTab }) {
  const { user } = useSession();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<ExploreTab>(initialTab);
  const [scope, setScope] = useState<Scope>("all");
  const [query, setQuery] = useState(params.get("q") || "");
  const [submitted, setSubmitted] = useState(params.get("q") || "");
  const { data, loading, error, reload, setData } = useAsync(async () => {
    const posts = await api.feed(40, scope === "following" ? "following" : scope === "official" ? "official" : "all").then((value) => value.items).catch(() => [] as Post[]);
    const search = submitted ? await api.search(submitted).catch(() => ({ users: [], posts: [], rewards: [] })) : { users: [], posts: [], rewards: [] };
    const directory = tab === "personas" ? await api.directory(submitted).then((value) => value.items).catch(() => [] as User[]) : [];
    const users = submitted ? search.users : directory;
    return { posts: submitted ? search.posts : posts, users, rewards: search.rewards };
  }, [submitted, tab, scope]);
  const posts = useMemo(() => {
    if (!data) return [];
    return tab === "videos" ? data.posts.filter((post) => post.clip_url || post.clip_poster_url) : data.posts;
  }, [data, tab]);
  const replacePost = (post: Post) => setData((current) => current ? { ...current, posts: current.posts.map((item) => item.id === post.id ? post : item) } : current);
  const submit = (event: React.FormEvent) => { event.preventDefault(); setSubmitted(query.trim()); setParams(query.trim() ? { q: query.trim() } : {}); };

  return <div className="pad stack">
    <PageHeader eyebrow="Descubre" title="Explorar" description="Publicaciones, clips y personas reales de la comunidad." />
    <form className="row" onSubmit={submit}><div className="grow" style={{ position: "relative" }}><Ms name="search" size={19} style={{ position: "absolute", left: 12, top: 12, color: "var(--muted-2)" }} /><input className="input" style={{ paddingLeft: 38 }} value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Buscar jugadores, publicaciones o recompensas" /></div><button className="btn btn-primary btn-sm" type="submit">Buscar</button></form>
    <Tabs value={tab} onChange={setTab} items={[{ value: "todo", label: "Todo" }, { value: "publicaciones", label: "Posts" }, { value: "videos", label: "Videos" }, { value: "personas", label: "Personas" }]} />
    <div className="chips"><button className={`chip ${scope === "all" ? "active" : ""}`} onClick={() => setScope("all")}>Todo</button><button className={`chip ${scope === "following" ? "active" : ""}`} onClick={() => setScope("following")}>Siguiendo</button><button className={`chip ${scope === "official" ? "active" : ""}`} onClick={() => setScope("official")}>Oficial</button>{user ? <Link className="chip" to="/directorio">Directorio</Link> : null}</div>
    {loading ? <Loader label="Buscando contenido real..." /> : error ? <ErrorState message={error} onRetry={reload} /> : <>
      {data?.rewards.length && tab !== "personas" ? <section><SectionTitle title="Recompensas relacionadas" /><div className="grid-2">{data.rewards.map((item) => <RewardCard key={item.id} item={item} />)}</div></section> : null}
      {data?.users.length && (tab === "personas" || tab === "todo") ? <section><SectionTitle title="Personas" action={<Link className="link" to="/directorio">Directorio</Link>} /><div className="stack">{data.users.slice(0, 12).map((person) => <UserCard key={person.id} person={person} />)}</div></section> : null}
      {tab !== "personas" ? <section><SectionTitle title={tab === "videos" ? "Clips y videos" : submitted ? `Resultados para “${submitted}”` : scope === "following" ? "Contenido que sigues" : "Publicaciones"} /><div className="stack">{posts.map((post) => <PostCard key={post.id} post={post} onChange={replacePost} onDeleted={(id) => setData((current) => current ? { ...current, posts: current.posts.filter((item) => item.id !== id) } : current)} />)}{!posts.length ? <Empty icon={tab === "videos" ? "videocam" : "search"} title={tab === "videos" ? "Sin clips publicados" : "Sin resultados"} body={scope === "following" ? "Sigue a más jugadores para llenar esta vista." : "Prueba otra búsqueda o vuelve cuando la comunidad publique algo."} /> : null}</div></section> : null}
      {tab === "personas" && !data?.users.length ? <Empty icon="group" title="Sin personas" body="No hay cuentas que coincidan con esa búsqueda." /> : null}
    </>}
  </div>;
}

export function VideosPage() {
  const { data, loading, error, reload, setData } = useAsync(() => api.feed(40, "videos"), []);
  return <div className="pad stack"><PageHeader eyebrow="Clips" title="Videos" description="Clips reales publicados por la comunidad. Sin transmisiones en directo." /><div className="stack">{loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data?.items.length ? data.items.map((post) => <PostCard key={post.id} post={post} onChange={(next) => setData((current) => current ? { ...current, items: current.items.map((item) => item.id === next.id ? next : item) } : current)} />) : <Empty icon="videocam" title="Sin clips todavía" body="Cuando alguien publique un clip aparecerá aquí." />}</div></div>;
}

export function PublicationsPage() {
  const [params] = useSearchParams();
  const scope = params.get("scope") === "official" ? "official" : params.get("scope") === "following" ? "following" : "all";
  const { data, loading, error, reload, setData } = useAsync(() => api.feed(50, scope), [scope]);
  return <div className="pad stack"><PageHeader eyebrow="Comunidad" title={scope === "official" ? "Comunicados oficiales" : "Publicaciones"} description="Todo lo que ves aquí viene del feed real de GRIID." /><div className="stack">{loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data?.items.length ? data.items.map((post) => <PostCard key={post.id} post={post} onChange={(next) => setData((current) => current ? { ...current, items: current.items.map((item) => item.id === next.id ? next : item) } : current)} />) : <Empty icon="dynamic_feed" title="Sin publicaciones" body="Este feed está vacío ahora mismo." />}</div></div>;
}
