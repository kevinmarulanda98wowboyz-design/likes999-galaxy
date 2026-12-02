import { useState } from "react";
import { Icon } from "../foundation/Icon";
import { aspectRatio, backdropStyle } from "../../features/stories/storyMath";
import styles from "./MediaFrame.module.css";

export type MediaFrameProps = {
  src: string;
  /** Dimensiones reales si el backend las conoce; si no, se miden al cargar. */
  width?: number | null;
  height?: number | null;
  alt?: string;
  priority?: boolean;
  /** Rellena el contenedor (carrusel) en vez de dictar su propia proporcion. */
  fill?: boolean;
  className?: string;
};

/**
 * Fotografia completa sobre su propio fondo difuminado.
 *
 * Regla: la imagen nunca se recorta ni se deforma (``object-fit: contain``).
 * Cuando no hay proporcion conocida se mide al cargar; si la imagen falla se
 * muestra el aviso neutro en vez de un icono de otra foto.
 */
export function MediaFrame({ src, width, height, alt = "", priority, fill, className }: MediaFrameProps) {
  const known = aspectRatio(width ?? null, height ?? null);
  const [measured, setMeasured] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const ratio = known || measured;

  if (failed) {
    return (
      <div className={styles.fallback} role="img" aria-label="Imagen no disponible">
        <Icon name="image_not_supported" size={28} />
        <span>Imagen no disponible</span>
      </div>
    );
  }

  return (
    <div
      className={`${styles.frame} ${fill ? styles.fill : ""} ${className || ""}`.trim()}
      style={!fill && ratio ? { aspectRatio: ratio } : undefined}
      data-testid="media-frame"
    >
      <span className={styles.backdrop} style={backdropStyle(src)} aria-hidden="true" />
      <img
        className={styles.image}
        src={src}
        alt={alt}
        loading={priority ? "eager" : "lazy"}
        decoding="async"
        onLoad={(event) => {
          const image = event.currentTarget;
          if (!known && image.naturalWidth && image.naturalHeight) {
            setMeasured(`${image.naturalWidth} / ${image.naturalHeight}`);
          }
        }}
        onError={() => setFailed(true)}
      />
    </div>
  );
}
