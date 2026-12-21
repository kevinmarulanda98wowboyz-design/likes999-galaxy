import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, avatarFor, formatDate, type Comment, type Post, type User } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { uniqueById } from "../../lib/collections";
import { buildThreads, commentPage } from "./commentThreads";
import { GriidAvatar } from "../../design-system/components/ui/GriidAvatar";
import { GriidBottomSheet } from "../../design-system/components/ui/GriidBottomSheet";
import { ProfileTap } from "../../components/social/ProfileTap";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import styles from "./PostCommentsSheet.module.css";

function formatCount(value: number): string {
  if (value < 1000) return String(value);
  const thousands = value / 1000;
  return `${thousands >= 10 ? Math.round(thousands) : thousands.toFixed(1).replace(/\.0$/, "")}k`;
}

function CommentRow({
  comment,
  onReply,
  onDelete,
  onLike,
  likeBusy = false,
  compact = false,
  canDelete
}: {
  comment: Comment;
  onReply: (comment: Comment) => void;
  onDelete: (comment: Comment) => void;
  onLike: (comment: Comment) => void;
  likeBusy?: boolean;
  canDelete: boolean;
  compact?: boolean;
}) {
  return (
    <article className={`${styles.comment} ${compact ? styles.reply : ""}`.trim()}>
      <GriidAvatar
        src={avatarFor(comment.author)}
        alt={`Avatar de ${comment.author.display_name}`}
        size={compact ? 30 : 36}
        online={comment.author.is_online}
        profileId={comment.author.id}
      />
      <div className={styles.commentBody}>
        <div className={styles.commentHead}>
          <span className={styles.commentName}>
            <ProfileTap userId={comment.author.id} label={`Abrir perfil de ${comment.author.display_name}`}>
              <strong>{comment.author.display_name}</strong>
            </ProfileTap>
            {comment.author.is_verified ? <VerifiedMark size={13} /> : null}
          </span>
          <span className={styles.commentDate}>{formatDate(comment.created_at)}</span>
        </div>
        <p>{comment.body}</p>
        <div className={styles.commentActions}>
          <button
            type="button"
            className={`${styles.commentLike} ${comment.liked ? styles.commentLiked : ""}`.trim()}
            onClick={() => onLike(comment)}
            disabled={likeBusy}
            aria-pressed={Boolean(comment.liked)}
            aria-label={comment.liked ? "Quitar me gusta al comentario" : "Me gusta del comentario"}
          >
            <Icon name="favorite" size={14} filled={Boolean(comment.liked)} />
            <span>{formatCount(comment.likes || 0)}</span>
          </button>
          <button type="button" onClick={() => onReply(comment)}>Responder</button>
          {canDelete ? <button type="button" className={styles.commentDelete} onClick={() => onDelete(comment)}>Eliminar</button> : null}
        </div>
      </div>
    </article>
  );
}

export type PostCommentsSheetProps = {
  post: Post | null;
  open: boolean;
  onClose: () => void;
  onCountChange?: (count: number) => void;
};

