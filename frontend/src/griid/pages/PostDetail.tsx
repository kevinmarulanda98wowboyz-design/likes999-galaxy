import { useEffect, useRef } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { PostCard } from "../../components/social/PostCard";
import { useSocial } from "../../features/social/SocialProvider";
import { GriidAppShell } from "../../design-system";
import { ErrorState, Loader, useAsync } from "../ui";

export function PostDetailPage() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const { openComments } = useSocial();
  const openedComment = useRef<string | null>(null);
  const postId = Number(id);
  const { data, loading, error, reload, setData } = useAsync(() => api.getPost(postId), [postId]);

  const commentId = params.get("comment");
  useEffect(() => {
    if (!data?.post || !commentId || openedComment.current === commentId) return;
    openedComment.current = commentId;
    openComments(data.post, (post) => setData({ post }));
  }, [commentId, data?.post, openComments, setData]);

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
