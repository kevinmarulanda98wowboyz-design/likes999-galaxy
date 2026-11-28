import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  avatarFor,
  relative,
  type ChatMessage,
  type Conversation,
  type Space,
  type SpaceMember,
  type SpaceMessage
} from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge,
  GriidButton,
  GriidCard,
  GriidChip,
  GriidSearchBar,
  GriidSkeleton
} from "../../design-system";
import styles from "./MessagesPage.module.css";

type ConversationFilter = "all" | "unread";
type ThreadData = { conversation: Conversation; items: ChatMessage[] };
type SpaceThreadData = { space: Space; items: SpaceMessage[] };

function errorMessage(error: unknown, fallback: string): string {
  const message = error instanceof Error ? error.message : "";
  if (message === "HTTP 404") return "Esa conversación no existe o ya no está disponible.";
  if (message === "HTTP 401") return "Entra para ver tus mensajes.";
  if (message === "HTTP 403") return "No tienes acceso a esta conversación.";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) return "El servidor no está disponible en este momento.";
  return message || fallback;
}

function timeLabel(value?: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" });
}

function dayLabel(value?: string | null): string {
  if (!value) return "Hoy";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Hoy";
  const today = new Date();
  if (date.toDateString() === today.toDateString()) return "Hoy";
  return date.toLocaleDateString("es-CO", { day: "2-digit", month: "short" });
}

function personName(person: { display_name?: string; displayName?: string; id?: number }): string {
  return person.display_name || person.displayName || `Jugador #${person.id ?? "?"}`;
}

function personHandle(person: { handle?: string; squad?: string }): string {
  return person.handle ? `@${person.handle}` : person.squad || "Jugador GRIID";
}

function ConversationSkeleton() {
  return (
    <div className={styles.skeletonList} aria-busy="true" aria-label="Cargando conversaciones">
      {[0, 1, 2, 3].map((item) => (
        <div className={styles.skeletonRow} key={item}>
          <GriidSkeleton width={44} height={44} circle />
          <span className={styles.skeletonCopy}>
            <GriidSkeleton width="62%" height={12} />
            <GriidSkeleton width="82%" height={10} />
          </span>
        </div>
      ))}
    </div>
  );
}

function ConversationRow({ conversation, active }: { conversation: Conversation; active: boolean }) {
  const last = conversation.last_message;
  return (
    <Link
      to={`/chat/${conversation.id}`}
      className={`${styles.conversationRow} ${active ? styles.conversationActive : ""}`.trim()}
      aria-current={active ? "page" : undefined}
    >
      <GriidAvatar src={avatarFor(conversation.other)} alt="" size={44} ring={conversation.unread ? "gold" : "muted"} />
      <span className={styles.conversationCopy}>
        <span className={styles.conversationName}>
          <strong>{personName(conversation.other)}</strong>
          {conversation.other.is_verified ? <Icon name="verified" size={14} filled className={styles.verified} /> : null}
        </span>
        <small className={last ? styles.preview : styles.previewMuted}>
          {last?.body || "Sin mensajes todavía"}
        </small>
      </span>
      <span className={styles.conversationMeta}>
        {conversation.unread ? <b className={styles.unread}>{conversation.unread > 99 ? "99+" : conversation.unread}</b> : null}
        <small>{relative(conversation.updated_at)}</small>
      </span>
    </Link>
  );
}

function MessageBubble({ message, peer }: { message: ChatMessage; peer: Conversation["other"] }) {
  const mine = message.mine;
  return (
    <div className={`${styles.messageRow} ${mine ? styles.messageMine : ""}`.trim()}>
      {!mine ? <GriidAvatar src={avatarFor(peer)} alt="" size={30} ring="muted" /> : null}
      <div className={styles.messageColumn}>
        {!mine ? <span className={styles.sender}>{personName(peer)}</span> : null}
        <div className={`${styles.bubble} ${mine ? styles.bubbleMine : ""}`.trim()}>
          <p>{message.body}</p>
          <span className={styles.bubbleMeta}>
            {timeLabel(message.created_at)}
            {mine ? <Icon name={message.read ? "done_all" : "done"} size={14} className={styles.readMark} /> : null}
          </span>
        </div>
      </div>
    </div>
  );
}

