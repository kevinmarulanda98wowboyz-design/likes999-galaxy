import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, formatDate, relative, type ChatMessage, type Conversation, type User } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Avatar, Button, Card, Empty, ErrorBox, Input, PageHeader, Spinner, useAsync } from "../components/UI";

export function ChatPage() {
  const { user } = useSession();
  const { id } = useParams();
  const navigate = useNavigate();
  const { push } = useToast();
  const conversationId = id ? Number(id) : 0;
  const list = useAsync(() => user ? api.conversations() : Promise.resolve({ items: [] as Conversation[] }), [user?.id]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [people, setPeople] = useState<User[]>([]);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!conversationId) { setMessages([]); setConversation(null); return; }
    api.messages(conversationId).then((data) => { setConversation(data.conversation); setMessages(data.items); void api.readConversation(conversationId); }).catch((reason) => push(reason?.message || "No se pudo abrir el chat.", "error"));
  }, [conversationId, push]);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  useEffect(() => {
    if (query.trim().length < 2) { setPeople([]); return; }
    const timer = window.setTimeout(() => { api.userSearch(query).then((data) => setPeople(data.items)).catch(() => setPeople([])); }, 250);
    return () => window.clearTimeout(timer);
  }, [query]);

  if (!user) return <div className="auth-gate"><Icon name="lock" size={30} /><h2>Entra para ver tus mensajes</h2><Link to="/entrar" className="btn btn-primary btn-md">Entrar</Link></div>;

  const start = async (person: User) => {
    try {
      const result = await api.startConversation(person.id);
      setQuery("");
      setPeople([]);
      navigate(`/chat/${result.conversation.id}`);
      await list.reload();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo abrir el chat.", "error");
    }
  };

  const send = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!conversationId || !body.trim()) return;
    setBusy(true);
    try {
      const result = await api.sendMessage(conversationId, body.trim(), undefined, undefined, undefined, conversation?.other.id);
      setMessages((current) => [...current, { ...result.message, mine: true, sender_id: user.id }]);
      setBody("");
      await list.reload();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo enviar.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader eyebrow="Mensajes" title="Tu squad, en privado" description="Conversaciones directas entre jugadores de GRIID." />
      <div className="chat-layout">
        <Card className="chat-list">
          <div className="chat-search"><Icon name="search" size={17} /><Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Buscar jugador..." /></div>
          {people.length ? <div className="chat-people">{people.map((person) => <button type="button" key={person.id} onClick={() => void start(person)}><Avatar user={person} size={34} /><span><strong>{person.display_name}</strong><small>{person.squad || "GRIID"}</small></span><Icon name="plus" size={15} /></button>)}</div> : null}
          {list.loading ? <Spinner label="Cargando chats..." /> : list.error ? <ErrorBox message={list.error} onRetry={list.reload} /> : list.data?.items.length ? (
            <div className="conversation-list">
              {list.data.items.map((conversation) => (
                <Link to={`/chat/${conversation.id}`} className={`conversation-row ${conversationId === conversation.id ? "active" : ""}`} key={conversation.id}>
                  <Avatar user={conversation.other} size={42} />
                  <span><strong>{conversation.other.display_name}</strong><small>{conversation.last_message?.body || "Sin mensajes"}</small></span>
                  <span className="conversation-meta">{conversation.unread ? <b>{conversation.unread}</b> : null}<small>{relative(conversation.updated_at)}</small></span>
                </Link>
              ))}
            </div>
          ) : <Empty icon="chat" title="Sin conversaciones" body="Busca a un jugador y abre el primer mensaje." />}
        </Card>

        <Card className="chat-panel">
          {conversation ? (
            <>
              <div className="chat-head"><Avatar user={conversation.other} size={40} /><div><strong>{conversation.other.display_name}</strong><small>{conversation.other.squad || "Jugador GRIID"}</small></div><Link to={`/u/${conversation.other.id}`} className="icon-btn"><Icon name="user" size={18} /></Link></div>
              <div className="chat-messages">
                {messages.map((message) => <div className={`chat-bubble ${message.mine ? "mine" : ""}`} key={message.id}><p>{message.body}</p><small>{formatDate(message.created_at)}</small></div>)}
                {!messages.length ? <p className="muted small center">Todavia no hay mensajes. Rompe el hielo.</p> : null}
                <div ref={endRef} />
              </div>
              <form className="chat-composer" onSubmit={send}><Input value={body} onChange={(event) => setBody(event.target.value)} placeholder="Escribe un mensaje..." maxLength={2000} /><Button type="submit" loading={busy} icon="send">Enviar</Button></form>
            </>
          ) : <div className="chat-empty"><Icon name="chat" size={36} /><h3>Elige una conversacion</h3><p>O busca un jugador para empezar.</p></div>}
        </Card>
      </div>
    </div>
  );
}
