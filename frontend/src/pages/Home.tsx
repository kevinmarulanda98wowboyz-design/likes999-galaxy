import { Link } from "react-router-dom";
import { api, asset, bannerFor } from "../lib/api";
import { useSession } from "../lib/session";
import { PostCard } from "../components/PostCard";
import { StoryRail } from "../components/StoryRail";
import { Icon } from "../components/Icon";
import { Avatar, Button, Card, Empty, ErrorBox, Progress, Spinner, useAsync } from "../components/UI";

export function HomePage() {
  const { user } = useSession();
  const { data, loading, error, reload } = useAsync(() => api.home(), [user?.id]);

  if (loading) return <Spinner label="Armando tu feed..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudo cargar el inicio."} onRetry={reload} />;

  const mission = data.missions?.categories?.daily;
  const wallet = data.wallet;

  return (
    <div className="home-page">
      <section className="hero">
        <div className="hero-copy">
          <span className="hero-kicker"><span className="live-dot" /> Temporada Alpha · comunidad abierta</span>
          <h1>Tu comunidad.<br /><em>Tu proximo drop.</em></h1>
          <p>Compite, comparte y construye tu reputacion en la red social competitiva de Free Fire. Todo tu progreso, en un solo lugar.</p>
          <div className="hero-actions">
            {user ? (
              <>
                <Link to="/comunidad?compose=1" className="btn btn-primary btn-lg"><Icon name="plus" size={18} /> Publicar ahora</Link>
                <Link to="/torneos" className="btn btn-secondary btn-lg">Ver torneos <Icon name="arrow" size={17} /></Link>
              </>
            ) : (
              <>
                <Link to="/entrar?mode=register" className="btn btn-primary btn-lg">Crear mi cuenta <Icon name="arrow" size={17} /></Link>
                <Link to="/explorar" className="btn btn-secondary btn-lg">Explorar GRIID</Link>
              </>
            )}
          </div>
          <div className="hero-proof">
            <span><strong>17</strong> modulos conectados</span>
            <span><strong>0</strong> datos inventados</span>
            <span><strong>24/7</strong> comunidad</span>
          </div>
        </div>
        <div className="hero-art">
          <img className="hero-banner" src={bannerFor(0)} alt="" />
          <div className="hero-card hero-card-top">
            <span className="mini-label">TU PERFIL</span>
            <div className="hero-profile">
              <Avatar user={user} size={52} />
              <div><strong>{user?.display_name || "Invitado GRIID"}</strong><small>{user ? `${wallet?.balance ?? user.credits_balance ?? 0} creditos` : "Crea tu cuenta gratis"}</small></div>
            </div>
            <div className="hero-bars">
              <Progress value={wallet?.followers || 0} max={Math.max(10, wallet?.followers || 0)} label={`${wallet?.followers || 0} seguidores`} />
              <Progress value={wallet?.following || 0} max={Math.max(10, wallet?.following || 0)} label={`${wallet?.following || 0} siguiendo`} />
            </div>
          </div>
          <div className="hero-card hero-card-bottom">
            <span className="mini-label">MISION DESTACADA</span>
            {mission?.items?.[0] ? (
              <>
                <strong>{mission.items[0].label}</strong>
                <Progress value={mission.items[0].progress} max={mission.items[0].goal} label={`${mission.items[0].progress}/${mission.items[0].goal}`} />
              </>
            ) : <span className="muted small">Entra para ver tus misiones diarias.</span>}
          </div>
        </div>
      </section>

      <StoryRail stories={data.stories} onCreated={reload} />

      <div className="home-grid">
        <div className="home-feed">
          <div className="section-head">
            <div><span className="eyebrow">Feed</span><h2>Lo que esta pasando</h2></div>
            <Link to="/comunidad" className="text-link">Ver comunidad <Icon name="arrow" size={15} /></Link>
          </div>
          {data.feed.length ? data.feed.map((post) => <PostCard key={post.id} post={post} />) : (
            <Empty icon="users" title="El feed esta esperando tu primera publicacion" body="Comparte una victoria, un clip o busca duo. La comunidad se construye entre todos." action={user ? <Link to="/comunidad?compose=1" className="btn btn-primary btn-md">Publicar algo</Link> : <Link to="/entrar" className="btn btn-primary btn-md">Entrar</Link>} />
          )}
        </div>

        <aside className="home-rail">
          <Card className="rail-card wallet-card">
            <div className="rail-head"><span className="eyebrow">Tu economia</span><Icon name="wallet" size={18} /></div>
            <div className="big-number">{wallet?.balance ?? user?.credits_balance ?? 0}</div>
            <p className="muted small">creditos disponibles</p>
            <div className="split-stats">
              <span><strong>{wallet?.followers ?? 0}</strong> seguidores</span>
              <span><strong>{wallet?.following ?? 0}</strong> siguiendo</span>
            </div>
            <Link to="/recompensas" className="btn btn-gold btn-md">Canjear recompensas</Link>
          </Card>

          <Card className="rail-card">
            <div className="rail-head"><span className="eyebrow">Misiones</span><Link to="/misiones" className="text-link">Todas</Link></div>
            {mission ? (
              <div className="rail-missions">
                {mission.items.slice(0, 3).map((item) => (
                  <div className="rail-mission" key={item.key}>
                    <div><strong>{item.label}</strong><small>{item.credits} creditos</small></div>
                    <Progress value={item.progress} max={item.goal} label={`${item.progress}/${item.goal}`} />
                  </div>
                ))}
              </div>
            ) : (
              <div className="rail-empty"><Icon name="flame" size={24} /><p>Entra para reclamar misiones diarias y ganar creditos reales.</p><Link to="/entrar" className="btn btn-secondary btn-sm">Entrar</Link></div>
            )}
          </Card>

          <Card className="rail-card event-card">
            <span className="eyebrow">Evento</span>
            <div className="event-art"><img src={asset("chest.png")} alt="" /></div>
            <h3>Cofre de temporada</h3>
            <p className="muted small">Canjea creditos por marcos, insignias y temas. Sin pagos obligatorios.</p>
            <Link to="/recompensas" className="text-link">Abrir catalogo <Icon name="arrow" size={15} /></Link>
          </Card>

          <Card className="rail-card">
            <div className="rail-head"><span className="eyebrow">Accesos</span></div>
            <div className="quick-links">
              <Link to="/directorio"><Icon name="search" size={17} /> Directorio</Link>
              <Link to="/herramientas"><Icon name="tools" size={17} /> Herramientas</Link>
              <Link to="/servicios"><Icon name="services" size={17} /> Servicios</Link>
              <Link to="/soporte"><Icon name="life" size={17} /> Soporte</Link>
            </div>
          </Card>
        </aside>
      </div>

      {!user ? (
        <section className="join-band">
          <div><span className="eyebrow">GRIID 2.0</span><h2>Tu identidad competitiva empieza aca.</h2><p>Perfil, ranking, creditos, torneos y comunidad. Sin ruido, sin datos falsos.</p></div>
          <Link to="/entrar?mode=register" className="btn btn-primary btn-lg">Crear cuenta gratis</Link>
        </section>
      ) : null}
    </div>
  );
}