function Composer({
  value,
  onChange,
  onSubmit,
  busy,
  placeholder
}: {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  busy: boolean;
  placeholder: string;
}) {
  return (
    <form
      className={styles.composer}
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <textarea
        className={styles.composerInput}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            onSubmit();
          }
        }}
        placeholder={placeholder}
        maxLength={2000}
        rows={1}
        aria-label="Escribir mensaje"
      />
      <GriidButton
        type="submit"
        size="sm"
        iconOnly
        loading={busy}
        disabled={!value.trim()}
        aria-label="Enviar mensaje"
        icon={<Icon name="send" size={19} />}
        className={styles.sendButton}
      />
    </form>
  );
}

export function MessagesPage() {
  const { user } = useSession();
  const { id } = useParams();
  const navigate = useNavigate();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const conversationId = Number(id) || 0;
  const [query, setQuery] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [filter, setFilter] = useState<ConversationFilter>("all");
  const [body, setBody] = useState("");
  const [sending, setSending] = useState(false);
  const [starting, setStarting] = useState(0);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => setSearchTerm(query.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [query]);

  const conversationsQuery = useQuery({
    queryKey: ["conversations", searchTerm],
    queryFn: () => api.conversations(searchTerm.length >= 2 ? searchTerm : ""),
    enabled: Boolean(user),
    staleTime: 5_000,
    refetchInterval: 15_000,
    retry: 1
  });

  const playersQuery = useQuery({
    queryKey: ["user-search", searchTerm],
    queryFn: () => api.userSearch(searchTerm),
    enabled: Boolean(user) && !conversationId && searchTerm.length >= 2,
    staleTime: 30_000,
    retry: 1
  });

  const threadQuery = useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: () => api.messages(conversationId),
    enabled: Boolean(user) && conversationId > 0,
    staleTime: 0,
    refetchInterval: conversationId > 0 ? 8_000 : false,
    retry: 1
  });

  const conversation = threadQuery.data?.conversation
    ?? conversationsQuery.data?.items.find((item) => item.id === conversationId)
    ?? null;

  const conversations = useMemo(() => {
    const items = conversationsQuery.data?.items ?? [];
    return filter === "unread" ? items.filter((item) => item.unread > 0) : items;
  }, [conversationsQuery.data?.items, filter]);

  const playerResults = useMemo(
    () => (playersQuery.data?.items ?? []).filter((player) => player.id !== user?.id),
    [playersQuery.data?.items, user?.id]
  );

  useEffect(() => {
    if (!threadQuery.data) return;
    let active = true;
    api.readConversation(conversationId)
      .then(() => {
        if (active) void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [conversationId, queryClient, threadQuery.data?.conversation.id]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [threadQuery.data?.items.length]);

  if (!user) return null;

  const startConversation = async (playerId: number) => {
    setStarting(playerId);
    try {
      const result = await api.startConversation(playerId);
      setQuery("");
      setSearchTerm("");
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      navigate(`/chat/${result.conversation.id}`);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo abrir el chat.", "error");
    } finally {
      setStarting(0);
    }
  };

  const submit = async () => {
    const text = body.trim();
    if (!conversationId || !text || sending) return;
    setSending(true);
    try {
      const result = await api.sendMessage(conversationId, text);
      queryClient.setQueryData<ThreadData>(["conversation", conversationId], (current) => {
        if (!current) return current;
        return {
          ...current,
          conversation: {
            ...current.conversation,
            last_message: {
              id: result.message.id,
              body: result.message.body,
              sender_id: result.message.sender_id,
              created_at: result.message.created_at
            },
            updated_at: result.message.created_at
          },
          items: [...current.items, { ...result.message, mine: true }]
        };
      });
      setBody("");
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo enviar el mensaje.", "error");
    } finally {
      setSending(false);
    }
  };

  const threadError = threadQuery.error ? errorMessage(threadQuery.error, "No se pudo abrir la conversación.") : "";
  const listError = conversationsQuery.error ? errorMessage(conversationsQuery.error, "No se pudieron cargar tus mensajes.") : "";

  return (
    <GriidAppShell active={undefined} headerVariant="hub" showHeader={!conversationId} contentClassName={styles.wideMain}>
      <div className={styles.page} data-testid="messages-page">
        <div className={styles.pageIntro}>
          <span className={styles.eyebrow}>Mensajes</span>
          <h1>Tu squad, en privado</h1>
          <p>Conversaciones directas entre jugadores de GRIID. Los mensajes se actualizan automáticamente.</p>
        </div>

        <div className={styles.layout}>
          <aside className={styles.inbox} data-thread={conversationId ? "true" : "false"}>
            <div className={styles.inboxHead}>
              <div>
                <span className={styles.eyebrow}>Bandeja</span>
                <strong>{conversations.length ? `${conversations.length} ${conversations.length === 1 ? "conversación" : "conversaciones"}` : "Mensajes"}</strong>
              </div>
              <Link to="/comunidad" className={styles.smallIcon} aria-label="Ir a comunidad">
                <Icon name="group" size={18} />
              </Link>
            </div>

            <GriidSearchBar
              value={query}
              onChange={setQuery}
              placeholder="Buscar conversación o jugador"
              label="Buscar conversación o jugador"
              className={styles.search}
            />

            <div className={styles.filters} role="group" aria-label="Filtrar conversaciones">
              <GriidChip selected={filter === "all"} onClick={() => setFilter("all")}>Todos</GriidChip>
              <GriidChip selected={filter === "unread"} onClick={() => setFilter("unread")}>No leídos</GriidChip>
            </div>

            {!conversationId && searchTerm.length >= 2 ? (
              <div className={styles.people}>
                <span className={styles.peopleTitle}>Jugadores</span>
                {playersQuery.isLoading ? <GriidSkeleton width="100%" height={44} /> : null}
                {playerResults.slice(0, 5).map((player) => (
                  <button
                    type="button"
                    className={styles.personRow}
                    key={player.id}
                    onClick={() => void startConversation(player.id)}
                    disabled={starting === player.id}
                  >
                    <GriidAvatar src={avatarFor(player)} alt="" size={34} ring="muted" />
                    <span><strong>{personName(player)}</strong><small>{personHandle(player)}</small></span>
                    <Icon name={starting === player.id ? "progress_activity" : "add"} size={17} />
                  </button>
                ))}
                {!playersQuery.isLoading && !playerResults.length ? (
                  <span className={styles.peopleEmpty}>Sin jugadores públicos con ese nombre.</span>
                ) : null}
              </div>
            ) : null}

            <div className={styles.conversationList} aria-live="polite">
              {conversationsQuery.isLoading ? <ConversationSkeleton /> : null}
              {listError ? <ErrorState message={listError} onRetry={() => void conversationsQuery.refetch()} /> : null}
              {!conversationsQuery.isLoading && !listError && conversations.map((item) => (
                <ConversationRow key={item.id} conversation={item} active={item.id === conversationId} />
              ))}
              {!conversationsQuery.isLoading && !listError && !conversations.length ? (
                <EmptyState
                  icon="forum"
                  title={filter === "unread" ? "Sin mensajes pendientes" : "Sin conversaciones"}
                  body="Busca a un jugador para abrir el primer mensaje."
                />
              ) : null}
            </div>
          </aside>

          <section className={styles.thread} data-thread={conversationId ? "true" : "false"} aria-live="polite">
            {!conversationId ? (
              <div className={styles.threadEmpty}>
                <span className={styles.threadEmptyIcon}><Icon name="forum" size={30} /></span>
                <h2>Elige una conversación</h2>
                <p>Selecciona un chat de la bandeja o busca a un jugador para empezar.</p>
              </div>
            ) : threadQuery.isLoading ? (
              <div className={styles.threadLoading}>
                <GriidSkeleton width="58%" height={16} />
                <GriidSkeleton width="76%" height={54} />
                <GriidSkeleton width="62%" height={54} />
              </div>
            ) : threadError || !conversation ? (
              <div className={styles.threadError}>
                <ErrorState message={threadError || "No se pudo abrir la conversación."} onRetry={() => void threadQuery.refetch()} />
                <Link to="/chat" className={styles.backLink}><Icon name="arrow_back" size={17} /> Volver a mensajes</Link>
              </div>
            ) : (
              <>
                <header className={styles.threadHead}>
                  <Link to="/chat" className={styles.threadBack} aria-label="Volver a mensajes">
                    <Icon name="arrow_back" size={20} />
                  </Link>
                  <Link to={`/u/${conversation.other.id}`} className={styles.peer}>
                    <GriidAvatar src={avatarFor(conversation.other)} alt="" size={42} ring={conversation.other.is_verified ? "gold" : "muted"} />
                    <span>
                      <strong>{personName(conversation.other)}</strong>
                      <small>{personHandle(conversation.other)}</small>
                    </span>
                  </Link>
                  <Link to={`/u/${conversation.other.id}`} className={styles.smallIcon} aria-label="Abrir perfil">
                    <Icon name="person" size={19} />
                  </Link>
                </header>

                <div className={styles.threadBody}>
                  <div className={styles.dayRule}><span>{dayLabel(threadQuery.data?.items[0]?.created_at)}</span></div>
                  {threadQuery.data?.items.length ? threadQuery.data.items.map((message) => (
                    <MessageBubble key={message.id} message={message} peer={conversation.other} />
                  )) : (
                    <EmptyState icon="waving_hand" title="Rompe el hielo" body="Todavía no hay mensajes en esta conversación." />
                  )}
                  <div ref={endRef} />
                </div>

                <Composer
                  value={body}
                  onChange={setBody}
                  onSubmit={() => void submit()}
                  busy={sending}
                  placeholder={`Escribe a ${personName(conversation.other)}...`}
                />
              </>
            )}
          </section>
        </div>

        <p className={styles.limitNote}>
          <Icon name="info" size={15} /> Los mensajes directos aceptan texto. Los adjuntos todavía no tienen soporte en la API.
        </p>
      </div>
    </GriidAppShell>
  );
}

export function SpaceChatPage() {
  const { user } = useSession();
  const { id } = useParams();
  const { push } = useToast();
  const queryClient = useQueryClient();
  const spaceId = Number(id) || 0;
  const [body, setBody] = useState("");
  const [sending, setSending] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  const spaceQuery = useQuery({
    queryKey: ["space", spaceId],
    queryFn: () => api.space(spaceId),
    enabled: Boolean(user) && spaceId > 0,
    staleTime: 30_000,
    retry: 1
  });

  const membersQuery = useQuery({
    queryKey: ["space", spaceId, "members"],
    queryFn: () => api.spaceMembers(spaceId),
    enabled: Boolean(user) && spaceId > 0,
    staleTime: 30_000,
    retry: 1
  });

  const threadQuery = useQuery({
    queryKey: ["space", spaceId, "messages"],
    queryFn: () => api.spaceMessages(spaceId),
    enabled: Boolean(user) && spaceId > 0,
    staleTime: 0,
    refetchInterval: spaceId > 0 ? 8_000 : false,
    retry: 1
  });

  const space = threadQuery.data?.space ?? spaceQuery.data?.space ?? null;
  const members: SpaceMember[] = membersQuery.data?.items ?? [];
  const backTo = space?.kind === "clan" ? `/clanes/${spaceId}` : `/grupos/${spaceId}`;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [threadQuery.data?.items.length]);

  if (!user) return null;

  const submit = async () => {
    const text = body.trim();
    if (!spaceId || !text || sending) return;
    setSending(true);
    try {
      const result = await api.sendSpaceMessage(spaceId, text);
      queryClient.setQueryData<SpaceThreadData>(["space", spaceId, "messages"], (current) => {
        if (!current) return current;
        return { ...current, items: [...current.items, result.message] };
      });
      setBody("");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo enviar el mensaje.", "error");
    } finally {
      setSending(false);
    }
  };

  const error = threadQuery.error ? errorMessage(threadQuery.error, "No se pudo abrir el chat del grupo.") : "";

  return (
    <GriidAppShell active="comunidad" showHeader={false} contentClassName={styles.wideMain}>
      <div className={styles.page} data-testid="space-chat-page">
        <div className={styles.groupTopbar}>
          <Link to={backTo} className={styles.smallIcon} aria-label="Volver al grupo">
            <Icon name="arrow_back" size={20} />
          </Link>
          <Link to={backTo} className={styles.groupIdentity}>
            {space?.emblem ? <GriidAvatar src={space.emblem} alt="" size={42} ring="gold" /> : <span className={styles.groupIcon}><Icon name="groups" size={22} /></span>}
            <span>
              <strong>{space?.name || "Chat del grupo"}</strong>
              <small>{space ? `${space.kind_label} · ${space.member_count} ${space.member_count === 1 ? "miembro" : "miembros"}` : "Cargando grupo..."}</small>
            </span>
          </Link>
          <GriidBadge tone="gold">{space?.my_role_label || "Miembro"}</GriidBadge>
        </div>

        {members.length ? (
          <div className={styles.memberRail} aria-label="Participantes">
            <span className={styles.memberRailLabel}>Participantes</span>
            {members.slice(0, 7).map((member) => (
              <Link key={member.user.id} to={`/u/${member.user.id}`} className={styles.memberChip} title={`${personName(member.user)} · ${member.role_label}`}>
                <GriidAvatar src={avatarFor(member.user)} alt="" size={28} ring={member.role === "owner" ? "gold" : "muted"} />
                <span>{personName(member.user)}</span>
              </Link>
            ))}
            {members.length > 7 ? <span className={styles.memberMore}>+{members.length - 7}</span> : null}
          </div>
        ) : null}

        <GriidCard className={styles.groupThread}>
          {threadQuery.isLoading ? (
            <div className={styles.threadLoading}>
              <GriidSkeleton width="58%" height={16} />
              <GriidSkeleton width="76%" height={54} />
              <GriidSkeleton width="62%" height={54} />
            </div>
          ) : error ? (
            <div className={styles.threadError}>
              <ErrorState message={error} onRetry={() => void threadQuery.refetch()} />
              <Link to={backTo} className={styles.backLink}><Icon name="arrow_back" size={17} /> Volver al grupo</Link>
            </div>
          ) : (
            <>
              <div className={styles.groupMessages}>
                <div className={styles.dayRule}><span>{dayLabel(threadQuery.data?.items[0]?.created_at)}</span></div>
                {threadQuery.data?.items.length ? threadQuery.data.items.map((message) => (
                  <div className={`${styles.groupMessage} ${message.mine ? styles.groupMessageMine : ""}`.trim()} key={message.id}>
                    {!message.mine ? <GriidAvatar src={avatarFor(message.sender)} alt="" size={28} ring="muted" /> : null}
                    <div className={styles.messageColumn}>
                      {!message.mine ? <span className={styles.sender}>{personName(message.sender)}</span> : null}
                      <div className={`${styles.bubble} ${message.mine ? styles.bubbleMine : ""}`.trim()}>
                        <p>{message.body}</p>
                        <span className={styles.bubbleMeta}>{timeLabel(message.created_at)}</span>
                      </div>
                    </div>
                  </div>
                )) : (
                  <EmptyState icon="forum" title="Sala vacía" body="Sé la primera persona en escribir en este grupo." />
                )}
                <div ref={endRef} />
              </div>
              <Composer
                value={body}
                onChange={setBody}
                onSubmit={() => void submit()}
                busy={sending}
                placeholder={`Escribe en ${space?.name || "el grupo"}...`}
              />
            </>
          )}
        </GriidCard>
      </div>
    </GriidAppShell>
  );
}
