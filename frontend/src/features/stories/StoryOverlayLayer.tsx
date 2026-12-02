import { useRef } from "react";
import { paintOrder, type OverlayItem } from "./storyOverlay";
import styles from "./StoryOverlayLayer.module.css";

type Props = {
  items: OverlayItem[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onMove: (id: string, x: number, y: number) => void;
};

/**
 * Capa editable sobre el lienzo 9:16. Las posiciones son fracciones del
 * lienzo (no píxeles), así lo que se ve es lo que se quema en la imagen.
 */
export function StoryOverlayLayer({ items, selectedId, onSelect, onMove }: Props) {
  const surfaceRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<{ id: string; pointerId: number } | null>(null);

  const pointToUnit = (clientX: number, clientY: number) => {
    const box = surfaceRef.current?.getBoundingClientRect();
    if (!box || box.width === 0 || box.height === 0) return null;
    return {
      x: (clientX - box.left) / box.width,
      y: (clientY - box.top) / box.height
    };
  };

  return (
    <div className={styles.surface} ref={surfaceRef} data-testid="story-overlay-surface">
      {paintOrder(items).map((item) => {
        const active = item.id === selectedId;
        return (
          <div
            key={item.id}
            role="button"
            tabIndex={0}
            aria-label={item.kind === "sticker" ? `Sticker ${item.text}` : `Texto ${item.text}`}
            aria-pressed={active}
            className={`${styles.item} ${active ? styles.itemActive : ""}`.trim()}
            style={{
              left: `${item.x * 100}%`,
              top: `${item.y * 100}%`,
              color: item.color,
              fontSize: `clamp(12px, ${item.size * 100}cqh, 64px)`,
              textAlign: item.align,
              fontWeight: item.bold ? 700 : 500,
              zIndex: item.z
            }}
            onPointerDown={(event) => {
              onSelect(item.id);
              dragRef.current = { id: item.id, pointerId: event.pointerId };
              (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
            }}
            onPointerMove={(event) => {
              const drag = dragRef.current;
              if (!drag || drag.id !== item.id || drag.pointerId !== event.pointerId) return;
              const point = pointToUnit(event.clientX, event.clientY);
              if (!point) return;
              onMove(item.id, point.x, point.y);
            }}
            onPointerUp={() => {
              dragRef.current = null;
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                onSelect(item.id);
              }
            }}
          >
            {item.text}
          </div>
        );
      })}
    </div>
  );
}
