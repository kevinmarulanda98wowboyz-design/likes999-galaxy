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
  assert.match(source, /items\.map\(/);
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

test("playback is muted, inline, preloaded and pauses when the page is hidden", () => {
  assert.match(source, /playsInline/);
  assert.match(source, /autoPlay=\{active\}/);
  assert.match(source, /muted=\{muted\}/);
  assert.match(source, /preload=\{active \? "auto"/);
  assert.match(source, /visibilitychange/);
  assert.match(source, /video\.pause\(\)/);
  assert.match(source, /videoRefs\.current\.forEach/);
});

test("the layout fills the available viewport and centers a vertical frame", () => {
  assert.match(css, /height: var\(--reel-height\)/);
  assert.match(css, /object-fit: cover/);
  assert.match(css, /scroll-snap-type: y mandatory/);
  assert.match(css, /max-width: 430px/);
  assert.doesNotMatch(css, /^\.grid\b/m);
  assert.doesNotMatch(css, /^\.thumb\b/m);
});

test("the tabs are text-only with a discreet active indicator", () => {
  assert.match(css, /\.scopeTab\s*\{[^}]*background: transparent/s);
  assert.match(css, /\.scopeTabActive::after\s*\{[^}]*opacity: 1/s);
  assert.match(css, /\.scopeTab::after\s*\{[^}]*height: 2px/s);
});
