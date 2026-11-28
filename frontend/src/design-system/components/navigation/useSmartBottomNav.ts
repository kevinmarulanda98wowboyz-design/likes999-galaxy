import { useEffect, useRef, useState } from "react";
import { nextNavVisibility, SMART_NAV_MOVE_THRESHOLD } from "./smartNav";

/**
 * Global scroll-direction state for the bottom navigation.
 *
 * The shell owns this hook, so pages never register their own scroll listeners.
 * The listener is passive, coalesced with requestAnimationFrame, and removed on
 * route changes/unmount. Focus inside a form always brings the bar back so the
 * keyboard and bottom sheets never leave the user without controls.
 */
export function useSmartBottomNav(resetKey?: string) {
  const [hidden, setHidden] = useState(false);
  const hiddenRef = useRef(false);
  const lastYRef = useRef(0);
  const frameRef = useRef<number | null>(null);

  useEffect(() => {
    hiddenRef.current = false;
    setHidden(false);
    lastYRef.current = Math.max(0, window.scrollY);

    const setNavHidden = (next: boolean) => {
      if (hiddenRef.current === next) return;
      hiddenRef.current = next;
      setHidden(next);
    };

    const onScroll = () => {
      if (frameRef.current !== null) return;
      frameRef.current = window.requestAnimationFrame(() => {
        frameRef.current = null;
        const y = Math.max(0, window.scrollY);
        const delta = y - lastYRef.current;
        if (Math.abs(delta) < SMART_NAV_MOVE_THRESHOLD) return;
        const next = nextNavVisibility(hiddenRef.current, lastYRef.current, y);
        lastYRef.current = y;
        setNavHidden(next);
      });
    };

    const showForFocus = (event: FocusEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true']")) {
        setNavHidden(false);
      }
    };

    const showOnOrientation = () => setNavHidden(false);

    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("orientationchange", showOnOrientation);
    document.addEventListener("focusin", showForFocus);

    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("orientationchange", showOnOrientation);
      document.removeEventListener("focusin", showForFocus);
      if (frameRef.current !== null) window.cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    };
  }, [resetKey]);

  return hidden;
}
