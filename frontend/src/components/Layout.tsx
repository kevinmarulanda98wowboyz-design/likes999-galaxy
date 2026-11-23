import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useSession } from "../lib/session";
import { Icon } from "./Icon";
import { Avatar, Button } from "./UI";

const primary = [
  { to: "/", label: "Inicio", icon: "home", end: true },
  { to: "/comunidad", label: "Comunidad", icon: "users" },
  { to: "/explorar", label: "Explorar", icon: "compass" },
  { to: "/perfiles", label: "Ranking", icon: "trophy" },
  { to: "/torneos", label: "Torneos", icon: "target" },
  { to: "/misiones", label: "Misiones", icon: "flame" }
];

const secondary = [
  { to: "/recompensas", label: "Recompensas", icon: "gift" },
  { to: "/planes", label: "Planes", icon: "crown" },
  { to: "/chat", label: "Mensajes", icon: "chat" },
  { to: "/herramientas", label: "Herramientas", icon: "tools" },
  { to: "/servicios", label: "Servicios", icon: "services" },
  { to: "/soporte", label: "Soporte", icon: "life" }
];

function NavItem({ to, label, icon, end, badge }: { to: string; label: string; icon: string; end?: boolean; badge?: number }) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}>
      <Icon name={icon} size={19} />
      <span>{label}</span>
      {badge ? <span className="nav-badge">{badge > 9 ? "9+" : badge}</span> : null}
    </NavLink>
  );
}

