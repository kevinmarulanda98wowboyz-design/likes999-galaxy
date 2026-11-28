export const SMART_NAV_MOVE_THRESHOLD = 8;
export const SMART_NAV_TOP_OFFSET = 24;

/**
 * Decide whether the bottom bar should be hidden for a scroll sample.
 * Small movements keep the previous state, and the bar always returns at the
 * top of the page so the user never loses navigation in an empty document.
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
  return delta > 0;
}
