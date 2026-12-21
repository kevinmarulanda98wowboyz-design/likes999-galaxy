import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, avatarFor, coverFor, formatDate, type User } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { Avatar, Badge, Button, Empty, ErrorState, Loader, Ms, PageHeader, SectionTitle, money, useAsync } from "../ui";

export function AccountPage() {
  const { user, refresh } = useSession();
  const history = useAsync(() => api.history(), [user?.id]);
  const wallet = useAsync(() => api.wallet(), [user?.id]);
  if (!user) return <Loader />;
  return <div className="stack" style={{ paddingBottom: 12 }}>
    <div className="profile-hero"><div className="cover"><img src={coverFor(user)} alt="" /></div><div className="profile-identity"><Avatar user={user} size={78} /><div className="profile-copy"><h1>{user.display_name} {user.is_verified ? <Badge tone="blue">Verificado</Badge> : null}</h1><p>{user.handle ? `@${user.handle}` : "Jugador GRIID"} · {user.country || "Sin país"}</p></div></div></div>
    <div className="pad stack">
      <div className="row" style={{ justifyContent: "flex-end" }}><Link className="icon-btn" to="/ajustes" aria-label="Ajustes"><Ms name="settings" size={18} /></Link><Link className="btn btn-secondary btn-sm" to="/cuenta/editar"><Ms name="edit" size={15} />Editar</Link></div>
      <div className="card stat-row"><Link className="stat" to={`/u/${user.id}/conexiones?tab=followers`}><strong>{user.followers_count || 0}</strong><span>Seguidores</span></Link><Link className="stat" to={`/u/${user.id}/conexiones?tab=following`}><strong>{user.following_count || 0}</strong><span>Siguiendo</span></Link><div className="stat"><strong>{history.data?.stats.posts ?? 0}</strong><span>Posts</span></div><div className="stat"><strong>{history.data?.stats.likes ?? 0}</strong><span>Likes</span></div></div>
      {user.bio ? <p className="lead">{user.bio}</p> : <div className="alert">Tu ficha aún no tiene biografía. <Link to="/cuenta/editar" style={{ color: "var(--money)" }}>Completar perfil</Link></div>}
      <div className="card card-pad"><div className="between"><div><span className="eyebrow">Saldo real</span><strong style={{ font: "700 26px var(--font-head)", color: "var(--money)" }}>{money(wallet.data?.balance ?? user.credits_balance)} FF</strong></div><Link className="btn btn-primary btn-sm" to="/wallet">Ver wallet</Link></div><div className="divider" /><div className="row" style={{ justifyContent: "space-between" }}><span className="small muted">Movimientos</span><strong className="small">{wallet.data?.ledger.length ?? 0}</strong></div></div>
      <div className="grid-2"><Link to="/planes/vip" className="tile clickable"><Ms name="workspace_premium" /><strong>Planes VIP</strong><small>Starter, Pro y Elite con datos reales</small></Link><Link to="/api-reventa" className="tile clickable"><Ms name="api" /><strong>API Reventa</strong><small>Licencia B2B separada de VIP</small></Link><Link to="/misiones" className="tile clickable"><Ms name="military_tech" /><strong>Misiones</strong><small>Progreso y cobros reales</small></Link><Link to="/historial" className="tile clickable"><Ms name="history" /><strong>Historial</strong><small>Solicitudes, créditos y movimientos</small></Link></div>
      <section className="card card-pad"><SectionTitle title="Actividad" action={<Link className="link" to="/historial">Historial</Link>} />{history.loading ? <Loader /> : history.error ? <ErrorState message={history.error} onRetry={history.reload} /> : <div className="grid-2"><div className="kv"><span>Publicaciones</span><span>{history.data?.stats.posts ?? 0}</span></div><div className="kv"><span>En feed</span><span>{history.data?.stats.in_feed ?? 0}</span></div><div className="kv"><span>Solicitudes</span><span>{history.data?.stats.requests ?? 0}</span></div><div className="kv"><span>Créditos</span><span>{money(history.data?.stats.credits ?? user.credits_balance)}</span></div></div>}</section>
      <section className="card card-pad"><div className="between"><div><strong style={{ font: "700 13px var(--font-head)" }}>Mi cuenta</strong><p className="tiny muted" style={{ margin: "3px 0 0" }}>{user.email || "Email no visible"}</p></div><Badge tone="green">Sesión activa</Badge></div><div className="divider" /><div className="kv"><span>Miembro desde</span><span>{user.created_at ? formatDate(user.created_at) : "—"}</span></div><div className="kv"><span>Privacidad</span><span>{user.is_private ? "Perfil privado" : "Perfil público"}</span></div></section>
      <button className="btn btn-ghost" onClick={async () => { await api.logout(); await refresh(); window.location.assign(`${import.meta.env.BASE_URL}entrar`); }}><Ms name="logout" size={17} />Cerrar sesión</button>
    </div>
  </div>;
}

