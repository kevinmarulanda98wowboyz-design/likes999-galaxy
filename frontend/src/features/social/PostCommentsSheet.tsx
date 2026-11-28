import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, avatarFor, formatDate, type Comment, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { uniqueById } from "../../lib/collections";
import { buildThreads, commentPage } from "./commentThreads";
import { GriidAvatar } from "../../design-system/components/ui/GriidAvatar";
import { GriidBottomSheet } from "../../design-system/components/ui/GriidBottomSheet";
import { Icon } from "../../components/foundation/Icon";
import styles from "./PostCommentsSheet.module.css";

function CommentRow({
  comment,
  onReply,
  onDelete,
  compact = false,
  canDelete
}: {
  comment: Comment;
  onReply: (comment: Comment) => void;
  onDelete: (comment: Comment) => void;
  canDelete: boolean;
  compact?: boolean;
}) {
  return (
    <article className={`${styles.comment} ${compact ? styles.reply : ""}`.trim()}>
      <GriidAvatar src={avatarFor(comment.author)} alt={`Avatar de ${comment.author.display_name}`} size={compact ? 30 : 36} />
      <div className={styles.commentBody}>
        <div className={styles.commentHead}>
          <strong>{comment.author.display_name}</strong>
          <span>{formatDate(comment.created_at)}</span>
        </div>
        <p>{comment.body}</p>
        <div className={styles.commentActions}>
          <button type="button" onClick={() => onReply(comment)}>Responder</button>
          {canDelete ? <button type="button" onClick={() => onDelete(comment)}>Eliminar</button> : null}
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
    void load();
    // Only reload when the sheet opens or the post changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, post?.id]);

  useEffect(() => {
    if (!open) return;
    const timer = window.setTimeout(() => inputRef.current?.focus(), 260);
    return () => window.clearTimeout(timer);
  }, [open]);

  const { threads, orphanReplies } = useMemo(() => buildThreads(items), [items]);
  const page = useMemo(
    () => commentPage(threads, orphanReplies, visibleCount),
    [threads, orphanReplies, visibleCount]
  );
  const prefix = replyTo ? `@${replyTo.author.display_name} ` : "";
  const maxBody = Math.max(1, 300 - prefix.length);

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
                <span>Respondiendo a <strong>@{replyTo.author.display_name}</strong></span>
                <button type="button" onClick={() => setReplyTo(null)} aria-label="Cancelar respuesta">
                  <Icon name="close" size={16} />
                </button>
              </div>
            ) : null}
            <div className={styles.composerRow}>
              <textarea
                ref={inputRef}
                className={styles.input}
                value={body}
                onChange={(event) => setBody(event.target.value.slice(0, maxBody))}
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
            <a href={`/v2/entrar?next=${encodeURIComponent(`/v2/p/${post?.id || ""}`)}`}>Entrar</a>
          </div>
        )
      }
    >
      {post ? (
        <div className={styles.postContext}>
          <GriidAvatar src={avatarFor(post.author)} alt={`Avatar de ${post.author.display_name}`} size={38} />
          <div>
            <strong>{post.author.display_name}</strong>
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
                  <CommentRow comment={root} onReply={setReplyTo} onDelete={(item) => void remove(item)} canDelete={canDelete(root)} />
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
              <CommentRow key={item.id} comment={item} onReply={setReplyTo} onDelete={(value) => void remove(value)} canDelete={canDelete(item)} />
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
