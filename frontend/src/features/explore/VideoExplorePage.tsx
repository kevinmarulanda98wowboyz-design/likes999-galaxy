import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, avatarFor, type Post } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { uniqueById } from "../../lib/collections";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { useSocial } from "../social/SocialProvider";
import { GriidAppShell, GriidAvatar, GriidChip, GriidSkeleton } from "../../design-system";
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

function VideoThumb({ post, index, onOpen }: { post: Post; index: number; onOpen: (index: number) => void }) {
  return (
    <button type="button" className={styles.thumb} onClick={() => onOpen(index)} aria-label={`Reproducir vídeo de ${authorName(post)}`}>
      {post.clip_poster_url ? (
        <img src={post.clip_poster_url} alt="" loading="lazy" className={styles.thumbMedia} />
      ) : (
        <video src={post.clip_url} muted playsInline preload="metadata" className={styles.thumbMedia} />
      )}
      <span className={styles.thumbScrim} aria-hidden="true" />
      <span className={styles.playMark} aria-hidden="true"><Icon name="play_arrow" size={28} filled /></span>
      <span className={styles.thumbCopy}>
        <span className={styles.thumbAuthor}>
          <GriidAvatar src={avatarFor(post.author)} alt="" size={26} ring="gold" />
          <strong>@{post.author?.handle || post.author?.id}</strong>
        </span>
        {post.body ? <span className={styles.thumbBody}>{post.body}</span> : null}
        <span className={styles.thumbMeta}>
          <span><Icon name="favorite" size={13} filled /> {formatCount(post.likes)}</span>
          <span><Icon name="chat_bubble" size={13} /> {formatCount(post.comments_count)}</span>
        </span>
      </span>
    </button>
  );
}

