import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const source = readFileSync(join(root, "src/features/explore/VideoExplorePage.tsx"), "utf8");
const css = readFileSync(join(root, "src/features/explore/VideoExplorePage.module.css"), "utf8");

test("video explorer is an inline reel, not a thumbnail grid or modal", () => {
  assert.doesNotMatch(source, /VideoThumb|styles\.grid|role="dialog"|const \[selected/);
  assert.match(source, /data-testid="video-player"/);
  assert.match(source, /data-testid="video-slide"/);
  assert.match(source, /entries\.map\(/);
});

test("video ads stay in one small, labelled slot and never end the feed", () => {
  assert.match(source, /data-testid="video-ad-slide"/);
  assert.match(source, /const AD_AFTER = 6/);
  assert.match(source, /const AD_SECONDS = 20/);
  assert.match(source, /items\.length > AD_AFTER \+ 1/);
  assert.match(source, /onFinished/);
  assert.match(css, /\.adProgress/);
  assert.match(source, /data-ad-slot=\{ADSENSE_VIDEO_SLOT\}/);
  assert.match(css, /\.adCard :global\(ins\.adsbygoogle:not\(\[data-ad-status="filled"\]\)\)/);
  assert.doesNotMatch(source, /AD_EVERY/);
});

test("the reel exposes minimal tabs and all requested controls", () => {
  assert.match(source, /data-testid="video-tab-foryou"/);
  assert.match(source, /data-testid="video-tab-following"/);
  assert.match(source, /data-testid="video-like"/);
  assert.match(source, /data-testid="video-comments"/);
  assert.match(source, /data-testid="video-share"/);
  assert.match(source, /data-testid="video-author"/);
  assert.match(source, /data-testid="video-copy"/);
  assert.match(source, /video-mute/);
});

test("the add-friend control is absent only from the video player", () => {
  assert.doesNotMatch(source, /person_add/);
  assert.doesNotMatch(source, /toggleFollow/);
  assert.match(source, /GriidAvatar/);
});

test("tocar el vídeo activa el sonido y el doble toque da me gusta", () => {
  assert.match(source, /onVideoTap/);
  assert.match(source, /if \(wasMuted\) setMuted\(false\)/);
  assert.match(source, /doubleTapLike/);
  assert.match(source, /data-testid="video-heart-burst"/);
  assert.match(source, /lastTap\.current\.postId === post\.id/);
  assert.match(css, /\.heartBurst\s*\{[^}]*pointer-events: none/s);
  assert.match(css, /@keyframes heartBurst/);
});

test("playback is muted, inline, preloaded and pauses when the page is hidden", () => {
  assert.match(source, /playsInline/);
  assert.match(source, /autoPlay=\{active\}/);
  assert.match(source, /muted=\{muted\}/);
  assert.match(source, /preload=\{active \? "auto"/);
  assert.match(source, /visibilitychange/);
  assert.match(source, /video\.pause\(\)/);
  assert.match(source, /videoRefs\.current\.forEach/);
});

test("the reel fills the whole viewport instead of subtracting chrome heights", () => {
  assert.match(css, /height: 100dvh/);
  assert.doesNotMatch(css, /--reel-height/);
  assert.match(css, /object-fit: cover/);
  assert.match(css, /scroll-snap-type: y mandatory/);
  assert.doesNotMatch(css, /^\.grid\b/m);
  assert.doesNotMatch(css, /^\.thumb\b/m);
});

test("Explorar uses the immersive shell so the header and nav float over the video", () => {
  assert.match(source, /<GriidAppShell[^>]*immersive/);
  const nav = readFileSync(join(root, "src/design-system/components/navigation/navigation.module.css"), "utf8");
  assert.match(nav, /\.mainImmersive\s*\{[^}]*height: 100dvh/s);
  assert.match(nav, /\.mainImmersive\s*\{[^}]*padding: 0/s);
  assert.match(nav, /\.headerOverlay\s*\{[^}]*position: fixed/s);
  assert.match(nav, /\.navOverlay\s*\{[^}]*background: linear-gradient/s);
  assert.match(nav, /\.bodyImmersive \.desktopRail\s*\{[^}]*display: none/s);
});

test("desktop keeps a centered vertical stage with full content height", () => {
  assert.match(css, /@media \(min-width: 720px\)[\s\S]*calc\(100dvh \* 0\.5625\)/);
});

test("feed cards render vertical clips and natural photo aspect", () => {
  const card = readFileSync(join(root, "src/components/social/PostCard.tsx"), "utf8");
  const cardCss = readFileSync(join(root, "src/components/social/PostCard.module.css"), "utf8");
  assert.match(cardCss, /\.mediaLinkVideo\s*\{[^}]*aspect-ratio: 9 \/ 16/s);
  assert.match(cardCss, /\.mediaLinkImage\s*\{[^}]*aspect-ratio: auto/s);
  assert.match(cardCss, /\.mediaWide \.media\s*\{[^}]*object-fit: contain/s);
  assert.match(cardCss, /\.carouselTrack\s*\{[^}]*scroll-snap-type: x mandatory/s);
  assert.match(card, /data-testid="post-carousel"/);
  assert.match(card, /Array\.isArray\(galleryRaw\)/);
  assert.match(card, /new IntersectionObserver/);
});

test("profile posts use a three column vertical grid", () => {
  const grid = readFileSync(join(root, "src/features/profile/ProfilePostGrid.tsx"), "utf8");
  const gridCss = readFileSync(join(root, "src/features/profile/ProfilePostGrid.module.css"), "utf8");
  assert.match(gridCss, /grid-template-columns: repeat\(3, minmax\(0, 1fr\)\)/);
  assert.match(gridCss, /\.thumb\s*\{[^}]*aspect-ratio: 3 \/ 4/s);
  assert.match(gridCss, /\.thumb img\s*\{[^}]*object-fit: cover/s);
  assert.match(grid, /data-testid="profile-post-grid"/);
  assert.match(grid, /to=\{`\/p\/\$\{post\.id\}`\}/);
});

test("the tabs are centered, text-only and free of underlines", () => {
  assert.match(css, /\.scopeTabs\s*\{[^}]*position: absolute[^}]*left: 50%[^}]*justify-content: center[^}]*transform: translateX\(-50%\)[^}]*\}/s);
  assert.match(css, /\.scopeTab\s*\{[^}]*background: transparent[^}]*text-align: center/s);
  assert.match(css, /\.scopeTabActive\s*\{[^}]*color: #fff/s);
  assert.doesNotMatch(css, /\.scopeTab::after/);
});
