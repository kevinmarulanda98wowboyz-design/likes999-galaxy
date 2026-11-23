import { useEffect, useState } from "react";
import { api, setCsrf, formatDate, type Reward, type Ticket, type Tournament, type User } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, PageHeader, Select, Spinner, Tabs, Textarea } from "../components/UI";

type Tab = "overview" | "users" | "reports" | "rewards" | "tournaments" | "tickets" | "audit";

export function AdminPage() {
  const { csrf: userCsrf } = useSession();
  const { push } = useToast();
  const [adminCsrf, setAdminCsrf] = useState("");
  const [login, setLogin] = useState({ username: "admin", password: "" });
  const [checking, setChecking] = useState(true);
  const [tab, setTab] = useState<Tab>("overview");
  const [metrics, setMetrics] = useState<Record<string, number | string | boolean> | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [reports, setReports] = useState<Array<Record<string, unknown>>>([]);
  const [rewards, setRewards] = useState<Reward[]>([]);
  const [tournaments, setTournaments] = useState<Tournament[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [audit, setAudit] = useState<Array<Record<string, unknown>>>([]);
  const [selectedTicket, setSelectedTicket] = useState<Ticket | null>(null);
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [rewardForm, setRewardForm] = useState({ key: "", name: "", description: "", cost_credits: 100, kind: "badge", payload: "", stock: -1, active: true });
  const [tournamentForm, setTournamentForm] = useState({ slug: "", name: "", description: "", mode: "squad", max_participants: 16, starts_at: "", status: "open" });

  useEffect(() => {
    api.adminSession().then((data) => { setAdminCsrf(data.csrf); setCsrf(data.csrf); }).catch(() => setAdminCsrf("")).finally(() => setChecking(false));
    return () => { setCsrf(userCsrf); };
  }, [userCsrf]);

  useEffect(() => {
    if (!adminCsrf) return;
    setCsrf(adminCsrf);
    if (tab === "overview") api.adminMetrics().then(setMetrics).catch((reason) => push(reason.message, "error"));
    if (tab === "users") api.adminUsers(query).then((data) => setUsers(data.items)).catch((reason) => push(reason.message, "error"));
    if (tab === "reports") api.adminReports().then((data) => setReports(data.items)).catch((reason) => push(reason.message, "error"));
    if (tab === "rewards") api.adminRewards().then((data) => setRewards(data.items)).catch((reason) => push(reason.message, "error"));
    if (tab === "tournaments") api.adminTournaments().then((data) => setTournaments(data.items)).catch((reason) => push(reason.message, "error"));
    if (tab === "tickets") api.adminTickets().then((data) => setTickets(data.items)).catch((reason) => push(reason.message, "error"));
    if (tab === "audit") api.adminAudit().then((data) => setAudit(data.items)).catch((reason) => push(reason.message, "error"));
  }, [tab, adminCsrf, query, push]);

  const doLogin = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      const data = await api.adminLogin(login);
      setAdminCsrf(data.csrf);
      setCsrf(data.csrf);
      push("Sesion de administracion iniciada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo entrar.", "error");
    } finally {
      setBusy(false);
    }
  };

  const refresh = () => {
    if (tab === "users") api.adminUsers(query).then((data) => setUsers(data.items));
    if (tab === "reports") api.adminReports().then((data) => setReports(data.items));
    if (tab === "rewards") api.adminRewards().then((data) => setRewards(data.items));
    if (tab === "tournaments") api.adminTournaments().then((data) => setTournaments(data.items));
    if (tab === "tickets") api.adminTickets().then((data) => setTickets(data.items));
    if (tab === "audit") api.adminAudit().then((data) => setAudit(data.items));
    if (tab === "overview") api.adminMetrics().then(setMetrics);
  };

  const moderate = async (id: number, action: string) => {
    try {
      await api.adminModerate(id, { action, hours: 24, reason: "Accion desde consola" });
      push("Cuenta actualizada.", "success");
      refresh();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo moderar.", "error");
    }
  };

  const resolve = async (id: number) => {
    try {
      await api.adminResolveReport(id, { status: "resolved", resolution: "Revisado desde consola" });
      push("Reporte resuelto.", "success");
      refresh();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo resolver.", "error");
    }
  };

  const createReward = async (event: React.FormEvent) => {
    event.preventDefault();
    try {
      await api.adminCreateReward(rewardForm);
      setRewardForm({ key: "", name: "", description: "", cost_credits: 100, kind: "badge", payload: "", stock: -1, active: true });
      push("Recompensa creada.", "success");
      refresh();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo crear.", "error");
    }
  };

  const createTournament = async (event: React.FormEvent) => {
    event.preventDefault();
    try {
      await api.adminCreateTournament({ ...tournamentForm, starts_at: tournamentForm.starts_at || null });
      setTournamentForm({ slug: "", name: "", description: "", mode: "squad", max_participants: 16, starts_at: "", status: "open" });
      push("Torneo creado.", "success");
      refresh();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo crear.", "error");
    }
  };

  const openTicket = async (ticket: Ticket) => {
    try { const data = await api.adminTicket(ticket.id); setSelectedTicket(data.ticket); } catch { setSelectedTicket(ticket); }
  };

  const replyTicket = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedTicket || !reply.trim()) return;
    try {
      const data = await api.adminReplyTicket(selectedTicket.id, reply.trim());
      setSelectedTicket(data.ticket);
      setReply("");
      push("Respuesta enviada.", "success");
      refresh();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo responder.", "error");
    }
  };

  if (checking) return <Spinner label="Verificando consola..." />;
  if (!adminCsrf) {
    return (
      <div className="admin-login">
        <Card>
          <span className="tool-icon"><Icon name="admin" size={26} /></span>
          <h1>Consola GRIID</h1>
          <p className="muted">Acceso reservado al equipo de administracion.</p>
          <form className="stack" onSubmit={doLogin}>
            <Field label="Usuario"><Input value={login.username} onChange={(event) => setLogin((current) => ({ ...current, username: event.target.value }))} autoComplete="username" /></Field>
            <Field label="Contrasena"><Input type="password" value={login.password} onChange={(event) => setLogin((current) => ({ ...current, password: event.target.value }))} autoComplete="current-password" /></Field>
            <Button type="submit" loading={busy}>Entrar a la consola</Button>
          </form>
        </Card>
      </div>
    );
  }

  return (
    <div>
      <PageHeader eyebrow="Administracion" title="Consola de GRIID" description="Moderacion, economia, torneos y soporte. Cada accion queda en la auditoria." actions={<Badge tone="success">Sesion admin</Badge>} />
      <Tabs value={tab} onChange={setTab} items={[{ value: "overview", label: "Resumen" }, { value: "users", label: "Usuarios" }, { value: "reports", label: "Reportes" }, { value: "rewards", label: "Recompensas" }, { value: "tournaments", label: "Torneos" }, { value: "tickets", label: "Tickets" }, { value: "audit", label: "Auditoria" }]} />

      {tab === "overview" && metrics ? (
        <div className="admin-metrics">
          {Object.entries(metrics).filter(([, value]) => typeof value === "number" || typeof value === "string" || typeof value === "boolean").map(([key, value]) => (
            <Card className="metric-card" key={key}><span>{key.replaceAll("_", " ")}</span><strong>{typeof value === "boolean" ? (value ? "Si" : "No") : String(value)}</strong></Card>
          ))}
        </div>
      ) : null}

      {tab === "users" ? (
        <Card className="admin-table-card">
          <div className="admin-toolbar"><Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Buscar por email, nombre o equipo" /><Button size="sm" variant="secondary" onClick={refresh}>Actualizar</Button></div>
          <div className="admin-table">
            {users.map((person) => (
              <div className="admin-row" key={person.id}>
                <span><strong>{person.display_name}</strong><small>{person.email}</small></span>
                <span>{person.is_verified ? "Verificado" : "Normal"}</span>
                <span>{person.muted_until ? "Silenciado" : "Activo"}</span>
                <div className="admin-actions"><button type="button" onClick={() => void moderate(person.id, person.is_verified ? "unverify" : "verify")}>{person.is_verified ? "Quitar verificado" : "Verificar"}</button><button type="button" onClick={() => void moderate(person.id, person.muted_until ? "unmute" : "mute")}>{person.muted_until ? "Quitar silencio" : "Silenciar 24h"}</button></div>
              </div>
            ))}
            {!users.length ? <p className="muted small">Sin usuarios para esa busqueda.</p> : null}
          </div>
        </Card>
      ) : null}

      {tab === "reports" ? (
        <Card className="admin-table-card">
          {reports.length ? reports.map((row) => (
            <div className="admin-row" key={String(row.id)}>
              <span><strong>{String(row.target_type)} #{String(row.target_id)}</strong><small>{String(row.details || row.reason)}</small></span>
              <Badge tone={row.status === "open" ? "accent" : "muted"}>{String(row.status)}</Badge>
              <span>{String(row.created_at || "")}</span>
              {row.status === "open" ? <button type="button" className="text-link" onClick={() => void resolve(Number(row.id))}>Resolver</button> : null}
            </div>
          )) : <Empty icon="shield" title="Sin reportes" body="La comunidad no ha reportado contenido." />}
        </Card>
      ) : null}

      {tab === "rewards" ? (
        <div className="admin-split">
          <Card className="admin-table-card"><div className="rail-head"><span className="eyebrow">Catalogo</span></div>{rewards.map((item) => <div className="admin-row" key={item.id}><span><strong>{item.name}</strong><small>{item.key} · {item.kind}</small></span><span>{item.cost_credits} cr</span><Badge tone={item.active ? "success" : "muted"}>{item.active ? "activo" : "off"}</Badge></div>)}</Card>
          <Card><form className="stack" onSubmit={createReward}><span className="eyebrow">Nueva recompensa</span><Field label="Clave"><Input value={rewardForm.key} onChange={(event) => setRewardForm((current) => ({ ...current, key: event.target.value }))} required /></Field><Field label="Nombre"><Input value={rewardForm.name} onChange={(event) => setRewardForm((current) => ({ ...current, name: event.target.value }))} required /></Field><Field label="Descripcion"><Textarea value={rewardForm.description} onChange={(event) => setRewardForm((current) => ({ ...current, description: event.target.value }))} rows={2} /></Field><div className="form-grid"><Field label="Costo"><Input type="number" value={rewardForm.cost_credits} onChange={(event) => setRewardForm((current) => ({ ...current, cost_credits: Number(event.target.value) }))} /></Field><Field label="Stock"><Input type="number" value={rewardForm.stock} onChange={(event) => setRewardForm((current) => ({ ...current, stock: Number(event.target.value) }))} /></Field></div><Field label="Tipo"><Select value={rewardForm.kind} onChange={(event) => setRewardForm((current) => ({ ...current, kind: event.target.value }))}><option value="badge">Insignia</option><option value="frame">Marco</option><option value="theme">Tema</option></Select></Field><Button type="submit">Crear recompensa</Button></form></Card>
        </div>
      ) : null}

      {tab === "tournaments" ? (
        <div className="admin-split">
          <Card className="admin-table-card"><div className="rail-head"><span className="eyebrow">Torneos</span></div>{tournaments.map((item) => <div className="admin-row" key={item.id}><span><strong>{item.name}</strong><small>{item.slug} · {item.status}</small></span><span>{item.participants}/{item.max_participants}</span><Badge tone="muted">{item.mode}</Badge></div>)}</Card>
          <Card><form className="stack" onSubmit={createTournament}><span className="eyebrow">Nuevo torneo</span><Field label="Slug"><Input value={tournamentForm.slug} onChange={(event) => setTournamentForm((current) => ({ ...current, slug: event.target.value }))} required /></Field><Field label="Nombre"><Input value={tournamentForm.name} onChange={(event) => setTournamentForm((current) => ({ ...current, name: event.target.value }))} required /></Field><Field label="Descripcion"><Textarea value={tournamentForm.description} onChange={(event) => setTournamentForm((current) => ({ ...current, description: event.target.value }))} rows={2} /></Field><div className="form-grid"><Field label="Cupo"><Input type="number" value={tournamentForm.max_participants} onChange={(event) => setTournamentForm((current) => ({ ...current, max_participants: Number(event.target.value) }))} /></Field><Field label="Estado"><Select value={tournamentForm.status} onChange={(event) => setTournamentForm((current) => ({ ...current, status: event.target.value }))}><option value="draft">Borrador</option><option value="open">Abierto</option><option value="live">En vivo</option></Select></Field></div><Field label="Inicio (ISO)"><Input value={tournamentForm.starts_at} onChange={(event) => setTournamentForm((current) => ({ ...current, starts_at: event.target.value }))} placeholder="2026-12-01T20:00:00-05:00" /></Field><Button type="submit">Crear torneo</Button></form></Card>
        </div>
      ) : null}

      {tab === "tickets" ? (
        <div className="admin-split">
          <Card className="admin-table-card"><div className="rail-head"><span className="eyebrow">Tickets</span></div>{tickets.map((ticket) => <button type="button" className={`admin-row ticket-select ${selectedTicket?.id === ticket.id ? "active" : ""}`} key={ticket.id} onClick={() => void openTicket(ticket)}><span><strong>#{ticket.id} {ticket.subject}</strong><small>{ticket.author.display_name} · {formatDate(ticket.updated_at)}</small></span><Badge tone={ticket.status === "open" ? "accent" : "muted"}>{ticket.status}</Badge></button>)}</Card>
          <Card>{selectedTicket ? <div className="stack"><div className="rail-head"><span className="eyebrow">Ticket #{selectedTicket.id}</span><Badge tone="accent">{selectedTicket.status}</Badge></div><div className="ticket-thread">{(selectedTicket.messages || []).map((message) => <div className={`ticket-message ${message.is_staff ? "staff" : ""}`} key={message.id}><strong>{message.is_staff ? "Soporte" : message.author?.display_name || "Usuario"}</strong><p>{message.body}</p><small>{formatDate(message.created_at)}</small></div>)}</div><form className="comment-form" onSubmit={replyTicket}><Input value={reply} onChange={(event) => setReply(event.target.value)} placeholder="Respuesta de soporte..." /><Button type="submit" size="sm">Responder</Button></form></div> : <p className="muted small">Elige un ticket para responder.</p>}</Card>
        </div>
      ) : null}

      {tab === "audit" ? (
        <Card className="admin-table-card">{audit.map((row) => <div className="admin-row" key={String(row.id)}><span><strong>{String(row.action)}</strong><small>{String(row.target_type)} #{String(row.target_id || "-")} · {String(row.detail || "")}</small></span><span>{String(row.created_at || "")}</span></div>)}</Card>
      ) : null}
    </div>
  );
}