export function Layout() {
  const { user, unread, logout } = useSession();
  const [menuOpen, setMenuOpen] = useState(false);
  const [query, setQuery] = useState("");
  const navigate = useNavigate();
  const location = useLocation();

  const submitSearch = (event: React.FormEvent) => {
    event.preventDefault();
    if (query.trim()) navigate(`/explorar?q=${encodeURIComponent(query.trim())}`);
  };

  return (
    <div className="app-shell">
      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div className="brand-row">
          <Link to="/" className="brand" onClick={() => setMenuOpen(false)}>
            <img src={`${import.meta.env.BASE_URL}assets/stitch/logo.png`} alt="" />
            <span><strong>GRIID</strong><small>2.0</small></span>
          </Link>
          <button className="icon-btn sidebar-close" type="button" onClick={() => setMenuOpen(false)} aria-label="Cerrar menu"><Icon name="x" /></button>
        </div>
        <nav className="nav-main">
          <span className="nav-label">Jugar</span>
          {primary.map((item) => <NavItem key={item.to} {...item} />)}
          <span className="nav-label">Cuenta</span>
          {secondary.map((item) => <NavItem key={item.to} {...item} badge={item.to === "/chat" ? unread : undefined} />)}
        </nav>
        <div className="sidebar-foot">
          {user ? (
            <>
              <Link to={`/u/${user.id}`} className="user-chip" onClick={() => setMenuOpen(false)}>
                <Avatar user={user} size={38} />
                <span><strong>{user.display_name}</strong><small>{user.credits_balance ?? 0} creditos</small></span>
              </Link>
              <div className="side-actions">
                <Link to="/cuenta" className="icon-btn" title="Mi cuenta"><Icon name="user" size={18} /></Link>
                <Link to="/ajustes" className="icon-btn" title="Ajustes"><Icon name="settings" size={18} /></Link>
                <button className="icon-btn" type="button" title="Salir" onClick={() => void logout().then(() => navigate("/entrar", { replace: true }))}><Icon name="logout" size={18} /></button>
              </div>
            </>
          ) : (
            <Link to="/entrar" className="btn btn-primary btn-md" onClick={() => setMenuOpen(false)}>Entrar a GRIID</Link>
          )}
          <Link to="/admin" className="admin-link"><Icon name="admin" size={15} /> Consola admin</Link>
        </div>
      </aside>

      {menuOpen ? <button className="sidebar-scrim" type="button" onClick={() => setMenuOpen(false)} aria-label="Cerrar menu" /> : null}

      <div className="main-shell">
        <header className="topbar">
          <button className="icon-btn menu-btn" type="button" onClick={() => setMenuOpen(true)} aria-label="Abrir menu"><Icon name="menu" /></button>
          <form className="top-search" onSubmit={submitSearch}>
            <Icon name="search" size={18} />
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Buscar jugadores, equipos, publicaciones..." aria-label="Buscar" />
            <kbd>Enter</kbd>
          </form>
          <div className="top-actions">
            <Link to="/notificaciones" className="icon-btn has-badge" aria-label="Notificaciones">
              <Icon name="bell" size={20} />
              {unread ? <span className="dot-badge" /> : null}
            </Link>
            <Link to="/chat" className="icon-btn" aria-label="Mensajes"><Icon name="chat" size={20} /></Link>
            {user ? (
              <Link to="/cuenta" className="top-user"><Avatar user={user} size={34} /></Link>
            ) : (
              <Link to="/entrar" className="btn btn-primary btn-sm">Entrar</Link>
            )}
          </div>
        </header>

        <main className={`page ${location.pathname === "/" ? "page-home" : ""}`}>
          <Outlet />
        </main>

        <nav className="mobile-nav" aria-label="Navegacion principal">
          {[primary[0], primary[1], primary[2], primary[3], { to: "/recompensas", label: "Premios", icon: "gift" }].map((item) => (
            <NavLink key={item.to} to={item.to} end={item.to === "/"} className={({ isActive }) => `mobile-nav-item ${isActive ? "active" : ""}`}>
              <Icon name={item.icon} size={21} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
      </div>
    </div>
  );
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useSession();
  const location = useLocation();
  if (loading) return <div className="page"><div className="loading-block"><span className="spinner" /><span>Verificando sesion...</span></div></div>;
  if (!user) {
    return (
      <div className="auth-gate">
        <span className="auth-gate-icon"><Icon name="lock" size={30} /></span>
        <h2>Necesitas una cuenta</h2>
        <p>Entra o crea tu cuenta para usar esta seccion de GRIID 2.0.</p>
        <div className="auth-gate-actions">
          <Link to={`/entrar?next=${encodeURIComponent(location.pathname)}`} className="btn btn-primary btn-md">Iniciar sesion</Link>
          <Link to={`/entrar?mode=register&next=${encodeURIComponent(location.pathname)}`} className="btn btn-secondary btn-md">Crear cuenta</Link>
        </div>
      </div>
    );
  }
  return <>{children}</>;
}

export function PageActions({ children }: { children: ReactNode }) {
  return <div className="page-actions">{children}</div>;
}

export function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return <Link to={to} className="back-link"><Icon name="arrow" size={16} style={{ transform: "rotate(180deg)" }} /> {children}</Link>;
}

export function AuthCta({ title, body }: { title: string; body: string }) {
  return (
    <div className="auth-cta">
      <div><strong>{title}</strong><p>{body}</p></div>
      <Link to="/entrar" className="btn btn-primary btn-sm">Entrar</Link>
    </div>
  );
}

export function ButtonLink({ to, children, variant = "secondary", icon }: { to: string; children: ReactNode; variant?: string; icon?: string }) {
  return <Link to={to} className={`btn btn-${variant} btn-md`}>{icon ? <Icon name={icon} size={16} /> : null}{children}</Link>;
}

export function UserLine({ name, meta, right }: { name: string; meta?: string; right?: ReactNode }) {
  return <div className="user-line"><div><strong>{name}</strong>{meta ? <small>{meta}</small> : null}</div>{right}</div>;
}

export function Stat({ label, value, icon }: { label: string; value: ReactNode; icon?: string }) {
  return (
    <div className="stat">
      {icon ? <span className="stat-icon"><Icon name={icon} size={17} /></span> : null}
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  );
}
