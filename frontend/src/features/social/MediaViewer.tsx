import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../../components/foundation/Icon";
import styles from "./MediaViewer.module.css";

export type MediaItem = {
  type: "image" | "video";
  src: string;
  poster?: string;
  alt?: string;
};

export function MediaViewer({
  items,
  index,
  onClose,
  onIndexChange
}: {
  items: MediaItem[];
  index: number;
  onClose: () => void;
  onIndexChange: (index: number) => void;
}) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const item = items[index];

  useEffect(() => {
    if (!item) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key === "ArrowRight" && items.length > 1) onIndexChange((index + 1) % items.length);
      if (event.key === "ArrowLeft" && items.length > 1) onIndexChange((index - 1 + items.length) % items.length);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener("keydown", onKey);
    };
  }, [item, index, items.length, onClose, onIndexChange]);

  if (!item || typeof document === "undefined") return null;

  return createPortal(
    <div className={styles.overlay} role="dialog" aria-modal="true" aria-label="Visor multimedia">
      <button ref={closeRef} type="button" className={styles.close} onClick={onClose} aria-label="Cerrar visor">
        <Icon name="close" size={26} />
      </button>
      {items.length > 1 ? (
        <>
          <button
            type="button"
            className={`${styles.nav} ${styles.prev}`}
            onClick={() => onIndexChange((index - 1 + items.length) % items.length)}
            aria-label="Anterior"
          >
            <Icon name="chevron_left" size={30} />
          </button>
          <button
            type="button"
            className={`${styles.nav} ${styles.next}`}
            onClick={() => onIndexChange((index + 1) % items.length)}
            aria-label="Siguiente"
          >
            <Icon name="chevron_right" size={30} />
          </button>
        </>
      ) : null}
      <div className={styles.stage} onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
        {item.type === "image" ? (
          <img className={styles.image} src={item.src} alt={item.alt || "Imagen de la publicación"} />
        ) : (
          <video
            className={styles.video}
            src={item.src}
            poster={item.poster}
            controls
            autoPlay
            playsInline
            preload="metadata"
          />
        )}
      </div>
      <div className={styles.bar}>
        <span>{items.length > 1 ? `${index + 1} / ${items.length}` : "GRIID"}</span>
      </div>
    </div>,
    document.body
  );
}