export function EditProfilePage() {
  const { user, refresh } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const options = useAsync(() => api.accountOptions(), []);
  const [form, setForm] = useState({ display_name: user?.display_name || "", bio: user?.bio || "", country: user?.country || "", play_style: user?.play_style || "", main_mode: user?.main_mode || "", squad: user?.squad || "", game_uid: user?.game_uid || "", is_private: Boolean(user?.is_private) });
  const [avatar, setAvatar] = useState(user?.avatar || "");
  const [cover, setCover] = useState(user?.cover || "");
  const [busy, setBusy] = useState("");
  useEffect(() => { if (user) { setForm({ display_name: user.display_name || "", bio: user.bio || "", country: user.country || "", play_style: user.play_style || "", main_mode: user.main_mode || "", squad: user.squad || "", game_uid: user.game_uid || "", is_private: Boolean(user.is_private) }); setAvatar(user.avatar || ""); setCover(user.cover || ""); } }, [user]);
  if (!user) return <Loader />;

  const image = async (file: File, kind: "avatar" | "cover") => {
    setBusy(kind);
    try { const result = await api.uploadImage(file); if (kind === "avatar") setAvatar(result.url); else setCover(result.url); push(`${kind === "avatar" ? "Avatar" : "Portada"} lista para guardar.`, "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo subir la imagen.", "error"); }
    finally { setBusy(""); }
  };
  const save = async (event: React.FormEvent) => {
    event.preventDefault(); setBusy("save");
    try { await api.updateAccount({ ...form, avatar, cover }); await refresh(); push("Perfil actualizado.", "success"); navigate("/cuenta"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo guardar.", "error"); }
    finally { setBusy(""); }
  };
  return <div className="pad stack"><PageHeader eyebrow="Mi cuenta" title="Editar perfil" description="Los cambios se guardan en tu cuenta real." back /><form className="stack" onSubmit={save}>
    <div className="card card-pad stack"><div className="between"><strong style={{ font: "700 13px var(--font-head)" }}>Imagen de perfil</strong><Avatar user={{ ...user, avatar }} size={52} /></div><input className="input" type="file" accept="image/*" onChange={(event) => { const file = event.target.files?.[0]; if (file) void image(file, "avatar"); }} /><div className="between"><strong style={{ font: "700 13px var(--font-head)" }}>Portada</strong><img src={cover || coverFor(user)} alt="" style={{ width: 100, height: 50, objectFit: "cover", borderRadius: 8 }} /></div><input className="input" type="file" accept="image/*" onChange={(event) => { const file = event.target.files?.[0]; if (file) void image(file, "cover"); }} /></div>
    <div className="card card-pad stack"><div className="field"><label>Nombre público</label><input className="input" value={form.display_name} onChange={(event) => setForm({ ...form, display_name: event.target.value })} maxLength={40} required /></div><div className="field"><label>Biografía</label><textarea className="input" value={form.bio} onChange={(event) => setForm({ ...form, bio: event.target.value })} maxLength={300} placeholder="Cuenta quién eres en Free Fire..." /></div><div className="form-grid"><div className="field"><label>País</label><select className="input" value={form.country} onChange={(event) => setForm({ ...form, country: event.target.value })}><option value="">Sin indicar</option>{(options.data?.countries || []).map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></div><div className="field"><label>UID</label><input className="input" value={form.game_uid} onChange={(event) => setForm({ ...form, game_uid: event.target.value })} inputMode="numeric" /></div><div className="field"><label>Estilo</label><select className="input" value={form.play_style} onChange={(event) => setForm({ ...form, play_style: event.target.value })}><option value="">Sin indicar</option>{(options.data?.play_styles || []).map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></div><div className="field"><label>Modo</label><select className="input" value={form.main_mode} onChange={(event) => setForm({ ...form, main_mode: event.target.value })}><option value="">Sin indicar</option>{(options.data?.main_modes || []).map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></div></div><div className="field"><label>Escuadra</label><input className="input" value={form.squad} onChange={(event) => setForm({ ...form, squad: event.target.value })} maxLength={40} /></div><label className="switch-row"><span><strong className="small">Perfil privado</strong><br /><small className="tiny muted">Solo seguidores y tú podrán ver tus publicaciones.</small></span><input type="checkbox" checked={form.is_private} onChange={(event) => setForm({ ...form, is_private: event.target.checked })} /></label></div>
    <Button type="submit" loading={busy === "save"} size="lg">Guardar cambios</Button>
  </form></div>;
}
