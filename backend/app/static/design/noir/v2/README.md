# GRIID Noir Complete Visual System v2

A production-oriented visual asset library that extends (does not replace) `GRIID_NOIR_COMPLETE_VISUAL_ASSET_PACK_v1`.

## Visual direction
Graphite and silver form the stable foundation. Gold is reserved for premium emphasis; ocean blue, emerald, orchid and coral distinguish social, progress, creator and event surfaces. The result should feel like a polished professional social network, not a monochrome dashboard or a neon game UI.

## Included
- Brand marks and light/dark wordmarks; app icon.
- 16 individually exported 512×512 WebP character portraits.
- 12 individual SVG profile frames.
- 12 SVG badges and 8 SVG medals.
- 24 individual SVG navigation/action icons.
- 12 section banners and 8 profile covers.
- 5 coin variants and 4 reward chests.
- 5 atmospheric background SVGs and 6 UI decoration elements.
- Contact sheet, asset manifest, screen mapping and OpenHands integration guide.

## File conventions
- SVG: scalable UI/brand/frame/icon artwork; use as external files or CSS backgrounds.
- WebP: avatar portrait imagery, 512×512.
- Use `object-fit: cover` for square avatar portraits. Apply frames as an overlay around the avatar; do not bake the frame into the portrait.
- Banner SVG viewBox: 1200×420. Profile cover SVG viewBox: 1200×520.
- All files are individually named and addressable. Do not use the preview contact sheet as a production asset.

## Integration safety
This package is artwork and documentation, not application code. OpenHands must inspect current templates and `griid_assets.py`, map exact paths, preserve existing asset URLs where in use, and avoid overwriting existing Noir files without a path-by-path diff. Existing user-generated media and business data must remain untouched.

## Limitations
Generated portraits are fictional stock-style character artwork, not identifiable real people. This package does not claim that every route is migrated; it provides resources and a screen mapping for the implementation phase. Validate contrast, responsive crops and accessibility in the actual app before deployment.
