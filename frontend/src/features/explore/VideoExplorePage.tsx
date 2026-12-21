import { useEffect, useMemo, useRef, useState, type MouseEvent, type UIEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, avatarFor, BACKEND_ORIGIN, type Post } from "../../lib/api";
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

declare global {
  interface Window {
    adsbygoogle?: unknown[];
  }
}

type Scope = "foryou" | "following";

const ADSENSE_CLIENT = "ca-pub-4628365603985976";
const ADSENSE_VIDEO_SLOT = "7647337834";
const ADSENSE_SCRIPT_ID = "griid-adsense-video";
const ADSENSE_SCRIPT_URL =
  `https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=${ADSENSE_CLIENT}`;
// Un solo anuncio por carga del feed, despues del sexto clip. No se inserta si
// quedaria al final: la ultima impresion debe ser contenido, no publicidad.
const AD_AFTER = 6;
// Duracion del bloque de video, alineada con LIKES999_AD_MIN_WATCH_SECONDS.
const AD_SECONDS = 20;
const AD_FILL_TIMEOUT_MS = 6000;
const AD_UNFILLED_TIMEOUT_MS = 1200;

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

type HeartBurst = { id: number; postId: number; x: number; y: number };
type FeedEntry = { kind: "post"; post: Post } | { kind: "ad"; id: string };

function VideoAdSlide({ active, onFinished }: { active: boolean; onFinished: () => void }) {
  const [started, setStarted] = useState(false);
  const [filled, setFilled] = useState(false);
  const [unfilled, setUnfilled] = useState(false);
  const [remaining, setRemaining] = useState(AD_SECONDS);
  const pushed = useRef(false);
  const completed = useRef(false);
  const insRef = useRef<HTMLModElement | null>(null);
  const onFinishedRef = useRef(onFinished);

  useEffect(() => {
    onFinishedRef.current = onFinished;
  }, [onFinished]);

  useEffect(() => {
    if (active) setStarted(true);
  }, [active]);

  useEffect(() => {
    if (!started || pushed.current) return;
    pushed.current = true;
    try {
      (window.adsbygoogle = window.adsbygoogle || []).push({});
    } catch {
      // Si el loader aun no esta listo, Google procesa la cola al cargar.
    }
  }, [started]);

  useEffect(() => {
    const node = insRef.current;
    if (!started || !node) return;
    const sync = () => {
      const status = node.getAttribute("data-ad-status");
      if (status === "filled") {
        setFilled(true);
        setUnfilled(false);
      } else if (status === "unfilled") {
        setUnfilled(true);
      }
    };
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(node, { attributes: true, attributeFilter: ["data-ad-status"] });
    return () => observer.disconnect();
  }, [started]);

  useEffect(() => {
    if (!active || !started || filled || completed.current) return;
    const timer = window.setTimeout(() => {
      if (completed.current) return;
      completed.current = true;
      onFinishedRef.current();
    }, unfilled ? AD_UNFILLED_TIMEOUT_MS : AD_FILL_TIMEOUT_MS);
    return () => window.clearTimeout(timer);
  }, [active, started, filled, unfilled]);

  useEffect(() => {
    if (!active || !filled || completed.current) return;
    const startedAt = Date.now();
    setRemaining(AD_SECONDS);
    const tick = () => {
      const left = Math.max(0, AD_SECONDS - Math.floor((Date.now() - startedAt) / 1000));
      setRemaining(left);
      if (left <= 0 && !completed.current) {
        completed.current = true;
        onFinishedRef.current();
      }
    };
    tick();
    const timer = window.setInterval(tick, 250);
    return () => window.clearInterval(timer);
  }, [active, filled]);

  const progress = Math.min(100, Math.max(0, ((AD_SECONDS - remaining) / AD_SECONDS) * 100));

  return (
    <article
      className={`${styles.slide} ${styles.adSlide}`}
      aria-hidden={!active}
      inert={!active}
      data-testid="video-ad-slide"
    >
      <div className={styles.adCard}>
        <div className={styles.adMeta}>
          <span className={styles.adLabel}>Publicidad</span>
          {filled ? <span className={styles.adCount}>{remaining}s</span> : null}
        </div>
        {filled ? (
          <span className={styles.adProgress} aria-hidden="true">
            <span style={{ width: `${progress}%` }} />
          </span>
        ) : null}
        {started ? (
          <ins
            ref={insRef}
            className="adsbygoogle"
            style={{ display: "block" }}
            data-ad-client={ADSENSE_CLIENT}
            data-ad-slot={ADSENSE_VIDEO_SLOT}
            data-ad-format="auto"
            data-full-width-responsive="true"
          />
        ) : (
          <span className={styles.adPlaceholder} aria-hidden="true" />
        )}
        <p className={styles.adHint}>
          {filled ? "El siguiente clip empieza en unos segundos." : "Desliza para seguir viendo clips."}
        </p>
      </div>
    </article>
  );
}

