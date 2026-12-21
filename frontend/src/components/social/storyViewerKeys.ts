const INTERACTIVE_SELECTOR =
  "button, a, input, textarea, select, [contenteditable='true']";

export function isStoryViewerInteractiveTarget(target: EventTarget | null | undefined): boolean {
  const element = target as Element | null;
  return Boolean(element?.closest?.(INTERACTIVE_SELECTOR));
}

export type StoryViewerSwipe = "previous" | "next" | "close" | null;

/** Horizontal swipe changes story; any vertical swipe dismisses the viewer. */
export function storyViewerSwipe(dx: number, dy: number): StoryViewerSwipe {
  if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy)) {
    return dx < 0 ? "next" : "previous";
  }
  if (Math.abs(dy) > 80 && Math.abs(dy) > Math.abs(dx)) {
    return "close";
  }
  return null;
}

export type StoryViewerDrag = {
  y: number;
  scale: number;
  opacity: number;
  blur: number;
};

/** Progreso visual del arrastre vertical: se encoge, se desvanece y se difumina. */
export function storyViewerDrag(dy: number, viewportHeight: number): StoryViewerDrag {
  const limit = Math.max(180, Math.abs(viewportHeight) * 0.45);
  const progress = Math.min(1, Math.abs(dy) / limit);
  return {
    y: dy,
    scale: 1 - progress * 0.14,
    opacity: Math.max(0.08, 1 - progress * 0.82),
    blur: progress * 12
  };
}
