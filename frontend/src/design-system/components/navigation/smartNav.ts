export const SMART_NAV_MOVE_THRESHOLD = 8;
export const SMART_NAV_HIDE_THRESHOLD = 18;
export const SMART_NAV_SHOW_THRESHOLD = 10;
export const SMART_NAV_TOP_OFFSET = 24;

/**
 * Decide whether the bottom bar should be hidden for a scroll sample.
 * Hiding needs a slightly larger downward gesture than showing, which keeps a
 * dense feed from making the bar flicker between two adjacent samples. Small
 * movements keep the previous state, and the bar always returns at the top so
 * navigation never disappears in an empty document.
 */
export function nextNavVisibility(
  previous: boolean,
  lastY: number,
  currentY: number,
  threshold = SMART_NAV_MOVE_THRESHOLD,
  topOffset = SMART_NAV_TOP_OFFSET
): boolean {
  const y = Math.max(0, currentY);
  if (y <= topOffset) return false;
  const delta = y - lastY;
  if (Math.abs(delta) < threshold) return previous;
  if (previous) return delta >= -Math.max(threshold, SMART_NAV_SHOW_THRESHOLD);
  return delta > Math.max(threshold, SMART_NAV_HIDE_THRESHOLD);
}
