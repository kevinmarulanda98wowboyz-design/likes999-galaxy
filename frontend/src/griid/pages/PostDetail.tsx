import { useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { PostCard } from "../../components/social/PostCard";
import { ErrorState, Loader, PageHeader, useAsync } from "../ui";

export function PostDetailPage() {
  const { id } = useParams();
  const postId = Number(id);
  const { data, loading, error, reload, setData } = useAsync(() => api.getPost(postId), [postId]);

  if (!Number.isFinite(postId)) return <div className="pad"><ErrorState message="Publicación no válida." /></div>;
  if (loading) return <Loader label="Cargando publicación..." />;
  if (error || !data) return <div className="pad"><ErrorState message={error || "No se encontró la publicación."} onRetry={reload} /></div>;

  return (
    <div className="pad stack">
      <PageHeader eyebrow="Publicación" title="Detalle" back />
      <PostCard post={data.post} onChange={(post) => setData({ post })} />
    </div>
  );
}
