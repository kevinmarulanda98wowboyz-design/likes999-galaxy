import { useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { PostCard } from "../../components/social/PostCard";
import { GriidAppShell } from "../../design-system";
import { ErrorState, Loader, useAsync } from "../ui";

export function PostDetailPage() {
  const { id } = useParams();
  const postId = Number(id);
  const { data, loading, error, reload, setData } = useAsync(() => api.getPost(postId), [postId]);

  return (
    <GriidAppShell headerVariant="stack" title="Publicación">
      <div className="pad stack">
        {!Number.isFinite(postId) ? (
          <ErrorState message="Publicación no válida." />
        ) : loading ? (
          <Loader label="Cargando publicación..." />
        ) : error || !data ? (
          <ErrorState message={error || "No se encontró la publicación."} onRetry={reload} />
        ) : (
          <PostCard post={data.post} onChange={(post) => setData({ post })} />
        )}
      </div>
    </GriidAppShell>
  );
}
