import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, avatarFor, relative, type ChatMessage, type Conversation, type User } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { Avatar, Empty, ErrorState, Loader, Ms, PageHeader, useAsync } from "../ui";

export function ChatPage() {
  const { id } = useParams();
  const conversationId = id ? Number(id) : null;
  const { user } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const conversations = useAsync(() => api.conversations(), []);
  const messages = useAsync(() => conversationId ? api.messages(conversationId) : Promise.resolve({ conversation: null as Conversation | null, items: [] as ChatMessage[] }), [conversationId]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<User[]>([]);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!conversationId) return;
    void api.readConversation(conversationId).catch(() => undefined);
    const timer = window.setInterval(() => { void api.messages(conversationId).then(messages.setData).catch(() => undefined); void api.conversations().then(conversations.setData).catch(() => undefined); }, 5000);
    return () => window.clearInterval(timer);
  }, [conversationId, conversations.setData, messages.setData]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages.data?.items.length]);
  useEffect(() => {
    if (!search.trim()) { setResults([]); return; }
    const timer = window.setTimeout(() => { void api.userSearch(search.trim()).then((data) => setResults(data.items)).catch(() => setResults([])); }, 250);
    return () => window.clearTimeout(timer);
  }, [search]);

  const openUser = async (person: User) => {
    try { const result = await api.startConversation(person.id); setSearch(""); setResults([]); navigate(`/chat/${result.conversation.id}`); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo abrir el chat.", "error"); }
  };
  const send = async (event: React.FormEvent) => {
    event.preventDefault(); if (!conversationId || !text.trim()) return; setBusy(true);
    try { const result = await api.sendMessage(conversationId, text.trim(), undefined, undefined, undefined, messages.data?.conversation?.other.id); setText(""); messages.setData((current) => current ? { ...current, items: [...current.items, result.message] } : current); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo enviar.", "error"); }
    finally { setBusy(false); }
  };

  if (conversationId) {
    const conversation = messages.data?.conversation;
    return <div className="pad stack" style={{ paddingBottom: 12 }}><PageHeader eyebrow="Mensajes" title={conversation?.other.display_name || "Conversación"} description={conversation ? `@${conversation.other.handle || conversation.other.id}` : "Chat privado"} back action={<Link className="icon-btn" to="/chat" aria-label="Lista de chats"><Ms name="list" size={18} /></Link>} />{messages.loading ? <Loader /> : messages.error ? <ErrorState message={messages.error} onRetry={messages.reload} /> : <div className="card card-pad stack" style={{ minHeight: 360 }}>{messages.data?.items.length ? messages.data.items.map((message) => <div key={message.id} style={{ alignSelf: message.mine ? "flex-end" : "flex-start", maxWidth: "84%" }}><div className="row" style={{ justifyContent: message.mine ? "flex-end" : "flex-start", marginBottom: 3 }}><small className="tiny muted">{message.mine ? "Tú" : conversation?.other.display_name || "Jugador"} · {relative(message.created_at)}</small></div><div className={message.mine ? "btn btn-primary" : "btn btn-secondary"} style={{ display: "block", textAlign: "left", whiteSpace: "pre-wrap", padding: "9px 11px", fontWeight: 400 }}>{message.body}</div></div>) : <Empty icon="chat_bubble" title="Sin mensajes" body="Escribe el primero." />}<div ref={endRef} /></div>}<form className="row" onSubmit={send}><input className="input grow" value={text} onChange={(event) => setText(event.target.value)} placeholder="Escribe un mensaje..." /><button className="btn btn-primary" type="submit" disabled={busy}><Ms name="send" size={17} /></button></form></div>;
  }

  return <div className="pad stack"><PageHeader eyebrow="Mensajes" title="Chat" description="Conversaciones privadas reales." /><div className="row"><input className="input grow" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Buscar jugador para iniciar un chat" /><Ms name="search" /></div>{results.length ? <div className="card card-pad">{results.map((person) => <button type="button" className="menu-row" key={person.id} onClick={() => void openUser(person)} style={{ width: "100%", background: "transparent", border: 0, textAlign: "left" }}><img className="avatar" src={avatarFor(person)} alt="" width={36} height={36} /><div className="list-main"><strong>{person.display_name}</strong><small>@{person.handle || person.id}</small></div><Ms name="chat_bubble" /></button>)}</div> : null}{conversations.loading ? <Loader /> : conversations.error ? <ErrorState message={conversations.error} onRetry={conversations.reload} /> : conversations.data?.items.length ? <div className="stack">{conversations.data.items.map((conversation) => <Link to={`/chat/${conversation.id}`} className="card card-pad row" key={conversation.id}><Avatar user={conversation.other} size={44} /><div className="list-main"><strong>{conversation.other.display_name}</strong><small>{conversation.last_message?.body || "Conversación iniciada"}</small></div><div style={{ textAlign: "right" }}><small className="tiny muted">{conversation.last_message ? relative(conversation.last_message.created_at) : ""}</small>{conversation.unread ? <BadgeDot count={conversation.unread} /> : null}</div></Link>)}</div> : <Empty icon="chat_bubble" title="Sin conversaciones" body={user ? "Busca a un jugador para iniciar un chat." : "Inicia sesión para ver tus mensajes."} />}</div>;
}

function BadgeDot({ count }: { count: number }) {
  return <span className="badge badge-gold" style={{ marginLeft: 6 }}>{count}</span>;
}
