import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { Badge, Button, Loader, Ms, PageHeader, Switch } from "../ui";

const rows = [
  { to: "/cuenta/editar", icon: "person", title: "Cuenta y perfil", sub: "Nombre, bio, avatar, portada y ficha" },
  { to: "/seguridad", icon: "lock", title: "Seguridad", sub: "Contraseña y acceso de la cuenta" },
  { to: "/ajustes/privacidad", icon: "visibility_off", title: "Privacidad", sub: "Quién puede ver tu contenido" },
  { to: "/ajustes/notificaciones", icon: "notifications", title: "Notificaciones", sub: "Estado real de las alertas" },
  { to: "/ajustes/apariencia", icon: "palette", title: "Apariencia", sub: "Tema visual de GRIID" },
  { to: "/planes/vip", icon: "workspace_premium", title: "Planes VIP", sub: "Starter, Pro y Elite" },
  { to: "/api-reventa", icon: "api", title: "API Reventa", sub: "Licencia y consumo B2B" },
  { to: "/soporte", icon: "support_agent", title: "Ayuda y soporte", sub: "Tickets y estado de atención" },
];

export function SettingsPage() {
  const { user, logout } = useSession();
  const navigate = useNavigate();
  const { push } = useToast();
  if (!user) return <Loader />;
  const signOut = async () => { if (!window.confirm("¿Cerrar sesión en este dispositivo?")) return; await logout(); push("Sesión cerrada.", "success"); navigate("/entrar"); };
  return <div className="pad stack"><PageHeader eyebrow="Mi cuenta" title="Ajustes" description="Configuración real de tu cuenta GRIID." back /><div className="card card-pad row"><img className="avatar" src={user.avatar || "/v2/assets/stitch/avatar-1-sm.jpg"} alt="" width={48} height={48} /><div className="list-main"><strong>{user.display_name}</strong><small>{user.email || "Cuenta GRIID"} · {user.is_private ? "Privada" : "Pública"}</small></div><Badge tone="green">Activa</Badge></div><div className="card card-pad">{rows.map((row) => <Link to={row.to} className="menu-row" key={row.to}><Ms name={row.icon} /><div className="list-main"><strong>{row.title}</strong><small>{row.sub}</small></div><Ms name="chevron_right" className="chev" /></Link>)}</div><button type="button" className="btn btn-ghost" onClick={() => void signOut()}><Ms name="logout" size={17} />Cerrar sesión</button><div className="alert">Las preferencias que no tienen soporte en el backend se muestran como no configuradas. No fingimos guardar ajustes que no existen.</div></div>;
}

export function PrivacyPage() {
  const { user, refresh } = useSession();
  const { push } = useToast();
  const [busy, setBusy] = useState(false);
  if (!user) return <Loader />;
  const toggle = async (value: boolean) => {
    setBusy(true);
    try { await api.updateAccount({ is_private: value }); await refresh(); push(value ? "Perfil privado activado." : "Perfil público activado.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo actualizar.", "error"); }
    finally { setBusy(false); }
  };
  return <div className="pad stack"><PageHeader eyebrow="Ajustes" title="Privacidad" description="Controla la visibilidad de tu perfil." back /><div className="card card-pad"><div className="switch-row"><div><strong className="small">Perfil privado</strong><p className="tiny muted" style={{ margin: "3px 0 0" }}>Solo tus seguidores y tú podréis ver tus publicaciones.</p></div><Switch checked={Boolean(user.is_private)} onChange={(value) => void toggle(value)} label="Perfil privado" /></div>{busy ? <Loader label="Guardando..." /> : null}</div><div className="card card-pad"><div className="kv"><span>Seguidores</span><span>{user.followers_count || 0}</span></div><div className="kv"><span>Siguiendo</span><span>{user.following_count || 0}</span></div><div className="kv"><span>Perfil</span><span>{user.is_private ? "Privado" : "Público"}</span></div></div><div className="alert">El backend solo persiste la visibilidad del perfil. Listas de bloqueo y permisos por publicación no están disponibles todavía.</div></div>;
}

