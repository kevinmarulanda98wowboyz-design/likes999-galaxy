import { useEffect, useMemo, useRef, useState, type UIEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, avatarFor, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { uniqueById } from "../../lib/collections";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import {
  applyServerReaction,
  optimisticReaction,
  reactionViewFromPost
} from "../../components/social/reactionState";
import { useSocial } from "../social/SocialProvider";
import { GriidAppShell, GriidAvatar } from "../../design-system";
import styles from "./VideoExplorePage.module.css";

type Scope = "foryou" | "following";

function formatCount(value: number): string {
  return new Intl.NumberFormat("es-CO", { notation: "compact", maximumFractionDigits: 1 }).format(value || 0);
}

function videoError(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message || "No se pudieron cargar los vídeos.";
}

function authorName(post: Post): string {
  return post.author?.display_name || `Jugador #${post.author?.id ?? post.user_id}`;
}

type ReelFeedProps = {
  posts: Post[];
  scope: Scope;
  searching: boolean;
  term: string;
  onScopeChange: (scope: Scope) => void;
  onClearSearch: () => void;
};

function ReelFeed({ posts, scope, searching, term, onScopeChange, onClearSearch }: ReelFeedProps) {
  const trackRef = useRef<HTMLDivElement>(null);
  const videoRefs = useRef<Array<HTMLVideoElement | null>>([]);
  const [current, setCurrent] = useState(0);
  const [muted, setMuted] = useState(true);
  const [local, setLocal] = useState<Record<number, Post>>({});
  const [liking, setLiking] = useState<number | null>(null);
  const viewedRef = useRef(new Set<number>());
  const { user } = useSession();
  const { openComments } = useSocial();
  const { push } = useToast();

  const items = useMemo(() => posts.map((post) => local[post.id] ?? post), [posts, local]);

  useEffect(() => {
    setCurrent(0);
    trackRef.current?.scrollTo({ top: 0, behavior: "auto" });
  }, [scope, searching, term]);

  useEffect(() => {
    if (!items.length) return;
    if (current > items.length - 1) setCurrent(items.length - 1);
  }, [current, items.length]);

  useEffect(() => {
    videoRefs.current.forEach((video, index) => {
      if (!video) return;
      if (index === current) {
        if (video.paused) void video.play().catch(() => undefined);
      } else if (!video.paused) {
        video.pause();
      }
    });
  }, [current, items.length]);

  useEffect(() => {
    videoRefs.current.forEach((video) => {
      if (video) video.muted = muted;
    });
  }, [muted, items.length]);

  useEffect(() => {
    const onVisibility = () => {
      const video = videoRefs.current[current];
      if (!video) return;
      if (document.hidden) video.pause();
      else if (video.paused) void video.play().catch(() => undefined);
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, [current]);

  useEffect(() => () => {
    videoRefs.current.forEach((video) => video?.pause());
  }, []);

  const update = (post: Post) => {
    setLocal((value) => ({ ...value, [post.id]: post }));
  };

  const activePost = items[current];
  useEffect(() => {
    if (!activePost || viewedRef.current.has(activePost.id)) return;
    const timer = window.setTimeout(() => {
      viewedRef.current.add(activePost.id);
      void api.viewPost(activePost.id)
        .then((result) => {
          if (result.views <= 0) return;
          setLocal((value) => ({
            ...value,
            [activePost.id]: { ...(value[activePost.id] ?? activePost), views: result.views }
          }));
        })
        .catch(() => undefined);
    }, 1200);
    return () => window.clearTimeout(timer);
  }, [activePost?.id]);

  const onScroll = (event: UIEvent<HTMLDivElement>) => {
    const height = event.currentTarget.clientHeight;
    if (!height) return;
    const next = Math.max(0, Math.min(items.length - 1, Math.round(event.currentTarget.scrollTop / height)));
    if (next !== current) setCurrent(next);
  };

  const togglePlay = (index: number) => {
    const video = videoRefs.current[index];
    if (!video) return;
    if (video.paused) void video.play().catch(() => undefined);
    else video.pause();
  };

  const toggleLike = async (post: Post) => {
    if (!user) {
      push("Inicia sesión para dar me gusta.", "info");
      return;
    }
    if (liking === post.id) return;
    const previous = reactionViewFromPost(post);
    const target = previous.reaction ? "" : "like";
    const optimistic = optimisticReaction(previous, target, { label: "Me gusta", tone: "var(--griid-like)" });
    update({ ...post, my_reaction: optimistic.reaction, likes: optimistic.likes, reactions: optimistic.breakdown });
    setLiking(post.id);
    try {
      const data = await api.react(post.id, target);
      const next = applyServerReaction(previous, data.state);
      update({ ...post, my_reaction: next.reaction, likes: next.likes, reactions: next.breakdown });
    } catch (error) {
      update(post);
      push(error instanceof Error ? error.message : "No se pudo registrar la reacción.", "error");
    } finally {
      setLiking(null);
    }
  };

  const share = async (post: Post) => {
    try {
      if (user) await api.sharePost(post.id);
    } catch {
      // El enlace sigue siendo útil aunque el contador social no esté disponible.
    }
    const url = `${window.location.origin}/v2/p/${post.id}`;
    try {
      if (navigator.share) await navigator.share({ title: "GRIID", text: authorName(post), url });
      else await navigator.clipboard?.writeText(url);
      push("Enlace del vídeo listo para compartir.", "success");
    } catch {
      push("No se pudo abrir el menú de compartir.", "info");
    }
  };

  const emptyBody = searching
    ? "Prueba con otro término o vuelve a Para ti."
    : scope === "following" && !user
      ? "Inicia sesión para ver los clips de las cuentas que sigues."
      : scope === "following"
        ? "Sigue a más jugadores para llenar esta vista."
        : "Los clips reales que publique la comunidad aparecerán aquí.";

  return (
    <div className={styles.feed} data-testid="video-feed">
      <div className={styles.viewport}>
        <div className={styles.topBar}>
          {searching ? (
            <div className={styles.searchStatus} role="status">
              <span>Resultados para “{term}”</span>
              <button type="button" onClick={onClearSearch}>Limpiar</button>
            </div>
          ) : (
            <div className={styles.scopeTabs} role="tablist" aria-label="Origen del feed de vídeos">
              <button
                type="button"
                role="tab"
                aria-selected={scope === "foryou"}
                className={`${styles.scopeTab} ${scope === "foryou" ? styles.scopeTabActive : ""}`.trim()}
                data-testid="video-tab-foryou"
                onClick={() => onScopeChange("foryou")}
              >
                Para ti
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={scope === "following"}
                className={`${styles.scopeTab} ${scope === "following" ? styles.scopeTabActive : ""}`.trim()}
                data-testid="video-tab-following"
                onClick={() => onScopeChange("following")}
              >
                Siguiendo
              </button>
            </div>
          )}
          <div className={styles.topActions}>
            {items.length > 0 ? <span className={styles.position} aria-live="polite">{current + 1} / {items.length}</span> : null}
            <button
              type="button"
              className={styles.roundButton}
              onClick={() => setMuted((value) => !value)}
              aria-label={muted ? "Activar sonido" : "Silenciar"}
              data-testid="video-mute"
            >
              <Icon name={muted ? "volume_off" : "volume_up"} size={21} />
            </button>
          </div>
        </div>

        {items.length ? (
          <div
            ref={trackRef}
            className={styles.reelTrack}
            onScroll={onScroll}
            data-testid="video-player"
            aria-label="Reproductor de vídeos"
          >
            {items.map((post, index) => {
              const active = index === current;
              return (
                <article
                  key={post.id}
                  className={styles.slide}
                  aria-hidden={!active}
                  inert={!active}
                  data-testid="video-slide"
                  data-post-id={post.id}
                >
                  <div className={styles.frame}>
                    <video
                      ref={(node) => { videoRefs.current[index] = node; }}
                      src={post.clip_url}
                      poster={post.clip_poster_url || undefined}
                      className={styles.reelVideo}
                      playsInline
                      loop
                      autoPlay={active}
                      muted={muted}
                      preload={active ? "auto" : Math.abs(index - current) === 1 ? "metadata" : "none"}
                      onClick={() => togglePlay(index)}
                      aria-label={`Vídeo de ${authorName(post)}`}
                    />
                    <div className={styles.topScrim} aria-hidden="true" />
                    <div className={styles.bottomScrim} aria-hidden="true" />

                    <div className={styles.actions} data-testid="video-actions">
                      <Link to={`/u/${post.author.id}`} className={styles.creatorAvatar} aria-label={`Abrir perfil de ${authorName(post)}`}>
                        <GriidAvatar src={avatarFor(post.author)} alt="" size={48} ring="gold" online={post.author.is_online} />
                      </Link>
                      <button
                        type="button"
                        className={`${styles.action} ${post.my_reaction ? styles.actionLiked : ""}`.trim()}
                        onClick={() => void toggleLike(post)}
                        aria-label="Me gusta"
                        aria-pressed={Boolean(post.my_reaction)}
                        data-testid="video-like"
                      >
                        <Icon name="favorite" size={27} filled={Boolean(post.my_reaction)} />
                        <span className={styles.actionCount}>{formatCount(post.likes)}</span>
                      </button>
                      <button
                        type="button"
                        className={styles.action}
                        onClick={() => openComments(post, update)}
                        aria-label="Ver comentarios"
                        data-testid="video-comments"
                      >
                        <Icon name="chat_bubble" size={25} />
                        <span>{formatCount(post.comments_count)}</span>
                      </button>
                      <button
                        type="button"
                        className={styles.action}
                        onClick={() => void share(post)}
                        aria-label="Compartir vídeo"
                        data-testid="video-share"
                      >
                        <Icon name="share" size={25} />
                      </button>
                      {typeof post.views === "number" && post.views > 0 ? (
                        <span className={styles.viewStat} aria-label={`${post.views} reproducciones`}>
                          <Icon name="visibility" size={24} />
                          <span>{formatCount(post.views)}</span>
                        </span>
                      ) : null}
                    </div>

                    <div className={styles.copy} data-testid="video-copy">
                      <Link to={`/u/${post.author.id}`} className={styles.author} data-testid="video-author">
                        @{post.author.handle || post.author.id}
                      </Link>
                      {post.body ? <p>{post.body}</p> : null}
                      <span className={styles.meta}>
                        {formatCount(post.likes)} me gusta · {formatCount(post.comments_count)} comentarios
                        {typeof post.views === "number" && post.views > 0
                          ? ` · ${formatCount(post.views)} reproducciones`
                          : ""}
                      </span>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <div className={styles.state} data-testid="video-empty">
            <EmptyState
              icon={searching ? "search_off" : "videocam_off"}
              title={searching ? "Sin vídeos para esa búsqueda" : scope === "following" ? "No hay vídeos de cuentas que sigues" : "Todavía no hay vídeos"}
              body={emptyBody}
              action={searching ? (
                <button type="button" className={styles.stateAction} onClick={onClearSearch}>Volver a Para ti</button>
              ) : scope === "following" && !user ? (
                <Link to="/entrar?next=%2Fexplorar%2Fvideos" className={styles.stateAction}>Iniciar sesión</Link>
              ) : scope === "following" ? (
                <button type="button" className={styles.stateAction} onClick={() => onScopeChange("foryou")}>Descubrir vídeos</button>
              ) : (
                <Link to="/crear/video" className={styles.stateAction}>Crear el primer vídeo</Link>
              )}
            />
          </div>
        )}
      </div>
    </div>
  );
}

export function VideoExplorePage() {
  const [params, setParams] = useSearchParams();
  const { user, loading: sessionLoading } = useSession();
  const { push } = useToast();
  const [scope, setScope] = useState<Scope>("foryou");
  const term = (params.get("q") || "").trim();
  const searching = term.length >= 2;

  const feedQuery = useQuery({
    queryKey: ["explore", "videos", scope, user?.id],
    queryFn: () => api.feed(60, scope === "following" ? "following" : "videos"),
    enabled: !searching && (scope === "foryou" || Boolean(user)),
    staleTime: 30_000,
    retry: 1
  });
  const searchQuery = useQuery({
    queryKey: ["explore", "video-search", term],
    queryFn: () => api.search(term),
    enabled: searching,
    staleTime: 20_000,
    retry: 1
  });

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = previous; };
  }, []);

  const items = searching ? searchQuery.data?.posts ?? [] : feedQuery.data?.items ?? [];
  const videos = useMemo(() => uniqueById(items).filter((post) => Boolean(post.clip_url)), [items]);
  const loading = searching ? searchQuery.isLoading : sessionLoading || feedQuery.isLoading;
  const error = searching ? searchQuery.error : feedQuery.error;

  const chooseScope = (next: Scope) => {
    setScope(next);
    if (next === "following" && !user) {
      push("Inicia sesión para ver los vídeos de las cuentas que sigues.", "info");
    }
  };

  const clearSearch = () => {
    const next = new URLSearchParams(params);
    next.delete("q");
    setParams(next, { replace: true });
  };

  return (
    <GriidAppShell active="explorar" headerVariant="hub" immersive>
      {loading ? (
        <div className={styles.page} data-testid="explore-page">
          <div className={styles.state} aria-busy="true">
            <div className={styles.loadingCard}>
              <span className={styles.loadingLine} />
              <span className={styles.loadingLineShort} />
              <span className={styles.loadingAvatar} />
            </div>
          </div>
        </div>
      ) : error ? (
        <div className={styles.page} data-testid="explore-page">
          <div className={styles.state}>
            <ErrorState message={videoError(error)} onRetry={() => void (searching ? searchQuery.refetch() : feedQuery.refetch())} />
          </div>
        </div>
      ) : (
        <div className={styles.page} data-testid="explore-page">
          <ReelFeed
            posts={videos}
            scope={scope}
            searching={searching}
            term={term}
            onScopeChange={chooseScope}
            onClearSearch={clearSearch}
          />
        </div>
      )}
    </GriidAppShell>
  );
}
