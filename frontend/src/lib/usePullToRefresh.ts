import { useEffect, useRef, useState } from "react";

type Options = {
  onRefresh: () => void | Promise<void>;
  enabled?: boolean;
  threshold?: number;
  maxPull?: number;
  minVisibleMs?: number;
};

const FORM_SELECTOR = "input, textarea, select, [contenteditable='true']";

function scrollableAncestor(target: EventTarget | null): HTMLElement | null {
  let node: HTMLElement | null = target instanceof Element ? (target as HTMLElement) : null;
  while (node && node !== document.body && node !== document.documentElement) {
    const style = window.getComputedStyle(node);
    if (
      (style.overflowY === "auto" || style.overflowY === "scroll" || style.overflowY === "overlay") &&
      node.scrollHeight > node.clientHeight + 1
    ) {
      return node;
    }
    node = node.parentElement;
  }
  return null;
}

function isHorizontalScroller(target: EventTarget | null): boolean {
  let node: HTMLElement | null = target instanceof Element ? (target as HTMLElement) : null;
  while (node && node !== document.body) {
    const style = window.getComputedStyle(node);
    if (
      (style.overflowX === "auto" || style.overflowX === "scroll") &&
      node.scrollWidth > node.clientWidth + 1
    ) {
      return true;
    }
    node = node.parentElement;
  }
  return false;
}

export function usePullToRefresh({
  onRefresh,
  enabled = true,
  threshold = 56,
  maxPull = 72,
  minVisibleMs = 450
}: Options) {
  const [pull, setPull] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const pullRef = useRef(0);
  const refreshingRef = useRef(false);
  const refreshRef = useRef(onRefresh);
  refreshRef.current = onRefresh;

  useEffect(() => {
    if (!enabled) {
      pullRef.current = 0;
      setPull(0);
      return;
    }
    const start = { x: null as number | null, y: null as number | null, axis: null as "x" | "y" | null };

    const reset = () => {
      pullRef.current = 0;
      setPull(0);
    };

    const onStart = (event: TouchEvent) => {
      if (refreshingRef.current || event.touches.length !== 1) {
        reset();
        return;
      }
      const target = event.target instanceof Element ? event.target : null;
      if (
        target?.closest(FORM_SELECTOR) ||
        target?.closest("[data-pull-ignore]") ||
        target?.closest("[role='dialog'], [aria-modal='true']") ||
        isHorizontalScroller(target)
      ) {
        start.x = null;
        start.y = null;
        start.axis = null;
        return;
      }
      const scroller = scrollableAncestor(target);
      const top = scroller ? scroller.scrollTop : window.scrollY;
      if (top > 0) {
        start.x = null;
        start.y = null;
        start.axis = null;
        return;
      }
      start.x = event.touches[0].clientX;
      start.y = event.touches[0].clientY;
      start.axis = null;
    };

    const onMove = (event: TouchEvent) => {
      if (start.x == null || start.y == null || event.touches.length !== 1) return;
      const touch = event.touches[0];
      const dx = touch.clientX - start.x;
      const dy = touch.clientY - start.y;
      if (start.axis == null && (Math.abs(dx) > 6 || Math.abs(dy) > 6)) {
        start.axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y";
      }
      if (start.axis === "x") {
        reset();
        return;
      }
      const scroller = scrollableAncestor(event.target);
      const top = scroller ? scroller.scrollTop : window.scrollY;
      if (dy <= 0 || top > 0) {
        reset();
        return;
      }
      const resisted = Math.min(maxPull, dy * 0.45);
      pullRef.current = resisted;
      setPull(resisted);
      if (dy > 8) event.preventDefault();
    };

    const onEnd = () => {
      if (start.y == null) return;
      const shouldRefresh = pullRef.current >= threshold;
      start.x = null;
      start.y = null;
      start.axis = null;
      reset();
      if (!shouldRefresh || refreshingRef.current) return;
      refreshingRef.current = true;
      setRefreshing(true);
      const minimumVisible = new Promise((resolve) => window.setTimeout(resolve, minVisibleMs));
      void Promise.allSettled([Promise.resolve(refreshRef.current()), minimumVisible]).then(() => {
        refreshingRef.current = false;
        setRefreshing(false);
      });
    };

    window.addEventListener("touchstart", onStart, { passive: true });
    window.addEventListener("touchmove", onMove, { passive: false });
    window.addEventListener("touchend", onEnd);
    window.addEventListener("touchcancel", onEnd);
    return () => {
      window.removeEventListener("touchstart", onStart);
      window.removeEventListener("touchmove", onMove);
      window.removeEventListener("touchend", onEnd);
      window.removeEventListener("touchcancel", onEnd);
    };
  }, [enabled, maxPull, minVisibleMs, threshold]);

  return { pull, refreshing };
}
