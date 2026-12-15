import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  addLocationLayer,
  addStickerLayer,
  addTextLayer,
  addTimeLayer,
  cycleAlign,
  cycleHighlight,
  cycleStyle,
  layerTransform,
  MAX_LAYERS,
  MAX_SCALE,
  MIN_SCALE,
  normalizeLayers,
  raiseLayer,
  removeLayer,
  updateLayer
} from "../src/features/stories/storyLayers.ts";

test("addTextLayer usa coordenadas normalizadas y recorta espacios", () => {
  const layers = addTextLayer([], "  Booyah   hoy  ");
  assert.equal(layers.length, 1);
  assert.equal(layers[0].kind, "text");
  assert.equal(layers[0].text, "Booyah hoy");
  assert.ok(layers[0].x >= 0 && layers[0].x <= 1);
  assert.ok(layers[0].y >= 0 && layers[0].y <= 1);
});

test("el editor respeta el tope de capas", () => {
  let layers = [];
  for (let index = 0; index < MAX_LAYERS + 3; index += 1) {
    layers = addTextLayer(layers, `capa ${index}`);
  }
  assert.equal(layers.length, MAX_LAYERS);
  assert.equal(addTimeLayer(layers).length, MAX_LAYERS);
  assert.equal(addStickerLayer(layers, "🔥").length, MAX_LAYERS);
  assert.equal(addLocationLayer(layers, "Bermuda").length, MAX_LAYERS);
});

test("updateLayer acota posición, escala y rotación", () => {
  const [layer] = addTextLayer([], "hola");
  const moved = updateLayer([layer], layer.id, { x: 4, y: -2, scale: 99, rotate: 99 })[0];
  assert.equal(moved.x, 1.2);
  assert.equal(moved.y, -0.2);
  assert.equal(moved.scale, MAX_SCALE);
  assert.ok(moved.rotate <= Math.PI * 2);
  const tiny = updateLayer([layer], layer.id, { scale: -1 })[0];
  assert.equal(tiny.scale, MIN_SCALE);
});

test("texto cambia fondo, tipografía y alineación sin perder la capa", () => {
  const [layer] = addTextLayer([], "uno");
  const highlighted = cycleHighlight([layer], layer.id)[0];
  const styled = cycleStyle([layer], layer.id)[0];
  const aligned = cycleAlign([layer], layer.id)[0];
  assert.equal(highlighted.kind, "text");
  assert.equal(highlighted.highlight, 1);
  assert.equal(styled.style, 1);
  assert.equal(aligned.align, "center");
});

test("raiseLayer y removeLayer solo afectan la capa pedida", () => {
  let layers = addTextLayer([], "uno");
  layers = addTextLayer(layers, "dos");
  const first = layers[0];
  const front = raiseLayer(layers, first.id, "front");
  assert.equal(front[front.length - 1].id, first.id);
  const back = raiseLayer(front, first.id, "back");
  assert.equal(back[0].id, first.id);
  const remaining = removeLayer(back, first.id);
  assert.equal(remaining.length, 1);
  assert.equal(remaining[0].text, "dos");
});

test("normalizeLayers descarta datos inválidos y acota los válidos", () => {
  const layers = normalizeLayers([
    { id: "a", kind: "text", text: "  hola  ", x: 5, y: -3, scale: 99, style: 9, highlight: 9 },
    { id: "a", kind: "text", text: "duplicada" },
    { id: "b", kind: "sticker", sticker: "🔥" },
    { id: "c", kind: "location", label: "  Bermuda  " },
    { id: "d", kind: "unknown" },
    null
  ]);
  assert.equal(layers.length, 3);
  assert.equal(layers[0].text, "hola");
  assert.equal(layers[0].x, 1.2);
  assert.equal(layers[0].y, -0.2);
  assert.equal(layers[0].scale, MAX_SCALE);
  assert.equal(layers[0].style, 2);
  assert.equal(layers[1].kind, "sticker");
  assert.equal(layers[2].label, "Bermuda");
});

test("layerTransform usa fracciones del lienzo, no píxeles fijos", () => {
  const [layer] = addTextLayer([], "hola");
  const transform = layerTransform(layer, 1080, 1920);
  assert.ok(transform.includes(`${layer.x * 1080}px`));
  assert.ok(transform.includes(`${layer.y * 1920}px`));
});

test("el editor no vuelve a posicionar capas con left/top en píxeles", () => {
  const source = readFileSync(
    new URL("../src/features/stories/StoryLayerView.tsx", import.meta.url),
    "utf8"
  );
  assert.ok(source.includes("layerTransform"));
  assert.ok(!source.includes("left: layer.x"));
  assert.ok(!source.includes("top: layer.y"));
});