function ReelPlayer({
  posts,
  initialIndex,
  onClose,
  onChange
}: {
  posts: Post[];
  initialIndex: number;
  onClose: () => void;
  onChange: (index: number) => void;
}) {
  const trackRef = useRef<HTMLDivElement>(null);
  const videoRefs = useRef<Array<HTMLVideoElement | null>>([]);
  const [current, setCurrent] = useState(initialIndex);
  const [muted, setMuted] = useState(true);
  const [following, setFollowing] = useState<Record<number, boolean>>({});
  const [local, setLocal] = useState<Record<number, Post>>({});
  const { user } = useSession();
  const { openComments } = useSocial();
  const { push } = useToast();

  const currentPost = local[posts[current]?.id] ?? posts[current];

  useEffect(() => {
    const track = trackRef.current;
    if (!track || !track.clientHeight) return;
    track.scrollTo({ top: initialIndex * track.clientHeight, behavior: "auto" });
    setCurrent(initialIndex);
    onChange(initialIndex);
  }, [initialIndex, onChange]);

  useEffect(() => {
    videoRefs.current.forEach((video, index) => {
      if (!video) return;
      if (index === current) {
        video.play().catch(() => undefined);
      } else {
        video.pause();
        video.currentTime = 0;
      }
    });
  }, [current, posts]);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key === "ArrowDown") setCurrent((value) => Math.min(posts.length - 1, value + 1));
      if (event.key === "ArrowUp") setCurrent((value) => Math.max(0, value - 1));
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", onKey);
    };
  }, [onClose, posts.length]);

  useEffect(() => {
    const track = trackRef.current;
    if (!track) return;
    track.scrollTo({ top: current * track.clientHeight, behavior: "smooth" });
    onChange(current);
  }, [current, onChange]);

  const update = (post: Post) => {
    setLocal((value) => ({ ...value, [post.id]: post }));
  };

  const toggleLike = async (post: Post) => {
    const active = Boolean(post.my_reaction);
    try {
      const result = await api.react(post.id, active ? "like" : "like");
      update({
        ...post,
        my_reaction: result.state.liked ? result.state.reaction || "like" : "",
        likes: result.state.likes
      });
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo registrar la reacción.", "error");
    }
  };

  const toggleFollow = async (post: Post) => {
    if (!user || user.id === post.author.id) return;
    const active = following[post.author.id] ?? false;
    try {
      await (active ? api.unfollow(post.author.id) : api.follow(post.author.id));
      setFollowing((value) => ({ ...value, [post.author.id]: !active }));
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo seguir a este creador.", "error");
    }
  };

  const share = async (post: Post) => {
    try {
      await api.sharePost(post.id);
    } catch {
      // Sharing is still useful when the social counter is unavailable.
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

  if (!currentPost) return null;

  return (
    <div className={styles.player} role="dialog" aria-modal="true" aria-label="Reproductor de vídeos" data-testid="video-player">
      <header className={styles.playerHead}>
        <button type="button" className={styles.close} onClick={onClose} aria-label="Cerrar reproductor">
          <Icon name="close" size={22} />
        </button>
        <span>{current + 1} / {posts.length}</span>
        <button type="button" className={styles.mute} onClick={() => setMuted((value) => !value)} aria-label={muted ? "Activar sonido" : "Silenciar"}>
          <Icon name={muted ? "volume_off" : "volume_up"} size={21} />
        </button>
      </header>

      <div
        ref={trackRef}
        className={styles.reelTrack}
        onScroll={(event) => {
          const height = event.currentTarget.clientHeight;
          if (!height) return;
          const next = Math.max(0, Math.min(posts.length - 1, Math.round(event.currentTarget.scrollTop / height)));
          if (next !== current) setCurrent(next);
        }}
      >
        {posts.map((post, index) => {
          const item = local[post.id] ?? post;
          const isActive = index === current;
          return (
            <article key={post.id} className={styles.slide} aria-hidden={!isActive}>
              <video
                ref={(node) => { videoRefs.current[index] = node; }}
                src={item.clip_url}
                poster={item.clip_poster_url || undefined}
                className={styles.reelVideo}
                playsInline
                loop
                muted={muted}
                preload={isActive ? "auto" : "metadata"}
                onClick={() => setMuted((value) => !value)}
              />
              <div className={styles.reelScrim} aria-hidden="true" />
              <div className={styles.reelActions}>
                <Link to={`/u/${item.author.id}`} className={styles.creatorAvatar} aria-label={`Abrir perfil de ${authorName(item)}`}>
                  <GriidAvatar src={avatarFor(item.author)} alt="" size={48} ring="gold" />
                </Link>
                {user && user.id !== item.author.id ? (
                  <button type="button" className={`${styles.action} ${following[item.author.id] ? styles.actionActive : ""}`.trim()} onClick={() => void toggleFollow(item)} aria-label={following[item.author.id] ? "Dejar de seguir" : "Seguir creador"}>
                    <Icon name={following[item.author.id] ? "check" : "person_add"} size={23} />
                  </button>
                ) : null}
                <button type="button" className={`${styles.action} ${item.my_reaction ? styles.actionActive : ""}`.trim()} onClick={() => void toggleLike(item)} aria-label="Me gusta">
                  <Icon name="favorite" size={25} filled={Boolean(item.my_reaction)} />
                  <span>{formatCount(item.likes)}</span>
                </button>
                <button type="button" className={styles.action} onClick={() => openComments(item, update)} aria-label="Ver comentarios">
                  <Icon name="chat_bubble" size={24} />
                  <span>{formatCount(item.comments_count)}</span>
                </button>
                <button type="button" className={styles.action} onClick={() => void share(item)} aria-label="Compartir vídeo">
                  <Icon name="share" size={24} />
                </button>
              </div>
              <div className={styles.reelCopy}>
                <Link to={`/u/${item.author.id}`} className={styles.reelAuthor}>@{item.author.handle || item.author.id}</Link>
                {item.body ? <p>{item.body}</p> : null}
                <span className={styles.reelMeta}>{formatCount(item.likes)} me gusta · {formatCount(item.comments_count)} comentarios</span>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}

export function VideoExplorePage() {
  const [params, setParams] = useSearchParams();
  const { user, loading: sessionLoading } = useSession();
  const [scope, setScope] = useState<Scope>("foryou");
  const [selected, setSelected] = useState<number | null>(null);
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

  const items = searching ? searchQuery.data?.posts ?? [] : feedQuery.data?.items ?? [];
  const videos = useMemo(() => uniqueById(items).filter((post) => Boolean(post.clip_url)), [items]);
  const loading = searching ? searchQuery.isLoading : (sessionLoading || feedQuery.isLoading);
  const error = searching ? searchQuery.error : feedQuery.error;

  const clearSearch = () => {
    const next = new URLSearchParams(params);
    next.delete("q");
    setParams(next, { replace: true });
  };

  return (
    <GriidAppShell active="explorar" headerVariant="hub">
      <div className={styles.page} data-testid="explore-page">
        <header className={styles.head}>
          <div>
            <span className={styles.eyebrow}>GRIID · Vídeo</span>
            <h1>Explorar</h1>
            <p>Descubre clips verticales de la comunidad. Desliza para seguir viendo.</p>
          </div>
          <Link to="/crear/video" className={styles.createLink} aria-label="Crear vídeo">
            <Icon name="videocam" size={20} />
          </Link>
        </header>

        {searching ? (
          <div className={styles.searchStatus}>
            <span>Resultados para “{term}”</span>
            <button type="button" onClick={clearSearch}>Limpiar</button>
          </div>
        ) : (
          <div className={styles.scopeTabs} role="tablist" aria-label="Origen del feed de vídeos">
            <GriidChip selected={scope === "foryou"} onClick={() => setScope("foryou")}>Para ti</GriidChip>
            <GriidChip selected={scope === "following"} disabled={!user} title={user ? "" : "Inicia sesión para ver vídeos de cuentas que sigues"} onClick={() => setScope("following")}>Siguiendo</GriidChip>
          </div>
        )}

        {loading ? (
          <div className={styles.grid} aria-busy="true">
            {[0, 1, 2, 3].map((item) => <GriidSkeleton key={item} width="100%" height={220} />)}
          </div>
        ) : error ? (
          <ErrorState message={videoError(error)} onRetry={() => void (searching ? searchQuery.refetch() : feedQuery.refetch())} />
        ) : videos.length ? (
          <div className={styles.grid} aria-label="Vídeos de GRIID">
            {videos.map((post, index) => (
              <VideoThumb key={post.id} post={post} index={index} onOpen={setSelected} />
            ))}
          </div>
        ) : (
          <EmptyState
            icon="videocam_off"
            title={searching ? "Sin vídeos para esa búsqueda" : scope === "following" ? "No hay vídeos de cuentas que sigues" : "Todavía no hay vídeos"}
            body={searching ? "Prueba con otro término o vuelve a Para ti." : "Los clips reales que publique la comunidad aparecerán aquí."}
            action={<Link to="/crear/video" className={styles.emptyAction}>Crear el primer vídeo</Link>}
          />
        )}
      </div>

      {selected !== null && videos.length ? (
        <ReelPlayer
          posts={videos}
          initialIndex={selected}
          onClose={() => setSelected(null)}
          onChange={setSelected}
        />
      ) : null}
    </GriidAppShell>
  );
}
