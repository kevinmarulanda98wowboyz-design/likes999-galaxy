import { Link, useNavigate } from "react-router-dom";
import { api, avatarFor, relative, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { PostCard } from "../PostCard";
import { StoryRail } from "../StoryRail";
import { Badge, Empty, ErrorState, Loader, Ms, SectionTitle, money, useAsync } from "../ui";

export function HomePage() {
  const { user } = useSession();
  const navigate = useNavigate();
  const { data, loading, error, reload, setData } = useAsync(() => api.home(), [user?.id]);
  if (loading) return <Loader label="Abriendo GRIID..." />;
  if (error || !data) return <div className="pad"><ErrorState message={error || "No se pudo cargar el inicio."} onRetry={reload} /></div>;

  const official = data.feed.filter((post) => post.author.is_verified);
  const hero = official[0];
  const missionCategory = data.missions?.categories[data.missions.order[0]];
  const replacePost = (post: Post) => setData((current) => current ? { ...current, feed: current.feed.map((item) => item.id === post.id ? post : item) } : current);

  return (
    <div className="pad stack">
      <div className="between" style={{ paddingTop: 4 }}>
        <div><span className="eyebrow">Temporada 38 · activa</span><h1 style={{ margin: 0, font: "700 24px/1.05 var(--font-head)" }}>Comunidad GRIID</h1></div>
        {user ? <Link to="/wallet" className="card-soft row" style={{ padding: "7px 10px", color: "var(--gold)" }}><Ms name="monetization_on" size={18} /><strong style={{ font: "700 12px var(--font-head)" }}>{money(user.credits_balance)} FF</strong></Link> : <Link to="/explorar" className="btn btn-secondary btn-sm">Explorar</Link>}
      </div>

      {hero ? <Link to={`/posts/${hero.id}`} className="hero"><img src={hero.media_url || "/v2/assets/stitch/banner-1.png"} alt="" /><div className="hero-copy"><span className="badge badge-gold">Comunicado oficial</span><h2>{hero.body || "Novedades de GRIID"}</h2><p>{relative(hero.created_at)} · información verificada de la comunidad</p><span className="btn btn-primary btn-sm" style={{ alignSelf: "flex-start" }}>Leer comunicado <Ms name="arrow_forward" size={15} /></span></div></Link> : <div className="card card-pad"><Empty icon="campaign" title="Sin comunicados oficiales" body="Cuando el equipo publique una novedad verificada aparecerá aquí." /></div>}

      <section>
        <SectionTitle title="Historias de escuadra" action={<Link className="link" to="/perfiles">Ver todas</Link>} />
        <StoryRail stories={data.stories} onCreate={() => navigate("/crear?tab=historia")} />
      </section>

      <section className="grid-2">
        <Link to="/misiones" className="tile clickable"><Ms name="military_tech" /><strong>Misiones</strong><small>{missionCategory ? `${missionCategory.done}/${missionCategory.total} completadas en ${missionCategory.label}` : "Inicia sesión para ver tu progreso real"}</small></Link>
        <Link to="/torneos" className="tile clickable"><Ms name="emoji_events" /><strong>Torneos</strong><small>Cartelera y registro de escuadras</small></Link>
        <Link to="/recompensas" className="tile clickable"><Ms name="redeem" /><strong>Recompensas</strong><small>Canjea créditos reales por beneficios</small></Link>
        <Link to="/herramientas" className="tile clickable"><Ms name="build" /><strong>Herramientas</strong><small>UID, nick, ping y caché</small></Link>
      </section>

      {user && data.notifications.length ? <section><SectionTitle title="Para ti" action={<Link className="link" to="/notificaciones">Abrir centro</Link>} /><div className="card card-pad">{data.notifications.slice(0, 3).map((item) => <Link to={item.link || "/notificaciones"} className="list-row" key={item.id}><Ms name={item.kind === "seguidor" ? "person_add" : item.kind === "comentario" ? "chat_bubble" : "notifications"} /><div className="list-main"><strong>{item.title}</strong><p>{item.body}</p></div>{!item.read ? <span className="badge badge-gold">Nueva</span> : null}</Link>)}</div></section> : null}

      <section>
        <SectionTitle title="Comunicados y campañas" action={<Link className="link" to="/publicaciones?scope=official">Ver todos</Link>} />
        <div className="stack">{official.slice(1, 4).map((post) => <PostCard key={post.id} post={post} onChange={replacePost} onDeleted={(id) => setData((current) => current ? { ...current, feed: current.feed.filter((item) => item.id !== id) } : current)} />)}</div>
        {official.length <= 1 ? <Empty icon="campaign" title="Sin más comunicados" body="No inventamos anuncios: las novedades aparecerán cuando el equipo las publique." /> : null}
      </section>

      {!user ? <div className="alert"><strong>Estás explorando como invitado.</strong> Inicia sesión para publicar, comentar, guardar y usar el chat. <Link to="/entrar" style={{ color: "var(--gold)", fontWeight: 700 }}>Entrar</Link></div> : null}
      <div className="tiny" style={{ textAlign: "center", color: "var(--muted-2)", padding: "4px 0 10px" }}><img src={avatarFor(user)} alt="" width={18} height={18} className="avatar" style={{ verticalAlign: "middle", marginRight: 5 }} /> GRIID 2.0 · Free Fire · datos reales, sin cifras de demostración</div>
    </div>
  );
}