export function NotificationPrefsPage() {
  return <div className="pad stack"><PageHeader eyebrow="Ajustes" title="Notificaciones" description="Estado del sistema de alertas." back /><div className="card card-pad"><div className="menu-row"><Ms name="notifications_active" /><div className="list-main"><strong>Centro de notificaciones</strong><small>Menciones, comentarios, seguidores y actividad.</small></div><Link className="btn btn-secondary btn-sm" to="/notificaciones">Abrir</Link></div><div className="menu-row"><Ms name="mark_email_read" /><div className="list-main"><strong>Alertas por email</strong><small>No configuradas en este entorno.</small></div><Badge>No disponible</Badge></div><div className="menu-row"><Ms name="phone_iphone" /><div className="list-main"><strong>Push del navegador</strong><small>Requiere permiso y backend de suscripción.</small></div><Badge>No disponible</Badge></div></div><div className="alert alert-warn">No hay endpoints de preferencias de notificaciones. No mostramos interruptores que no guarden nada.</div></div>;
}

export function AppearancePage() {
  return <div className="pad stack"><PageHeader eyebrow="Ajustes" title="Apariencia" description="Identidad visual de GRIID 2.0." back /><div className="card card-pad"><div className="menu-row"><Ms name="dark_mode" /><div className="list-main"><strong>Tema oscuro táctico</strong><small>Diseño Stitch aprobado, con oro, cian y violeta.</small></div><Badge tone="gold">Activo</Badge></div><div className="menu-row"><Ms name="text_fields" /><div className="list-main"><strong>Tipografías</strong><small>Space Grotesk para titulares, Outfit para lectura.</small></div><Badge>Stitch</Badge></div></div><div className="alert">El tema es fijo en esta versión. No se ofrece un selector que no tenga persistencia real.</div></div>;
}

export function SecurityPage() {
  const { user } = useSession();
  const { push } = useToast();
  const [form, setForm] = useState({ current_password: "", new_password: "", confirm: "" });
  const [busy, setBusy] = useState(false);
  if (!user) return <Loader />;
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (form.new_password.length < 8) { push("La nueva contraseña debe tener al menos 8 caracteres.", "info"); return; }
    if (form.new_password !== form.confirm) { push("Las contraseñas no coinciden.", "info"); return; }
    setBusy(true);
    try { await api.changePassword({ current_password: form.current_password, new_password: form.new_password }); setForm({ current_password: "", new_password: "", confirm: "" }); push("Contraseña actualizada.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo cambiar la contraseña.", "error"); }
    finally { setBusy(false); }
  };
  return <div className="pad stack"><PageHeader eyebrow="Ajustes" title="Seguridad" description="Protege el acceso a tu cuenta." back /><div className="card card-pad"><div className="kv"><span>Email de acceso</span><span>{user.email || "No visible"}</span></div><div className="kv"><span>Sesión</span><span>Cookie firmada</span></div><div className="kv"><span>Verificación</span><span>{user.is_verified ? "Cuenta verificada" : "Sin verificación"}</span></div></div><form className="card card-pad stack" onSubmit={submit}><span className="eyebrow">Cambiar contraseña</span><div className="field"><label>Contraseña actual</label><input className="input" type="password" autoComplete="current-password" value={form.current_password} onChange={(event) => setForm({ ...form, current_password: event.target.value })} required /></div><div className="field"><label>Nueva contraseña</label><input className="input" type="password" autoComplete="new-password" value={form.new_password} onChange={(event) => setForm({ ...form, new_password: event.target.value })} minLength={8} required /></div><div className="field"><label>Repetir nueva contraseña</label><input className="input" type="password" autoComplete="new-password" value={form.confirm} onChange={(event) => setForm({ ...form, confirm: event.target.value })} minLength={8} required /></div><Button type="submit" loading={busy}>Actualizar contraseña</Button></form><div className="alert">La gestión de sesiones activas y la recuperación automática por email no están implementadas en este backend. No mostramos una lista falsa de dispositivos.</div></div>;
}
