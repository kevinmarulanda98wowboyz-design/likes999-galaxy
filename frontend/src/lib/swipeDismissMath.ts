export type SwipeDismissDrag = {
  x: number;
  scale: number;
  opacity: number;
  blur: number;
};

export const SWIPE_DISMISS_THRESHOLD = 90;

export function swipeDismissDrag(dx: number, viewportWidth: number): SwipeDismissDrag {
  const limit = Math.max(140, Math.abs(viewportWidth) * 0.35);
  const progress = Math.min(1, Math.abs(dx) / limit);
  return {
    x: dx,
    scale: 1 - progress * 0.14,
    opacity: Math.max(0.08, 1 - progress * 0.82),
    blur: progress * 10
  };
}

export function swipeDismissOut(direction: number, viewportWidth: number): SwipeDismissDrag {
  const distance = Math.max(420, Math.abs(viewportWidth));
  return { ...swipeDismissDrag(direction * distance, viewportWidth), opacity: 0 };
}
