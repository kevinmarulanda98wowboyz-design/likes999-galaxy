import { useState } from "react";
import { api, formatDate, type Ticket } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, Textarea, useAsync } from "../components/UI";

export function SupportPage() {
  const { user } = useSession();
  const { push } = useToast();
  const status = useAsync(() => api.supportStatus(), []);
  const tickets = useAsync(() => user ? api.tickets() : Promise.resolve({ items: [] as Ticket[] }), [user?.id]);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<Ticket | null>(null);
  const [form, setForm] = useState({ subject: "", category: "general", priority: "normal", body: "" });
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await api.createTicket(form);
      setForm({ subject: "", category: "general", priority: "normal", body: "" });
      setCreating(false);
      setSelected(result.ticket);
      await tickets.reload();
      push("Ticket creado. Soporte lo revisara.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo crear el ticket.", "error");
    } finally {
      setBusy(false);
    }
  };

  const open = async (ticket: Ticket) => {
    try {
      const result = await api.ticket(ticket.id);
      setSelected(result.ticket);
    } catch {
      setSelected(ticket);
    }
  };

  const sendReply = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selected || !reply.trim()) return;
    setBusy(true);
    try {
      const result = await api.replyTicket(selected.id, reply.trim());
      setSelected(result.ticket);
      setReply("");
      await tickets.reload();
      push("Respuesta enviada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo responder.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader eyebrow="Soporte" title="Estamos para ayudarte" description="Tickets con seguimiento y respuesta del equipo. Sin bots que prometen resolverlo todo." actions={user ? <Button size="sm" icon="plus" onClick={() => setCreating(true)}>Nuevo ticket</Button> : <span className="muted small">Entra para abrir un ticket</span>} />
      <div className="support-status">
        {status.data?.channels.map((channel) => (
          <Card className="channel-card" key={channel.key}>
            <span className={`status-dot ${channel.available ? "ok" : "off"}`} />
            <div><strong>{channel.label}</strong><small>{channel.available ? "Disponible" : channel.reason || "No disponible"}</small></div>
          </Card>
        ))}
      </div>

      {!user ? <div className="auth-cta"><div><strong>¿Necesitas ayuda con tu cuenta?</strong><p>Entra para abrir un ticket y seguir su estado.</p></div><a href="/entrar" className="btn btn-primary btn-sm">Entrar</a></div> : null}
      {user ? (
        tickets.loading ? <Spinner label="Cargando tickets..." /> : tickets.error ? <ErrorBox message={tickets.error} onRetry={tickets.reload} /> : tickets.data?.items.length ? (
          <Card className="ticket-list">
            {tickets.data.items.map((ticket) => (
              <button type="button" className="ticket-row" key={ticket.id} onClick={() => void open(ticket)}>
                <span className="ticket-icon"><Icon name="life" size={20} /></span>
                <span><strong>#{ticket.id} · {ticket.subject}</strong><small>{ticket.category} · {formatDate(ticket.updated_at)}</small></span>
                <Badge tone={ticket.status === "open" ? "accent" : ticket.status === "closed" ? "muted" : "success"}>{ticket.status}</Badge>
                <Icon name="chevron" size={16} />
              </button>
            ))}
          </Card>
        ) : <Empty icon="life" title="No tienes tickets abiertos" body="Si algo no funciona, abre un ticket y te responderemos desde la consola." action={<Button size="sm" onClick={() => setCreating(true)}>Abrir ticket</Button>} />
      ) : null}

      <Modal open={creating} onClose={() => setCreating(false)} title="Nuevo ticket de soporte">
        <form className="stack" onSubmit={create}>
          <Field label="Asunto"><Input value={form.subject} onChange={(event) => setForm((current) => ({ ...current, subject: event.target.value }))} maxLength={120} required /></Field>
          <div className="form-grid">
            <Field label="Categoria"><Select value={form.category} onChange={(event) => setForm((current) => ({ ...current, category: event.target.value }))}><option value="general">General</option><option value="cuenta">Cuenta</option><option value="pagos">Pagos</option><option value="torneos">Torneos</option><option value="contenido">Contenido</option></Select></Field>
            <Field label="Prioridad"><Select value={form.priority} onChange={(event) => setForm((current) => ({ ...current, priority: event.target.value }))}><option value="normal">Normal</option><option value="high">Alta</option><option value="urgent">Urgente</option></Select></Field>
          </div>
          <Field label="Mensaje"><Textarea rows={5} value={form.body} onChange={(event) => setForm((current) => ({ ...current, body: event.target.value }))} maxLength={2000} required /></Field>
          <Button type="submit" loading={busy}>Enviar ticket</Button>
        </form>
      </Modal>

      <Modal open={Boolean(selected)} onClose={() => setSelected(null)} title={selected ? `Ticket #${selected.id}` : "Ticket"}>
        {selected ? (
          <div className="ticket-detail">
            <div className="ticket-detail-head"><div><strong>{selected.subject}</strong><small>{selected.category} · {selected.status}</small></div><Badge tone="accent">{selected.priority}</Badge></div>
            <div className="ticket-thread">
              {(selected.messages || []).map((message) => (
                <div className={`ticket-message ${message.is_staff ? "staff" : ""}`} key={message.id}>
                  <strong>{message.is_staff ? "Soporte GRIID" : message.author?.display_name || "Tu"}</strong>
                  <p>{message.body}</p>
                  <small>{formatDate(message.created_at)}</small>
                </div>
              ))}
            </div>
            {selected.status !== "closed" ? <form className="comment-form" onSubmit={sendReply}><Input value={reply} onChange={(event) => setReply(event.target.value)} placeholder="Escribe una respuesta..." /><Button type="submit" size="sm" loading={busy}>Enviar</Button></form> : null}
          </div>
        ) : null}
      </Modal>
    </div>
  );
}
