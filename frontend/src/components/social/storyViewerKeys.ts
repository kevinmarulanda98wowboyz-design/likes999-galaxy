const INTERACTIVE_SELECTOR =
  "button, a, input, textarea, select, [contenteditable='true']";

export function isStoryViewerInteractiveTarget(target: EventTarget | null | undefined): boolean {
  const element = target as Element | null;
  return Boolean(element?.closest?.(INTERACTIVE_SELECTOR));
}