function ReelFeed({ posts, scope, searching, term, onScopeChange, onClearSearch }: ReelFeedProps) {
  const trackRef = useRef<HTMLDivElement>(null);
  const videoRefs = useRef<Array<HTMLVideoElement | null>>([]);
  const [current, setCurrent] = useState(0);
  const [muted, setMuted] = useState(true);
  const [local, setLocal] = useState<Record<number, Post>>({});
  const [liking, setLiking] = useState<number | null>(null);
  const [bursts, setBursts] = useState<HeartBurst[]>([]);
  const viewedRef = useRef(new Set<number>());
  const tapTimer = useRef<number | null>(null);
  const burstTimers = useRef<number[]>([]);
  const lastTap = useRef({ postId: 0, at: 0 });
  const { user } = useSession();
  const { openComments } = useSocial();
  const { push } = useToast();

  const items = useMemo(() => posts.map((post) => local[post.id] ?? post), [posts, local]);
  const entries = useMemo<FeedEntry[]>(() => {
    const out: FeedEntry[] = [];
    items.forEach((post, index) => {
      out.push({ kind: "post", post });
      if (index === AD_AFTER - 1 && items.length > AD_AFTER + 1) {
        out.push({ kind: "ad", id: `ad-${post.id}` });
      }
    });
    return out;
  }, [items]);
  const hasAd = entries.some((entry) => entry.kind === "ad");

  useEffect(() => {
    if (!hasAd) return;
    if (document.getElementById(ADSENSE_SCRIPT_ID)) return;
    const script = document.createElement("script");
    script.id = ADSENSE_SCRIPT_ID;
    script.async = true;
    script.crossOrigin = "anonymous";
    script.src = ADSENSE_SCRIPT_URL;
    document.head.appendChild(script);
    return () => {
      script.remove();
      document
        .querySelectorAll("ins.adsbygoogle, iframe[id^='aswift'], iframe[id^='google_ads_iframe'], [id^='aswift'], [id^='google_ads_iframe'], .adsbygoogle")
        .forEach((node) => node.remove());
    };
  }, [hasAd]);

  useEffect(() => {
    setCurrent(0);
    if (tapTimer.current) window.clearTimeout(tapTimer.current);
    tapTimer.current = null;
    lastTap.current = { postId: 0, at: 0 };
    trackRef.current?.scrollTo({ top: 0, behavior: "auto" });
  }, [scope, searching, term]);

  useEffect(() => {
    if (!entries.length) return;
    if (current > entries.length - 1) setCurrent(entries.length - 1);
  }, [current, entries.length]);

  useEffect(() => {
    entries.forEach((entry, index) => {
      if (entry.kind === "ad") videoRefs.current[index] = null;
    });
  }, [entries]);

  useEffect(() => {
    videoRefs.current.forEach((video, index) => {
      if (!video) return;
      if (index === current) {
        if (video.paused) void video.play().catch(() => undefined);
      } else if (!video.paused) {
        video.pause();
      }
    });
  }, [current, entries.length]);

  useEffect(() => {
    videoRefs.current.forEach((video) => {
      if (video) video.muted = muted;
    });
  }, [muted, entries.length]);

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
    if (tapTimer.current) window.clearTimeout(tapTimer.current);
    burstTimers.current.forEach((timer) => window.clearTimeout(timer));
  }, []);

  const update = (post: Post) => {
    setLocal((value) => ({ ...value, [post.id]: post }));
  };

  const activeEntry = entries[current];
  const activePost = activeEntry?.kind === "post" ? activeEntry.post : undefined;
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
    const next = Math.max(0, Math.min(entries.length - 1, Math.round(event.currentTarget.scrollTop / height)));
    if (next !== current) setCurrent(next);
  };

  const setReaction = async (post: Post, target: "" | "like") => {
    if (!user) {
      push("Inicia sesión para dar me gusta.", "info");
      return;
    }
    if (liking === post.id) return;
    const previous = reactionViewFromPost(post);
    if (previous.reaction === target) return;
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

  const toggleLike = (post: Post) => void setReaction(post, post.my_reaction ? "" : "like");

  const burstHeart = (event: MouseEvent<HTMLVideoElement>, post: Post) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const id = Date.now() + Math.random();
    setBursts((value) => [
      ...value,
      { id, postId: post.id, x: event.clientX - rect.left, y: event.clientY - rect.top }
    ]);
    const timer = window.setTimeout(() => {
      setBursts((value) => value.filter((item) => item.id !== id));
      burstTimers.current = burstTimers.current.filter((item) => item !== timer);
    }, 720);
    burstTimers.current.push(timer);
  };

  const doubleTapLike = (event: MouseEvent<HTMLVideoElement>, post: Post) => {
    if (tapTimer.current) window.clearTimeout(tapTimer.current);
    tapTimer.current = null;
    if (!user) {
      push("Inicia sesión para dar me gusta.", "info");
      return;
    }
    burstHeart(event, post);
    if (!post.my_reaction) void setReaction(post, "like");
  };

  const onVideoTap = (event: MouseEvent<HTMLVideoElement>, index: number, post: Post) => {
    const now = Date.now();
    const double = lastTap.current.postId === post.id && now - lastTap.current.at < 300;
    lastTap.current = { postId: post.id, at: now };
    const wasMuted = muted;
    if (wasMuted) setMuted(false);

    if (double) {
      doubleTapLike(event, post);
      return;
    }

    if (tapTimer.current) window.clearTimeout(tapTimer.current);
    tapTimer.current = window.setTimeout(() => {
      tapTimer.current = null;
      const video = videoRefs.current[index];
      if (!video) return;
      if (wasMuted) {
        if (video.paused) void video.play().catch(() => undefined);
      } else if (video.paused) {
        void video.play().catch(() => undefined);
      } else {
        video.pause();
      }
    }, 220);
  };

  const share = async (post: Post) => {
    try {
      if (user) await api.sharePost(post.id);
    } catch {
      // El enlace sigue siendo útil aunque el contador social no esté disponible.
    }
    const url = `${BACKEND_ORIGIN}/v2/p/${post.id}`;
    try {
      if (navigator.share) await navigator.share({ title: "GRIID", text: authorName(post), url });
      else await navigator.clipboard?.writeText(url);
      push("Enlace del vídeo listo para compartir.", "success");
    } catch {
      push("No se pudo abrir el menú de compartir.", "info");
    }
  };

  const scrollToEntry = (index: number) => {
    const track = trackRef.current;
    if (!track) return;
    const target = Math.max(0, Math.min(entries.length - 1, index));
    track.scrollTo({ top: track.clientHeight * target, behavior: "smooth" });
    setCurrent(target);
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
            {entries.length > 0 ? <span className={styles.position} aria-live="polite">{current + 1} / {entries.length}</span> : null}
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
            {entries.map((entry, index) => {
              const active = index === current;
              if (entry.kind === "ad") {
                return (
                  <VideoAdSlide
                    key={entry.id}
                    active={active}
                    onFinished={() => scrollToEntry(index + 1)}
                  />
                );
              }
              const post = entry.post;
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
                      onClick={(event) => onVideoTap(event, index, post)}
                      aria-label={`Vídeo de ${authorName(post)}. Toca para activar el sonido y doble toque para dar me gusta.`}
                    />
                    {bursts.filter((burst) => burst.postId === post.id).map((burst) => (
                      <span
                        key={burst.id}
                        className={styles.heartBurst}
                        style={{ left: burst.x, top: burst.y }}
                        aria-hidden="true"
                        data-testid="video-heart-burst"
                      >
                        <Icon name="favorite" size={96} filled />
                      </span>
                    ))}
                    <div className={styles.topScrim} aria-hidden="true" />
                    <div className={styles.bottomScrim} aria-hidden="true" />

                    <div className={styles.actions} data-testid="video-actions">
                      <Link to={`/u/${post.author.id}`} className={styles.creatorAvatar} aria-label={`Abrir perfil de ${authorName(post)}`}>
                        <GriidAvatar src={avatarFor(post.author)} alt="" size={48} ring={post.author.frame ? "gold" : "muted"} online={post.author.is_online} frame={post.author.frame} />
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
                        {authorName(post)}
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
    <GriidAppShell active="explorar" headerVariant="hub" immersive showHeader={false}>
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
