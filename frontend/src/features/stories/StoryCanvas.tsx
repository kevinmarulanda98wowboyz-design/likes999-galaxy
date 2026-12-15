import { useEffect, useRef, type ReactNode } from "react";
import { backdropStyle, storyMediaStyle, type StoryMediaTransform } from "./storyMath";
import styles from "./StoryCanvas.module.css";

export type StoryCanvasProps = {
  kind: "image" | "video";
  src: string;
  /** Fotograma inicial del video (data URL) para el fondo difuminado. */
  poster?: string;
  body?: string;
  musicLabel?: string;
  /** Filtro CSS del efecto elegido en el editor; se quema igual al publicar. */
  filter?: string;
  /** Linea de credito exacta cuando la licencia la exige. */
  musicCredit?: string;
  /** El visor reproduce solo la historia activa. */
  active?: boolean;
  /** El visor avanza cuando el video termina. */
  onEnded?: () => void;
  /** Con musica de catalogo, el video no aporta una segunda pista de audio. */
  muted?: boolean;
  /** Editor: cover. Visor: contain para no perder lo publicado. */
  fit?: "contain" | "cover";
  /** Zoom y desplazamiento del medio; el fondo difuminado queda detrás. */
  media?: StoryMediaTransform;
  /** Capas normalizadas, encima del medio y debajo del cromo. */
  overlay?: ReactNode;
  className?: string;
};

/**
 * Lienzo 9:16 de historia.
 *
 * La pieza se muestra **completa** (``object-fit: contain``) y el espacio que
 * sobra lo ocupa la misma imagen ampliada y difuminada: nunca se estira, nunca
 * se recorta y no aparecen franjas negras. En video el fondo es el fotograma
 * inicial, de modo que no se decodifica dos veces el mismo archivo.
 */
export function StoryCanvas({
  kind,
  src,
  poster,
  body,
  musicLabel,
  filter = "",
  musicCredit,
  active = true,
  onEnded,
  muted = false,
  fit = "contain",
  media,
  overlay,
  className
}: StoryCanvasProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = 0;
    void video.play().catch(() => undefined);
  }, [src]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    if (active) void video.play().catch(() => undefined);
    else video.pause();
  }, [active]);

  const backdrop = backdropStyle(kind === "image" ? src : poster || "");
  const backdropClass = `${styles.backdrop} ${backdrop ? "" : styles.backdropFallback}`.trim();

  return (
    <div className={`${styles.canvas} ${className || ""}`.trim()} data-testid="story-canvas">
      <div className={backdropClass} style={backdrop} aria-hidden="true" />
      <div className={styles.mediaWrap}>
        <div className={styles.mediaTransform} style={storyMediaStyle(media)}>
          {kind === "video" ? (
            <video
              ref={videoRef}
              className={`${styles.media} ${fit === "cover" ? styles.mediaCover : ""}`.trim()}
              src={src}
              poster={poster}
              playsInline
              muted={muted}
              controls={false}
              preload="metadata"
              onEnded={onEnded}
              data-testid="story-video"
            />
          ) : (
            <img
              className={`${styles.media} ${fit === "cover" ? styles.mediaCover : ""}`.trim()}
              src={src}
              alt=""
              decoding="async"
              style={filter ? { filter } : undefined}
              data-testid="story-image"
            />
          )}
        </div>
      </div>
      <div className={styles.shade} aria-hidden="true" />
      {overlay}
      {musicCredit ? (
        <p className={styles.credit} data-testid="story-music-credit">
          {musicCredit}
        </p>
      ) : null}

      {musicLabel ? (
        <div className={styles.musicTag} data-testid="story-music-tag">
          <span className={styles.musicIcon} aria-hidden="true">♪</span>
          <span>{musicLabel}</span>
        </div>
      ) : null}
      {body ? <p className={styles.caption}>{body}</p> : null}
    </div>
  );
}
