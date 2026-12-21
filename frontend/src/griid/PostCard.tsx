import { useState } from "react";
import { Link } from "react-router-dom";
import { api, BACKEND_ORIGIN, formatDate, relative, type Comment, type Post } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Avatar, Badge, Button, Modal, Ms, userLine } from "./ui";

export function PostCard({ post, onChange, onDeleted }: { post: Post; onChange?: (post: Post) => void; onDeleted?: (id: number) => void }) {
  const { user } = useSession();
  const { push } = useToast();
  const [busy, setBusy] = useState("");
  const [commentsOpen, setCommentsOpen] = useState(false);
  const [comments, setComments] = useState<Comment[]>([]);
  const [comment, setComment] = useState("");
  const [loadingComments, setLoadingComments] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [reportReason, setReportReason] = useState("otro");

  const update = (patch: Partial<Post>) => onChange?.({ ...post, ...patch });

  const react = async () => {
    if (!user) { push("Inicia sesión para reaccionar.", "info"); return; }
    if (busy === "react") return;
    setBusy("react");
    try {
      const next = post.my_reaction ? "" : "like";
      const result = await api.react(post.id, next);
      update({
        my_reaction: result.state.reaction || "",
        likes: result.state.likes || 0,
        reactions: result.state.breakdown || []
      });
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo reaccionar.", "error");
    } finally { setBusy(""); }
  };

  const save = async () => {
    if (!user) { push("Inicia sesión para guardar.", "info"); return; }
    setBusy("save");
    try { await api.savePost(post.id); update({ saved: !post.saved }); push(post.saved ? "Publicación quitada de guardados." : "Publicación guardada.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo guardar.", "error"); }
    finally { setBusy(""); }
  };

  const share = async () => {
    setBusy("share");
    try {
      await api.sharePost(post.id).catch(() => undefined);
      const url = `${BACKEND_ORIGIN}/v2/posts/${post.id}`;
      if (navigator.share) await navigator.share({ title: "GRIID", text: post.body || "Publicación GRIID", url }).catch(() => undefined);
      else { await navigator.clipboard?.writeText(url); push("Enlace copiado.", "success"); }
    } finally { setBusy(""); }
  };

  const openComments = async () => {
    setCommentsOpen(true);
    setLoadingComments(true);
    try { const data = await api.comments(post.id); setComments(data.items); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudieron cargar los comentarios.", "error"); }
    finally { setLoadingComments(false); }
  };

  const sendComment = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!user) { push("Inicia sesión para comentar.", "info"); return; }
    const body = comment.trim();
    if (!body) return;
    setBusy("comment");
    try {
      await api.comment(post.id, body);
      setComment("");
      const data = await api.comments(post.id);
      setComments(data.items);
      update({ comments_count: data.items.length });
      push("Comentario publicado.", "success");
    } catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo comentar.", "error"); }
    finally { setBusy(""); }
  };

  const deletePost = async () => {
    if (!window.confirm("¿Eliminar esta publicación?")) return;
    try { await api.deletePost(post.id); onDeleted?.(post.id); push("Publicación eliminada.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo eliminar.", "error"); }
  };

  const report = async () => {
    try { await api.report({ target_type: "post", target_id: post.id, reason: reportReason }); setReportOpen(false); push("Reporte enviado a moderación.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo reportar.", "error"); }
  };

  return (
    <article className="card post">
      <div className="post-head">
        <Link to={`/u/${post.author.id}`}><Avatar user={post.author} size={38} /></Link>
        <div className="post-author"><Link to={`/u/${post.author.id}`}><strong>{post.author.display_name} {post.author.is_verified ? <Badge tone="blue">Verificado</Badge> : null}</strong></Link><small>{userLine(post.author)} · {relative(post.created_at)}</small></div>
        <button type="button" className="icon-btn" onClick={() => setReportOpen(true)} aria-label="Opciones"><Ms name="more_vert" size={18} /></button>
      </div>
      {post.body ? <div className="post-body">{post.body}</div> : null}
      {post.clip_url ? <div className="media-frame" style={{ margin: "0 12px 10px" }}><video src={post.clip_url} poster={post.clip_poster_url || undefined} controls playsInline preload="metadata" /></div> : post.media_url ? <Link to={`/posts/${post.id}`}><img className="post-media" src={post.media_url} alt="" loading="lazy" /></Link> : null}
      <div className="post-actions">
        <button type="button" className={`post-action ${post.my_reaction ? "active" : ""}`} disabled={busy === "react"} onClick={() => void react()} aria-label="Me gusta"><Ms name="favorite" fill={Boolean(post.my_reaction)} />{post.likes || 0}</button>
        <button type="button" className="post-action" onClick={() => void openComments()} aria-label="Comentarios"><Ms name="chat_bubble" />{post.comments_count || 0}</button>
        <button type="button" className="post-action" disabled={busy === "save"} onClick={() => void save()} aria-label="Guardar"><Ms name="bookmark" fill={post.saved} /></button>
        <button type="button" className="post-action right" disabled={busy === "share"} onClick={() => void share()} aria-label="Compartir"><Ms name="share" /></button>
      </div>
      <Modal open={commentsOpen} onClose={() => setCommentsOpen(false)} title="Comentarios">
        {loadingComments ? <div className="loader"><span className="spinner" />Cargando comentarios...</div> : comments.length ? <div>{comments.map((item) => <div className="list-row" key={item.id}><Avatar user={item.author} size={32} /><div className="list-main"><strong>{item.author.display_name}</strong><p>{item.body}</p><small>{formatDate(item.created_at)}</small></div></div>)}</div> : <div className="empty"><Ms name="chat_bubble" /><strong>Sé el primero en comentar</strong></div>}
        <form className="row" style={{ marginTop: 12 }} onSubmit={sendComment}><input className="input" value={comment} onChange={(event) => setComment(event.target.value)} placeholder={user ? "Escribe un comentario..." : "Inicia sesión para comentar"} maxLength={300} /><Button type="submit" size="sm" loading={busy === "comment"}>Enviar</Button></form>
      </Modal>
      <Modal open={reportOpen} onClose={() => setReportOpen(false)} title="Reportar publicación" footer={<><Button variant="ghost" onClick={() => setReportOpen(false)}>Cancelar</Button><Button variant="danger" onClick={() => void report()}>Enviar reporte</Button></>}>
        <p className="lead">Cuéntanos qué ocurre. El equipo de moderación revisará el contenido.</p>
        <select className="input" value={reportReason} onChange={(event) => setReportReason(event.target.value)}><option value="otro">Otro</option><option value="spam">Spam</option><option value="acoso">Acoso</option><option value="contenido">Contenido inapropiado</option><option value="suplantacion">Suplantación</option></select>
        {user?.id === post.user_id ? <Button variant="danger" style={{ marginTop: 12 }} onClick={() => void deletePost()}>Eliminar mi publicación</Button> : null}
      </Modal>
    </article>
  );
}
