import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type Post, type Reward, type User } from "../lib/api";
import { PostCard } from "../components/PostCard";
import { Icon } from "../components/Icon";
import { Avatar, Card, Empty, ErrorBox, Input, PageHeader, Spinner, Tabs } from "../components/UI";

type Tab = "players" | "posts" | "rewards";

export function ExplorePage() {
  const [params, setParams] = useSearchParams();
  const initial = params.get("q") || "";
  const [query, setQuery] = useState(initial);
  const [tab, setTab] = useState<Tab>("players");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<{ users: User[]; posts: Post[]; rewards: Reward[] } | null>(null);
  const [directory, setDirectory] = useState<User[]>([]);

  useEffect(() => {
    setLoading(true);
    setError("");
    const run = query.trim().length >= 2 ? api.search(query.trim()) : api.directory("", false).then((data) => ({ users: data.items, posts: [], rewards: [] }));
    run.then(setResult).catch((reason) => setError(reason?.message || "No se pudo buscar.")).finally(() => setLoading(false));
  }, [query]);

  useEffect(() => {
    api.directory("", false).then((data) => setDirectory(data.items)).catch(() => setDirectory([]));
  }, []);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setParams(query.trim() ? { q: query.trim() } : {});
  };

  const counts = { players: result?.users.length || 0, posts: result?.posts.length || 0, rewards: result?.rewards.length || 0 };

  return (
    <div>
      <PageHeader eyebrow="Explorar" title="Encuentra tu proximo squad" description="Busca jugadores, equipos, publicaciones y recompensas. Todo dentro de GRIID." />
      <Card className="explore-search">
        <form onSubmit={submit}>
          <Icon name="search" size={20} />
          <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Busca por nombre, equipo o tema..." autoFocus />
          <button type="submit" className="btn btn-primary btn-sm">Buscar</button>
        </form>
        <div className="search-suggestions">
          {["Temporada Alpha", "Duos", "Clips", "Torneos", "Rango"].map((term) => <button type="button" key={term} onClick={() => setQuery(term)}>{term}</button>)}
        </div>
      </Card>

      <div className="explore-grid">
        <div>
          <div className="feed-toolbar">
            <Tabs value={tab} onChange={setTab} items={[{ value: "players", label: `Jugadores ${counts.players}` }, { value: "posts", label: `Publicaciones ${counts.posts}` }, { value: "rewards", label: `Recompensas ${counts.rewards}` }]} />
          </div>
          {loading ? <Spinner label="Buscando..." /> : error ? <ErrorBox message={error} /> : (
            <>
              {tab === "players" ? (
                result?.users.length ? <div className="people-grid">{result.users.map((person) => (
                  <Link to={`/u/${person.id}`} className="person-card" key={person.id}>
                    <Avatar user={person} size={64} />
                    <strong>{person.display_name}</strong>
                    <small>{person.squad || "Jugador GRIID"}</small>
                    <span>{person.followers_count} seguidores</span>
                  </Link>
                ))}</div> : <Empty icon="users" title="Sin jugadores para esa busqueda" body="Prueba con otro nombre o revisa el directorio completo." />
              ) : null}
              {tab === "posts" ? (
                result?.posts.length ? result.posts.map((post) => <PostCard key={post.id} post={post} />) : <Empty icon="message" title="Sin publicaciones" body="Cuando la comunidad hable de ese tema, aparecera aca." />
              ) : null}
              {tab === "rewards" ? (
                result?.rewards.length ? <div className="reward-grid compact">{result.rewards.map((reward) => (
                  <Card className="reward-card" key={reward.id}><span className="eyebrow">{reward.kind}</span><h3>{reward.name}</h3><p>{reward.description}</p><strong>{reward.cost_credits} creditos</strong></Card>
                ))}</div> : <Empty icon="gift" title="Sin recompensas" body="El catalogo se actualiza desde la consola." />
              ) : null}
            </>
          )}
        </div>
        <aside className="explore-rail">
          <Card>
            <div className="rail-head"><span className="eyebrow">Directorio</span><Link to="/directorio" className="text-link">Abrir</Link></div>
            <div className="people-list">
              {directory.slice(0, 6).map((person) => (
                <Link to={`/u/${person.id}`} className="person-row" key={person.id}><Avatar user={person} size={34} /><span><strong>{person.display_name}</strong><small>{person.squad || "GRIID"}</small></span><Icon name="chevron" size={14} /></Link>
              ))}
              {!directory.length ? <p className="muted small">El directorio se llena cuando las cuentas completan su perfil.</p> : null}
            </div>
          </Card>
          <Card className="rail-note"><Icon name="compass" size={22} /><div><strong>Busqueda real</strong><p className="muted small">Los resultados salen de la base de datos de GRIID. No hay perfiles de ejemplo.</p></div></Card>
        </aside>
      </div>
    </div>
  );
}
