/**
 * Layout constants that cannot be expressed as CSS custom properties.
 * Breakpoints are provisional architecture defaults, not extracted from Stitch.
 */
export const GRIID_BREAKPOINTS = {
  mobile: 480,
  tablet: 768,
  desktop: 1024
} as const;

export const GRIID_LAYOUT = {
  headerHeight: 64,
  bottomNavHeight: 64,
  touchMin: 48,
  contentMax: 760
} as const;
