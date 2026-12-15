import { useEffect, useRef, useState, type CSSProperties, type PointerEvent } from "react";
import { Icon } from "../../components/foundation/Icon";
import { layerTransform, type StoryLayer } from "./storyLayers";
import styles from "./StoryLayerView.module.css";

type Props = {
  layers: StoryLayer[];
  selectedId?: string | null;
  interactive?: boolean;
  onSelect?: (id: string) => void;
  onPointerDownLayer?: (event: PointerEvent<HTMLDivElement>, id: string) => void;
  onDoubleClickLayer?: (id: string) => void;
};

function useStageSize() {
  const ref = useRef<HTMLDivElement | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const update = () => {
      const rect = node.getBoundingClientRect();
      setSize({ width: rect.width, height: rect.height });
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return { ref, size };
}

function TimeSticker({ fontSize }: { fontSize: number }) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <span className={styles.pill} style={{ fontSize }}>
      <Icon name="schedule" size={Math.round(fontSize * 1.05)} />
      {now.toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" })}
    </span>
  );
}

export function StoryLayerView({
  layers,
  selectedId = null,
  interactive = false,
  onSelect,
  onPointerDownLayer,
  onDoubleClickLayer
}: Props) {
  const { ref, size } = useStageSize();
  const textSize = size.width ? size.width * 0.068 : 26;
  const stickerSize = size.width ? size.width * 0.11 : 42;
  const pillSize = size.width ? Math.max(10, size.width * 0.034) : 13;

  return (
    <div
      ref={ref}
      className={`${styles.surface} ${interactive ? styles.interactive : ""}`.trim()}
      data-testid="story-layer-surface"
    >
      {layers.map((layer) => {
        const selected = interactive && selectedId === layer.id;
        const style: CSSProperties = {
          transform: layerTransform(layer, size.width, size.height),
          transformOrigin: "0 0"
        };
        return (
          <div
            key={layer.id}
            className={`${styles.layer} ${selected ? styles.selected : ""}`.trim()}
            data-story-layer={layer.id}
            data-kind={layer.kind}
            data-selected={selected || undefined}
            style={style}
            onPointerDown={
              interactive
                ? (event) => {
                    onSelect?.(layer.id);
                    onPointerDownLayer?.(event, layer.id);
                  }
                : undefined
            }
            onDoubleClick={interactive ? () => onDoubleClickLayer?.(layer.id) : undefined}
          >
            {layer.kind === "text" ? (
              <span
                className={`${styles.text} ${styles[`highlight${layer.highlight}`]} ${styles[`style${layer.style}`]}`.trim()}
                style={{ fontSize: textSize, textAlign: layer.align, maxWidth: size.width ? size.width * 0.78 : undefined }}
              >
                {layer.text}
              </span>
            ) : null}
            {layer.kind === "sticker" ? (
              <span className={styles.sticker} style={{ fontSize: stickerSize }}>
                {layer.sticker}
              </span>
            ) : null}
            {layer.kind === "time" ? <TimeSticker fontSize={pillSize} /> : null}
            {layer.kind === "location" ? (
              <span className={styles.pill} style={{ fontSize: pillSize }}>
                <Icon name="location_on" size={Math.round(pillSize * 1.05)} />
                {layer.label}
              </span>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
