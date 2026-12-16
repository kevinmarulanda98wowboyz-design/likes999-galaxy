import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type WheelEvent as ReactWheelEvent } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../../components/foundation/Icon";
import styles from "./PhotoFramingEditor.module.css";

export type PhotoFramingKind = "avatar" | "cover";

export type PhotoFramingResult = {
  file: File | null;
  unchanged: boolean;
};

type Point = { x: number; y: number };
type Offset = { x: number; y: number };

const ZOOM_MIN = 1;
const ZOOM_MAX = 4;
const OUTPUT_SIZE: Record<PhotoFramingKind, { width: number; height: number }> = {
  avatar: { width: 1024, height: 1024 },
  cover: { width: 1920, height: 800 }
};

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value));
}

function pointerDistance(first: Point, second: Point) {
  return Math.hypot(second.x - first.x, second.y - first.y);
}

export function PhotoFramingEditor({
  open,
  kind,
  file,
  src,
  busy = false,
  onCancel,
  onApply
}: {
  open: boolean;
  kind: PhotoFramingKind;
  file?: File | null;
  src?: string | null;
  busy?: boolean;
  onCancel: () => void;
  onApply: (result: PhotoFramingResult) => void | Promise<void>;
}) {
  const frameRef = useRef<HTMLDivElement>(null);
  const pointers = useRef(new Map<number, Point>());
  const dragRef = useRef<{ id: number; start: Point; offset: Offset } | null>(null);
  const pinchRef = useRef<{ distance: number; zoom: number } | null>(null);
  const onCancelRef = useRef(onCancel);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [frame, setFrame] = useState({ width: 0, height: 0 });
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState<Offset>({ x: 0, y: 0 });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    onCancelRef.current = onCancel;
  }, [onCancel]);

  useEffect(() => {
    if (!open) return;
    setImage(null);
    setFrame({ width: 0, height: 0 });
    setZoom(1);
    setOffset({ x: 0, y: 0 });
    setError("");

    let cancelled = false;
    let objectUrl = "";
    const source = file ? (objectUrl = URL.createObjectURL(file)) : (src || "");
    if (!source) {
      setError("No hay una imagen para ajustar.");
      return () => {
        if (objectUrl) URL.revokeObjectURL(objectUrl);
      };
    }

    const next = new Image();
    next.crossOrigin = "anonymous";
    next.onload = () => {
      if (!cancelled) setImage(next);
    };
    next.onerror = () => {
      if (!cancelled) setError("No se pudo cargar la imagen. Prueba con JPG, PNG o WebP.");
    };
    next.src = source;

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [file, open, src]);

  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onCancelRef.current();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", onKey);
    };
  }, [busy, open]);

  useEffect(() => {
    if (!open || !image) return;
    const node = frameRef.current;
    if (!node) return;
    const measure = () => setFrame({ width: node.clientWidth, height: node.clientHeight });
    measure();
    window.addEventListener("resize", measure);
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    observer?.observe(node);
    return () => {
      window.removeEventListener("resize", measure);
      observer?.disconnect();
    };
  }, [image, open]);

  const baseScale = useMemo(() => {
    if (!image || !frame.width || !frame.height) return 1;
    return Math.max(frame.width / image.naturalWidth, frame.height / image.naturalHeight);
  }, [frame.height, frame.width, image]);

  const displayed = useMemo(() => {
    if (!image) return { width: 0, height: 0, maxX: 0, maxY: 0 };
    const width = image.naturalWidth * baseScale * zoom;
    const height = image.naturalHeight * baseScale * zoom;
    return {
      width,
      height,
      maxX: Math.max(0, (width - frame.width) / 2),
      maxY: Math.max(0, (height - frame.height) / 2)
    };
  }, [baseScale, frame.height, frame.width, image, zoom]);

  const clampOffset = useCallback((next: Offset, nextZoom = zoom): Offset => {
    if (!image || !frame.width || !frame.height) return next;
    const width = image.naturalWidth * baseScale * nextZoom;
    const height = image.naturalHeight * baseScale * nextZoom;
    return {
      x: clamp(next.x, -Math.max(0, (width - frame.width) / 2), Math.max(0, (width - frame.width) / 2)),
      y: clamp(next.y, -Math.max(0, (height - frame.height) / 2), Math.max(0, (height - frame.height) / 2))
    };
  }, [baseScale, frame.height, frame.width, image, zoom]);

  const applyZoom = useCallback((next: number) => {
    const value = clamp(next, ZOOM_MIN, ZOOM_MAX);
    setZoom(value);
    setOffset((current) => clampOffset(current, value));
  }, [clampOffset]);

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.currentTarget.setPointerCapture?.(event.pointerId);
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.current.size === 1) {
      dragRef.current = {
        id: event.pointerId,
        start: { x: event.clientX, y: event.clientY },
        offset
      };
      pinchRef.current = null;
    } else if (pointers.current.size === 2) {
      const [first, second] = [...pointers.current.values()];
      pinchRef.current = { distance: Math.max(1, pointerDistance(first, second)), zoom };
      dragRef.current = null;
    }
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!pointers.current.has(event.pointerId)) return;
    event.preventDefault();
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });

    if (pointers.current.size >= 2) {
      const [first, second] = [...pointers.current.values()];
      if (pinchRef.current) {
        const distance = Math.max(1, pointerDistance(first, second));
        applyZoom(pinchRef.current.zoom * (distance / pinchRef.current.distance));
      }
      return;
    }

    const drag = dragRef.current;
    if (!drag || drag.id !== event.pointerId) return;
    setOffset(clampOffset({
      x: drag.offset.x + (event.clientX - drag.start.x),
      y: drag.offset.y + (event.clientY - drag.start.y)
    }));
  };

  const finishPointer = (event: ReactPointerEvent<HTMLDivElement>) => {
    pointers.current.delete(event.pointerId);
    if (pointers.current.size === 0) {
      dragRef.current = null;
      pinchRef.current = null;
      return;
    }
    if (pointers.current.size === 1) {
      const [remaining] = [...pointers.current.entries()];
      dragRef.current = {
        id: remaining[0],
        start: { x: remaining[1].x, y: remaining[1].y },
        offset
      };
      pinchRef.current = null;
    }
  };

  const onWheel = (event: ReactWheelEvent<HTMLDivElement>) => {
    event.preventDefault();
    applyZoom(zoom * (event.deltaY < 0 ? 1.08 : 0.92));
  };

  const save = async () => {
    if (!image || !frame.width || !frame.height || saving || busy) return;
    if (!file && src && zoom === 1 && Math.abs(offset.x) < 0.5 && Math.abs(offset.y) < 0.5) {
      await onApply({ file: null, unchanged: true });
      return;
    }

    setSaving(true);
    setError("");
    try {
      const output = OUTPUT_SIZE[kind];
      const base = Math.max(output.width / image.naturalWidth, output.height / image.naturalHeight);
      const drawWidth = image.naturalWidth * base * zoom;
      const drawHeight = image.naturalHeight * base * zoom;
      const drawX = (output.width - drawWidth) / 2 + offset.x * (output.width / frame.width);
      const drawY = (output.height - drawHeight) / 2 + offset.y * (output.height / frame.height);
      const canvas = document.createElement("canvas");
      canvas.width = output.width;
      canvas.height = output.height;
      const context = canvas.getContext("2d");
      if (!context) throw new Error("El navegador no pudo preparar el lienzo.");
      context.fillStyle = "#0e0e10";
      context.fillRect(0, 0, output.width, output.height);
      context.imageSmoothingEnabled = true;
      context.imageSmoothingQuality = "high";
      context.drawImage(image, drawX, drawY, drawWidth, drawHeight);

      const blob = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob((value) => value ? resolve(value) : reject(new Error("No se pudo generar la imagen.")), "image/jpeg", 0.92);
      });
      const outputFile = new File([blob], `griid-${kind}-${Date.now()}.jpg`, { type: "image/jpeg" });
      await onApply({ file: outputFile, unchanged: false });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo preparar la imagen.");
    } finally {
      setSaving(false);
    }
  };

  if (!open || typeof document === "undefined") return null;

  const titleId = `griid-photo-editor-title-${kind}`;
  const disabled = saving || busy;

  return createPortal(
    <div className={styles.overlay} role="presentation">
      <section className={styles.dialog} role="dialog" aria-modal="true" aria-labelledby={titleId} data-testid="photo-framing-editor">
        <header className={styles.dialogHeader}>
          <div>
            <h2 id={titleId} className={styles.title}>{kind === "avatar" ? "Ajusta tu foto de perfil" : "Ajusta tu portada"}</h2>
            <p className={styles.subtitle}>{kind === "avatar" ? "Así se verá en tu perfil circular." : "Así se verá en la cabecera de tu perfil."}</p>
          </div>
          <button type="button" className={styles.close} onClick={onCancel} disabled={disabled} aria-label="Cerrar editor">
            <Icon name="close" size={22} />
          </button>
        </header>

        <div className={styles.stage}>
          <div
            ref={frameRef}
            className={`${styles.frame} ${kind === "avatar" ? styles.avatarFrame : styles.coverFrame}`.trim()}
            data-testid="photo-framing-frame"
            data-pinch-zoom
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={finishPointer}
            onPointerCancel={finishPointer}
            onWheel={onWheel}
            onDoubleClick={() => { setZoom(1); setOffset({ x: 0, y: 0 }); }}
          >
            {image ? (
              <img
                className={styles.preview}
                src={image.src}
                alt=""
                draggable={false}
                style={{
                  width: displayed.width,
                  height: displayed.height,
                  transform: `translate(calc(-50% + ${offset.x}px), calc(-50% + ${offset.y}px))`
                }}
              />
            ) : (
              <span className={styles.frameState}>{error || "Cargando imagen..."}</span>
            )}
            {kind === "cover" ? <span className={styles.safeGuide} aria-hidden="true" /> : null}
          </div>
        </div>

        <div className={styles.zoomRow}>
          <button type="button" className={styles.zoomButton} onClick={() => applyZoom(zoom - 0.1)} disabled={zoom <= ZOOM_MIN} aria-label="Reducir imagen">
            <Icon name="remove" size={19} />
          </button>
          <input
            className={styles.zoomRange}
            type="range"
            min={ZOOM_MIN}
            max={ZOOM_MAX}
            step="0.01"
            value={zoom}
            onChange={(event) => applyZoom(Number(event.target.value))}
            aria-label="Nivel de zoom"
          />
          <button type="button" className={styles.zoomButton} onClick={() => applyZoom(zoom + 0.1)} disabled={zoom >= ZOOM_MAX} aria-label="Ampliar imagen">
            <Icon name="add" size={19} />
          </button>
          <button type="button" className={styles.centerButton} onClick={() => setOffset({ x: 0, y: 0 })}>
            <Icon name="center_focus_strong" size={18} />
            Centrar
          </button>
        </div>

        <p className={styles.hint}>Arrastra para mover. Usa dos dedos o el control para ampliar y reducir. Toca dos veces para volver al centro.</p>
        {error ? <p className={styles.error} role="alert">{error}</p> : null}

        <footer className={styles.actions}>
          <button type="button" className={styles.cancel} onClick={onCancel} disabled={disabled} data-testid="photo-framing-cancel">Cancelar</button>
          <button type="button" className={styles.save} onClick={() => void save()} disabled={disabled || !image || !frame.width} data-testid="photo-framing-save">
            {disabled ? "Preparando..." : "Guardar encuadre"}
          </button>
        </footer>
      </section>
    </div>,
    document.body
  );
}
