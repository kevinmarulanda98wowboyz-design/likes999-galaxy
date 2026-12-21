import { useEffect, useState, type ButtonHTMLAttributes, type CSSProperties, type ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { api, asset, avatarFor, type User } from "../lib/api";
import { useBack } from "../lib/useBack";
import { useSession } from "../lib/session";

export function Ms({ name, size, fill, className = "", style }: { name: string; size?: number; fill?: boolean; className?: string; style?: CSSProperties }) {
  return <span className={`ms ${className}`} style={{ fontSize: size, ...style, fontVariationSettings: fill ? "'FILL' 1" : undefined }} aria-hidden="true">{name}</span>;
}

export function Avatar({ user, size = 40, className = "" }: { user?: Partial<User> | null; size?: number; className?: string }) {
  return <img className={`avatar ${className}`} src={avatarFor(user)} alt={user?.display_name || "Avatar"} width={size} height={size} style={{ width: size, height: size }} loading="lazy" />;
}

export function Button({ children, variant = "primary", size = "md", loading, className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger" | "cyan"; size?: "sm" | "md" | "lg"; loading?: boolean }) {
  return <button className={`btn btn-${variant} btn-${size} ${className}`} disabled={loading || props.disabled} {...props}>{loading ? <span className="spinner" /> : null}{children}</button>;
}

export function Badge({ children, tone = "" }: { children: ReactNode; tone?: "gold" | "blue" | "cyan" | "green" | "danger" | "violet" | "" }) {
  return <span className={`badge ${tone ? `badge-${tone}` : ""}`}>{children}</span>;
}

export function Empty({ icon = "inbox", title, body, action }: { icon?: string; title: string; body?: string; action?: ReactNode }) {
  return <div className="empty"><Ms name={icon} /><strong>{title}</strong>{body ? <p style={{ margin: "5px 0 10px" }}>{body}</p> : null}{action}</div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="error"><Ms name="error" size={18} /><span>{message}</span>{onRetry ? <button type="button" onClick={onRetry}>Reintentar</button> : null}</div>;
}

export function Loader({ label = "Cargando..." }: { label?: string }) {
  return <div className="loader"><span className="spinner" />{label}</div>;
}

export function PageHeader({ eyebrow, title, description, back, action }: { eyebrow?: string; title: string; description?: string; back?: boolean; action?: ReactNode }) {
  const goBack = useBack("/");
  return (
    <div className="page-head">
      <div className="row" style={{ alignItems: "flex-start", minWidth: 0 }}>
        {back ? <button type="button" className="icon-btn" onClick={goBack} aria-label="Volver"><Ms name="arrow_back_ios_new" size={18} /></button> : null}
        <div style={{ minWidth: 0 }}>
          {eyebrow ? <span className="eyebrow">{eyebrow}</span> : null}
          <h1>{title}</h1>
          {description ? <p className="lead" style={{ margin: "4px 0 0" }}>{description}</p> : null}
        </div>
      </div>
      {action ? <div className="row" style={{ flexShrink: 0 }}>{action}</div> : null}
    </div>
  );
}

export function SectionTitle({ title, action }: { title: string; action?: ReactNode }) {
  return <div className="section-title"><h2>{title}</h2>{action}</div>;
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (value: T) => void; items: Array<{ value: T; label: string }> }) {
  return <div className="tabs" role="tablist">{items.map((item) => <button key={item.value} type="button" role="tab" aria-selected={value === item.value} className={value === item.value ? "active" : ""} onClick={() => onChange(item.value)}>{item.label}</button>)}</div>;
}

export function Modal({ open, onClose, title, children, footer }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><div className="modal" role="dialog" aria-modal="true" aria-label={title}><div className="modal-head"><h2>{title}</h2><button className="icon-btn" type="button" onClick={onClose} aria-label="Cerrar"><Ms name="close" size={18} /></button></div><div className="modal-body">{children}</div>{footer ? <div className="modal-foot">{footer}</div> : null}</div></div>;
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (value: boolean) => void; label: string }) {
  return <button type="button" className={`switch ${checked ? "on" : ""}`} onClick={() => onChange(!checked)} aria-pressed={checked} aria-label={label}><span /></button>;
}

export function TopBar() {
  const { user, unread } = useSession();
  return (
    <header className="app-header">
      <div className="app-header-inner">
        <Link to="/" className="brand" aria-label="GRIID inicio"><img src={asset("griid-mark.png?v=20261213c")} alt="GRIID" /><div className="brand-copy"><span className="brand-title">GRIID.online</span><span className="brand-sub">Tu comunidad Free Fire</span></div></Link>
        <div className="header-actions">
          {user ? <>
            <Link className="header-action" to="/notificaciones" aria-label="Notificaciones"><Ms name="notifications" />{unread ? <span className="dot" /> : null}</Link>
            <Link className="header-action" to="/chat" aria-label="Mensajes"><Ms name="chat_bubble" /></Link>
            <Link to="/cuenta" aria-label="Mi perfil"><Avatar user={user} size={34} className="header-avatar" /></Link>
          </> : <Link className="header-login" to="/entrar">Entrar</Link>}
        </div>
      </div>
    </header>
  );
}

const NAV = [
  { to: "/", icon: "sports_esports", label: "Inicio" },
  { to: "/explorar", icon: "explore", label: "Explorar" },
  { to: "/crear", icon: "add", label: "Crear", plus: true },
  { to: "/comunidad", icon: "groups", label: "Comunidad" },
  { to: "/perfiles", icon: "leaderboard", label: "Perfiles" },
];

export function BottomNav() {
  const location = useLocation();
  const active = (to: string) => to === "/" ? location.pathname === "/" : location.pathname === to || location.pathname.startsWith(`${to}/`);
  return (
    <nav className="bottom-nav" aria-label="Navegación inferior">
      <div className="bottom-nav-inner">
        {NAV.map((item) => item.plus ? <Link key={item.to} to={item.to} className="nav-plus" aria-label="Crear contenido"><Ms name="add" /></Link> : <Link key={item.to} to={item.to} className={`nav-item ${active(item.to) ? "active" : ""}`} aria-current={active(item.to) ? "page" : undefined}><Ms name={item.icon} /><span>{item.label}</span></Link>)}
      </div>
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return <div className="app-frame"><TopBar /><main className="app-main">{children}</main><BottomNav /></div>;
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useSession();
  const location = useLocation();
  if (loading) return <Loader label="Comprobando sesión..." />;
  if (!user) {
    const next = `${location.pathname}${location.search}`;
    return <Navigate to={`/entrar?next=${encodeURIComponent(next)}`} replace />;
  }
  return <>{children}</>;
}

export function useAsync<T>(loader: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    loader().then((value) => { if (active) setData(value); }).catch((reason) => { if (active) setError(reason instanceof Error ? reason.message : "No se pudo cargar."); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, loading, error, reload: () => setTick((value) => value + 1), setData };
}

export function money(value?: number | null) {
  return Number(value || 0).toLocaleString("es-CO");
}

export function userLine(user?: Partial<User> | null) {
  if (!user) return "Jugador GRIID";
  return user.handle ? `@${user.handle}` : `@jugador${user.id || ""}`;
}

export function copyText(text: string) {
  return navigator.clipboard?.writeText(text).catch(() => undefined);
}
