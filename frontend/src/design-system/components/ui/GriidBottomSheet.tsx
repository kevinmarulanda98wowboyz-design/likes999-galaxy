import { useCallback, useEffect, useId, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../../../components/foundation/Icon";
import styles from "../../styles/components.module.css";

export type GriidBottomSheetProps = {
  open: boolean;
  onClose: () => void;
  title?: string;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
  closeOnBackdrop?: boolean;
  onBeforeClose?: () => boolean;
  expandable?: boolean;
  compact?: boolean;
  className?: string;
};

const FOCUSABLE = [
  "a[href]",
  "button:not([disabled])",
  "textarea:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "[tabindex]:not([tabindex='-1'])"
].join(",");

export function GriidBottomSheet({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  closeOnBackdrop = true,
  onBeforeClose,
  expandable = false,
  compact = false,
  className = ""
}: GriidBottomSheetProps) {
  const titleId = useId();
  const descriptionId = useId();
  const sheetRef = useRef<HTMLDivElement>(null);
  const previousFocus = useRef<HTMLElement | null>(null);
  const historyPushed = useRef(false);
  const closingRef = useRef(false);
  const dragStart = useRef(0);
  const dragging = useRef(false);
  const dragOffset = useRef(0);
  const onCloseRef = useRef(onClose);
  const onBeforeCloseRef = useRef(onBeforeClose);
  const [closing, setClosing] = useState(false);
  const [dragY, setDragY] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const [viewportHeight, setViewportHeight] = useState<number | null>(null);

  useEffect(() => {
    onCloseRef.current = onClose;
    onBeforeCloseRef.current = onBeforeClose;
  }, [onClose, onBeforeClose]);

  const close = useCallback(() => {
    if (closingRef.current) return;
    if (onBeforeCloseRef.current?.() === false) return;
    closingRef.current = true;
    setClosing(true);
    if (historyPushed.current) {
      historyPushed.current = false;
      window.history.back();
    }
    window.setTimeout(() => onCloseRef.current(), 190);
  }, []);

  useEffect(() => {
    if (!open) return;
    closingRef.current = false;
    setClosing(false);
    setDragY(0);
    setExpanded(false);
    dragOffset.current = 0;
    previousFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    try {
      window.history.pushState({ ...(window.history.state || {}), griidSheet: true }, "");
      historyPushed.current = true;
    } catch {
      historyPushed.current = false;
    }

    const onPop = () => {
      if (!historyPushed.current) return;
      historyPushed.current = false;
      if (closingRef.current) return;
      if (onBeforeCloseRef.current?.() === false) {
        try {
          window.history.pushState({ ...(window.history.state || {}), griidSheet: true }, "");
          historyPushed.current = true;
        } catch {
          historyPushed.current = false;
        }
        return;
      }
      closingRef.current = true;
      setClosing(true);
      window.setTimeout(() => onCloseRef.current(), 190);
    };

    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        close();
        return;
      }
      if (event.key !== "Tab") return;
      const focusables = Array.from(
        sheetRef.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? []
      ).filter((node) => node.offsetParent !== null);
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    window.addEventListener("popstate", onPop);
    window.addEventListener("keydown", onKey);
    const focusTimer = window.setTimeout(() => sheetRef.current?.focus(), 30);

    return () => {
      window.removeEventListener("popstate", onPop);
      window.removeEventListener("keydown", onKey);
      window.clearTimeout(focusTimer);
      document.body.style.overflow = previousOverflow;
      previousFocus.current?.focus();
      if (historyPushed.current) {
        historyPushed.current = false;
        window.history.back();
      }
    };
  }, [open, close]);

  useEffect(() => {
    if (!open || typeof window === "undefined") return;
    const viewport = window.visualViewport;
    if (!viewport) return;
    const update = () => setViewportHeight(Math.round(viewport.height));
    update();
    viewport.addEventListener("resize", update);
    viewport.addEventListener("scroll", update);
    return () => {
      viewport.removeEventListener("resize", update);
      viewport.removeEventListener("scroll", update);
      setViewportHeight(null);
    };
  }, [open]);

  if (!open || typeof document === "undefined") return null;

  const startDrag = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    dragging.current = true;
    dragStart.current = event.clientY;
    dragOffset.current = 0;
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const moveDrag = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragging.current) return;
    const offset = Math.max(-96, Math.min(140, event.clientY - dragStart.current));
    dragOffset.current = offset;
    setDragY(offset);
  };

  const endDrag = () => {
    if (!dragging.current) return;
    dragging.current = false;
    const offset = dragOffset.current;
    if (offset > 88) {
      close();
    } else if (expandable && offset < -40) {
      setExpanded(true);
    } else if (expandable && expanded && offset > 40) {
      setExpanded(false);
    }
    dragOffset.current = 0;
    setDragY(0);
  };

  return createPortal(
    <div
      className={`${styles.overlay} ${styles.sheetOverlay} ${closing ? styles.sheetOverlayClosing : ""}`.trim()}
      onMouseDown={(event) => {
        if (closeOnBackdrop && event.target === event.currentTarget) close();
      }}
    >
      <div
        ref={sheetRef}
        className={`${styles.sheet} ${compact ? styles.sheetCompact : ""} ${expandable ? styles.sheetExpandable : ""} ${expanded ? styles.sheetExpanded : ""} ${closing ? styles.sheetClosing : ""} ${className}`.trim()}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
        aria-describedby={description ? descriptionId : undefined}
        tabIndex={-1}
        data-expanded={expanded ? "true" : undefined}
        style={{
          ...(dragY ? { transform: `translateY(${dragY}px)` } : {}),
          ...(viewportHeight ? { "--griid-sheet-viewport": `${viewportHeight}px` } : {})
        } as CSSProperties}
      >
        <div
          className={styles.sheetGrabber}
          aria-hidden="true"
          onPointerDown={startDrag}
          onPointerMove={moveDrag}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
        />
        <div className={styles.dialogHead}>
          <div>
            {title ? <h2 id={titleId} className={styles.dialogTitle}>{title}</h2> : <span />}
            {description ? <p id={descriptionId} className={styles.dialogDescription}>{description}</p> : null}
          </div>
          <button type="button" className={styles.closeButton} onClick={close} aria-label="Cerrar">
            <Icon name="close" size={22} />
          </button>
        </div>
        <div className={styles.dialogBody}>{children}</div>
        {footer ? <div className={styles.dialogFooter}>{footer}</div> : null}
      </div>
    </div>,
    document.body
  );
}
