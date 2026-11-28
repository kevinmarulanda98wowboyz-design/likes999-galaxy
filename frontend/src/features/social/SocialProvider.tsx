import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { Post } from "../../lib/api";
import { PostCommentsSheet } from "./PostCommentsSheet";
import { PostComposerSheet } from "./PostComposerSheet";
import { MediaViewer, type MediaItem } from "./MediaViewer";

type CommentTarget = {
  post: Post;
  onChange?: (post: Post) => void;
};

type ComposerRequest = {
  file?: File | null;
};

type SocialContextValue = {
  openComments: (post: Post, onChange?: (post: Post) => void) => void;
  openComposer: (options?: ComposerRequest) => void;
  openMedia: (items: MediaItem[], index?: number) => void;
};

const SocialContext = createContext<SocialContextValue | null>(null);

export function SocialProvider({ children }: { children: ReactNode }) {
  const [comments, setComments] = useState<CommentTarget | null>(null);
  const [composerRequest, setComposerRequest] = useState<ComposerRequest | null>(null);
  const [viewer, setViewer] = useState<{ items: MediaItem[]; index: number } | null>(null);
  const commentsRef = useRef<CommentTarget | null>(null);

  useEffect(() => {
    commentsRef.current = comments;
  }, [comments]);

  const openComments = useCallback((post: Post, onChange?: (post: Post) => void) => {
    setComments({ post, onChange });
  }, []);

  const openComposer = useCallback((options?: ComposerRequest) => setComposerRequest(options ?? {}), []);

  const openMedia = useCallback((items: MediaItem[], index = 0) => {
    setViewer({ items, index });
  }, []);

  const handleCountChange = useCallback((count: number) => {
    const current = commentsRef.current;
    if (!current) return;
    const next = { ...current.post, comments_count: count };
    current.onChange?.(next);
    setComments({ ...current, post: next });
  }, []);

  const value = useMemo(
    () => ({ openComments, openComposer, openMedia }),
    [openComments, openComposer, openMedia]
  );

  return (
    <SocialContext.Provider value={value}>
      {children}
      <PostCommentsSheet
        post={comments?.post ?? null}
        open={Boolean(comments)}
        onClose={() => setComments(null)}
        onCountChange={handleCountChange}
      />
      <PostComposerSheet
        open={Boolean(composerRequest)}
        initialFile={composerRequest?.file ?? null}
        onClose={() => setComposerRequest(null)}
      />
      {viewer ? (
        <MediaViewer
          items={viewer.items}
          index={viewer.index}
          onIndexChange={(index) => setViewer((current) => (current ? { ...current, index } : current))}
          onClose={() => setViewer(null)}
        />
      ) : null}
    </SocialContext.Provider>
  );
}

export function useSocial() {
  const value = useContext(SocialContext);
  if (!value) throw new Error("useSocial debe usarse dentro de SocialProvider");
  return value;
}
