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