export function PostCommentsSheet({ post, open, onClose, onCountChange }: PostCommentsSheetProps) {
  const { user } = useSession();
  const { push } = useToast();
  const [items, setItems] = useState<Comment[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [body, setBody] = useState("");
  const [replyTo, setReplyTo] = useState<Comment | null>(null);
  const [sending, setSending] = useState(false);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const [visibleCount, setVisibleCount] = useState(20);
  const [likeBusy, setLikeBusy] = useState<number | null>(null);
  const [mentionQuery, setMentionQuery] = useState("");
  const [mentionUsers, setMentionUsers] = useState<User[]>([]);
  const [mentionBusy, setMentionBusy] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const sendingRef = useRef(false);

  const load = useCallback(async (): Promise<Comment[] | undefined> => {
    if (!post) return undefined;
    setLoading(true);
    setError("");
    try {
      const data = await api.comments(post.id);
      const nextItems = uniqueById(data.items);
      setItems(nextItems);
      onCountChange?.(nextItems.length);
      return nextItems;
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudieron cargar los comentarios.");
      return undefined;
    } finally {
      setLoading(false);
    }
  }, [post, onCountChange]);

  useEffect(() => {
    if (!open || !post) return;
    setBody("");
    setReplyTo(null);
    setExpanded({});
    setVisibleCount(20);
    setMentionQuery("");
    setMentionUsers([]);
    void load();
    // Only reload when the sheet opens or the post changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, post?.id]);

  useEffect(() => {
    if (!open) return;
    const timer = window.setTimeout(() => inputRef.current?.focus(), 260);
    return () => window.clearTimeout(timer);
  }, [open]);

  useEffect(() => {
    if (!open || mentionQuery.length < 2) {
      setMentionUsers([]);
      setMentionBusy(false);
      return;
    }
    let cancelled = false;
    setMentionBusy(true);
    const timer = window.setTimeout(() => {
      api
        .userSearch(mentionQuery)
        .then((data) => {
          if (!cancelled) setMentionUsers(data.items.slice(0, 6));
        })
        .catch(() => {
          if (!cancelled) setMentionUsers([]);
        })
        .finally(() => {
          if (!cancelled) setMentionBusy(false);
        });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [mentionQuery, open]);

  const { threads, orphanReplies } = useMemo(() => buildThreads(items), [items]);
  const page = useMemo(
    () => commentPage(threads, orphanReplies, visibleCount),
    [threads, orphanReplies, visibleCount]
  );
  const replyHandle = replyTo
    ? replyTo.author.handle || replyTo.author.display_name.replace(/\s+/g, "")
    : "";
  const prefix = replyHandle ? `@${replyHandle} ` : "";
  const maxBody = Math.max(1, 300 - prefix.length);

  const syncMention = (text: string, cursor: number) => {
    const match = text.slice(0, cursor).match(/(?:^|\s)@([^\s@]*)$/);
    setMentionQuery(match ? match[1] : "");
  };

  const insertMention = (mention: User) => {
    const handle = mention.handle || mention.display_name.replace(/\s+/g, "");
    const input = inputRef.current;
    const cursor = input?.selectionStart ?? body.length;
    const before = body.slice(0, cursor).replace(/@([^\s@]*)$/, `@${handle} `);
    const after = body.slice(cursor);
    const next = `${before}${after}`.slice(0, maxBody);
    setBody(next);
    setMentionQuery("");
    setMentionUsers([]);
    window.requestAnimationFrame(() => {
      input?.focus();
      const position = Math.min(before.length, next.length);
      input?.setSelectionRange(position, position);
    });
  };

  const like = async (comment: Comment) => {
    if (!user) {
      push("Inicia sesión para dar me gusta.", "error");
      return;
    }
    if (likeBusy === comment.id) return;
    setLikeBusy(comment.id);
    try {
      const result = await api.likeComment(comment.id);
      setItems((current) =>
        current.map((item) =>
          item.id === comment.id
            ? { ...item, liked: result.state.liked, likes: result.state.likes }
            : item
        )
      );
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo dar me gusta.", "error");
    } finally {
      setLikeBusy(null);
    }
  };

  const scrollToLatest = () => {
    window.requestAnimationFrame(() => {
      const scroller = listRef.current?.parentElement;
      scroller?.scrollTo({ top: scroller.scrollHeight, behavior: "smooth" });
    });
  };

  const focusInput = () => {
    window.setTimeout(() => inputRef.current?.scrollIntoView({ block: "nearest" }), 240);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!post || !user || sendingRef.current) return;
    const text = body.trim();
    if (!text) return;
    const payload = `${prefix}${text.slice(0, maxBody)}`.trim();
    sendingRef.current = true;
    setSending(true);
    try {
      await api.comment(post.id, payload);
      setBody("");
      setReplyTo(null);
      setMentionQuery("");
      setMentionUsers([]);
      const nextItems = await load();
      if (nextItems) setVisibleCount(nextItems.length);
      push("Comentario publicado.", "success");
      scrollToLatest();
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo publicar el comentario.", "error");
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };

  const remove = async (comment: Comment) => {
    if (!window.confirm("¿Eliminar este comentario?")) return;
    try {
      await api.deleteComment(comment.id);
      await load();
      push("Comentario eliminado.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo eliminar el comentario.", "error");
    }
  };

  const canDelete = (comment: Comment) => Boolean(user && (user.id === comment.author.id || user.id === post?.user_id));

  return (
    <GriidBottomSheet
      open={open}
      onClose={onClose}
      title="Comentarios"
      description={post ? `${post.author.display_name} · ${items.length || post.comments_count || 0} comentarios` : undefined}
      expandable
      footer={
        user ? (
          <form className={styles.composer} onSubmit={submit}>
            {replyTo ? (
              <div className={styles.replyChip}>
                <span>Respondiendo a <strong>@{replyHandle}</strong></span>
                <button type="button" onClick={() => setReplyTo(null)} aria-label="Cancelar respuesta">
                  <Icon name="close" size={16} />
                </button>
              </div>
            ) : null}
            {mentionQuery.length >= 2 ? (
              <div className={styles.mentions} role="listbox" aria-label="Mencionar usuario">
                {mentionBusy ? (
                  <span className={styles.mentionState}>Buscando usuarios…</span>
                ) : mentionUsers.length ? (
                  mentionUsers.map((mention) => (
                    <button
                      type="button"
                      className={styles.mention}
                      key={mention.id}
                      onClick={() => insertMention(mention)}
                      role="option"
                    >
                      <GriidAvatar src={avatarFor(mention)} alt={`Avatar de ${mention.display_name}`} size={28} online={mention.is_online} />
                      <span>
                        <strong>@{mention.handle || mention.display_name.replace(/\s+/g, "")}{mention.is_verified ? <VerifiedMark size={12} /> : null}</strong>
                        <small>{mention.display_name}</small>
                      </span>
                    </button>
                  ))
                ) : (
                  <span className={styles.mentionState}>Sin coincidencias.</span>
                )}
              </div>
            ) : null}
            <div className={styles.composerRow}>
              <textarea
                ref={inputRef}
                className={styles.input}
                value={body}
                onChange={(event) => {
                  const next = event.target.value.slice(0, maxBody);
                  setBody(next);
                  syncMention(next, event.target.selectionStart ?? next.length);
                }}
                onKeyUp={(event) => syncMention(event.currentTarget.value, event.currentTarget.selectionStart ?? 0)}
                onClick={(event) => syncMention(event.currentTarget.value, event.currentTarget.selectionStart ?? 0)}
                placeholder={replyTo ? "Escribe una respuesta..." : "Escribe un comentario..."}
                rows={1}
                maxLength={maxBody}
                enterKeyHint="send"
                aria-label={replyTo ? "Respuesta" : "Comentario"}
                onFocus={focusInput}
              />
              <button type="submit" className={styles.send} disabled={sending || !body.trim()} aria-label="Enviar comentario">
                <Icon name={sending ? "progress_activity" : "send"} size={20} className={sending ? styles.spin : ""} />
              </button>
            </div>
            <span className={styles.counter}>{body.length}/{maxBody}</span>
          </form>
        ) : (
          <div className={styles.login}>
            <Icon name="lock" size={18} />
            <span>Inicia sesión para comentar.</span>
            <a href={`${import.meta.env.BASE_URL}entrar?next=${encodeURIComponent(`${import.meta.env.BASE_URL}p/${post?.id || ""}`)}`}>Entrar</a>
          </div>
        )
      }
    >
      {post ? (
        <div className={styles.postContext}>
          <GriidAvatar src={avatarFor(post.author)} alt={`Avatar de ${post.author.display_name}`} size={38} online={post.author.is_online} profileId={post.author.id} frame={post.author.frame} />
          <div>
            <strong>{post.author.display_name}{post.author.is_verified ? <VerifiedMark size={13} /> : null}</strong>
            <p>{post.body || "Publicación sin texto"}</p>
          </div>
        </div>
      ) : null}
      <div className={styles.list} ref={listRef} aria-live="polite">
        {loading ? <div className={styles.state}>Cargando comentarios…</div> : null}
        {error ? (
          <div className={styles.state}>
            <span>{error}</span>
            <button type="button" onClick={() => void load()}>Reintentar</button>
          </div>
        ) : null}
        {!loading && !error && !items.length ? (
          <div className={styles.empty}>
            <Icon name="chat_bubble" size={30} />
            <strong>Sé el primero en comentar</strong>
            <span>La conversación empieza aquí.</span>
          </div>
        ) : null}
        {!loading && !error
          ? page.threads.map(({ root, replies }) => {
              const isOpen = expanded[root.id] !== false;
              return (
                <div className={styles.thread} key={root.id}>
                  <CommentRow
                    comment={root}
                    onReply={setReplyTo}
                    onDelete={(item) => void remove(item)}
                    onLike={(item) => void like(item)}
                    likeBusy={likeBusy === root.id}
                    canDelete={canDelete(root)}
                  />
                  {replies.length ? (
                    <button
                      type="button"
                      className={styles.expand}
                      onClick={() => setExpanded((current) => ({ ...current, [root.id]: !isOpen }))}
                      aria-expanded={isOpen}
                    >
                      <Icon name={isOpen ? "expand_less" : "expand_more"} size={16} />
                      {isOpen ? "Ocultar" : "Ver"} {replies.length} {replies.length === 1 ? "respuesta" : "respuestas"}
                    </button>
                  ) : null}
                  {isOpen
                    ? replies.map((item) => (
                        <CommentRow
                          key={item.id}
                          comment={item}
                          onReply={setReplyTo}
                          onDelete={(value) => void remove(value)}
                          onLike={(value) => void like(value)}
                          likeBusy={likeBusy === item.id}
                          canDelete={canDelete(item)}
                          compact
                        />
                      ))
                    : null}
                </div>
              );
            })
          : null}
        {!loading && !error
          ? page.orphanReplies.map((item) => (
              <CommentRow
                key={item.id}
                comment={item}
                onReply={setReplyTo}
                onDelete={(value) => void remove(value)}
                onLike={(value) => void like(value)}
                likeBusy={likeBusy === item.id}
                canDelete={canDelete(item)}
              />
            ))
          : null}
        {!loading && !error && page.remaining > 0 ? (
          <button type="button" className={styles.more} onClick={() => setVisibleCount((current) => current + 20)}>
            Ver más comentarios
            <Icon name="expand_more" size={17} />
          </button>
        ) : null}
      </div>
    </GriidBottomSheet>
  );
}
