import { useState } from "react";
import { useParams } from "react-router-dom";
import { api, formatDate, type Comment } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { PostCard } from "../PostCard";
import { Avatar, Button, Empty, ErrorState, Loader, Ms, PageHeader, useAsync } from "../ui";

export function PostDetailPage() {
  const { id } = useParams();
  const postId = Number(id);
  const { user } = useSession();
  const { push } = useToast();
  const { data, loading, error, reload, setData } = useAsync(() => api.getPost(postId), [postId]);
  const comments = useAsync(() => api.comments(postId), [postId]);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    try { await api.comment(postId, body.trim()); setBody(""); comments.reload(); push("Comentario publicado.", "success"); }
    catch (reason) { push(reason instanceof Error ? reason.message : "No se pudo comentar.", "error"); }
    finally { setBusy(false); }
  };

  if (!Number.isFinite(postId)) return <div className="pad"><ErrorState message="Publicación no válida." /></div>;
  if (loading) return <Loader label="Cargando publicación..." />;
  if (error || !data) return <div className="pad"><ErrorState message={error || "No se encontró la publicación."} onRetry={reload} /></div>;

  return <div className="pad stack">
    <PageHeader eyebrow="Publicación" title="Detalle" back />
    <PostCard post={data.post} onChange={(post) => setData({ post })} />
    <section className="card card-pad">
      <div className="between"><strong style={{ font: "700 14px var(--font-head)" }}>Comentarios</strong>{comments.data ? <span className="badge">{comments.data.items.length}</span> : null}</div>
      {comments.loading ? <Loader label="Cargando comentarios..." /> : comments.error ? <ErrorState message={comments.error} onRetry={comments.reload} /> : comments.data?.items.length ? <div style={{ marginTop: 8 }}>{comments.data.items.map((item: Comment) => <div className="list-row" key={item.id}><Avatar user={item.author} size={34} /><div className="list-main"><strong>{item.author.display_name}</strong><p>{item.body}</p><small>{formatDate(item.created_at)}</small></div></div>)}</div> : <Empty icon="chat_bubble" title="Sin comentarios" body="Abre la conversación con el primer comentario." />}
      {user ? <form className="row" style={{ marginTop: 12 }} onSubmit={submit}><input className="input" value={body} onChange={(event) => setBody(event.target.value)} maxLength={300} placeholder="Escribe un comentario..." /><Button type="submit" size="sm" loading={busy}>Enviar</Button></form> : <div className="alert" style={{ marginTop: 12 }}><Ms name="lock" size={16} /> Inicia sesión para comentar. <a href={`/v2/entrar?next=${encodeURIComponent(`/v2/posts/${postId}`)}`} style={{ color: "var(--gold)" }}>Entrar</a></div>}
    </section>
  </div>;
}
