import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, BACKEND_ORIGIN, formatDate, relative, uploadAsset, type Comment, type Post } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "./Icon";
import { VerifiedMark } from "./foundation/VerifiedMark";
import { Avatar, Button, Input } from "./UI";

export function PostCard({ post, onChange }: { post: Post; onChange?: (post: Post) => void }) {
  const { user } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const [liked, setLiked] = useState(Boolean(post.my_reaction));
  const [likes, setLikes] = useState(post.likes);
  const [saved, setSaved] = useState(post.saved);
  const [comments, setComments] = useState<Comment[]>(post.comments_preview || []);
  const [showComments, setShowComments] = useState(false);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [menu, setMenu] = useState(false);

  const update = (patch: Partial<Post>) => onChange?.({ ...post, ...patch });

  const toggleLike = async () => {
    if (!user) { push("Entra para reaccionar.", "info"); return; }
    if (busy) return;
    setBusy(true);
    try {
      const result = await api.react(post.id, liked ? "" : "like");
      const next = Boolean(result.state.reaction);
      setLiked(next);
      setLikes(result.state.likes || 0);
      update({
        my_reaction: result.state.reaction || "",
        likes: result.state.likes || 0,
        reactions: result.state.breakdown || []
      });
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo reaccionar.", "error");
    } finally {
      setBusy(false);
    }
  };

  const toggleSave = async () => {
    if (!user) { push("Entra para guardar.", "info"); return; }
    try {
      await api.savePost(post.id);
      setSaved((value) => !value);
      push(saved ? "Quitado de guardados." : "Guardado en tu coleccion.", "success");
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo guardar.", "error");
    }
  };

  const loadComments = async () => {
    setShowComments((value) => !value);
    if (!showComments) {
      try {
        const data = await api.comments(post.id);
        setComments(data.items);
      } catch {
        // Keep the preview if the comments endpoint is unavailable.
      }
    }
  };

  const submitComment = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!user) { push("Entra para comentar.", "info"); return; }
    if (!body.trim()) return;
    setBusy(true);
    try {
      await api.comment(post.id, body.trim());
      const data = await api.comments(post.id);
      setComments(data.items);
      setBody("");
      update({ comments_count: data.items.length });
      push("Comentario publicado.", "success");
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo comentar.", "error");
    } finally {
      setBusy(false);
    }
  };

  const share = async () => {
    try {
      await api.sharePost(post.id);
      const url = `${BACKEND_ORIGIN}/v2/posts/${post.id}`;
      if (navigator.share) await navigator.share({ title: "GRIID 2.0", url });
      else await navigator.clipboard.writeText(url);
      push("Enlace copiado.", "success");
    } catch {
      push("No se pudo compartir.", "error");
    }
  };

  const remove = async () => {
    if (!window.confirm("¿Borrar esta publicacion?")) return;
    try {
      await api.deletePost(post.id);
      push("Publicacion borrada.", "success");
      onChange?.({ ...post, body: "" });
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo borrar.", "error");
    }
  };

  const report = async () => {
    if (!user) return;
    const reason = window.prompt("Motivo del reporte (spam, acoso, contenido...)");
    if (!reason) return;
    try {
      await api.report({ target_type: "post", target_id: post.id, reason, details: "" });
      push("Reporte enviado a moderacion.", "success");
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo reportar.", "error");
    }
    setMenu(false);
  };

  return (
    <article className="post-card">
      <header className="post-head">
        <Link to={`/u/${post.author.id}`}><Avatar user={post.author} size={44} /></Link>
        <div className="post-author">
          <Link to={`/u/${post.author.id}`} className="post-name">{post.author.display_name}{post.author.is_verified ? <Icon name="check" size={13} className="verified" /> : null}</Link>
          <span>{post.author.squad || post.author.handle || "Jugador GRIID"} · {relative(post.created_at)}</span>
        </div>
        <div className="post-menu-wrap">
          <button className="icon-btn" type="button" onClick={() => setMenu((value) => !value)} aria-label="Opciones"><Icon name="more" size={19} /></button>
          {menu ? (
            <div className="mini-menu">
              {user?.id === post.author.id ? <button type="button" onClick={() => void remove()}>Borrar publicacion</button> : null}
              <button type="button" onClick={() => void report()}>Reportar</button>
              <button type="button" onClick={() => void share()}>Copiar enlace</button>
            </div>
          ) : null}
        </div>
      </header>

      {post.body ? <p className="post-body">{post.body}</p> : null}
      {post.media_url ? (
        <img
          className="post-media"
          src={uploadAsset(post.media_url)}
          alt="Abrir foto de la publicación"
          loading="lazy"
          decoding="async"
          role="button"
          tabIndex={0}
          style={{ cursor: "zoom-in" }}
          onClick={() => navigate(`/p/${post.id}/0`)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              navigate(`/p/${post.id}/0`);
            }
          }}
        />
      ) : null}
      {post.game_uid ? <div className="post-tag"><Icon name="gamepad" size={14} /> UID {post.game_uid}{post.region ? ` · ${post.region}` : ""}</div> : null}

      <footer className="post-actions">
        <button type="button" className={liked ? "active" : ""} onClick={() => void toggleLike()} aria-label="Me gusta"><Icon name="favorite" size={18} /> {likes}</button>
        <button type="button" onClick={() => void loadComments()} aria-label="Comentarios"><Icon name="message" size={18} /> {post.comments_count}</button>
        <button type="button" onClick={() => void share()} aria-label="Compartir"><Icon name="share" size={18} /></button>
        <button type="button" className={`ml-auto ${saved ? "active" : ""}`} onClick={() => void toggleSave()} aria-label="Guardar"><Icon name="bookmark" size={18} /></button>
      </footer>

      {showComments ? (
        <div className="comments">
          {comments.length ? comments.map((comment) => (
            <div className="comment" key={comment.id}>
              <Avatar user={comment.author} size={28} />
              <div><strong>{comment.author.display_name}{comment.author.is_verified ? <VerifiedMark size={12} /> : null}</strong><p>{comment.body}</p><small>{formatDate(comment.created_at)}</small></div>
            </div>
          )) : <p className="muted small">Todavia no hay comentarios.</p>}
          <form className="comment-form" onSubmit={submitComment}>
            <Input value={body} onChange={(event) => setBody(event.target.value)} placeholder="Escribe un comentario..." maxLength={1000} />
            <Button type="submit" size="sm" loading={busy}>Enviar</Button>
          </form>
        </div>
      ) : null}
    </article>
  );
}
