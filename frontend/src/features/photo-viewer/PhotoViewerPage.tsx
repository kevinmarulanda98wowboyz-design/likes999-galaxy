import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent
} from "react";
import { useQuery } from "@tanstack/react-query";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useSession } from "../../lib/session";
import { Avatar } from "../../components/brand/Avatar";
import { Icon } from "../../components/foundation/Icon";
import { useSocial } from "../social/SocialProvider";
import { PostShareSheet } from "../social/PostActionSheets";
import {
  clampPhotoIndex,
  formatPhotoCount,
  formatPhotoDate,
  photoVisibility,
  photosForPost
} from "./photoViewer";
import { blurhashToDataUrl } from "./blurhash";
import styles from "./PhotoViewerPage.module.css";

type Mode = "idle" | "drag" | "pan" | "swipe" | "pinch";
type Point = { x: number; y: number };

const clamp = (value: number, min: number, max: number) =>
  Math.min(Math.max(value, min), max);

export function PhotoViewerPage() {
  const { postId: rawPostId, index: rawIndex } = useParams();
  const postId = Number(rawPostId);
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useSession();
  const { openComments } = useSocial();
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["post", postId],
    queryFn: () => api.getPost(postId),
    enabled: Number.isFinite(postId) && postId > 0
  });
  const post = data?.post;
  const photos = useMemo(() => (post ? photosForPost(post) : []), [post]);
  const index = clampPhotoIndex(Number(rawIndex), photos.length);
  const photo = photos[index];
  const blurUrl = useMemo(() => {
    const hash = photo?.blurhash || post?.blurhash || "";
    return hash ? blurhashToDataUrl(hash) : "";
  }, [photo?.blurhash, post?.blurhash]);

  const stageRef = useRef<HTMLDivElement>(null);
  const sheetRef = useRef<HTMLElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const ptsRef = useRef(new Map<number, Point>());
  const modeRef = useRef<Mode>("idle");
  const startRef = useRef({ x: 0, y: 0, dist: 0, scale: 1, offsetX: 0, offsetY: 0 });
  const movedRef = useRef(false);
  const lastTapRef = useRef(0);
  const sheetDragRef = useRef<{ y: number } | null>(null);
  const sheetMovedRef = useRef(false);
  const likeInFlight = useRef(false);
  const viewedPhotoRef = useRef("");

  const [scale, setScale] = useState(1);
  const scaleRef = useRef(1);
  const [origin, setOrigin] = useState<[number, number]>([50, 50]);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [sheet, setSheet] = useState<"peek" | "full">("peek");
  const [dragging, setDragging] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [imgError, setImgError] = useState(false);
  const [imgKey, setImgKey] = useState(0);
  const [hint, setHint] = useState(false);
  const [liked, setLiked] = useState(false);
  const [likes, setLikes] = useState(0);
  const [comments, setComments] = useState(0);
  const [shares, setShares] = useState(0);
  const [shareOpen, setShareOpen] = useState(false);
  const [views, setViews] = useState(0);

  useEffect(() => {
    scaleRef.current = scale;
  }, [scale]);

  useEffect(() => {
    if (!post) return;
    setLiked(Boolean(post.my_reaction));
    setLikes(post.likes || 0);
    setComments(post.comments_count || 0);
    setShares(post.shares || 0);
  }, [post?.id, post?.my_reaction, post?.likes, post?.comments_count, post?.shares]);

  useEffect(() => {
    setScale(1);
    scaleRef.current = 1;
    setOrigin([50, 50]);
    setOffset({ x: 0, y: 0 });
    setLoaded(false);
    setImgError(false);
    setImgKey((current) => current + 1);
  }, [index, photo?.url]);

  useEffect(() => {
    const root = document.documentElement;
    const previous = root.style.overflow;
    root.style.overflow = "hidden";
    return () => {
      root.style.overflow = previous;
    };
  }, []);

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    return () => previous?.focus?.();
  }, []);

  useEffect(() => {
    try {
      if (window.localStorage.getItem("griid.pv.hint")) return;
    } catch {
      // Storage can be blocked; the hint still shows for this visit.
    }
    setHint(true);
    const timer = window.setTimeout(() => {
      setHint(false);
      try {
        window.localStorage.setItem("griid.pv.hint", "1");
      } catch {
        // Ignore a blocked storage write.
      }
    }, 2000);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    setViews(post?.views || 0);
  }, [post?.id, post?.views, index]);

  useEffect(() => {
    if (!post) return;
    const key = `pv:${post.id}:${index}`;
    if (viewedPhotoRef.current === key) return;
    viewedPhotoRef.current = key;
    try {
      const cached = window.sessionStorage.getItem(key);
      if (cached !== null) {
        setViews(Number(cached) || 0);
        return;
      }
    } catch {
      // Storage can be blocked; the backend still deduplicates by day.
    }
    void api
      .viewPhoto(post.id, index)
      .then((result) => {
        const total = result.post_views ?? result.views;
        setViews(total);
        try {
          window.sessionStorage.setItem(key, String(total));
        } catch {
          // The backend already deduplicated the opening.
        }
      })
      .catch(() => undefined);
  }, [post?.id, index]);

  useEffect(() => {
    [index - 1, index + 1].forEach((neighbor) => {
      const url = photos[neighbor]?.url;
      if (url) new Image().src = url;
    });
  }, [index, photos]);

  const resetPull = useCallback(() => {
    stageRef.current?.style.setProperty("--pull", "0px");
    sheetRef.current?.style.setProperty("--pull", "0px");
  }, []);

  const resetSwipe = useCallback(() => {
    stageRef.current?.style.setProperty("--swipe", "0px");
  }, []);

  useEffect(() => {
    resetPull();
    resetSwipe();
  }, [index, resetPull, resetSwipe]);

  const close = useCallback(() => {
    if (location.key !== "default") navigate(-1);
    else navigate("/", { replace: true });
  }, [location.key, navigate]);

  const go = useCallback(
    (next: number) => {
      if (!post || photos.length <= 1) return;
      const target = clampPhotoIndex(next, photos.length);
      if (target === index) return;
      navigate(`/p/${post.id}/${target}`, { replace: true });
    },
    [index, navigate, photos.length, post]
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
      if (event.key === "ArrowRight") go(index + 1);
      if (event.key === "ArrowLeft") go(index - 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close, go, index]);

  const toggleZoomAt = (clientX: number, clientY: number) => {
    if (scaleRef.current > 1) {
      scaleRef.current = 1;
      setScale(1);
      setOrigin([50, 50]);
      setOffset({ x: 0, y: 0 });
      return;
    }
    const rect = stageRef.current?.getBoundingClientRect();
    if (!rect) return;
    scaleRef.current = 2.4;
    setOrigin([
      ((clientX - rect.left) / rect.width) * 100,
      ((clientY - rect.top) / rect.height) * 100
    ]);
    setScale(2.4);
    setOffset({ x: 0, y: 0 });
  };

  const onDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    ptsRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (ptsRef.current.size === 2) {
      const [a, b] = [...ptsRef.current.values()];
      startRef.current = {
        ...startRef.current,
        dist: Math.hypot(a.x - b.x, a.y - b.y),
        scale: scaleRef.current
      };
      modeRef.current = "pinch";
      setDragging(false);
      return;
    }
    if (ptsRef.current.size > 2) return;
    startRef.current = {
      ...startRef.current,
      x: event.clientX,
      y: event.clientY,
      offsetX: offset.x,
      offsetY: offset.y
    };
    modeRef.current = scaleRef.current > 1 ? "pan" : "idle";
    movedRef.current = false;
  };

  const onMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!ptsRef.current.has(event.pointerId)) return;
    ptsRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });

    if (modeRef.current === "pinch" && ptsRef.current.size >= 2) {
      const [a, b] = [...ptsRef.current.values()];
      const distance = Math.hypot(a.x - b.x, a.y - b.y);
      if (startRef.current.dist > 0) {
        const next = clamp(startRef.current.scale * (distance / startRef.current.dist), 1, 4);
        scaleRef.current = next;
        setScale(next);
      }
      movedRef.current = true;
      return;
    }

    const dx = event.clientX - startRef.current.x;
    const dy = event.clientY - startRef.current.y;
    if (Math.abs(dx) > 6 || Math.abs(dy) > 6) movedRef.current = true;

    if (modeRef.current === "idle" && scaleRef.current === 1) {
      if (Math.abs(dy) > 8 && Math.abs(dy) > Math.abs(dx)) {
        modeRef.current = "drag";
        setDragging(true);
      } else if (Math.abs(dx) > 8) {
        modeRef.current = "swipe";
        setDragging(true);
      }
    }

    if (modeRef.current === "drag") {
      const pull = dy < 0 ? dy * 0.35 : dy;
      stageRef.current?.style.setProperty("--pull", `${pull}px`);
      sheetRef.current?.style.setProperty("--pull", `${pull}px`);
    }

    if (modeRef.current === "swipe") {
      stageRef.current?.style.setProperty("--swipe", `${dx}px`);
    }

    if (modeRef.current === "pan") {
      setOffset({
        x: startRef.current.offsetX + dx,
        y: startRef.current.offsetY + dy
      });
    }
  };

  const onUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    ptsRef.current.delete(event.pointerId);
    if (ptsRef.current.size > 0) {
      if (modeRef.current === "pinch" && ptsRef.current.size === 1) {
        const [remaining] = [...ptsRef.current.values()];
        startRef.current = {
          ...startRef.current,
          x: remaining.x,
          y: remaining.y,
          offsetX: offset.x,
          offsetY: offset.y
        };
        modeRef.current = scaleRef.current > 1 ? "pan" : "idle";
      }
      return;
    }

    const mode = modeRef.current;
    const dx = event.clientX - startRef.current.x;
    const dy = event.clientY - startRef.current.y;

    if (mode === "drag") {
      resetPull();
      if (dy > 120) {
        close();
        return;
      }
      if (dy < -60) setSheet("full");
      else if (dy > 60) setSheet("peek");
    }

    if (mode === "swipe") {
      resetSwipe();
      if (Math.abs(dx) > 70) go(dx < 0 ? index + 1 : index - 1);
    }

    if (mode === "pan" && scaleRef.current <= 1.02) {
      scaleRef.current = 1;
      setScale(1);
      setOffset({ x: 0, y: 0 });
    }

    if (mode === "idle" && !movedRef.current && Math.abs(dx) < 6 && Math.abs(dy) < 6) {
      const now = Date.now();
      if (now - lastTapRef.current < 300) {
        lastTapRef.current = 0;
        toggleZoomAt(event.clientX, event.clientY);
      } else {
        lastTapRef.current = now;
      }
    }

    setDragging(false);
    modeRef.current = "idle";
  };

  const onCancel = () => {
    ptsRef.current.clear();
    sheetDragRef.current = null;
    sheetMovedRef.current = false;
    modeRef.current = "idle";
    resetPull();
    resetSwipe();
    setDragging(false);
  };

  const onSheetDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    event.stopPropagation();
    event.currentTarget.setPointerCapture?.(event.pointerId);
    sheetDragRef.current = { y: event.clientY };
    sheetMovedRef.current = false;
    setDragging(true);
  };

  const onSheetMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!sheetDragRef.current) return;
    const dy = event.clientY - sheetDragRef.current.y;
    if (Math.abs(dy) > 6) sheetMovedRef.current = true;
    stageRef.current?.style.setProperty("--pull", `${dy}px`);
    sheetRef.current?.style.setProperty("--pull", `${dy}px`);
  };

  const onSheetUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!sheetDragRef.current) return;
    const dy = event.clientY - sheetDragRef.current.y;
    sheetDragRef.current = null;
    resetPull();
    setDragging(false);
    if (dy > 80) setSheet("peek");
    else if (dy < -60) setSheet("full");
  };

  const toggleSheet = () => setSheet((current) => (current === "peek" ? "full" : "peek"));

  const onGrabClick = () => {
    if (sheetMovedRef.current) {
      sheetMovedRef.current = false;
      return;
    }
    toggleSheet();
  };

  const toggleLike = async () => {
    if (!post || likeInFlight.current) return;
    if (!user) {
      navigate(`/entrar?next=${encodeURIComponent(location.pathname)}`);
      return;
    }
    const previous = { liked, likes };
    const nextLiked = !liked;
    setLiked(nextLiked);
    setLikes((current) => Math.max(0, current + (nextLiked ? 1 : -1)));
    likeInFlight.current = true;
    try {
      const result = await api.react(post.id, nextLiked ? "like" : "");
      setLiked(Boolean(result.state.reaction));
      setLikes(result.state.likes);
    } catch {
      setLiked(previous.liked);
      setLikes(previous.likes);
    } finally {
      likeInFlight.current = false;
    }
  };

  const retryImage = () => {
    setImgError(false);
    setLoaded(false);
    setImgKey((current) => current + 1);
  };

  if (isLoading) {
    return (
      <div className={styles.pv} role="dialog" aria-modal="true" aria-label="Foto">
        <button ref={closeRef} type="button" className={styles.btn} onClick={close} aria-label="Cerrar">
          <Icon name="close" size={24} />
        </button>
        <div className={styles.state} role="status" aria-live="polite">
          <span className={styles.spinner} />
          <p>Cargando foto…</p>
        </div>
      </div>
    );
  }

  if (isError || !post) {
    return (
      <div className={styles.pv} role="dialog" aria-modal="true" aria-label="Foto">
        <button ref={closeRef} type="button" className={styles.btn} onClick={close} aria-label="Cerrar">
          <Icon name="close" size={24} />
        </button>
        <div className={styles.state}>
          <Icon name="image_not_supported" size={40} />
          <h1>Publicación no disponible</h1>
          <p>{error instanceof Error ? error.message : "No se encontró la publicación."}</p>
          <button type="button" className={styles.retry} onClick={close}>
            Cerrar
          </button>
        </div>
      </div>
    );
  }

  if (!photo) {
    return (
      <div className={styles.pv} role="dialog" aria-modal="true" aria-label="Foto">
        <button ref={closeRef} type="button" className={styles.btn} onClick={close} aria-label="Cerrar">
          <Icon name="close" size={24} />
        </button>
        <div className={styles.state}>
          <Icon name="hide_image" size={40} />
          <h1>Esta publicación no tiene fotos</h1>
          <button type="button" className={styles.retry} onClick={close}>
            Cerrar
          </button>
        </div>
      </div>
    );
  }

  const visibility = photoVisibility(post);

  return (
    <div
      className={styles.pv}
      data-dragging={dragging}
      role="dialog"
      aria-modal="true"
      aria-label={`Foto de ${post.author.display_name}`}
    >
      <div
        ref={stageRef}
        className={styles.stage}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onCancel}
      >
        {!imgError ? (
          <>
            <div
              className={styles.blur}
              aria-hidden="true"
              style={
                blurUrl
                  ? {
                      backgroundImage: `url(${blurUrl})`,
                      backgroundPosition: "center",
                      backgroundSize: "cover",
                      filter: "blur(18px)",
                      transform: "scale(1.08)"
                    }
                  : undefined
              }
            />
            <img
              key={imgKey}
              className={styles.img}
              data-loaded={loaded}
              src={photo.url}
              alt={photo.alt || post.body || ""}
              draggable={false}
              decoding="async"
              fetchPriority="high"
              style={{
                transform: `translate3d(calc(var(--swipe, 0px) + ${offset.x}px), ${offset.y}px, 0) scale(${scale})`,
                transformOrigin: `${origin[0]}% ${origin[1]}%`
              }}
              onLoad={() => setLoaded(true)}
              onError={() => setImgError(true)}
            />
          </>
        ) : (
          <div className={styles.imageError} role="img" aria-label="No se pudo cargar">
            <Icon name="broken_image" size={38} />
            <span>No se pudo cargar</span>
            <button type="button" className={styles.retry} onClick={retryImage}>
              Reintentar
            </button>
          </div>
        )}
        {photos.length > 1 ? (
          <div className={styles.dots} aria-hidden="true">
            {photos.map((item, dotIndex) => (
              <i key={`${item.url}-${dotIndex}`} data-on={dotIndex === index} />
            ))}
          </div>
        ) : null}
        {hint ? (
          <p className={styles.hint} role="status">
            Pellizca para ampliar
          </p>
        ) : null}
      </div>

      <button ref={closeRef} type="button" className={styles.btn} onClick={close} aria-label="Cerrar">
        <Icon name="close" size={24} />
      </button>

      <section ref={sheetRef} className={styles.sheet} data-state={sheet} aria-label="Detalles de la foto">
        <div
          className={styles.grab}
          onClick={onGrabClick}
          onPointerDown={onSheetDown}
          onPointerMove={onSheetMove}
          onPointerUp={onSheetUp}
          onPointerCancel={onCancel}
          role="button"
          tabIndex={0}
          aria-label={sheet === "peek" ? "Ampliar detalles" : "Contraer detalles"}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              toggleSheet();
            }
          }}
        />

        <div className={styles.author}>
          <Avatar user={post.author} size={36} />
          <div className={styles.identity}>
            <strong>{post.author.display_name}</strong>
            <span className={styles.meta}>
              <Icon name={visibility.icon} size={12} />
              {visibility.label} · <time dateTime={post.created_at}>{formatPhotoDate(post.created_at)}</time>
            </span>
          </div>
        </div>

        <p className={styles.caption} onClick={() => setSheet("full")}>
          {post.body}
        </p>

        <div className={styles.bar}>
          <button
            type="button"
            className={styles.react}
            aria-pressed={liked}
            onClick={() => void toggleLike()}
          >
            <Icon name="favorite" size={18} filled={liked} />
            <span aria-live="polite">{formatPhotoCount(likes)}</span>
          </button>
          <button
            type="button"
            className={styles.react}
            onClick={() => openComments(post, (next) => setComments(next.comments_count || 0))}
            aria-label={`Ver comentarios: ${comments}`}
          >
            <Icon name="chat_bubble" size={18} />
            <span>{formatPhotoCount(comments)}</span>
          </button>
          <button
            type="button"
            className={styles.react}
            onClick={() => setShareOpen(true)}
            aria-label={`Compartir: ${shares}`}
          >
            <Icon name="share" size={18} />
            <span>{formatPhotoCount(shares)}</span>
          </button>
          <span
            className={styles.views}
            aria-label={`${views} ${views === 1 ? "visualización" : "visualizaciones"}`}
          >
            <Icon name="visibility" size={16} /> {formatPhotoCount(views)}{" "}
            {views === 1 ? "visualización" : "visualizaciones"}
          </span>
        </div>
      </section>

      <PostShareSheet
        post={post}
        open={shareOpen}
        onClose={() => {
          setShareOpen(false);
          void refetch();
        }}
      />
    </div>
  );
}
