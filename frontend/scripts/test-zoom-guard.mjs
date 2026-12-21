import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const index = read("../index.html");
const appCss = read("../src/styles/app.css");
const zoomGuard = read("../src/lib/zoomGuard.ts");
const main = read("../src/main.tsx");
const viewer = read("../src/features/photo-viewer/PhotoViewerPage.tsx");
const viewerCss = read("../src/features/photo-viewer/PhotoViewerPage.module.css");
const postCard = read("../src/components/PostCard.tsx");
const storyStudio = read("../src/features/stories/StoryStudio.tsx");
const framing = read("../src/features/profile/PhotoFramingEditor.tsx");

test("el navegador no puede ampliar la página", () => {
  assert.match(index, /maximum-scale=1\.0/);
  assert.match(index, /user-scalable=no/);
  assert.match(appCss, /html, body \{ touch-action: pan-x pan-y;[^}]*\}/);
});

test("el guardia bloquea gestos, rueda con Ctrl y atajos de zoom", () => {
  assert.match(zoomGuard, /gesturestart/);
  assert.match(zoomGuard, /gesturechange/);
  assert.match(zoomGuard, /gestureend/);
  assert.match(zoomGuard, /event\.ctrlKey \|\| event\.metaKey/);
  assert.match(zoomGuard, /event\.preventDefault\(\)/);
  assert.match(zoomGuard, /ZOOM_KEYS = new Set\(\["\+", "-", "="\]\)/);
  assert.match(zoomGuard, /data-pinch-zoom/);
  assert.match(main, /installZoomGuard\(\)/);
});

test("sólo la foto abierta conserva pinza y doble toque para ampliar", () => {
  assert.match(viewer, /type Mode = "idle" \| "drag" \| "pan" \| "swipe" \| "pinch";/);
  assert.match(viewer, /toggleZoomAt/);
  assert.match(viewer, /Pellizca o toca dos veces para ampliar/);
  assert.match(viewer, /scale\(\$\{scale\}\)/);
  assert.match(viewer, /data-pinch-zoom/);
  assert.match(viewerCss, /\.pv \{[\s\S]*?touch-action: none;/);
  assert.match(postCard, /style=\{\{ cursor: "zoom-in" \}\}/);
});

test("los editores conservan el zoom porque forma parte del recorte", () => {
  assert.match(storyStudio, /story-media-zoom/);
  assert.match(storyStudio, /data-pinch-zoom/);
  assert.match(framing, /aria-label="Nivel de zoom"/);
  assert.match(framing, /data-pinch-zoom/);
});
