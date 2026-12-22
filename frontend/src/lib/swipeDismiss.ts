import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent
} from "react";
import {
  SWIPE_DISMISS_THRESHOLD,
  swipeDismissDrag,
  swipeDismissOut,
  type SwipeDismissDrag
} from "./swipeDismissMath";

type SwipeState = SwipeDismissDrag & {
  active: boolean;
  dismissing: boolean;
};

const IDLE: SwipeState = { x: 0, scale: 1, opacity: 1, blur: 0, active: false, dismissing: false };

type Gesture = {
  startX: number;
  startY: number;
  dx: number;
  axis: "x" | "y" | null;
  pointerId: number;
  target: HTMLElement;
};

export function useSwipeDismiss({
  onDismiss,
  disabled = false,
  threshold = SWIPE_DISMISS_THRESHOLD
}: {
  onDismiss: () => void;
  disabled?: boolean;
  threshold?: number;
}) {
  const [state, setState] = useState<SwipeState>(IDLE);
  const gesture = useRef<Gesture | null>(null);
  const dismissRef = useRef(onDismiss);
  const timer = useRef<number | null>(null);
  const done = useRef(false);
  const suppressClick = useRef(false);

  dismissRef.current = onDismiss;

  useEffect(() => () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
  }, []);

  const reset = useCallback(() => {
    gesture.current = null;
    setState(IDLE);
  }, []);

  const onPointerDown = (event: ReactPointerEvent<HTMLElement>) => {
    if (disabled || done.current) return;
    if (event.pointerType === "mouse" && event.button !== 0) return;
    suppressClick.current = false;
    gesture.current = {
      startX: event.clientX,
      startY: event.clientY,
      dx: 0,
      axis: null,
      pointerId: event.pointerId,
      target: event.currentTarget
    };
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLElement>) => {
    const current = gesture.current;
    if (!current) return;
    const dx = event.clientX - current.startX;
    const dy = event.clientY - current.startY;
    if (!current.axis && Math.max(Math.abs(dx), Math.abs(dy)) > 6) {
      current.axis = Math.abs(dx) >= Math.abs(dy) ? "x" : "y";
      if (current.axis === "x") {
        try {
          current.target.setPointerCapture(current.pointerId);
        } catch {
          /* captura opcional */
        }
      }
    }
    if (current.axis !== "x") return;
    event.preventDefault();
    current.dx = dx;
    if (Math.abs(dx) > 8) suppressClick.current = true;
    setState({ ...swipeDismissDrag(dx, window.innerWidth), active: true, dismissing: false });
  };

  const finish = (event: ReactPointerEvent<HTMLElement>) => {
    const current = gesture.current;
    if (!current) return;
    gesture.current = null;
    if (current.axis !== "x" || Math.abs(current.dx) < threshold) {
      reset();
      return;
    }
    const direction = current.dx >= 0 ? 1 : -1;
    setState({ ...swipeDismissOut(direction, window.innerWidth), active: false, dismissing: true });
    done.current = true;
    timer.current = window.setTimeout(() => {
      timer.current = null;
      dismissRef.current();
    }, 190);
    try {
      current.target.releasePointerCapture(event.pointerId);
    } catch {
      /* el puntero ya se liberó */
    }
  };

  const onPointerCancel = () => reset();

  const onClickCapture = (event: React.MouseEvent<HTMLElement>) => {
    if (suppressClick.current || done.current) {
      suppressClick.current = false;
      event.preventDefault();
      event.stopPropagation();
    }
  };

  const style: CSSProperties = {
    transform: `translate3d(${state.x}px, 0, 0) scale(${state.scale})`,
    opacity: state.opacity,
    filter: state.blur > 0.05 ? `blur(${state.blur}px)` : undefined,
    transition: state.active || state.dismissing
      ? "none"
      : "transform 220ms cubic-bezier(.2,.8,.2,1), opacity 220ms ease, filter 220ms ease",
    touchAction: "pan-y",
    willChange: "transform, opacity"
  };

  return {
    dragging: state.active,
    dismissing: state.dismissing,
    style,
    handlers: { onPointerDown, onPointerMove, onPointerUp: finish, onPointerCancel },
    onClickCapture
  };
}
